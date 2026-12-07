"""API de leitura do harness: RBAC, 404, isolamento por documento, incremental e schema.

Os eventos sao gravados pelo proprio emissor (sem simulacao) e lidos pelas rotas reais.
"""

from datetime import timedelta

import pytest

from app.core.config import ApiUser, settings
from app.core.security import hash_api_key
from app.db.models.document import Document
from app.db.models.harness import HarnessRun
from app.services import harness_events as he
from tests.processing_harness import utc_naive_now

BASE = f"{settings.API_V1_STR}/documents"
ANALISTA_SECRET = "segredo-analista-harness-0123456789abcdef0123456789abcdef"
AUDITOR_SECRET = "segredo-auditor-harness-0123456789abcdef0123456789abcdef"
ANALISTA_HASH = hash_api_key(ANALISTA_SECRET)
AUDITOR_HASH = hash_api_key(AUDITOR_SECRET)
FREE_TEXT = "CERTIDAO CONTENDO DADOS DO DOCUMENTO"


@pytest.fixture
def secured(monkeypatch):
    """Producao: sem acesso anonimo, com chaves pessoais de dois perfis."""
    monkeypatch.setattr(settings, "ALLOW_ANONYMOUS_ACCESS", False)
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(user_id="ana.harness", role="ANALISTA", key_hash=ANALISTA_HASH),
            ApiUser(user_id="aud.harness", role="AUDITOR", key_hash=AUDITOR_HASH),
        ],
    )


def _add_document(db, document_id: str) -> None:
    stamp = utc_naive_now()
    db.add(
        Document(
            id=document_id,
            filename=f"{document_id}.pdf",
            original_filename="cnd.pdf",
            content_type="application/pdf",
            file_size=10,
            storage_path=f"s3://documents/{document_id}.pdf",
            status="PENDING",
            created_at=stamp,
            updated_at=stamp,
        )
    )
    db.commit()


def _start_run(document_id: str) -> str:
    run_id = he.start_run(document_id, "UPLOAD")
    assert run_id is not None
    return run_id


def _emit(run_id: str, count: int, offset: int = 0) -> None:
    recorder = he.HarnessRecorder(run_id)
    for index in range(offset, offset + count):
        recorder.emit("EXTRACT", "SUCCEEDED", metrics={"pages": index + 1})


def test_requires_credentials(client, db_session, secured):
    _add_document(db_session, "doc-auth")
    for suffix in ("harness/runs/latest", "harness/runs"):
        assert client.get(f"{BASE}/doc-auth/{suffix}").status_code == 401
        invalid = client.get(f"{BASE}/doc-auth/{suffix}", headers={"X-API-Key": "invalida:segredo"})
        assert invalid.status_code == 401


def test_service_and_personal_keys_can_read(client, db_session, secured):
    _add_document(db_session, "doc-rbac")
    _emit(_start_run("doc-rbac"), 1)
    headers = [
        {"X-API-Key": settings.API_KEY},
        {"X-API-Key": f"ana.harness:{ANALISTA_SECRET}"},
        {"X-API-Key": f"aud.harness:{AUDITOR_SECRET}"},
    ]
    for header in headers:
        latest = client.get(f"{BASE}/doc-rbac/harness/runs/latest", headers=header)
        runs = client.get(f"{BASE}/doc-rbac/harness/runs", headers=header)
        assert latest.status_code == 200
        assert runs.status_code == 200


def test_unknown_document_returns_404(client, db_session):
    for suffix in ("harness/runs/latest", "harness/runs"):
        response = client.get(f"{BASE}/doc-inexistente/{suffix}")
        assert response.status_code == 404
        assert response.json()["detail"] == "Documento nao encontrado."


def test_document_without_runs_returns_null_run(client, db_session):
    _add_document(db_session, "doc-sem-execucao")
    latest = client.get(f"{BASE}/doc-sem-execucao/harness/runs/latest").json()
    assert latest == {"run": None, "events": [], "next_after_seq": 0}
    runs = client.get(f"{BASE}/doc-sem-execucao/harness/runs").json()
    assert runs == {"runs": []}


def test_run_timestamps_are_serialized_with_utc_offset(client, db_session):
    """O banco guarda UTC sem fuso; a resposta precisa ser RFC 3339 com fuso (format date-time)."""
    _add_document(db_session, "doc-com-fuso")
    _start_run("doc-com-fuso")
    latest = client.get(f"{BASE}/doc-com-fuso/harness/runs/latest").json()
    assert latest["run"]["started_at"].endswith(("Z", "+00:00"))
    runs = client.get(f"{BASE}/doc-com-fuso/harness/runs").json()
    assert runs["runs"][0]["started_at"].endswith(("Z", "+00:00"))


def test_latest_run_returns_events_in_sequence_order(client, db_session):
    _add_document(db_session, "doc-ordem")
    run_id = _start_run("doc-ordem")
    _emit(run_id, 3)

    body = client.get(f"{BASE}/doc-ordem/harness/runs/latest").json()
    assert body["run"]["id"] == run_id
    assert body["run"]["trigger"] == "UPLOAD"
    assert body["run"]["status"] == "RUNNING"
    assert [event["sequence"] for event in body["events"]] == [1, 2, 3]
    assert body["events"][0]["stage"] == "EXTRACT"
    assert body["events"][0]["metrics"] == {"pages": 1}
    assert body["next_after_seq"] == 3


def test_after_seq_returns_only_new_events(client, db_session):
    _add_document(db_session, "doc-incremento")
    run_id = _start_run("doc-incremento")
    _emit(run_id, 3)

    partial = client.get(f"{BASE}/doc-incremento/harness/runs/latest?after_seq=2").json()
    assert [event["sequence"] for event in partial["events"]] == [3]
    assert partial["next_after_seq"] == 3

    nothing_new = client.get(f"{BASE}/doc-incremento/harness/runs/latest?after_seq=3").json()
    assert nothing_new["events"] == []
    assert nothing_new["next_after_seq"] == 3

    _emit(run_id, 2, offset=3)
    later = client.get(f"{BASE}/doc-incremento/harness/runs/latest?after_seq=3").json()
    assert [event["sequence"] for event in later["events"]] == [4, 5]
    assert later["next_after_seq"] == 5


@pytest.mark.parametrize("value", ["-1", "501", "abc"])
def test_after_seq_out_of_range_is_rejected(client, db_session, value):
    _add_document(db_session, "doc-limite")
    response = client.get(f"{BASE}/doc-limite/harness/runs/latest?after_seq={value}")
    assert response.status_code == 422


def test_runs_are_isolated_per_document(client, db_session):
    _add_document(db_session, "doc-a")
    _add_document(db_session, "doc-b")
    run_a = _start_run("doc-a")
    _emit(run_a, 2)

    other = client.get(f"{BASE}/doc-b/harness/runs/latest").json()
    assert other == {"run": None, "events": [], "next_after_seq": 0}
    assert client.get(f"{BASE}/doc-b/harness/runs").json() == {"runs": []}

    own = client.get(f"{BASE}/doc-a/harness/runs/latest").json()
    assert own["run"]["id"] == run_a
    assert len(own["events"]) == 2


def test_latest_is_the_most_recent_run_and_list_is_newest_first(client, db_session):
    _add_document(db_session, "doc-recentes")
    older = _start_run("doc-recentes")
    newer = _start_run("doc-recentes")
    run = db_session.get(HarnessRun, older)
    run.started_at = run.started_at - timedelta(minutes=5)
    db_session.commit()
    _emit(newer, 1)

    latest = client.get(f"{BASE}/doc-recentes/harness/runs/latest").json()
    assert latest["run"]["id"] == newer

    listed = client.get(f"{BASE}/doc-recentes/harness/runs").json()["runs"]
    assert [item["id"] for item in listed] == [newer, older]
    assert all("events" not in item for item in listed)


def test_run_list_is_capped_at_twenty(client, db_session):
    _add_document(db_session, "doc-muitas")
    for _ in range(he.RUNS_LISTED + 2):
        _start_run("doc-muitas")
    listed = client.get(f"{BASE}/doc-muitas/harness/runs").json()["runs"]
    assert len(listed) == he.RUNS_LISTED


def test_metrics_expose_only_numbers_booleans_and_codes(client, db_session):
    _add_document(db_session, "doc-metricas")
    run_id = _start_run("doc-metricas")
    recorder = he.HarnessRecorder(run_id)
    recorder.emit(
        "CLASSIFY",
        "SUCCEEDED",
        metrics={
            "pages": 4,
            "grounded": True,
            "document_type": "CND_FEDERAL",
            "texto_do_documento": FREE_TEXT,
            "result": FREE_TEXT,
        },
    )
    recorder.emit("MAKER", "FAILED", message_code=FREE_TEXT)

    response = client.get(f"{BASE}/doc-metricas/harness/runs/latest")
    body = response.json()
    classify, maker = body["events"]
    assert classify["metrics"] == {"pages": 4, "grounded": True, "document_type": "CND_FEDERAL"}
    assert maker["message_code"] is None
    assert FREE_TEXT not in response.text
