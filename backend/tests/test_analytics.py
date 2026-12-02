from datetime import datetime, timezone

from pydantic import ValidationError
import pytest

from app.db.models.compliance import AuditLog
from app.schemas.analytics import EvalRunReport
from app.services.analytics_service import save_eval_run


def example_report() -> dict:
    return {
        "run_id": "a18ae990-5728-4a16-a503-cd7955c7c537",
        "origin": "synthetic",
        "app_commit": "e" * 40,
        "corpus_sha256": "d" * 64,
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "reference_date": "2026-10-29",
        "metrics": [
            {
                "document_type": "CND_FEDERAL",
                "documents": 6,
                "correct": 5,
                "false_positives": 0,
                "fields_expected": 8,
                "fields_correct": 6,
                "reference_characters": 120,
                "edit_distance": 3,
            }
        ],
    }


def test_dashboard_operational_events_and_eval_reimport(client, db_session):
    db_session.add_all(
        [
            AuditLog(
                entity_type="DOCUMENT",
                entity_id="old-document",
                action="COMPLIANCE_EVALUATION",
                details={
                    "overall_status": "COMPLIANT",
                    "trigger": "CELERY_WORKER",
                    "document_type": "CND_FEDERAL",
                },
            ),
            AuditLog(
                entity_type="DOCUMENT",
                entity_id="current-document",
                action="COMPLIANCE_EVALUATION",
                details={
                    "overall_status": "MANUAL_REVIEW_REQUIRED",
                    "trigger": "CELERY_WORKER",
                    "document_type": "CND_FEDERAL",
                    "processing_duration_ms": 842,
                },
            ),
        ]
    )
    db_session.commit()
    report = EvalRunReport.model_validate(example_report())
    save_eval_run(db_session, report)
    save_eval_run(db_session, report)
    response = client.get("/api/v1/analytics")
    assert response.status_code == 200
    dashboard = response.json()
    assert dashboard["operational"] == {
        "documents": 2,
        "manual_review_documents": 1,
        "manual_review_rate": 0.5,
        "duration_samples": 1,
        "mean_processing_ms": 842.0,
    }
    (item,) = dashboard["evaluations"]
    assert item["accuracy"] == 5 / 6
    assert item["recall"] == 0.75
    assert item["character_error_rate"] == 0.025
    filtered = client.get("/api/v1/analytics?origin=real_anonymized&document_type=CRF_FGTS")
    assert filtered.json()["evaluations"] == []
    assert filtered.json()["operational"]["manual_review_rate"] is None


def test_report_validation_and_restricted_import(client):
    report = example_report()
    assert client.put("/api/v1/analytics/eval-runs", json=report).status_code == 401
    report["metrics"][0]["fields_correct"] = 200
    with pytest.raises(ValidationError, match="Campos corretos"):
        EvalRunReport.model_validate(report)


def test_invalid_period_distinguishes_business_rules_from_data_format(client):
    url = "/api/v1/analytics"
    response = client.get(url, params={"start": "2026-01-02", "end": "2026-01-01"})
    assert response.status_code == 400
    assert isinstance(response.json()["detail"], str)
    response = client.get(url, params={"start": "invalid"})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    responses = client.get("/api/v1/openapi.json").json()["paths"][url]["get"]["responses"]
    assert set(responses) >= {"400", "422"}
