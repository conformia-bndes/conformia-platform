from datetime import datetime, timedelta
from io import BytesIO

from pypdf import PdfReader

from app.core.config import settings
from app.db.models.compliance import AuditLog, ComplianceCheck
from app.db.models.document import Document
from app.db.models.review import ReviewEvent


def _document(n: int) -> Document:
    return Document(
        id=f"doc-{n:03}",
        filename=f"{n}.pdf",
        original_filename=f"Certidão {n:03}.pdf",
        content_type="application/pdf",
        file_size=20,
        storage_path=f"s3://documents/{n}.pdf",
        status="COMPLETED",
        created_at=datetime(2026, 1, 1) + timedelta(minutes=n),
    )


def test_current_report_pdf_is_deterministic_and_tracks_review(client, db_session, tmp_path):
    doc = _document(1)
    db_session.add(doc)
    db_session.flush()
    db_session.add(
        ComplianceCheck(
            document_id=doc.id,
            rule_id="R01",
            rule_title="Situação fiscal",
            category="Fiscal",
            status="MANUAL_REVIEW_REQUIRED",
            checker_type="DETERMINISTIC",
            findings="Revisão necessária.",
            evidence={"citations": [{"text": "Certidão válida até março.", "page": 2}]},
            created_at=datetime(2026, 1, 2),
        )
    )
    db_session.commit()
    url = "/api/v1/compliance/results/doc-001/pdf"
    response = client.get(url)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.content == client.get(url).content
    (tmp_path / "report.pdf").write_bytes(response.content)

    def extract(data):
        return "\n".join(page.extract_text() for page in PdfReader(BytesIO(data)).pages)

    text = extract(response.content)
    assert "Página 2: Certidão válida até março." in text
    assert "SHA-256 do original: Não registrado" in text
    assert "NO_REVIEW" in text and "MANUAL_REVIEW_REQUIRED" in text
    prop = ReviewEvent(
        document_id=doc.id,
        event_type="PROPOSED",
        decision="EXCEPTION",
        actor_id="maker",
        actor_role="ANALISTA",
        justification="Exceção por motivo documentado.",
        created_at=datetime(2026, 1, 3),
    )
    db_session.add(prop)
    db_session.flush()
    db_session.add(
        ReviewEvent(
            document_id=doc.id,
            event_type="CONFIRMED",
            resolves_id=prop.id,
            actor_id="checker",
            actor_role="AUDITOR",
            justification="Conferência concluída.",
            created_at=datetime(2026, 1, 4),
        )
    )
    db_session.commit()
    final = client.get(url)
    assert response.content != final.content
    assert "FINAL" in extract(final.content) and "EXCEPTION" in extract(final.content)
    assert "maker" in extract(final.content) and "checker" in extract(final.content)
    assert db_session.query(AuditLog).count() == 0


def test_report_requires_checks_and_authorization(client, db_session, monkeypatch):
    db_session.add(_document(1))
    db_session.commit()
    url = "/api/v1/compliance/results/doc-001/pdf"
    assert client.get(url).status_code == 404
    monkeypatch.setattr(settings, "ALLOW_ANONYMOUS_ACCESS", False)
    assert client.get(url).status_code == 401
