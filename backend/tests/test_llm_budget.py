"""Orcamento global de avaliacao LLM por documento e propagacao de excecoes do worker.

Servidores HTTP reais em loopback (127.0.0.1); nenhum teste contacta provedor externo.
"""

import threading
import time

import httpx
import pytest
from celery.exceptions import SoftTimeLimitExceeded
from pydantic import ValidationError

from app.ai.llm_client import (
    EvaluationBudget,
    LLMBudgetExhaustedError,
    LLMClient,
    MakerCheckerValidator,
)
from app.core.config import Settings, settings
from app.services.rules_engine import RulesEngine
from tests.test_llm_deadline import TOLERANCE_SECONDS, _Loopback

HYBRID_RULE = {
    "id": "RULE-BUDGET-TEST",
    "title": "Certidao de teste",
    "required_keywords": ["FALENCIA", "NADA CONSTA"],
}
# Seis blocos de ~2.5 mil caracteres: 6 blocos x (Maker + Checker) = 12 chamadas possiveis.
MULTI_BLOCK_DOCUMENT = ("FALENCIA NADA CONSTA. " + "apoio " * 500) * 6
EMPTY_JSON = "{}"


@pytest.fixture
def llm_settings(monkeypatch):
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 30.0)
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 0)


def _server_for(monkeypatch, behaviours):
    server = _Loopback(behaviours)
    monkeypatch.setattr(settings, "LLM_BASE_URL", server.base_url)
    return server


def test_shared_budget_stops_remaining_blocks_as_budget_exhausted(monkeypatch, llm_settings):
    """12 chamadas de 0,3 s nao cabem em 1,0 s: a regra vai a revisao manual, sem COMPLIANT."""
    server = _server_for(monkeypatch, [("delayed_ok", 0.3, EMPTY_JSON)] * 12)
    budget_seconds = 1.0
    validator = MakerCheckerValidator(client=LLMClient(api_key="test-key"))
    try:
        started = time.monotonic()
        result = validator.evaluate_rule(
            HYBRID_RULE,
            MULTI_BLOCK_DOCUMENT,
            budget=EvaluationBudget(budget_seconds),
        )
        elapsed = time.monotonic() - started
    finally:
        server.close()

    assert result["status"] == "MANUAL_REVIEW_REQUIRED"
    assert result["error"] == "LLM_BUDGET_EXHAUSTED"
    assert result["is_verified"] is False
    assert elapsed <= budget_seconds + TOLERANCE_SECONDS, f"orcamento estourado: {elapsed:.2f}s"
    assert 1 <= server.served < 12


def test_expired_budget_makes_no_provider_request(monkeypatch, llm_settings):
    server = _server_for(monkeypatch, [])
    expired = EvaluationBudget(0.5, started_at=time.monotonic() - 1.0)
    try:
        result = MakerCheckerValidator(client=LLMClient(api_key="test-key")).evaluate_rule(
            HYBRID_RULE, MULTI_BLOCK_DOCUMENT, budget=expired
        )
    finally:
        server.close()

    assert result["error"] == "LLM_BUDGET_EXHAUSTED"
    assert result["status"] == "MANUAL_REVIEW_REQUIRED"
    assert server.served == 0


def test_each_call_is_capped_by_remaining_budget_not_llm_timeout(monkeypatch, llm_settings):
    """LLM_TIMEOUT de 30 s nao pode prolongar uma chamada alem do orcamento restante de 1 s."""
    server = _server_for(monkeypatch, [("hold_headers",)])
    try:
        started = time.monotonic()
        with pytest.raises(LLMBudgetExhaustedError):
            LLMClient(api_key="test-key").generate("prompt", budget=EvaluationBudget(1.0))
        elapsed = time.monotonic() - started
    finally:
        server.close()

    assert 0.9 <= elapsed <= 1.0 + TOLERANCE_SECONDS, f"chamada fora do prazo: {elapsed:.2f}s"


def test_engine_hands_the_same_budget_to_every_rule_and_reports_progress(monkeypatch):
    engine = RulesEngine()
    budgets = []
    progress = []

    def fake_single_rule(rule, full_text, extracted_data, budget):
        budgets.append(budget)
        return {"rule_id": rule["id"], "status": "NOT_APPLICABLE"}

    monkeypatch.setattr(engine, "_evaluate_single_rule", fake_single_rule)
    engine.evaluate({"full_text": "texto"}, on_rule_evaluated=lambda: progress.append(1))

    assert len(budgets) == len(engine.rules) > 1
    assert all(b is budgets[0] for b in budgets)
    assert len(progress) == len(budgets)


def test_soft_time_limit_crosses_llm_client_unwrapped(monkeypatch, llm_settings):
    """Regressao: SoftTimeLimitExceeded nao vira LLM_UNAVAILABLE; chega ao worker."""

    def interrupted_transport(*args, **kwargs):
        raise SoftTimeLimitExceeded()

    monkeypatch.setattr(httpx, "stream", interrupted_transport)
    with pytest.raises(SoftTimeLimitExceeded):
        LLMClient(api_key="test-key").generate("prompt")


def test_soft_time_limit_crosses_maker_checker_unwrapped():
    class InterruptedClient:
        def generate(self, prompt, system_prompt=None, *, budget=None):
            raise SoftTimeLimitExceeded()

    with pytest.raises(SoftTimeLimitExceeded):
        MakerCheckerValidator(client=InterruptedClient()).evaluate_rule(HYBRID_RULE, "texto")


def test_soft_time_limit_during_transport_wait_crosses_unwrapped(monkeypatch, llm_settings):
    """Regressao: o sinal do Celery chega na thread principal enquanto a chamada espera o
    transporte (join). Deve atravessar o cliente e o Maker-Checker sem virar LLM_UNAVAILABLE."""

    def unreachable_stream(*args, **kwargs):
        raise httpx.ConnectError("transporte indisponivel no teste")

    def interrupted_join(self, timeout=None):
        raise SoftTimeLimitExceeded()

    monkeypatch.setattr(httpx, "stream", unreachable_stream)
    monkeypatch.setattr(threading.Thread, "join", interrupted_join)

    with pytest.raises(SoftTimeLimitExceeded):
        LLMClient(api_key="test-key").generate("prompt")
    with pytest.raises(SoftTimeLimitExceeded):
        MakerCheckerValidator(client=LLMClient(api_key="test-key")).evaluate_rule(
            HYBRID_RULE, "texto"
        )


def test_programming_error_is_not_reported_as_provider_unavailable(monkeypatch, llm_settings):
    """Somente falhas do provedor viram indisponibilidade; um erro interno deve propagar."""

    def broken_transport(*args, **kwargs):
        raise RuntimeError("defeito interno")

    monkeypatch.setattr(httpx, "stream", broken_transport)
    with pytest.raises(RuntimeError, match="defeito interno"):
        LLMClient(api_key="test-key").generate("prompt")


def _settings(**overrides):
    return Settings(
        _env_file=None,
        SECRET_KEY="s",
        API_KEY="k",
        POSTGRES_PASSWORD="p",
        MINIO_ROOT_USER="u",
        MINIO_ROOT_PASSWORD="mp",
        **overrides,
    )


def test_default_time_budget_order_is_accepted():
    cfg = _settings()
    assert (
        cfg.LLM_TIMEOUT_SECONDS
        <= cfg.LLM_EVALUATION_BUDGET_SECONDS
        < cfg.CELERY_SOFT_TIME_LIMIT_SECONDS
        < cfg.CELERY_HARD_TIME_LIMIT_SECONDS
        < cfg.PROCESSING_TIMEOUT_SECONDS
    )


def test_reasoning_effort_defaults_to_unset():
    assert _settings().LLM_REASONING_EFFORT is None


@pytest.mark.parametrize("value", ["none", "minimal", "low", "medium", "high"])
def test_reasoning_effort_accepts_known_values(value):
    assert _settings(LLM_REASONING_EFFORT=value).LLM_REASONING_EFFORT == value


@pytest.mark.parametrize("value", ["", "off", "NONE", "max"])
def test_reasoning_effort_rejects_unknown_values(value):
    with pytest.raises(ValidationError):
        _settings(LLM_REASONING_EFFORT=value)


@pytest.mark.parametrize(
    "overrides",
    [
        {"LLM_EVALUATION_BUDGET_SECONDS": 540.0},  # igual ao soft limit
        {"LLM_EVALUATION_BUDGET_SECONDS": 600.0},  # acima do soft limit
        {"CELERY_SOFT_TIME_LIMIT_SECONDS": 600},  # soft igual ao hard
        {"CELERY_HARD_TIME_LIMIT_SECONDS": 900},  # hard igual ao watchdog
        {"PROCESSING_TIMEOUT_SECONDS": 500},  # watchdog antes do hard limit
        {"LLM_TIMEOUT_SECONDS": 200.0, "LLM_EVALUATION_BUDGET_SECONDS": 100.0},
    ],
)
def test_out_of_order_time_budget_is_rejected(overrides):
    with pytest.raises(ValidationError):
        _settings(**overrides)
