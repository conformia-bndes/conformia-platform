"""Regressao H6: expiracao preguicosa e condicional, sem sobrescrever o resultado do worker."""

import pytest

from app.core.config import settings
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.services.document_recovery import TIMEOUT_CODE, expire_stale_processing_documents
from tests.processing_harness import stale_timestamp, utc_naive_now

pytest_plugins = ["tests.processing_harness"]

TIMEOUT = 600


@pytest.fixture
def timeout_setting(monkeypatch):
    monkeypatch.setattr(settings, "PROCESSING_TIMEOUT_SECONDS", TIMEOUT)
    return TIMEOUT


def test_lazy_expiry_does_not_overwrite_document_completed_by_worker(
    processing_env, timeout_setting
):
    env = processing_env
    env.add_document(
        "doc-lazy-1",
        status="PROCESSING",
        updated_at=stale_timestamp(TIMEOUT + 300),
        processing_attempt=1,
    )
    db = env.session_factory()
    try:
        stale_docs = db.query(Document).all()
        # O worker conclui o documento depois da leitura feita pela consulta.
        with env.session_factory() as worker:
            worker.query(Document).filter(Document.id == "doc-lazy-1").update(
                {"status": "COMPLETED", "updated_at": utc_naive_now()},
                synchronize_session=False,
            )
            worker.commit()

        updated = expire_stale_processing_documents(db, stale_docs)
    finally:
        db.close()

    assert updated is False
    assert env.read("doc-lazy-1").status == "COMPLETED"
    assert env.count_audit("doc-lazy-1", "PROCESSING_TIMEOUT") == 0


def test_lazy_expiry_expires_stale_processing_document_with_audit(processing_env, timeout_setting):
    env = processing_env
    env.add_document(
        "doc-lazy-2",
        status="PROCESSING",
        updated_at=stale_timestamp(TIMEOUT + 300),
        processing_attempt=1,
    )
    with env.session_factory() as db:
        docs = db.query(Document).all()
        updated = expire_stale_processing_documents(db, docs)

    assert updated is True
    doc = env.read("doc-lazy-2")
    assert doc.status == "EXTRACTION_FAILED"
    assert doc.extracted_metadata["error_detail"]["code"] == TIMEOUT_CODE
    assert env.count_audit("doc-lazy-2", "PROCESSING_TIMEOUT") == 1
    with env.session_factory() as db:
        audit = db.query(AuditLog).filter_by(entity_id="doc-lazy-2").one()
        assert audit.details["attempt"] == 1
