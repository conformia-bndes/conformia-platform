"""Emissor de eventos do harness: falhas isoladas, sequence, teto, metricas e retencao."""

import os
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import _with_explicit_postgres_driver
from app.db.models.document import Document
from app.db.models.harness import HarnessRun, HarnessRunEvent
from app.db.session import Base
from app.services import harness_events as he

# PostgreSQL descartavel (mesma variavel das migrations): o schema publico e recriado.
POSTGRES_URL = os.environ.get("MIGRATION_TEST_DATABASE_URL")


@pytest.fixture(
    params=[
        "sqlite",
        pytest.param(
            "postgres",
            marks=pytest.mark.skipif(not POSTGRES_URL, reason="defina MIGRATION_TEST_DATABASE_URL"),
        ),
    ]
)
def harness_db(request, monkeypatch, tmp_path):
    if request.param == "postgres":
        engine = create_engine(_with_explicit_postgres_driver(POSTGRES_URL))
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))
    else:
        engine = create_engine(
            f"sqlite:///{tmp_path / 'harness.db'}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr("app.db.session.SessionLocal", factory)
    yield factory
    engine.dispose()


def _add_document(factory, document_id: str, created_at: datetime | None = None) -> None:
    stamp = created_at or datetime.now(timezone.utc).replace(tzinfo=None)
    with factory() as db:
        db.add(
            Document(
                id=document_id,
                filename=f"{document_id}_cnd.pdf",
                original_filename="cnd.pdf",
                content_type="application/pdf",
                file_size=10,
                storage_path=f"s3://documents/{document_id}_cnd.pdf",
                status="PROCESSING",
                created_at=stamp,
                updated_at=stamp,
            )
        )
        db.commit()


def _events(factory, run_id: str) -> list[HarnessRunEvent]:
    with factory() as db:
        return list(
            db.scalars(
                select(HarnessRunEvent)
                .where(HarnessRunEvent.run_id == run_id)
                .order_by(HarnessRunEvent.sequence)
            ).all()
        )


def _new_run(factory, document_id: str = "doc-a") -> str:
    _add_document(factory, document_id)
    run_id = he.start_run(document_id, "UPLOAD")
    assert run_id is not None
    return run_id


def test_emit_never_propagates_when_session_cannot_be_opened(monkeypatch, harness_db):
    run_id = _new_run(harness_db)

    def broken_session():
        raise RuntimeError("falha forcada de sessao")

    monkeypatch.setattr("app.db.session.SessionLocal", broken_session)
    recorder = he.HarnessRecorder(run_id)

    recorder.emit("INGEST", "SUCCEEDED", metrics={"bytes": 10})
    recorder.stage_started("MAKER", rule_id="R1")
    recorder.llm_retry(429, 1)
    recorder.stage_finished("SUCCEEDED")
    recorder.set_task("t-1")
    recorder.finish("COMPLETED")
    assert he.start_run("doc-x", "UPLOAD") is None


def test_emit_never_propagates_when_run_does_not_exist(harness_db):
    recorder = he.HarnessRecorder("run-inexistente")
    recorder.emit("PERSIST", "SUCCEEDED")  # nao levanta
    assert recorder.run_id == "run-inexistente"


def test_recorder_without_run_is_a_noop(harness_db):
    recorder = he.HarnessRecorder(None)
    recorder.emit("INGEST", "SUCCEEDED")
    recorder.stage_started("MAKER", rule_id="R1")
    recorder.stage_finished("FAILED", message_code="LLM_TIMEOUT")
    recorder.finish("FAILED")
    with harness_db() as db:
        assert db.scalar(select(func.count()).select_from(HarnessRunEvent)) == 0


def test_sequence_is_unique_and_gapless_under_concurrent_emission(harness_db):
    run_id = _new_run(harness_db)
    errors: list[BaseException] = []

    def emit_many(stage: str) -> None:
        try:
            recorder = he.HarnessRecorder(run_id)
            for index in range(40):
                recorder.emit(stage, "SUCCEEDED", chunk_index=index, chunk_total=40)
        except BaseException as exc:  # pragma: no cover - reportado abaixo
            errors.append(exc)

    threads = [threading.Thread(target=emit_many, args=(stage,)) for stage in ("INGEST", "STORE")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)

    assert errors == []
    events = _events(harness_db, run_id)
    sequences = [event.sequence for event in events]
    assert sequences == list(range(1, 81))
    assert len({(event.stage, event.chunk_index) for event in events}) == 80


def test_event_limit_writes_one_marker_and_stops(harness_db):
    run_id = _new_run(harness_db)
    recorder = he.HarnessRecorder(run_id)
    for index in range(he.MAX_EVENTS_PER_RUN + 10):
        recorder.emit("RULES_DETERMINISTIC", "SUCCEEDED", rule_id=f"R{index}")

    events = _events(harness_db, run_id)
    assert len(events) == he.MAX_EVENTS_PER_RUN
    assert events[-1].sequence == he.MAX_EVENTS_PER_RUN
    assert events[-1].message_code == he.EVENT_LIMIT_CODE
    assert events[-1].status == "SKIPPED"
    assert sum(1 for event in events if event.message_code == he.EVENT_LIMIT_CODE) == 1


def test_metrics_keep_only_allowed_numbers_booleans_and_codes():
    clean = he.sanitize_metrics(
        {
            "pages": 3,
            "grounded": True,
            "http_status": 429,
            "document_type": "CND_FEDERAL",
            "bytes": 1024.5,
            "texto_do_documento": "CERTIDAO NEGATIVA DE DEBITOS",
            "attempt": "um texto livre com espacos",
            "result": "nao e codigo",
            "approved": float("nan"),
        }
    )
    assert clean == {
        "pages": 3,
        "grounded": True,
        "http_status": 429,
        "document_type": "CND_FEDERAL",
        "bytes": 1024.5,
    }
    assert he.sanitize_metrics({"pages": "xx"}) is None
    assert he.sanitize_metrics(None) is None


def test_message_codes_must_be_short_codes(harness_db):
    run_id = _new_run(harness_db)
    recorder = he.HarnessRecorder(run_id)
    recorder.emit("MAKER", "FAILED", message_code="Mensagem livre do provedor: sk-xyz")
    recorder.emit("MAKER", "FAILED", message_code="LLM_TIMEOUT")
    events = _events(harness_db, run_id)
    assert events[0].message_code is None
    assert events[1].message_code == "LLM_TIMEOUT"


def test_stage_retry_flow_records_started_retrying_and_succeeded(harness_db):
    run_id = _new_run(harness_db)
    recorder = he.HarnessRecorder(run_id, attempt=2)
    recorder.stage_started("MAKER", rule_id="CND-01", chunk_index=1, chunk_total=2)
    recorder.llm_retry(429, 1)
    recorder.stage_finished("SUCCEEDED", metrics={"parsed": True})

    events = _events(harness_db, run_id)
    assert [(e.stage, e.status) for e in events] == [
        ("MAKER", "STARTED"),
        ("MAKER", "RETRYING"),
        ("MAKER", "SUCCEEDED"),
    ]
    assert events[1].message_code == "LLM_HTTP_429"
    assert events[1].metrics == {"http_status": 429, "http_attempt": 1}
    final = events[2]
    assert final.metrics == {"http_attempts": 2, "http_status": 429, "parsed": True}
    # Campo de topo = tentativa do processamento (2); tentativas HTTP ficam em metrics.
    assert events[1].attempt == events[2].attempt == 2
    assert final.duration_ms is not None and final.duration_ms >= 0
    assert final.attempt == 2
    assert (final.chunk_index, final.chunk_total) == (1, 2)


def test_finish_closes_the_run_and_stops_later_events(harness_db):
    run_id = _new_run(harness_db)
    recorder = he.HarnessRecorder(run_id)
    recorder.emit("PERSIST", "SUCCEEDED")
    recorder.finish("COMPLETED")
    recorder.emit("PERSIST", "FAILED", message_code="PERSIST_ERROR")

    with harness_db() as db:
        run = db.get(HarnessRun, run_id)
        assert run.status == "COMPLETED"
        assert run.finished_at is not None
    assert [e.status for e in _events(harness_db, run_id)] == ["SUCCEEDED"]


def test_start_run_rejects_unknown_trigger(harness_db):
    _add_document(harness_db, "doc-t")
    assert he.start_run("doc-t", "MANUAL") is None


def test_worker_run_reuses_the_running_upload_run(harness_db):
    upload_run = _new_run(harness_db, "doc-w")
    worker_run = he.find_or_start_worker_run("doc-w", "task-9", attempt=2)
    assert worker_run == upload_run
    with harness_db() as db:
        run = db.get(HarnessRun, upload_run)
        assert run.task_id == "task-9"
        assert run.attempt == 2


def test_retention_removes_runs_of_documents_older_than_thirty_days(harness_db):
    old_stamp = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=40)
    _add_document(harness_db, "doc-antigo", created_at=old_stamp)
    old_run = he.HarnessRecorder(he.start_run("doc-antigo", "UPLOAD"))
    old_run.emit("INGEST", "SUCCEEDED")
    _add_document(harness_db, "doc-recente")
    recent_run_id = he.start_run("doc-recente", "UPLOAD")
    assert old_run.run_id is not None

    _add_document(harness_db, "doc-novo")
    he.start_run("doc-novo", "UPLOAD")  # dispara a limpeza oportunista

    with harness_db() as db:
        assert db.get(HarnessRun, old_run.run_id) is None
        assert (
            db.scalar(
                select(func.count())
                .select_from(HarnessRunEvent)
                .where(HarnessRunEvent.run_id == old_run.run_id)
            )
            == 0
        )
        assert db.get(HarnessRun, recent_run_id) is not None
