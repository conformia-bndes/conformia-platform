"""Prontidao operacional (GET /api/v1/readiness): estados, falhas de dependencia e seguranca."""

import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy.exc import OperationalError

from app.ai.llm_client import LLMUnavailableError
from app.api.v1.endpoints import readiness
from app.api.v1.endpoints.readiness import ComponentState
from app.core.config import ApiUser, settings
from app.core.security import hash_api_key

READINESS_URL = f"{settings.API_V1_STR}/readiness"
AUDITOR_KEY = "aud.readiness:segredo-auditor-readiness-0123456789abcdef0123456789abcdef"
ANALYST_KEY = "ana.readiness:segredo-analista-readiness-0123456789abcdef0123456789abcdef"
ADMIN_KEY = "adm.readiness:segredo-admin-readiness-0123456789abcdef0123456789abcdef"
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
SECRET_MARKERS = ("test-secret-key", "test-api-key", "test-postgres-password", "test-redis-pw")
PROVIDER_SENTINEL = "SEGREDO-TESTE-123"
# Hashes calculados uma vez por modulo: PBKDF2 e caro e o fixture roda em cada teste.
_KEY_HASHES = {
    raw: hash_api_key(raw.split(":", 1)[1]) for raw in (AUDITOR_KEY, ANALYST_KEY, ADMIN_KEY)
}


@pytest.fixture(autouse=True)
def _production_auth(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ALLOW_ANONYMOUS_ACCESS", False)
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(user_id="aud.readiness", role="AUDITOR", key_hash=_KEY_HASHES[AUDITOR_KEY]),
            ApiUser(user_id="ana.readiness", role="ANALISTA", key_hash=_KEY_HASHES[ANALYST_KEY]),
            ApiUser(user_id="adm.readiness", role="ADMIN", key_hash=_KEY_HASHES[ADMIN_KEY]),
        ],
    )


@pytest.fixture(autouse=True)
def _reset_llm_probe_state():
    readiness._llm_probe_state.update({"completed_at": None, "status": None})
    yield
    readiness._llm_probe_state.update({"completed_at": None, "status": None})


class _FakeRedis:
    def __init__(self, fail_with: Exception | None = None):
        self.store: dict = {}
        self.fail_with = fail_with

    def _maybe_fail(self):
        if self.fail_with is not None:
            raise self.fail_with

    def ping(self):
        self._maybe_fail()
        return True

    def get(self, key):
        self._maybe_fail()
        return self.store.get(key)

    def set(self, key, value, ex=None):
        self._maybe_fail()
        self.store[key] = value

    def close(self):
        return None


def _all_operational(monkeypatch):
    monkeypatch.setattr(readiness, "_check_database", lambda db: _ok("banco"))
    monkeypatch.setattr(readiness, "_check_redis", lambda: _ok("redis"))
    monkeypatch.setattr(readiness, "_check_storage", lambda: _ok("minio"))
    monkeypatch.setattr(readiness, "_inspect_workers_safely", lambda: {"celery@w": {"total": {}}})
    monkeypatch.setattr(readiness, "_check_beat", lambda stats, now: _ok("beat"))
    monkeypatch.setattr(readiness, "_check_ocr", lambda: _ok("ocr"))
    monkeypatch.setattr(readiness, "_check_analysts", lambda: _ok("analistas"))


def _ok(reason):
    return readiness.ComponentStatus(state=ComponentState.OPERATIONAL, reason=reason)


def _state(components, name):
    return components[name].state


# --- Autorizacao ------------------------------------------------------------------------


def test_readiness_requires_credentials(client):
    assert client.get(READINESS_URL).status_code == 401


def test_readiness_rejects_invalid_key(client):
    response = client.get(READINESS_URL, headers={"X-API-Key": "usuario:chave-errada"})
    assert response.status_code == 401


def test_readiness_is_readable_by_auditor(client, monkeypatch):
    _all_operational(monkeypatch)
    response = client.get(READINESS_URL, headers={"X-API-Key": AUDITOR_KEY})
    assert response.status_code == 200
    assert response.json()["status"] == "OPERATIONAL"


# --- Estado geral e propagacao de falhas -----------------------------------------------


def test_overall_is_worst_severity_among_components(client, monkeypatch):
    _all_operational(monkeypatch)
    monkeypatch.setattr(
        readiness,
        "_check_ocr",
        lambda: readiness.ComponentStatus(
            state=ComponentState.NOT_CONFIGURED, reason="tesseract nao instalado"
        ),
    )
    monkeypatch.setattr(
        readiness,
        "_check_redis",
        lambda: readiness.ComponentStatus(state=ComponentState.UNAVAILABLE, reason="x"),
    )
    body = client.get(READINESS_URL, headers={"X-API-Key": AUDITOR_KEY}).json()
    assert body["status"] == "UNAVAILABLE"
    assert body["components"]["ocr"]["state"] == "NOT_CONFIGURED"


def test_llm_not_verified_by_default_does_not_block_overall(client, monkeypatch):
    _all_operational(monkeypatch)
    body = client.get(READINESS_URL, headers={"X-API-Key": AUDITOR_KEY}).json()
    assert body["components"]["llm"]["state"] == "NOT_VERIFIED"
    assert body["status"] == "OPERATIONAL"


def test_missing_workers_make_worker_and_overall_unavailable(client, monkeypatch):
    _all_operational(monkeypatch)
    monkeypatch.setattr(readiness, "_inspect_workers_safely", lambda: None)
    body = client.get(READINESS_URL, headers={"X-API-Key": AUDITOR_KEY}).json()
    assert body["components"]["worker"]["state"] == "UNAVAILABLE"
    assert body["status"] == "UNAVAILABLE"


def test_broker_error_during_inspection_is_unavailable_not_500(monkeypatch):
    def broken_inspect():
        raise OperationalError("SELECT", {}, Exception("redis://:test-redis-pw@redis:6379/0"))

    monkeypatch.setattr(readiness, "_inspect_workers", broken_inspect)
    assert readiness._inspect_workers_safely() is None


# --- Banco de dados ----------------------------------------------------------------------


class _FakeSession:
    def __init__(self, scalar=None, error=None):
        self._scalar = scalar
        self._error = error
        self.rolled_back = False

    def execute(self, statement):
        if self._error is not None:
            raise self._error
        return SimpleNamespace(scalar=lambda: self._scalar)

    def rollback(self):
        self.rolled_back = True


def test_database_at_head_is_operational():
    head = readiness._alembic_head()
    assert head, "o repositorio deve ter exatamente uma revisao de migracao"
    status = readiness._check_database(_FakeSession(scalar=head))
    assert status.state == ComponentState.OPERATIONAL


def test_database_behind_head_is_unavailable():
    status = readiness._check_database(_FakeSession(scalar="0000_antiga"))
    assert status.state == ComponentState.UNAVAILABLE
    assert "revisao" in status.reason


def test_database_error_is_unavailable_without_exception_text():
    session = _FakeSession(error=OperationalError("SELECT", {}, Exception("senha-do-banco-vazada")))
    status = readiness._check_database(session)
    assert status.state == ComponentState.UNAVAILABLE
    assert "senha-do-banco-vazada" not in status.reason
    assert session.rolled_back is True


# --- Redis e armazenamento ---------------------------------------------------------------


def test_redis_failure_does_not_leak_connection_url(monkeypatch):
    error = ConnectionError("redis://:test-redis-pw@redis:6379/0 recusada")
    monkeypatch.setattr(readiness, "_redis_client", lambda: _FakeRedis(fail_with=error))
    status = readiness._check_redis()
    assert status.state == ComponentState.UNAVAILABLE
    assert "test-redis-pw" not in status.reason


def test_storage_exception_is_unavailable(monkeypatch):
    def boom():
        raise RuntimeError("falha interna")

    monkeypatch.setattr(readiness.storage_service, "ping", boom)
    assert readiness._check_storage().state == ComponentState.UNAVAILABLE


# --- Beat (observacao por contador de execucao) ------------------------------------------


def _stats(count):
    return {"celery@w": {"total": {readiness.BEAT_PROBE_TASK: count}}}


def test_beat_first_observation_is_not_verified(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(readiness, "_redis_client", lambda: fake)
    status = readiness._check_beat(_stats(5), NOW)
    assert status.state == ComponentState.NOT_VERIFIED


def test_beat_counter_increase_is_operational(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(readiness, "_redis_client", lambda: fake)
    readiness._check_beat(_stats(5), NOW)
    status = readiness._check_beat(_stats(6), NOW + timedelta(seconds=60))
    assert status.state == ComponentState.OPERATIONAL


def test_beat_without_recent_increase_is_degraded(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(readiness, "_redis_client", lambda: fake)
    readiness._check_beat(_stats(5), NOW)
    readiness._check_beat(_stats(6), NOW + timedelta(seconds=60))
    status = readiness._check_beat(_stats(6), NOW + timedelta(seconds=60 + 181))
    assert status.state == ComponentState.DEGRADED


def test_beat_recent_increase_without_new_run_stays_operational(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(readiness, "_redis_client", lambda: fake)
    readiness._check_beat(_stats(5), NOW)
    readiness._check_beat(_stats(6), NOW + timedelta(seconds=60))
    status = readiness._check_beat(_stats(6), NOW + timedelta(seconds=120))
    assert status.state == ComponentState.OPERATIONAL


def test_beat_counter_reset_after_worker_restart_restarts_observation(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(readiness, "_redis_client", lambda: fake)
    readiness._check_beat(_stats(50), NOW)
    readiness._check_beat(_stats(51), NOW + timedelta(seconds=60))
    status = readiness._check_beat(_stats(0), NOW + timedelta(seconds=120))
    assert status.state == ComponentState.NOT_VERIFIED


def test_beat_without_workers_is_unavailable():
    assert readiness._check_beat(None, NOW).state == ComponentState.UNAVAILABLE


def test_beat_snapshot_store_failure_is_degraded(monkeypatch):
    monkeypatch.setattr(readiness, "_redis_client", lambda: _FakeRedis(fail_with=ConnectionError()))
    assert readiness._check_beat(_stats(1), NOW).state == ComponentState.DEGRADED


# --- OCR ---------------------------------------------------------------------------------


def test_ocr_missing_binary_is_not_configured(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("tesseract")

    monkeypatch.setattr(readiness.subprocess, "run", missing)
    assert readiness._check_ocr().state == ComponentState.NOT_CONFIGURED


def test_ocr_without_portuguese_pack_is_not_configured(monkeypatch):
    completed = subprocess.CompletedProcess(
        args=[], returncode=0, stdout="List of available languages (1):\neng\n", stderr=""
    )
    monkeypatch.setattr(readiness.subprocess, "run", lambda *a, **k: completed)
    assert readiness._check_ocr().state == ComponentState.NOT_CONFIGURED


def test_ocr_with_portuguese_pack_is_operational(monkeypatch):
    completed = subprocess.CompletedProcess(
        args=[], returncode=0, stdout="List of available languages (2):\neng\npor\n", stderr=""
    )
    monkeypatch.setattr(readiness.subprocess, "run", lambda *a, **k: completed)
    assert readiness._check_ocr().state == ComponentState.OPERATIONAL


def test_ocr_timeout_is_degraded(monkeypatch):
    def slow(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="tesseract", timeout=5)

    monkeypatch.setattr(readiness.subprocess, "run", slow)
    assert readiness._check_ocr().state == ComponentState.DEGRADED


def test_ocr_uses_timeout_and_no_shell(monkeypatch):
    seen = {}

    def capture(args, **kwargs):
        seen.update(kwargs)
        seen["args"] = args
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="por\n", stderr="")

    monkeypatch.setattr(readiness.subprocess, "run", capture)
    readiness._check_ocr()
    assert seen["timeout"] == readiness.OCR_TIMEOUT_SECONDS
    assert seen.get("shell", False) is False
    assert seen["args"][-1] == "--list-langs"


# --- LLM (sob demanda) -------------------------------------------------------------------


@pytest.fixture
def fake_llm(monkeypatch):
    """Substitui a chamada real ao provedor: conta as chamadas e pode simular uma falha."""
    fake = SimpleNamespace(calls=0, error=None)

    def send_probe():
        fake.calls += 1
        if fake.error is not None:
            raise fake.error

    monkeypatch.setattr(readiness, "_send_probe", send_probe)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-llm-key")
    return fake


@pytest.fixture
def clock(monkeypatch):
    """Relogio monotonico controlado para testar o cooldown sem esperar 60 s."""
    now = [1000.0]
    monkeypatch.setattr(readiness, "_now_monotonic", lambda: now[0])
    return now


def test_llm_is_not_called_without_probe_flag(client, monkeypatch, fake_llm):
    _all_operational(monkeypatch)
    for key in (AUDITOR_KEY, ANALYST_KEY, ADMIN_KEY):
        response = client.get(READINESS_URL, headers={"X-API-Key": key})
        assert response.status_code == 200
        assert response.json()["components"]["llm"]["state"] == "NOT_VERIFIED"
        assert response.json()["probe_cached"] is None
    assert fake_llm.calls == 0


def test_probe_requires_credentials(client, monkeypatch, fake_llm):
    _all_operational(monkeypatch)
    assert client.get(READINESS_URL, params={"probe_llm": "true"}).status_code == 401
    bad = {"X-API-Key": "adm.readiness:chave-errada"}
    assert client.get(READINESS_URL, params={"probe_llm": "true"}, headers=bad).status_code == 401
    assert fake_llm.calls == 0


def test_probe_is_not_anonymous_even_when_dev_anonymous_access_is_on(client, monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "ALLOW_ANONYMOUS_ACCESS", True)
    response = client.get(READINESS_URL, params={"probe_llm": "true"})
    assert response.status_code == 401
    assert fake_llm.calls == 0


@pytest.mark.parametrize("key", [AUDITOR_KEY, ANALYST_KEY])
def test_probe_is_forbidden_for_non_admin_profiles(client, monkeypatch, fake_llm, key):
    _all_operational(monkeypatch)
    response = client.get(READINESS_URL, params={"probe_llm": "true"}, headers={"X-API-Key": key})
    assert response.status_code == 403
    assert fake_llm.calls == 0


def test_probe_rejects_service_key(client, monkeypatch, fake_llm):
    _all_operational(monkeypatch)
    response = client.get(
        READINESS_URL, params={"probe_llm": "true"}, headers={"X-API-Key": settings.API_KEY}
    )
    assert response.status_code == 401
    assert fake_llm.calls == 0


def test_non_admin_read_without_probe_still_allowed(client, monkeypatch, fake_llm):
    _all_operational(monkeypatch)
    response = client.get(READINESS_URL, headers={"X-API-Key": ANALYST_KEY})
    assert response.status_code == 200
    assert fake_llm.calls == 0


def test_admin_probe_reports_operational_with_fresh_result(client, monkeypatch, fake_llm):
    _all_operational(monkeypatch)
    response = client.get(
        READINESS_URL, params={"probe_llm": "true"}, headers={"X-API-Key": ADMIN_KEY}
    )
    body = response.json()
    assert response.status_code == 200
    assert body["components"]["llm"]["state"] == "OPERATIONAL"
    assert body["probe_cached"] is False
    assert body["probe_age_s"] == 0.0
    assert fake_llm.calls == 1


def test_probe_inside_cooldown_returns_cache_without_provider_call(
    client, monkeypatch, fake_llm, clock
):
    _all_operational(monkeypatch)
    headers = {"X-API-Key": ADMIN_KEY}
    client.get(READINESS_URL, params={"probe_llm": "true"}, headers=headers)
    clock[0] += 15.0
    body = client.get(READINESS_URL, params={"probe_llm": "true"}, headers=headers).json()
    assert body["probe_cached"] is True
    assert body["probe_age_s"] == 15.0
    assert body["components"]["llm"]["state"] == "OPERATIONAL"
    assert fake_llm.calls == 1


def test_probe_cooldown_is_60_seconds(monkeypatch, fake_llm, clock):
    first = readiness._check_llm(True)
    clock[0] += 59.0
    second = readiness._check_llm(True)
    clock[0] += 1.0
    third = readiness._check_llm(True)
    assert first.status.state == second.status.state == ComponentState.OPERATIONAL
    assert second.cached is True and second.age_s == 59.0
    assert third.cached is False
    assert fake_llm.calls == 2


def test_concurrent_probes_share_one_provider_call(monkeypatch):
    calls = []

    def slow_send():
        calls.append(1)
        time.sleep(0.2)

    monkeypatch.setattr(readiness, "_send_probe", slow_send)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-llm-key")
    results = []
    workers = [
        threading.Thread(target=lambda: results.append(readiness._check_llm(True)))
        for _ in range(4)
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=10)
    assert len(calls) == 1
    assert sorted(r.cached for r in results) == [False, True, True, True]
    assert all(r.status.state == ComponentState.OPERATIONAL for r in results)


def test_probe_failure_is_unavailable_with_code_and_no_provider_text(monkeypatch, fake_llm):
    fake_llm.error = LLMUnavailableError(f"fora do ar {PROVIDER_SENTINEL}", code="LLM_HTTP_5XX")
    status = readiness._check_llm(True).status
    assert status.state == ComponentState.UNAVAILABLE
    assert status.code == "LLM_HTTP_5XX"
    assert PROVIDER_SENTINEL not in status.reason


def test_probe_timeout_is_degraded_with_code_and_never_500(client, monkeypatch, fake_llm):
    _all_operational(monkeypatch)
    fake_llm.error = LLMUnavailableError("prazo interno", code="LLM_TIMEOUT")
    response = client.get(
        READINESS_URL, params={"probe_llm": "true"}, headers={"X-API-Key": ADMIN_KEY}
    )
    body = response.json()
    assert response.status_code == 200
    assert body["components"]["llm"]["state"] == "DEGRADED"
    assert body["components"]["llm"]["code"] == "LLM_TIMEOUT"
    assert body["status"] == "DEGRADED"


def test_transport_timeout_maps_to_llm_timeout(monkeypatch):
    def timed_out(*args, **kwargs):
        raise httpx.ReadTimeout("leitura expirou")

    monkeypatch.setattr(readiness, "_post_within_deadline", timed_out)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-llm-key")
    status = readiness._run_probe_once()
    assert status.state == ComponentState.DEGRADED
    assert status.code == "LLM_TIMEOUT"


@pytest.mark.parametrize(
    "error",
    [
        LLMUnavailableError(f"corpo {PROVIDER_SENTINEL}"),
        RuntimeError(f"erro inesperado {PROVIDER_SENTINEL}"),
    ],
)
def test_probe_never_echoes_provider_or_key_text(client, monkeypatch, fake_llm, error):
    _all_operational(monkeypatch)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", PROVIDER_SENTINEL)
    fake_llm.error = error
    response = client.get(
        READINESS_URL, params={"probe_llm": "true"}, headers={"X-API-Key": ADMIN_KEY}
    )
    assert response.status_code == 200
    assert PROVIDER_SENTINEL not in response.text
    assert "Traceback" not in response.text
    assert response.json()["components"]["llm"]["state"] == "UNAVAILABLE"


def test_probe_request_is_single_attempt_with_capped_timeout_and_minimal_tokens(monkeypatch):
    sent = []

    def rate_limited(url, headers, payload, deadline):
        sent.append((url, payload, deadline))
        return 429, b"{}"

    monkeypatch.setattr(readiness, "_post_within_deadline", rate_limited)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-llm-key")
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 2)
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 120.0)
    before = time.monotonic()
    status = readiness._run_probe_once()
    assert len(sent) == 1, "o probe nao pode repetir a chamada"
    _, payload, deadline = sent[0]
    assert payload["max_tokens"] == readiness.LLM_PROBE_MAX_TOKENS
    assert readiness.LLM_PROBE_MAX_TOKENS <= 8
    assert "response_format" not in payload
    assert payload["messages"] == [{"role": "user", "content": readiness.LLM_PROBE_PROMPT}]
    assert deadline - before <= readiness.LLM_PROBE_TIMEOUT_CAP_SECONDS + 1.0
    assert status.state == ComponentState.UNAVAILABLE
    assert status.code == "LLM_RATE_LIMITED"


def test_probe_timeout_is_min_of_provider_timeout_and_cap(monkeypatch):
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 120.0)
    assert readiness._probe_timeout_seconds() == 30.0
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 10.0)
    assert readiness._probe_timeout_seconds() == 10.0


def test_llm_without_key_is_not_configured_and_never_calls_provider(monkeypatch, fake_llm):
    monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
    status = readiness._check_llm(True).status
    assert status.state == ComponentState.NOT_CONFIGURED
    assert status.code == "LLM_NOT_CONFIGURED"
    assert fake_llm.calls == 0


# --- Analistas ---------------------------------------------------------------------------


def test_one_analyst_is_not_enough(monkeypatch):
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(
                user_id="ana.unico",
                role="ANALISTA",
                key_hash=hash_api_key("segredo-unico-para-teste-0123456789abcdef0123456789abcdef"),
            )
        ],
    )
    assert readiness._check_analysts().state == ComponentState.NOT_CONFIGURED


def test_two_distinct_analysts_are_operational(monkeypatch):
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(
                user_id="ana.um",
                role="ANALISTA",
                key_hash=hash_api_key("segredo-um-teste-0123456789abcdef0123456789abcdef"),
            ),
            ApiUser(
                user_id="ana.dois",
                role="ANALISTA",
                key_hash=hash_api_key("segredo-dois-0123456789abcdef0123456789abcdef"),
            ),
            ApiUser(
                user_id="aud.um",
                role="AUDITOR",
                key_hash=hash_api_key("segredo-aud-teste-0123456789abcdef0123456789abcdef"),
            ),
        ],
    )
    status = readiness._check_analysts()
    assert status.state == ComponentState.OPERATIONAL
    assert "ana.um" not in status.reason and "ana.dois" not in status.reason


# --- Vazamento de segredos na resposta ---------------------------------------------------


def test_response_never_exposes_configured_secrets(client, monkeypatch):
    _all_operational(monkeypatch)
    monkeypatch.setattr(
        readiness,
        "_check_redis",
        lambda: readiness.ComponentStatus(
            state=ComponentState.UNAVAILABLE, reason="redis nao respondeu"
        ),
    )
    response = client.get(
        READINESS_URL, params={"probe_llm": "false"}, headers={"X-API-Key": AUDITOR_KEY}
    )
    text = response.text
    for marker in SECRET_MARKERS + (settings.SECRET_KEY, settings.API_KEY):
        assert marker not in text
    assert ANALYST_KEY.split(":", 1)[1] not in text
    assert "Traceback" not in text


def test_alembic_head_is_single_revision():
    head = readiness._alembic_head()
    assert isinstance(head, str) and head
