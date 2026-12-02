from datetime import datetime, timedelta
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


def test_filter_and_queue_across_pages(client, db_session):
    db_session.add_all([_document(n) for n in range(61)])
    db_session.flush()
    proposed = ReviewEvent(
        document_id="doc-001",
        event_type="PROPOSED",
        decision="REJECT",
        justification="Os dados não correspondem às evidências.",
        actor_id="maker",
        actor_role="ANALISTA",
        created_at=datetime(2026, 1, 2),
    )
    db_session.add(proposed)
    db_session.flush()
    db_session.add(
        ReviewEvent(
            document_id="doc-001",
            event_type="RETURNED",
            resolves_id=proposed.id,
            justification="Revisar os dados novamente.",
            actor_id="checker",
            actor_role="AUDITOR",
            created_at=datetime(2026, 1, 3),
        )
    )
    db_session.commit()
    url = "/api/v1/documents"
    page = client.get(url, params={"limit": 10, "skip": 50, "active_document_id": "doc-010"}).json()
    assert [item["id"] for item in page["items"]] == [f"doc-{n:03}" for n in range(10, 0, -1)]
    assert page["counts"]["RETURNED"] == 1 and page["counts"]["NO_REVIEW"] == 60
    assert page["queue"]["current_index"] == 50
    assert page["queue"]["previous_doc"]["id"] == "doc-011"
    assert page["queue"]["next_doc"]["id"] == "doc-009"
    result = client.get(url, params={"search": "001", "filter_by": "RETURNED"}).json()
    assert result["total"] == 1 and result["items"][0]["review_state"] == "RETURNED"
    assert client.get(url, params={"search": "%"}).json()["total"] == 0
    assert client.get(url, params={"filter_by": "invalid"}).status_code == 422
