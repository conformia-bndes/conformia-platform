"""Tests for the extended smoke test script (Issue #57)."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.api.v1.endpoints import documents, health
from app.core.celery_app import process_document_task
from app.core.config import ApiUser, Settings, settings
from app.core.security import resolve_principal
from app.core.storage import storage_service
from app.db.models.review import ReviewEvent


def _load_smoke_module():
    path = Path(__file__).resolve().parents[1] / "scripts" / "smoke_test.py"
    spec = importlib.util.spec_from_file_location("smoke_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_setup_env_file_registers_two_analysts_and_is_idempotent(tmp_path, monkeypatch):
    smoke = _load_smoke_module()
    env_file = tmp_path / ".env"
    env_file.write_text("SECRET_KEY=segredo\nAPI_USERS=[]\n", encoding="utf-8")

    smoke.main(["--setup-env", str(env_file)])
    content = env_file.read_text(encoding="utf-8")
    kv = dict(
        line.split("=", 1)
        for line in content.splitlines()
        if line.strip() and not line.startswith("#")
    )

    # Seguranca (CodeQL): nenhuma chave em texto claro e gravada no .env; apenas o hash PBKDF2.
    assert "SMOKE_MAKER_KEY" not in kv
    assert "SMOKE_CHECKER_KEY" not in kv
    # O key_hash tem "$": entre aspas simples, o Docker Compose nao o interpola em env_file.
    assert kv["API_USERS"].startswith("'[") and kv["API_USERS"].endswith("]'")
    users = [ApiUser(**u) for u in json.loads(kv["API_USERS"][1:-1])]
    assert {u.user_id for u in users} == {"smoke.maker", "smoke.checker"}
    assert all(u.role == "ANALISTA" for u in users)

    monkeypatch.setattr(settings, "API_USERS", users)
    maker_cred = smoke.resolve_smoke_credential("smoke.maker", kv["API_USERS"])
    checker_cred = smoke.resolve_smoke_credential("smoke.checker", kv["API_USERS"])
    maker = resolve_principal(maker_cred)
    checker = resolve_principal(checker_cred)
    assert (maker.user_id, maker.role) == ("smoke.maker", "ANALISTA")
    assert (checker.user_id, checker.role) == ("smoke.checker", "ANALISTA")

    # Segunda chamada nao altera as entradas geradas.
    smoke.main(["--setup-env", str(env_file)])
    assert env_file.read_text(encoding="utf-8") == content


def test_extended_smoke_exercises_upload_worker_compliance_and_human_review(
    client, db_session, monkeypatch, tmp_path, capsys
):
    smoke = _load_smoke_module()
    env_file = tmp_path / ".env"
    env_file.write_text("API_USERS=[]\n", encoding="utf-8")
    smoke.setup_env_file(env_file)
    kv = dict(line.split("=", 1) for line in env_file.read_text(encoding="utf-8").splitlines())

    users = [ApiUser(**u) for u in json.loads(kv["API_USERS"][1:-1])]
    monkeypatch.setattr(settings, "API_USERS", users)
    # Confirma que o smoke nao depende de chaves de LLM nem de chaves em texto claro no .env.
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", None)
    monkeypatch.delenv("SMOKE_MAKER_KEY", raising=False)
    monkeypatch.delenv("SMOKE_CHECKER_KEY", raising=False)
    monkeypatch.setenv("API_USERS", kv["API_USERS"])

    # Simula ambiente saudavel (Postgres + Redis + MinIO) e fila Celery consumida pelo worker.
    monkeypatch.setattr(storage_service, "ping", lambda: True)
    monkeypatch.setattr(
        health,
        "_redis_client",
        lambda: SimpleNamespace(ping=lambda: True),
    )
    # MinIO falso que guarda o objeto: a API descarta a copia local (AUD-15) e o worker
    # baixa o original do storage, como no deploy real.
    stored_objects = {}

    def fake_upload_file(file_data, object_name, *args, **kwargs):
        stored_objects[object_name] = file_data
        return f"s3://documents/{object_name}"

    def fake_download_file(object_name, destination_path):
        with open(destination_path, "wb") as fh:
            fh.write(stored_objects[object_name])

    monkeypatch.setattr(storage_service, "upload_file", fake_upload_file)
    monkeypatch.setattr(storage_service, "download_file", fake_download_file)
    monkeypatch.setattr("app.db.session.SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    task_results = {}

    def fake_delay(doc_id, file_path, object_name=None):
        res = process_document_task.run(doc_id, file_path, object_name=object_name)
        task_id = f"smoke-task-{doc_id}"
        task_results[task_id] = res
        return SimpleNamespace(id=task_id)

    def fake_async_result(task_id):
        return SimpleNamespace(
            state="SUCCESS",
            ready=lambda: True,
            successful=lambda: True,
            result=task_results.get(task_id),
        )

    monkeypatch.setattr(documents.process_document_task, "delay", fake_delay)
    monkeypatch.setattr(
        documents, "AsyncResult", lambda task_id, app=None: fake_async_result(task_id)
    )

    def client_request(method, url, body=None, headers=None):
        path = url.replace(smoke.API_URL, "")
        resp = client.request(method, path, content=body, headers=headers or {})
        return resp.status_code, resp.json()

    monkeypatch.setattr(smoke, "request", client_request)

    smoke.main([])
    output = capsys.readouterr().out
    assert "5/6 laudo de conformidade OK: overall_status=COMPLIANT" in output
    assert "6/6 revisao humana OK: state=FINAL decision=APPROVE" in output

    assert len(task_results) == 1
    worker_payload = next(iter(task_results.values()))
    summary = worker_payload["compliance_summary"]
    assert summary["overall_status"] == "COMPLIANT"
    assert summary["evaluated_rules"] >= 1
    assert any(
        r["rule_id"] == "RULE-BNDES-001" and r["status"] == "COMPLIANT" for r in summary["results"]
    )

    events = db_session.query(ReviewEvent).order_by(ReviewEvent.created_at).all()
    assert [(e.event_type, e.actor_id, e.decision) for e in events] == [
        ("PROPOSED", "smoke.maker", "APPROVE"),
        ("CONFIRMED", "smoke.checker", None),
    ]
    assert events[1].resolves_id == events[0].id


def test_smoke_fails_when_review_keys_are_missing(monkeypatch):
    smoke = _load_smoke_module()
    monkeypatch.delenv("SMOKE_MAKER_KEY", raising=False)
    monkeypatch.delenv("SMOKE_CHECKER_KEY", raising=False)
    monkeypatch.delenv("API_USERS", raising=False)
    monkeypatch.setattr(smoke, "_DOTENV", {})

    def fake_request(method, url, body=None, headers=None):
        if url.endswith("/health"):
            return 200, {"status": "healthy", "services": {"database": "healthy"}}
        if url.endswith("/documents/upload"):
            return 201, {"id": "doc-1", "task_id": "task-1"}
        if url.endswith("/documents/tasks/task-1"):
            return 200, {"state": "SUCCESS", "result": {"status": "COMPLETED"}}
        if url.endswith("/documents/doc-1"):
            return 200, {"id": "doc-1", "status": "COMPLETED", "metadata": {"total_pages": 1}}
        if url.endswith("/compliance/results/doc-1"):
            return (
                200,
                {
                    "document_id": "doc-1",
                    "overall_status": "COMPLIANT",
                    "evaluated_rules": 1,
                    "checks": [{"rule_id": "RULE-BNDES-001", "status": "COMPLIANT"}],
                },
            )
        return 404, {}

    monkeypatch.setattr(smoke, "request", fake_request)
    with pytest.raises(SystemExit) as exc:
        smoke.main([])
    assert exc.value.code == 1


def test_setup_env_file_keeps_quoted_api_users_on_second_run(tmp_path):
    """Segunda execucao le o API_USERS entre aspas e nao regrava as chaves do smoke."""
    smoke = _load_smoke_module()
    env_file = tmp_path / ".env"
    env_file.write_text("SECRET_KEY=segredo\nAPI_USERS=[]\n", encoding="utf-8")

    smoke.main(["--setup-env", str(env_file)])
    first = env_file.read_text(encoding="utf-8")
    smoke.main(["--setup-env", str(env_file)])

    assert env_file.read_text(encoding="utf-8") == first


def test_setup_env_file_preserves_existing_users_written_with_quotes(tmp_path):
    smoke = _load_smoke_module()
    _, other = smoke.build_smoke_user("ana.silva", "ANALISTA")
    env_file = tmp_path / ".env"
    env_file.write_text(
        "API_USERS='" + json.dumps([other], separators=(",", ":")) + "'\n", encoding="utf-8"
    )

    smoke.main(["--setup-env", str(env_file)])
    rows = env_file.read_text(encoding="utf-8").splitlines()
    line = next(row for row in rows if row.startswith("API_USERS="))
    ids = {u["user_id"] for u in json.loads(line.split("=", 1)[1][1:-1])}

    assert ids == {"ana.silva", "smoke.maker", "smoke.checker"}


def test_setup_env_file_validates_against_settings_and_makefile_does_not_swallow_errors(
    tmp_path, monkeypatch
):
    """Issue #127: valida .env gerado por --setup-env direto em Settings e alvo env do Makefile."""
    smoke = _load_smoke_module()
    repo_root = Path(__file__).resolve().parents[2]
    env_example = (repo_root / ".env.example").read_text(encoding="utf-8")
    env_file = tmp_path / ".env"
    env_file.write_text(env_example.replace("CHANGE_ME", "segredo_valido_123456"), encoding="utf-8")

    smoke.main(["--setup-env", str(env_file)])

    raw_line = next(
        row
        for row in env_file.read_text(encoding="utf-8").splitlines()
        if row.startswith("API_USERS=")
    )
    raw_value = raw_line.split("=", 1)[1]
    assert raw_value.startswith("'[") and raw_value.endswith("]'")

    monkeypatch.delenv("API_USERS", raising=False)
    loaded = Settings(_env_file=str(env_file))
    assert {u.user_id for u in loaded.API_USERS} == {"smoke.maker", "smoke.checker"}

    # Tambem valida quando o valor bruto com aspas simples e repassado diretamente ao validador.
    monkeypatch.setenv("API_USERS", raw_value)
    loaded_from_raw_env = Settings(_env_file=str(env_file))
    assert {u.user_id for u in loaded_from_raw_env.API_USERS} == {"smoke.maker", "smoke.checker"}

    makefile = (repo_root / "Makefile").read_text(encoding="utf-8")
    env_target_lines = []
    in_env = False
    for line in makefile.splitlines():
        if line.startswith("env:"):
            in_env = True
            continue
        if in_env:
            if line.startswith("\t"):
                env_target_lines.append(line)
            elif line.strip():
                break
    assert any("smoke_test.py --setup-env .env" in line for line in env_target_lines)
    assert all("2>/dev/null" not in line and "|| true" not in line for line in env_target_lines)
