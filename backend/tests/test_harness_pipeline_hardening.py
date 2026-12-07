"""Regressoes do pipeline (celery) e do harness: prazo entre tentativas, persistencia, estados."""

import logging
import time

import pytest

from app.core.celery_app import process_document_task
from app.core.config import settings
from app.db.models.compliance import AuditLog
from app.services import harness_events
from app.services.compliance_service import evaluation_input, persist_evaluation, run_evaluation
from tests.processing_harness import FAKE_TEXT
from tests.test_harness_pipeline import (  # noqa: F401  (fixture reutilizada)
    HYBRID_TEXT,
    _document_status,
    _run_events,
    _seed_document,
    _stub_extractor,
    pipeline,
)

pytest_plugins = ["tests.processing_harness"]


# H3: o prazo do documento atravessa as tentativas e persistencia nao reexecuta a avaliacao


def test_retry_past_evaluation_deadline_fails_without_calling_llm(
    pipeline,  # noqa: F811
    monkeypatch,
):
    _stub_extractor(monkeypatch, HYBRID_TEXT)
    _seed_document(pipeline.factory, "doc-prazo-1", HYBRID_TEXT)
    expired_start = time.time() - settings.LLM_EVALUATION_BUDGET_SECONDS - 60

    result = process_document_task.run("doc-prazo-1", evaluation_started_at=expired_start)

    assert result["status"] == "EXTRACTION_FAILED"
    assert result["error_code"] == "EXTRACTION_TIMEOUT"
    assert pipeline.transport.calls == []
    assert _document_status(pipeline.factory, "doc-prazo-1") == "EXTRACTION_FAILED"


def test_persistence_failure_is_terminal_and_never_retries_evaluation(
    pipeline,  # noqa: F811
    monkeypatch,
):
    _stub_extractor(monkeypatch, FAKE_TEXT)
    _seed_document(pipeline.factory, "doc-persist-2", FAKE_TEXT)
    retry_calls = []
    monkeypatch.setattr(process_document_task, "retry", lambda *a, **k: retry_calls.append(k))

    def unavailable_db(*args, **kwargs):
        raise RuntimeError("banco indisponivel durante a gravacao")

    monkeypatch.setattr("app.services.processing_lifecycle.persist_evaluation", unavailable_db)

    result = process_document_task.run("doc-persist-2")

    assert retry_calls == []
    assert result["status"] == "EXTRACTION_FAILED"
    assert _document_status(pipeline.factory, "doc-persist-2") == "EXTRACTION_FAILED"


def test_transient_failure_retry_carries_original_evaluation_start(
    pipeline,  # noqa: F811
    monkeypatch,
):
    _stub_extractor(monkeypatch, FAKE_TEXT)
    _seed_document(pipeline.factory, "doc-retry-1", FAKE_TEXT)
    retry_calls = []
    monkeypatch.setattr(process_document_task, "retry", lambda *a, **k: retry_calls.append(k))

    def transient(*args, **kwargs):
        raise ConnectionError("conexao transitoria")

    monkeypatch.setattr("app.services.compliance_service.run_evaluation", transient)
    original_start = time.time() - 30

    process_document_task.run("doc-retry-1", evaluation_started_at=original_start)

    assert len(retry_calls) == 1
    assert retry_calls[0]["kwargs"]["evaluation_started_at"] == pytest.approx(original_start)


# H12: CLASSIFY so e SUCCEEDED com tipologia identificada


def test_unidentified_document_classify_stage_is_failed(pipeline, monkeypatch):  # noqa: F811
    text = "Texto sem qualquer tipologia reconhecivel para a plataforma."
    _stub_extractor(monkeypatch, text)
    _seed_document(pipeline.factory, "doc-classify-1", text)

    process_document_task.run("doc-classify-1")

    _, events = _run_events(pipeline.factory, "doc-classify-1")
    classify = [(e[1], e[3]) for e in events if e[0] == "CLASSIFY"]
    assert classify == [("FAILED", "TYPE_NOT_IDENTIFIED")]


# X3: falha de persistencia do harness e registrada com traceback, sem derrubar o fluxo


def test_harness_finish_failure_is_logged_with_traceback(monkeypatch, caplog):
    def broken_session():
        raise RuntimeError("sessao indisponivel")

    monkeypatch.setattr("app.db.session.SessionLocal", broken_session)

    with caplog.at_level(logging.WARNING, logger="app.services.harness_events"):
        harness_events.finish_run("run-inexistente", "COMPLETED")

    records = [r for r in caplog.records if "nao encerrada" in r.getMessage()]
    assert records and records[0].exc_info is not None


# X4: reavaliacao identica continua gerando COMPLIANCE_EVALUATION na trilha


def test_identical_reevaluation_is_still_recorded_in_audit(processing_env):
    env = processing_env
    env.add_document("doc-audit-1", status="PROCESSING", processing_attempt=1)
    evaluation = run_evaluation(evaluation_input(FAKE_TEXT, {}))

    for _ in range(2):
        with env.session_factory() as db:
            persist_evaluation(
                db,
                "doc-audit-1",
                evaluation,
                None,
                performed_by="CELERY_WORKER",
            )
            db.commit()

    assert env.count_audit("doc-audit-1", "COMPLIANCE_EVALUATION") == 2
    with env.session_factory() as db:
        assert db.query(AuditLog).filter_by(entity_id="doc-audit-1").count() >= 2


# H9: codigo curto rejeita sufixo de nova linha (fullmatch, nao $)


@pytest.mark.parametrize("value", ["LLM_TIMEOUT\n", "LLM_TIMEOUT\r\n", " LLM_TIMEOUT"])
def test_short_code_rejects_trailing_newline_or_space(value):
    assert harness_events._clean_code(value) is None
    assert harness_events.sanitize_metrics({"document_type": value}) is None


def test_short_code_accepts_canonical_code():
    assert harness_events._clean_code("LLM_TIMEOUT") == "LLM_TIMEOUT"


def test_schema_short_code_rejects_trailing_newline():
    from pydantic import ValidationError

    from app.schemas.harness import HarnessEventOut

    base = {
        "sequence": 1,
        "stage": "MAKER",
        "status": "FAILED",
        "attempt": 1,
    }
    HarnessEventOut(**base, message_code="LLM_TIMEOUT")
    with pytest.raises(ValidationError):
        HarnessEventOut(**base, message_code="LLM_TIMEOUT\n")
