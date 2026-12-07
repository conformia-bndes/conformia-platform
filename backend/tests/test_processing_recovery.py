"""Watchdog de PROCESSING: expiracao por inatividade, tentativa vigente e corrida com o worker."""

import threading
from datetime import timedelta

import pytest

from app.core.celery_app import celery, process_document_task, reconcile_stale_processing_task
from app.core.config import settings
from app.db.models.compliance import AuditLog
from app.services import processing_lifecycle as lifecycle
from app.services.compliance_service import evaluation_input, run_evaluation
from app.services.document_recovery import (
    TIMEOUT_CODE,
    WATCHDOG_ACTOR,
    _expire_one,
    reconcile_stale_processing,
)
from tests.processing_harness import FAKE_TEXT, stale_timestamp, utc_naive_now

pytest_plugins = ["tests.processing_harness"]

DOC = "doc-wd-1"
TIMEOUT = 600


@pytest.fixture
def timeout_setting(monkeypatch):
    monkeypatch.setattr(settings, "PROCESSING_TIMEOUT_SECONDS", TIMEOUT)
    return TIMEOUT


def _evaluation() -> dict:
    return run_evaluation(evaluation_input(FAKE_TEXT, {}))


def test_watchdog_expires_stale_document_with_timeout_code_and_audit(
    processing_env, timeout_setting
):
    env = processing_env
    env.add_document(
        DOC,
        status="PROCESSING",
        updated_at=stale_timestamp(TIMEOUT + 60),
        processing_attempt=1,
    )

    assert reconcile_stale_processing(env.session_factory) == 1

    doc = env.read(DOC)
    assert doc.status == "EXTRACTION_FAILED"
    assert doc.extracted_metadata["error_detail"]["code"] == TIMEOUT_CODE
    assert doc.extracted_metadata["error_detail"]["details"]["timeout_seconds"] == TIMEOUT
    with env.session_factory() as db:
        audit = db.query(AuditLog).filter_by(entity_id=DOC, action="PROCESSING_TIMEOUT").one()
        assert audit.performed_by == WATCHDOG_ACTOR
        assert audit.details == {
            "error_code": TIMEOUT_CODE,
            "attempt": 1,
            "timeout_seconds": TIMEOUT,
        }


def test_watchdog_is_idempotent_across_runs(processing_env, timeout_setting):
    env = processing_env
    env.add_document(
        DOC, status="PROCESSING", updated_at=stale_timestamp(TIMEOUT + 60), processing_attempt=1
    )

    assert reconcile_stale_processing(env.session_factory) == 1
    assert reconcile_stale_processing(env.session_factory) == 0
    assert env.count_audit(DOC, "PROCESSING_TIMEOUT") == 1


def test_recent_legitimate_processing_document_is_untouched(processing_env, timeout_setting):
    env = processing_env
    env.add_document(DOC, status="PROCESSING", updated_at=stale_timestamp(60), processing_attempt=1)

    assert reconcile_stale_processing(env.session_factory) == 0

    doc = env.read(DOC)
    assert doc.status == "PROCESSING"
    assert env.count_audit(DOC, "PROCESSING_TIMEOUT") == 0


def test_stage_milestones_refresh_updated_at_and_keep_document_alive(
    processing_env, timeout_setting
):
    env = processing_env
    env.add_document(
        DOC, status="PROCESSING", updated_at=stale_timestamp(TIMEOUT + 60), processing_attempt=1
    )

    with env.session_factory() as db:
        lifecycle.record_activity(db, DOC, 1)

    assert reconcile_stale_processing(env.session_factory) == 0
    assert env.read(DOC).status == "PROCESSING"


def test_worker_store_extraction_refreshes_updated_at(processing_env, timeout_setting):
    env = processing_env
    env.add_document(
        DOC, status="PROCESSING", updated_at=stale_timestamp(TIMEOUT + 60), processing_attempt=1
    )

    with env.session_factory() as db:
        lifecycle.store_extraction(db, DOC, 1, FAKE_TEXT, {"pages": []})

    assert env.read(DOC).updated_at > utc_naive_now() - timedelta(seconds=60)


def test_final_worker_commit_does_not_overwrite_watchdog_terminal_state(
    processing_env, timeout_setting
):
    env = processing_env
    env.add_document(
        DOC, status="PROCESSING", updated_at=stale_timestamp(TIMEOUT + 60), processing_attempt=1
    )
    assert reconcile_stale_processing(env.session_factory) == 1

    with env.session_factory() as db:
        with pytest.raises(lifecycle.StaleAttemptError):
            lifecycle.commit_evaluation(
                db, DOC, 1, _evaluation(), "FALENCIA_RECUPERACAO", "CELERY_WORKER"
            )

    doc = env.read(DOC)
    assert doc.status == "EXTRACTION_FAILED"
    assert doc.extracted_metadata["error_detail"]["code"] == TIMEOUT_CODE
    assert env.count_checks(DOC) == 0
    assert env.count_audit(DOC, "COMPLIANCE_EVALUATION") == 0


def test_watchdog_ignores_document_whose_attempt_has_advanced(processing_env, timeout_setting):
    env = processing_env
    env.add_document(
        DOC, status="PROCESSING", updated_at=stale_timestamp(TIMEOUT + 60), processing_attempt=2
    )
    cutoff = utc_naive_now() - timedelta(seconds=TIMEOUT)

    with env.session_factory() as db:
        expired = _expire_one(db, DOC, 1, cutoff, utc_naive_now())

    assert expired is False
    doc = env.read(DOC)
    assert doc.status == "PROCESSING"
    assert env.count_audit(DOC, "PROCESSING_TIMEOUT") == 0


def test_hard_killed_worker_after_claim_is_recovered_by_watchdog(processing_env, timeout_setting):
    env = processing_env
    env.add_document(DOC, status="PENDING")
    with env.session_factory() as db:
        claim = lifecycle.claim_for_processing(db, DOC)
    assert claim.claimed

    # O worker morre sem nenhum marco; o watchdog executa apos o prazo de inatividade.
    later = utc_naive_now() + timedelta(seconds=TIMEOUT + 1)
    assert reconcile_stale_processing(env.session_factory, now=later) == 1
    assert env.read(DOC).status == "EXTRACTION_FAILED"


def test_redelivery_after_watchdog_is_ignored_as_final(processing_env, timeout_setting):
    env = processing_env
    env.add_document(
        DOC, status="PROCESSING", updated_at=stale_timestamp(TIMEOUT + 60), processing_attempt=1
    )
    assert reconcile_stale_processing(env.session_factory) == 1

    result = process_document_task.run(DOC)

    assert result["skipped"] is True
    assert result["status"] == "EXTRACTION_FAILED"
    assert env.llm.calls == []


def test_reconcile_task_runs_against_the_configured_session_factory(
    processing_env, timeout_setting
):
    env = processing_env
    env.add_document(
        DOC, status="PROCESSING", updated_at=stale_timestamp(TIMEOUT + 60), processing_attempt=1
    )

    assert reconcile_stale_processing_task.run() == 1
    assert env.read(DOC).status == "EXTRACTION_FAILED"


def test_reconcile_schedule_runs_every_60_seconds():
    entry = celery.conf.beat_schedule["documents-reconcile-stale-processing"]
    assert entry["task"] == "documents.reconcile_stale_processing"
    assert entry["schedule"] == 60.0


@pytest.mark.parametrize("round_index", range(5))
def test_watchdog_versus_worker_race_has_exactly_one_winner(
    processing_env, timeout_setting, round_index
):
    env = processing_env
    doc_id = f"doc-race-{round_index}"
    env.add_document(
        doc_id, status="PROCESSING", updated_at=stale_timestamp(TIMEOUT + 60), processing_attempt=1
    )
    evaluation = _evaluation()
    gate = threading.Barrier(2)
    outcome = {}

    def watchdog():
        gate.wait(timeout=10)
        outcome["watchdog"] = reconcile_stale_processing(env.session_factory)

    def worker():
        gate.wait(timeout=10)
        try:
            with env.session_factory() as db:
                lifecycle.commit_evaluation(
                    db, doc_id, 1, evaluation, "FALENCIA_RECUPERACAO", "CELERY_WORKER"
                )
            outcome["worker"] = "COMMITTED"
        except lifecycle.StaleAttemptError:
            outcome["worker"] = "STALE"

    threads = [threading.Thread(target=watchdog), threading.Thread(target=worker)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
        assert not thread.is_alive()

    final = env.read(doc_id).status
    if outcome["worker"] == "COMMITTED":
        assert outcome["watchdog"] == 0
        assert final == "COMPLETED"
        assert env.count_audit(doc_id, "PROCESSING_TIMEOUT") == 0
    else:
        assert outcome["watchdog"] == 1
        assert final == "EXTRACTION_FAILED"
        assert env.count_checks(doc_id) == 0
        assert env.count_audit(doc_id, "COMPLIANCE_EVALUATION") == 0
        assert env.count_audit(doc_id, "PROCESSING_TIMEOUT") == 1
