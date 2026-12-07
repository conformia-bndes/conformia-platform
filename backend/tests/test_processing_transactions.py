"""Fases de processamento: nenhuma transacao durante o LLM, gravacao condicional por tentativa."""

import json
import threading

import pytest
from celery.exceptions import SoftTimeLimitExceeded

import app.ai.llm_client as llm_client_module
from app.ai.llm_client import LLMBudgetExhaustedError
from app.core.celery_app import process_document_task
from app.core.config import settings
from app.db.models.compliance import AuditLog, ComplianceCheck
from app.db.models.document import Document
from app.services import processing_lifecycle as lifecycle
from app.services.compliance_service import evaluation_input, run_evaluation
from tests.processing_harness import FAKE_TEXT, REAL_LLM_CLASS, WorkerLost
from tests.verify_auth import VERIFY_HEADERS, install_verify_analyst


@pytest.fixture(autouse=True)
def _verify_analyst(monkeypatch):
    install_verify_analyst(monkeypatch)


pytest_plugins = ["tests.processing_harness"]

DOC = "doc-tx-1"
FALENCIA_TYPE = "FALENCIA_RECUPERACAO"


def _evaluation() -> dict:
    return run_evaluation(evaluation_input(FAKE_TEXT, {}))


def test_no_session_is_open_during_llm_calls(processing_env):
    env = processing_env
    env.add_document(DOC)

    result = process_document_task.run(DOC)

    assert result["status"] == "COMPLETED"
    assert env.llm.calls, "o LLM falso deveria ter sido exercitado pelas regras HYBRID"
    assert env.llm.open_sessions_during_calls == [0] * len(env.llm.calls)


def test_document_is_processing_with_current_attempt_during_llm_calls(processing_env):
    env = processing_env
    env.add_document(DOC)
    observed = []

    def probe(_n):
        doc = env.read(DOC)
        observed.append((doc.status, doc.processing_attempt))

    env.llm.on_call = probe

    process_document_task.run(DOC)

    assert observed
    assert all(status == "PROCESSING" and attempt == 1 for status, attempt in observed)


def test_two_simultaneous_tasks_persist_exactly_one(processing_env):
    env = processing_env
    env.add_document(DOC)
    gate = threading.Barrier(2)

    def wait_for_peer(_n):
        try:
            gate.wait(timeout=2)
        except threading.BrokenBarrierError:
            pass  # a outra tarefa ja foi superada antes da avaliacao

    env.llm.on_call = wait_for_peer
    results = {}

    def run(name):
        results[name] = process_document_task.run(DOC)

    threads = [threading.Thread(target=run, args=(name,)) for name in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
        assert not thread.is_alive()

    persisted = [r for r in results.values() if r["status"] == "COMPLETED" and not r.get("skipped")]
    assert len(persisted) == 1
    assert env.read(DOC).status == "COMPLETED"
    assert env.count_audit(DOC, "COMPLIANCE_EVALUATION") == 1
    assert env.count_checks(DOC) == persisted[0]["compliance_summary"]["total_rules"]


def test_stale_attempt_commit_is_rejected_without_overwriting(processing_env):
    env = processing_env
    env.add_document(DOC, status="PENDING")
    with env.session_factory() as db:
        first = lifecycle.claim_for_processing(db, DOC)
    with env.session_factory() as db:
        second = lifecycle.claim_for_processing(db, DOC)
    assert (first.attempt, second.attempt) == (1, 2)

    with env.session_factory() as db:
        with pytest.raises(lifecycle.StaleAttemptError):
            lifecycle.commit_evaluation(
                db, DOC, first.attempt, _evaluation(), FALENCIA_TYPE, "CELERY_WORKER"
            )

    doc = env.read(DOC)
    assert doc.status == "PROCESSING"
    assert doc.processing_attempt == 2
    assert env.count_checks(DOC) == 0
    assert env.count_audit(DOC, "COMPLIANCE_EVALUATION") == 0

    with env.session_factory() as db:
        lifecycle.commit_evaluation(
            db, DOC, second.attempt, _evaluation(), FALENCIA_TYPE, "CELERY_WORKER"
        )
    assert env.read(DOC).status == "COMPLETED"
    assert env.count_audit(DOC, "COMPLIANCE_EVALUATION") == 1


def test_expired_evaluation_budget_makes_zero_llm_transport_calls(processing_env, monkeypatch):
    env = processing_env
    env.add_document(DOC)
    transport_calls = []
    monkeypatch.setattr(llm_client_module, "LLMClient", REAL_LLM_CLASS)

    def record_transport(*args, **kwargs):
        transport_calls.append(args)
        return 200, b"{}"

    monkeypatch.setattr(llm_client_module, "_post_within_deadline", record_transport)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "chave-ficticia-de-teste")
    monkeypatch.setattr(settings, "LLM_EVALUATION_BUDGET_SECONDS", 1e-9)

    result = process_document_task.run(DOC)

    assert result["status"] == "COMPLETED"
    assert transport_calls == []
    results = result["compliance_summary"]["results"]
    hybrid = [r for r in results if r["status"] == "MANUAL_REVIEW_REQUIRED"]
    assert hybrid, "regras HYBRID deveriam ter sido encaminhadas para revisao manual"
    assert "LLM_BUDGET_EXHAUSTED" in json.dumps(hybrid, ensure_ascii=False)


def test_budget_exhaustion_is_typed_before_transport(monkeypatch):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "chave-ficticia-de-teste")
    monkeypatch.setattr(
        llm_client_module,
        "_post_within_deadline",
        lambda *a, **k: pytest.fail("o transporte nao deveria ser chamado"),
    )
    budget = llm_client_module.EvaluationBudget(1e-9)
    with pytest.raises(LLMBudgetExhaustedError):
        REAL_LLM_CLASS().generate("prompt", budget=budget)


def test_activity_heartbeat_fires_once_per_evaluated_rule(processing_env, monkeypatch):
    env = processing_env
    env.add_document(DOC)
    beats = []
    original = lifecycle.record_activity

    def counting(db, document_id, attempt):
        beats.append(attempt)
        original(db, document_id, attempt)

    monkeypatch.setattr(lifecycle, "record_activity", counting)

    result = process_document_task.run(DOC)

    assert result["status"] == "COMPLETED"
    assert len(beats) == result["compliance_summary"]["evaluated_rules"]
    assert set(beats) == {1}


def test_soft_time_limit_during_semantic_evaluation_fails_without_retry(
    processing_env, monkeypatch
):
    env = processing_env
    env.add_document(DOC)

    def raise_soft_limit(_n):
        raise SoftTimeLimitExceeded()

    env.llm.on_call = raise_soft_limit
    retry_calls = []
    monkeypatch.setattr(process_document_task, "retry", lambda *a, **kw: retry_calls.append(kw))

    result = process_document_task.run(DOC)

    assert result["status"] == "EXTRACTION_FAILED"
    assert retry_calls == []
    doc = env.read(DOC)
    assert doc.status == "EXTRACTION_FAILED"
    assert doc.extracted_metadata["error_detail"]["details"]["error_class"] == (
        "SoftTimeLimitExceeded"
    )
    assert env.count_checks(DOC) == 0
    assert env.count_audit(DOC, "COMPLIANCE_EVALUATION") == 0


def test_worker_loss_leaves_processing_and_redelivery_completes(processing_env):
    env = processing_env
    env.add_document(DOC)
    lost = {"active": True}

    def lose_worker(_n):
        if lost["active"]:
            raise WorkerLost()

    env.llm.on_call = lose_worker

    with pytest.raises(WorkerLost):
        process_document_task.run(DOC)
    interrupted = env.read(DOC)
    assert interrupted.status == "PROCESSING"
    assert interrupted.processing_attempt == 1

    lost["active"] = False
    result = process_document_task.run(DOC)

    assert result["status"] == "COMPLETED"
    assert env.read(DOC).status == "COMPLETED"
    assert env.count_checks(DOC) == result["compliance_summary"]["total_rules"]
    assert env.count_audit(DOC, "COMPLIANCE_EVALUATION") == 1


def test_verify_endpoint_holds_no_transaction_during_llm(client, db_session, monkeypatch):
    db_session.add(
        Document(
            id="doc-verify-tx",
            filename="doc-verify-tx_falencia.pdf",
            original_filename="falencia.pdf",
            content_type="application/pdf",
            file_size=128,
            storage_path="s3://documents/doc-verify-tx_falencia.pdf",
            status="COMPLETED",
            extracted_text=FAKE_TEXT,
            extracted_metadata={},
        )
    )
    db_session.commit()
    observed = []

    class ProbeLLM:
        def generate(self, prompt, system_prompt=None, *, budget=None):
            observed.append(db_session.in_transaction())
            return "{}"

    monkeypatch.setattr(llm_client_module, "LLMClient", lambda *a, **k: ProbeLLM())

    response = client.post("/api/v1/compliance/verify/doc-verify-tx", headers=VERIFY_HEADERS)

    assert response.status_code == 200
    assert observed
    assert not any(observed)


def test_verify_endpoint_returns_409_when_document_changes_during_evaluation(
    client, db_session, monkeypatch
):
    db_session.add(
        Document(
            id="doc-verify-race",
            filename="doc-verify-race_falencia.pdf",
            original_filename="falencia.pdf",
            content_type="application/pdf",
            file_size=128,
            storage_path="s3://documents/doc-verify-race_falencia.pdf",
            status="COMPLETED",
            extracted_text=FAKE_TEXT,
            extracted_metadata={},
            processing_attempt=0,
        )
    )
    db_session.commit()

    class ReprocessingLLM:
        def generate(self, prompt, system_prompt=None, *, budget=None):
            # Outro processamento assume o documento durante a avaliacao.
            db_session.query(Document).filter(Document.id == "doc-verify-race").update(
                {
                    Document.status: "PROCESSING",
                    Document.processing_attempt: Document.processing_attempt + 1,
                },
                synchronize_session=False,
            )
            db_session.commit()
            return "{}"

    monkeypatch.setattr(llm_client_module, "LLMClient", lambda *a, **k: ReprocessingLLM())

    response = client.post("/api/v1/compliance/verify/doc-verify-race", headers=VERIFY_HEADERS)

    assert response.status_code == 409
    assert db_session.query(ComplianceCheck).filter_by(document_id="doc-verify-race").count() == 0
    assert (
        db_session.query(AuditLog)
        .filter_by(entity_id="doc-verify-race", action="COMPLIANCE_EVALUATION")
        .count()
        == 0
    )
