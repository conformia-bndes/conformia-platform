"""Regressoes do motor de regras: flexao de termos impeditivos, catalogo fail-closed, eventos."""

import json
from datetime import date

import pytest

from app.ai.llm_client import EvaluationBudget
from app.core.config import settings
from app.services.rules_engine import RulesEngine

RULES_FILE_NAME = "bndes_sample_checklist.json"

ANTI_RULE = {
    "id": "RULE-T-001",
    "code": "CND_FEDERAL",
    "title": "CND de teste",
    "category": "FISCAL",
    "type": "DETERMINISTIC",
    "required_keywords": ["CERTIDAO NEGATIVA"],
    "anti_keywords": ["CONSTA PENDENCIA"],
    "regex_patterns": [],
    "requires_validity": False,
    "failure_message": "Documento nao comprova regularidade.",
}


def _write_rules(path, rules):
    path.write_text(json.dumps({"rules": rules}, ensure_ascii=False), encoding="utf-8")
    return path


def _engine(tmp_path, monkeypatch, rules=None):
    monkeypatch.delenv("RULES_FILE_PATH", raising=False)
    rules_file = _write_rules(tmp_path / "rules.json", rules or [ANTI_RULE])
    return RulesEngine(rules_file=str(rules_file), today=lambda: date(2026, 12, 1))


def _rule_status(engine, text):
    results = engine.evaluate({"full_text": text})["results"]
    return next(r for r in results if r["rule_id"] == "RULE-T-001")["status"]


# H1: termo impeditivo casa com flexao (singular/plural) e acentos


@pytest.mark.parametrize(
    "text",
    [
        "CERTIDAO NEGATIVA. CONSTA PENDENCIA.",
        "CERTIDAO NEGATIVA. CONSTAM PENDENCIAS.",
        "CERTIDAO NEGATIVA. Consta pendencias em aberto.",
        "CERTIDÃO NEGATIVA. CONSTA PENDÊNCIA EM ABERTO.",
    ],
)
def test_impeding_term_detected_across_inflections(tmp_path, monkeypatch, text):
    engine = _engine(tmp_path, monkeypatch)
    assert _rule_status(engine, text) == "NON_COMPLIANT"


def test_negated_term_is_not_detected(tmp_path, monkeypatch):
    engine = _engine(tmp_path, monkeypatch)
    assert _rule_status(engine, "CERTIDAO NEGATIVA. NAO CONSTAM PENDENCIAS.") == "COMPLIANT"
    assert _rule_status(engine, "CERTIDAO NEGATIVA. NAO CONSTA PENDENCIA.") == "COMPLIANT"


def test_inflection_does_not_match_unrelated_word(tmp_path, monkeypatch):
    engine = _engine(tmp_path, monkeypatch)
    # "PENDENCIADOR" nao e flexao de "PENDENCIA".
    assert _rule_status(engine, "CERTIDAO NEGATIVA. CONSTA PENDENCIADOR.") == "COMPLIANT"


# X1: catalogo de regras fail-closed (sem embutido, RULES_PATH lido)


@pytest.mark.parametrize(
    "content",
    [None, "{ isto nao e json", json.dumps({"rules": []})],
    ids=["ausente", "json_invalido", "lista_vazia"],
)
def test_unusable_rules_file_never_yields_compliant(tmp_path, monkeypatch, content):
    monkeypatch.delenv("RULES_FILE_PATH", raising=False)
    path = tmp_path / "rules.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    engine = RulesEngine(rules_file=str(path), today=lambda: date(2026, 12, 1))

    result = engine.evaluate({"full_text": "CERTIDAO NEGATIVA DE DEBITOS FEDERAIS"})

    assert engine.load_error is not None
    assert result["status"] == "MANUAL_REVIEW_REQUIRED"
    assert result["results"] == []
    assert "COMPLIANT" not in result["overall_status"]


def test_rules_path_setting_is_read_when_no_explicit_file(tmp_path, monkeypatch):
    monkeypatch.delenv("RULES_FILE_PATH", raising=False)
    _write_rules(tmp_path / RULES_FILE_NAME, [ANTI_RULE])
    monkeypatch.setattr(settings, "RULES_PATH", str(tmp_path))

    engine = RulesEngine()

    assert engine.load_error is None
    assert [rule["id"] for rule in engine.rules] == ["RULE-T-001"]


def test_explicit_missing_file_does_not_fall_back_to_repository_rules(tmp_path, monkeypatch):
    monkeypatch.delenv("RULES_FILE_PATH", raising=False)
    engine = RulesEngine(rules_file=str(tmp_path / "nao_existe.json"))

    assert engine.rules == []
    assert engine.load_error is not None


# H13: emissor de eventos que falha nao interrompe a avaliacao


class _ExplodingObserver:
    def emit(self, *args, **kwargs):
        raise RuntimeError("falha do emissor")


def test_failing_observer_does_not_interrupt_rule_evaluation(tmp_path, monkeypatch):
    monkeypatch.delenv("RULES_FILE_PATH", raising=False)
    engine = _engine(tmp_path, monkeypatch)
    budget = EvaluationBudget(60, observer=_ExplodingObserver())

    result = engine.evaluate({"full_text": "CERTIDAO NEGATIVA. NADA."}, budget=budget)

    assert result["results"][0]["status"] == "COMPLIANT"


# H7: VALIDATE so e SUCCEEDED quando a validacao foi de fato aprovada


class _EventObserver:
    def __init__(self):
        self.events = []

    def emit(self, stage, status, *, rule_id=None, message_code=None, metrics=None, **kwargs):
        self.events.append((stage, status, message_code))


def test_deterministic_rule_without_grounded_citation_validate_failed():
    observer = _EventObserver()
    result = {
        "status": "COMPLIANT",
        "checker_type": "DETERMINISTIC",
        "evidence": {"citations": [{"text": "TRECHO QUE NAO EXISTE", "page": 1}]},
    }

    RulesEngine._observe_rule(observer, ANTI_RULE, result, "CERTIDAO NEGATIVA DE DEBITOS")

    assert ("VALIDATE", "FAILED", "GROUNDING_FAILED") in observer.events
    assert ("VALIDATE", "SUCCEEDED", None) not in observer.events


def test_deterministic_rule_with_grounded_citation_validate_succeeded():
    observer = _EventObserver()
    result = {
        "status": "COMPLIANT",
        "checker_type": "DETERMINISTIC",
        "evidence": {"citations": [{"text": "CERTIDAO NEGATIVA", "page": 1}]},
    }

    RulesEngine._observe_rule(observer, ANTI_RULE, result, "CERTIDAO NEGATIVA DE DEBITOS")

    assert ("VALIDATE", "SUCCEEDED", None) in observer.events


def test_checker_rejected_hybrid_rule_validate_failed_with_checker_code():
    observer = _EventObserver()
    result = {
        "status": "MANUAL_REVIEW_REQUIRED",
        "checker_type": "MAKER_CHECKER",
        "evidence": {
            "maker_output": {"assessment": "COMPLIANT"},
            "evidence_grounded": True,
            "evidence_related": True,
            "is_verified": False,
            "error": None,
        },
    }

    RulesEngine._observe_rule(observer, ANTI_RULE, result, "TEXTO")

    assert ("VALIDATE", "FAILED", "CHECKER_REJECTED") in observer.events
    assert ("VALIDATE", "SUCCEEDED", None) not in observer.events


def test_verified_hybrid_rule_validate_succeeded():
    observer = _EventObserver()
    result = {
        "status": "COMPLIANT",
        "checker_type": "MAKER_CHECKER",
        "evidence": {
            "maker_output": {"assessment": "COMPLIANT"},
            "evidence_grounded": True,
            "evidence_related": True,
            "is_verified": True,
            "error": None,
        },
    }

    RulesEngine._observe_rule(observer, ANTI_RULE, result, "TEXTO")

    assert ("VALIDATE", "SUCCEEDED", None) in observer.events
