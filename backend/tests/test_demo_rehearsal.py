"""Regressao do driver de ensaio: cadeia MAKER->CHECKER so e real com ambos os estagios."""

import importlib.util
import sys
from pathlib import Path

import pytest

DRIVER = Path(__file__).resolve().parents[2] / "scripts" / "demo_rehearsal.py"


@pytest.fixture(scope="module")
def rehearsal():
    spec = importlib.util.spec_from_file_location("demo_rehearsal", DRIVER)
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolve anotacoes via sys.modules: o modulo precisa estar registrado.
    sys.modules["demo_rehearsal"] = module
    spec.loader.exec_module(module)
    return module


def _llm_event(stage: str, status: str) -> dict:
    return {
        "sequence": 1,
        "stage": stage,
        "status": status,
        "rule_id": "RULE-BNDES-005",
        "chunk_index": 0,
        "attempt": 1,
        "duration_ms": 1000,
        "message_code": None if status == "SUCCEEDED" else "LLM_HTTP_429",
    }


def _chain(rehearsal, events: list) -> str:
    return rehearsal.summarize_harness(events, None, [])["llm_chain"]


def test_chain_is_real_only_when_both_stages_succeed(rehearsal):
    events = [_llm_event("MAKER", "SUCCEEDED"), _llm_event("CHECKER", "SUCCEEDED")]
    assert _chain(rehearsal, events) == "real"


def test_failed_checker_after_successful_maker_is_partial(rehearsal):
    events = [_llm_event("MAKER", "SUCCEEDED"), _llm_event("CHECKER", "FAILED")]
    assert _chain(rehearsal, events) == "parcial"


def test_only_failed_calls_are_not_a_chain(rehearsal):
    events = [_llm_event("MAKER", "FAILED"), _llm_event("CHECKER", "FAILED")]
    assert _chain(rehearsal, events) == "ausente"


def test_no_llm_events_is_absent(rehearsal):
    assert _chain(rehearsal, []) == "ausente"
