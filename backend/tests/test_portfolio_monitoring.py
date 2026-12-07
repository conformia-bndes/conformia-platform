"""Regressao RF14: carteira, avisos e outbox SMTP."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import smtplib
import ssl
from threading import Barrier

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.v1.endpoints import portfolio
from app.core.config import settings
from app.core.security import Principal
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.db.models.portfolio import CreditOperation, ExpiryDelivery, PortfolioDocument, Revalidation
from app.db.models.review import ReviewEvent
from app.services.revalidation import revalidate_batch, ScheduledChecker
from app.core.celery_app import celery
from app.db.session import Base
from app.main import app
from app.services import delivery, expiry_service
from app.services.portfolio import insert_once
from app.idp.parser import extract_fields_and_evidence

TODAY = date(2026, 12, 1)
ROOT = "/api/v1/portfolio"


def seed(db, id_, active=True, legacy=False):
    message = (
        "CERTIDAO NEGATIVA DE DEBITOS RELATIVOS AOS TRIBUTOS FEDERAIS E A DIVIDA "
        "ATIVA DA UNIAO. Valida ate: 15/12/2026."
    )
    parsed = extract_fields_and_evidence(message).model_dump(mode="json")
    db.add(
        Document(
            id=id_,
            filename="x.pdf",
            original_filename="x.pdf",
            content_type="application/pdf",
            file_size=8,
            storage_path="x",
            status="COMPLETED",
            extracted_text=message,
            extracted_metadata={} if legacy else {"extraction": parsed},
        )
    )
    db.add(CreditOperation(reference=id_, active=active))
    db.flush()
    db.add(PortfolioDocument(operation_ref=id_, document_id=id_))
    db.commit()


def test_daily_snapshot_is_independent_from_human_review(client, db_session):
    seed(db_session, "active", legacy=True)
    seed(db_session, "closed", active=False)
    proposal = ReviewEvent(
        document_id="active",
        event_type="PROPOSED",
        decision="APPROVE",
        justification="Conferido pelo analista.",
        actor_id="maker",
        actor_role="ANALISTA",
        report_status="COMPLIANT",
    )
    db_session.add(proposal)
    db_session.flush()
    db_session.add(
        ReviewEvent(
            document_id="active",
            event_type="CONFIRMED",
            decision=None,
            justification="Conferido por segundo analista.",
            actor_id="checker",
            actor_role="ADMIN",
            resolves_id=proposal.id,
        )
    )
    db_session.commit()
    assert revalidate_batch(db_session, TODAY, 1) == 1
    db_session.commit()
    assert revalidate_batch(db_session, TODAY, 1) == 0
    assert revalidate_batch(db_session, date(2026, 12, 16), 1) == 1
    db_session.commit()
    versions = db_session.query(Revalidation).order_by(Revalidation.reference_date).all()
    assert [v.document_id for v in versions] == ["active", "active"]
    assert versions[-1].report["overall_status"] == "NON_COMPLIANT"
    assert len(versions[-1].report["rules_sha256"]) == 64
    assert versions[-1].review_state == "FINAL"
    doc = db_session.get(Document, "active")
    assert "extraction" in doc.extracted_metadata and not doc.compliance_checks
    assert db_session.query(ReviewEvent).count() == 2
    assert all(e.details["llm_calls"] == 0 for e in db_session.query(AuditLog))
    response = client.get(ROOT + "/revalidations?limit=1")
    assert response.status_code == 200
    assert response.json()[0]["overall_status"] == "NON_COMPLIANT"
    assert response.json()[0]["review_state"] == "FINAL"


def test_beat_registers_all_tasks_and_semantics_have_zero_llm_quota():
    from app.core.celery_app import reconcile_stale_processing_task
    from app.services import portfolio_tasks

    scheduled = {s["task"] for s in celery.conf.beat_schedule.values()}
    assert scheduled == {
        portfolio_tasks.deliver.name,
        portfolio_tasks.expiry.name,
        portfolio_tasks.revalidate.name,
        reconcile_stale_processing_task.name,
    }
    assert ScheduledChecker().evaluate_rule({}, "texto")["status"] == "MANUAL_REVIEW_REQUIRED"


def test_portfolio_admin_and_audit(client, db_session):
    seed(db_session, "sample", active=False)
    assert not client.get(ROOT + "/access").json()["administer"]
    assert client.put(ROOT + "/operations/test", json={"active": True}).status_code == 401
    app.dependency_overrides[portfolio.admin] = lambda: Principal("admin", "ADMIN")
    assert client.put(ROOT + "/operations/test", json={"active": True}).status_code == 204
    link = ROOT + "/operations/test/documents/sample"
    assert client.put(link).status_code == 204
    assert client.put(link).status_code == 204
    assert client.get(ROOT + "/operations/test/documents").json() == ["sample"]
    assert client.delete(link).status_code == 204
    assert client.get(ROOT + "/operations/test/documents").json() == []
    assert db_session.query(AuditLog).filter_by(action="PORTFOLIO_LINKED").count() == 1


def queue_smtp(db_session, monkeypatch):
    monkeypatch.setattr(settings, "EXPIRY_CHANNEL", "smtp")
    monkeypatch.setattr(settings, "SMTP_TO", "oversight@example.invalid")
    monkeypatch.setattr(settings, "SMTP_FROM", "alerts@example.invalid")
    seed(db_session, "active")
    seed(db_session, "closed", active=False)
    for expected in [(1, 0), (0, 1)]:
        assert (
            expiry_service.emit_expiry_alerts(
                db_session, None, today=TODAY, days=30, performed_by="worker"
            )
            == expected
        )
        db_session.commit()


def test_smtp_retries_only_after_definite_failure(db_session, monkeypatch):
    queue_smtp(db_session, monkeypatch)
    messages = []

    def transmit(message):
        messages.append(message)
        return "PENDING" if len(messages) == 1 else "SENT"

    monkeypatch.setattr(delivery, "_send_smtp", transmit)
    assert delivery.dispatch_batch(db_session, 10) == 0
    row = db_session.query(ExpiryDelivery).one()
    assert row.state == "PENDING" and row.attempts == 1
    assert delivery.dispatch_batch(db_session, 10) == 0
    row.available_at = datetime.utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert delivery.dispatch_batch(db_session, 10) == 1
    assert delivery.dispatch_batch(db_session, 10) == 0
    assert messages[0]["Message-ID"] == messages[1]["Message-ID"]


def test_stale_claim_requires_operator_resolution(db_session, monkeypatch, client):
    queue_smtp(db_session, monkeypatch)
    row = db_session.query(ExpiryDelivery).one()
    row.state, row.available_at = "SENDING", datetime.utcnow() - timedelta(hours=1)
    db_session.commit()
    assert delivery.dispatch_batch(db_session, 10) == 0
    assert row.state == "UNCERTAIN"
    app.dependency_overrides[portfolio.admin] = lambda: Principal("admin", "ADMIN")
    assert (
        client.post(
            f"{ROOT}/deliveries/{row.id}/resolve", json={"action": "confirm_sent"}
        ).status_code
        == 204
    )
    assert row.state == "SENT"


def test_smtp_validates_tls_and_treats_lost_ack_as_uncertain(db_session, monkeypatch):
    queue_smtp(db_session, monkeypatch)
    monkeypatch.setattr(settings, "SMTP_TLS", "starttls")

    class Relay:
        def __init__(self, *args, **kwargs):
            self.secure = False

        def starttls(self, context):
            assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
            self.secure = True

        def send_message(self, message):
            assert self.secure and message["Message-ID"]
            raise smtplib.SMTPServerDisconnected()

        def close(self):
            pass

    monkeypatch.setattr(smtplib, "SMTP", Relay)
    assert delivery.dispatch_batch(db_session, 10) == 0
    assert db_session.query(ExpiryDelivery).one().state == "UNCERTAIN"


def test_duplicate_reservation_from_independent_sessions(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'workers.db'}")
    Base.metadata.create_all(eng)
    barrier = Barrier(2)

    def insert_competing(_):
        with Session(eng) as db:
            barrier.wait(timeout=5)
            inserted = insert_once(db, CreditOperation, {"reference": "one", "active": True})
            db.commit()
            return inserted

    try:
        with ThreadPoolExecutor(2) as workers:
            assert sorted(workers.map(insert_competing, range(2))) == [False, True]
    finally:
        eng.dispose()
