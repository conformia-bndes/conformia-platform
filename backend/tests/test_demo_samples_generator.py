"""Gerador de amostras da demo: datas relativas, tipologia detectada e RULE-BNDES-005 com LLM falso.

Nenhum teste chama provedor real: o cliente de LLM e um fake explicito injetado no motor.
"""

import importlib.util
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pdfplumber
import pytest

from app.ai.llm_client import MakerCheckerValidator
from app.idp.extractor import DocumentExtractor
from app.idp.parser import extract_fields_and_evidence
from app.services.rules_engine import RulesEngine

REPO_ROOT = Path(__file__).resolve().parents[2]
GENERATOR_PATH = REPO_ROOT / "backend" / "scripts" / "generate_demo_samples.py"
REFERENCE_DAYS = [date(2026, 12, 6), date(2031, 2, 28)]
LICENCA_TEXT_LABEL = "LICENCA AMBIENTAL DE OPERACAO"


def _load_generator():
    spec = importlib.util.spec_from_file_location("generate_demo_samples", GENERATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


generator = _load_generator()


def _br_to_date(raw: str) -> date:
    day, month, year = (int(part) for part in raw.split("/"))
    return date(year, month, day)


def _pdf_text(path: Path) -> str:
    with pdfplumber.open(str(path)) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def _dates_after(label: str, text: str) -> date:
    match = re.search(label + r"[^0-9]*(\d{2}/\d{2}/\d{4})", text, flags=re.IGNORECASE)
    assert match, f"rotulo ausente no PDF gerado: {label}"
    return _br_to_date(match.group(1))


class _ScriptedClient:
    """Cliente LLM falso: devolve respostas em ordem (Maker, depois Checker)."""

    def __init__(self, *responses):
        self._responses = list(responses)
        self.calls = 0

    def generate(self, prompt, system_prompt=None, *, budget=None):
        self.calls += 1
        return self._responses.pop(0)


def _maker(citation):
    return json.dumps(
        {
            "assessment": "COMPLIANT",
            "extracted_value": citation,
            "confidence": 0.9,
            "reasoning": "Trecho literal fundamenta a avaliacao.",
        }
    )


def _checker():
    return json.dumps(
        {
            "validation": "APPROVED",
            "critique": "ok",
            "hallucination_detected": False,
            "evidence_supports_assessment": True,
            "independent_assessment": "COMPLIANT",
            "confidence": 0.95,
        }
    )


@pytest.fixture(params=REFERENCE_DAYS, ids=lambda d: d.isoformat())
def generated(request, tmp_path):
    reference = request.param
    paths = generator.generate_all(output_dir=tmp_path, today=reference)
    by_name = {p.name: p for p in paths}
    return reference, by_name


def test_generator_writes_the_two_new_samples(generated):
    _, by_name = generated
    assert "cnd_federal_valida.pdf" in by_name
    assert "licenca_ambiental_hibrida.pdf" in by_name
    for path in by_name.values():
        assert path.read_bytes().startswith(b"%PDF-")


def test_relative_only_writes_just_the_two_relative_samples(tmp_path):
    paths = generator.generate_relative(output_dir=tmp_path, today=date(2026, 12, 6))
    expected = ["cnd_federal_valida.pdf", "licenca_ambiental_hibrida.pdf"]
    assert sorted(p.name for p in paths) == expected
    assert sorted(p.name for p in tmp_path.glob("*.pdf")) == expected


def test_cnd_valida_dates_are_relative_to_generation_day(generated):
    reference, by_name = generated
    text = _pdf_text(by_name["cnd_federal_valida.pdf"])
    issued = _dates_after("Emitida em:", text)
    valid_until = _dates_after("Valida ate:", text)
    assert issued == reference
    assert valid_until == reference + timedelta(days=generator.CND_VALIDITY_DAYS)
    assert valid_until > reference


def test_licenca_hibrida_dates_are_relative_to_generation_day(generated):
    reference, by_name = generated
    text = _pdf_text(by_name["licenca_ambiental_hibrida.pdf"])
    valid_until = _dates_after("VALIDA ATE:", text)
    assert valid_until == reference + timedelta(days=generator.LICENCA_VALIDITY_DAYS)


def test_default_reference_day_is_date_today(tmp_path, monkeypatch):
    class _Frozen(date):
        @classmethod
        def today(cls):
            return date(2030, 5, 10)

    monkeypatch.setattr(generator, "date", _Frozen)
    paths = generator.generate_all(output_dir=tmp_path)
    text = _pdf_text(next(p for p in paths if p.name == "cnd_federal_valida.pdf"))
    assert _dates_after("Emitida em:", text) == date(2030, 5, 10)


def test_detected_typology_of_hybrid_license_is_licenca_ambiental(generated):
    _, by_name = generated
    result = DocumentExtractor().extract(str(by_name["licenca_ambiental_hibrida.pdf"]))
    assert result["metadata"]["total_pages"] == 1
    parsed = extract_fields_and_evidence(result["full_text"], pages=result["pages"])
    assert parsed.document_type == "LICENCA_AMBIENTAL"


def test_rule_005_triggers_llm_for_hybrid_license_with_fake_client(generated):
    reference, by_name = generated
    result = DocumentExtractor().extract(str(by_name["licenca_ambiental_hibrida.pdf"]))
    client = _ScriptedClient(_maker(LICENCA_TEXT_LABEL), _checker())
    engine = RulesEngine(
        maker_checker=MakerCheckerValidator(client=client), today=lambda: reference
    )
    evaluated = engine.evaluate(
        {"full_text": result["full_text"], "metadata": {}}, document_type="LICENCA_AMBIENTAL"
    )
    rule = next(r for r in evaluated["results"] if r["rule_id"] == "RULE-BNDES-005")
    assert client.calls == 2, "Maker e Checker devem ser chamados uma vez cada"
    assert rule["checker_type"] == "MAKER_CHECKER"
    assert rule["status"] == "COMPLIANT"


def test_cnd_valida_is_compliant_without_llm(generated):
    reference, by_name = generated
    result = DocumentExtractor().extract(str(by_name["cnd_federal_valida.pdf"]))
    client = _ScriptedClient()
    engine = RulesEngine(
        maker_checker=MakerCheckerValidator(client=client), today=lambda: reference
    )
    evaluated = engine.evaluate(
        {"full_text": result["full_text"], "metadata": {}}, document_type="CND_FEDERAL"
    )
    rule = next(r for r in evaluated["results"] if r["rule_id"] == "RULE-BNDES-001")
    assert rule["status"] == "COMPLIANT"
    assert client.calls == 0
