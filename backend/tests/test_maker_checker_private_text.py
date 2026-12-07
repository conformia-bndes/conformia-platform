"""Texto livre do modelo nunca sai do Maker-Checker: a justificativa e calculada pelo sistema.

O LLM e falso (roteiro): o marcador exclusivo abaixo so existe no texto que o modelo devolve.
"""

import json

from app.ai.llm_client import MakerCheckerValidator

PRIVATE_MARKER = "MARCADOR-RACIOCINIO-PRIVADO-9731"

RULE = {
    "id": "RULE-BNDES-004",
    "title": "Certidao Negativa de Falencia",
    "required_keywords": ["FALENCIA", "NADA CONSTA"],
}
DOCUMENT = "TRIBUNAL DE JUSTICA - CERTIDAO DE FALENCIA - NADA CONSTA A RESPEITO DO REU."
CITATION = "NADA CONSTA A RESPEITO DO REU"

MAKER_KEYS = {"assessment", "extracted_value", "confidence", "reasoning"}
CHECKER_KEYS = {
    "validation",
    "hallucination_detected",
    "evidence_supports_assessment",
    "independent_assessment",
    "confidence",
    "critique",
}


class _ScriptedClient:
    def __init__(self, *responses):
        self._responses = list(responses)
        self.system_prompts = []

    def generate(self, prompt, system_prompt=None, *, budget=None):
        self.system_prompts.append(system_prompt or "")
        return self._responses.pop(0)


def _maker(assessment="COMPLIANT", citation=CITATION, extra=None):
    payload = {
        "assessment": assessment,
        "extracted_value": citation,
        "confidence": 0.9,
        "reasoning": f"{PRIVATE_MARKER} raciocinio livre do modelo",
    }
    payload.update(extra or {})
    return json.dumps(payload)


def _checker(validation="APPROVED", hallucination=False, extra=None):
    payload = {
        "validation": validation,
        "critique": f"{PRIVATE_MARKER} critica livre do modelo",
        "hallucination_detected": hallucination,
        "evidence_supports_assessment": True,
        "independent_assessment": "COMPLIANT",
        "confidence": 0.95,
    }
    payload.update(extra or {})
    return json.dumps(payload)


def _run(*responses):
    client = _ScriptedClient(*responses)
    return MakerCheckerValidator(client=client).evaluate_rule(RULE, DOCUMENT)


def test_prompts_do_not_ask_the_model_for_free_text():
    client = _ScriptedClient(_maker(), _checker())
    MakerCheckerValidator(client=client).evaluate_rule(RULE, DOCUMENT)

    maker_system, checker_system = client.system_prompts
    assert "'reasoning'" not in maker_system
    assert "'critique'" not in checker_system
    assert "Nao inclua explicacoes em texto livre." in maker_system
    assert "Nao inclua explicacoes em texto livre." in checker_system


def test_free_text_of_maker_and_checker_never_leaves_the_validator():
    result = _run(
        _maker(extra={"notas_livres": PRIVATE_MARKER}),
        _checker(extra={"observacao": PRIVATE_MARKER}),
    )

    assert result["status"] == "COMPLIANT"
    assert PRIVATE_MARKER not in json.dumps(result, ensure_ascii=False)
    assert set(result["maker_output"]) == MAKER_KEYS
    assert set(result["checker_output"]) == CHECKER_KEYS


def test_persisted_fields_keep_the_verifiable_citation_and_typed_verdicts():
    result = _run(_maker(), _checker())

    assert result["maker_output"]["assessment"] == "COMPLIANT"
    assert result["maker_output"]["extracted_value"] == CITATION
    assert result["checker_output"]["validation"] == "APPROVED"
    assert result["checker_output"]["hallucination_detected"] is False
    assert result["checker_output"]["independent_assessment"] == "COMPLIANT"


def test_justification_is_built_by_the_system_for_an_approved_verdict():
    result = _run(_maker(), _checker())

    assert result["reasoning"].startswith("Criterio atendido")
    assert PRIVATE_MARKER not in result["reasoning"]
    assert PRIVATE_MARKER not in result["checker_output"]["critique"]
    assert "validacao APPROVED" in result["checker_output"]["critique"]


def test_justification_names_the_grounding_failure_code():
    result = _run(_maker(citation="TEXTO QUE NAO EXISTE NO DOCUMENTO"), _checker())

    assert result["status"] == "MANUAL_REVIEW_REQUIRED"
    assert "GROUNDING_FAILED" in result["reasoning"]
    assert PRIVATE_MARKER not in result["reasoning"]


def test_justification_names_the_checker_rejection_code():
    result = _run(_maker(), _checker(validation="REJECTED"))

    assert result["status"] == "MANUAL_REVIEW_REQUIRED"
    assert "CHECKER_REJECTED" in result["reasoning"]
    assert "nao confirmada" in result["checker_output"]["critique"]
    assert PRIVATE_MARKER not in json.dumps(result, ensure_ascii=False)


def test_unparseable_responses_are_described_by_the_system_only():
    result = _run("texto livre sem JSON " + PRIVATE_MARKER, _checker())

    assert result["status"] == "MANUAL_REVIEW_REQUIRED"
    assert result["maker_output"]["reasoning"] == "Resposta do Maker nao deserializada."
    assert PRIVATE_MARKER not in json.dumps(result, ensure_ascii=False)


def test_citation_not_found_in_document_is_not_persisted():
    prose = f"{PRIVATE_MARKER} o documento parece atender ao criterio"
    result = _run(_maker(citation=prose), _checker())

    assert result["evidence_grounded"] is False
    assert result["maker_output"]["extracted_value"] is None
    assert result["maker_output"]["reasoning"] == (
        "Maker propos veredito COMPLIANT; citacao nao localizada no documento."
    )
    assert PRIVATE_MARKER not in json.dumps(result, ensure_ascii=False)
