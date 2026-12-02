"""CRF validity windows use synthetic text and a fixed reference date."""

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.idp.parser import extract_fields_and_evidence
from app.schemas.extraction import ExtractedField
from app.services.rules_engine import RulesEngine

HEADER = (
    "Certificado de Regularidade do FGTS - CRF\n"
    "Situação regular\n"
    "CNPJ: 00.000.000/0000-00\n"
    "CRF00000000"
)


def inspect_crf(validity: str, today: date) -> tuple[dict[str, ExtractedField], dict[str, Any]]:
    pages = [{"page_number": 1, "text": HEADER}, {"page_number": 2, "text": validity}]
    text = f"{HEADER}\n{validity}"
    fields = extract_fields_and_evidence(text, pages).fields
    evaluation = RulesEngine(today=lambda: today).evaluate(
        {"full_text": text, "metadata": {"pages": pages}}, document_type="CRF_FGTS"
    )
    rule = next(r for r in evaluation["results"] if r["rule_id"] == "RULE-BNDES-002")
    return fields, rule


@pytest.mark.parametrize(
    ("today", "status"),
    [
        (date(2026, 11, 30), "NON_COMPLIANT"),
        (date(2026, 12, 1), "COMPLIANT"),
        (date(2026, 12, 15), "COMPLIANT"),
        (date(2026, 12, 30), "COMPLIANT"),
        (date(2026, 12, 31), "NON_COMPLIANT"),
    ],
)
def test_crf_range_boundaries_and_page_citation(today: date, status: str) -> None:
    literal = "Validade: 01/12/2026 a 30/12/2026"
    fields, rule = inspect_crf(literal, today)
    expiry = fields["data_validade"]
    assert expiry.value == "2026-12-30"
    assert expiry.evidence is not None
    assert expiry.evidence.text == literal and expiry.evidence.page == 2
    assert rule["status"] == status
    assert rule["evidence"]["validity_date"] == "30/12/2026"
    assert {"matched_term": literal, "text": literal, "page": 2} in rule["evidence"]["citations"]


@pytest.mark.parametrize(
    "validity",
    [
        "Validade: 31/11/2026 a 30/12/2026",
        "Validade: 01/12/2026 a 31/02/2027",
        "Validade: 30/12/2026 a 01/12/2026",
        "Validade: 01/12/2026 a",
        "Validade: de 01/12/2026",
        "Validade: ilegível até 30/12/2026",
        "Validade: 01/12/2026 30/12/2026",
        "Validade: 01/12/2026 a 30/12/2026 a 31/12/2026",
        "Validade: 01/12/2026 a 30/12/2026\nValidade: 01/12/2026 a 29/12/2026",
        "Validade: 01/12/2026 a 30/12/2026\nVigência de 02/12/2026 até 30/12/2026",
        "Validade: 01/12/2026 a 30/12/2026\nValidade até 29/12/2026",
    ],
)
def test_crf_uncertain_intervals_require_review(validity: str) -> None:
    fields, rule = inspect_crf(validity, date(2026, 12, 15))
    assert "data_validade" not in fields
    assert rule["status"] == "MANUAL_REVIEW_REQUIRED"
    assert any(c["page"] == 2 for c in rule["evidence"]["citations"])


def test_crf_duplicate_window_and_matching_expiry_are_consistent() -> None:
    literal = "Período de validade: de 01/12/2026 até 30/12/2026"
    fields, rule = inspect_crf(f"Válido até 30/12/2026\n{literal}\n{literal}", date(2026, 12, 15))
    assert fields["data_validade"].value == "2026-12-30"
    assert rule["status"] == "COMPLIANT"
    evidence = fields["data_validade"].evidence
    assert evidence is not None and evidence.text == literal
    assert any(c["text"] == literal and c["page"] == 2 for c in rule["evidence"]["citations"])


@pytest.mark.parametrize(
    "literal",
    ["Vigência: 15.12.2026–15.12.2026", "Validade: 15.12.2026", "Validade: 15-12-2026"],
)
def test_crf_valid_on_expiry_including_one_day_window(literal: str) -> None:
    fields, rule = inspect_crf(literal, date(2026, 12, 15))
    assert fields["data_validade"].value == "2026-12-15"
    assert rule["status"] == "COMPLIANT"


@pytest.mark.parametrize("extra_text", ["", "Texto da Caixa\n"])
def test_crf_truncated_range_keeps_following_label_and_evidence(extra_text: str) -> None:
    incomplete = "Validade: 01/12/2026 a"
    intact = "Validade até 30/12/2026"
    fields, rule = inspect_crf(f"{incomplete}\n{extra_text}{intact}", date(2026, 12, 15))
    assert "data_validade" not in fields
    assert rule["status"] == "MANUAL_REVIEW_REQUIRED"
    assert rule["evidence"]["validity_dates"] == ["30/12/2026"]
    assert rule["evidence"]["invalid_validity_dates"] == [incomplete]
    cited = {c["matched_term"] for c in rule["evidence"]["citations"] if c["page"] == 2}
    assert {incomplete, intact} <= cited


@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize(
    ("identifier", "status"),
    [
        ("CRF00000000", "COMPLIANT"),
        ("Certificação Número: " + "0" * 22, "COMPLIANT"),
        ("CERTIFICACAO NUMERO: " + "0" * 22, "COMPLIANT"),
        ("Certificação Número: " + "0" * 21, "MANUAL_REVIEW_REQUIRED"),
        ("Certificação Número: " + "0" * 23, "MANUAL_REVIEW_REQUIRED"),
        ("Certificação Número: " + "0" * 22 + "X", "MANUAL_REVIEW_REQUIRED"),
        ("Inscrição: " + "0" * 22, "MANUAL_REVIEW_REQUIRED"),
        ("0" * 22, "MANUAL_REVIEW_REQUIRED"),
        ("XCRF00000000", "MANUAL_REVIEW_REQUIRED"),
        ("CRF" + "0" * 15, "MANUAL_REVIEW_REQUIRED"),
    ],
)
def test_crf_identifier_requires_label_and_exact_length(
    tmp_path: Path, fallback: bool, identifier: str, status: str
) -> None:
    engine = RulesEngine(today=lambda: date(2026, 12, 15))
    if fallback:
        engine.rules_file = str(tmp_path / "unavailable.json")
        engine.rules = engine._load_rules()
    text = HEADER.replace("CRF00000000", identifier) + "\nValidade: 01/12/2026 a 30/12/2026"
    results = engine.evaluate({"full_text": text}, document_type="CRF_FGTS")["results"]
    rule = next(r for r in results if r["rule_id"] == "RULE-BNDES-002")
    assert rule["status"] == status
    if status == "COMPLIANT":
        assert any(c["text"] == identifier for c in rule["evidence"]["citations"])


def test_crf_conflict_with_definite_expiry_preserves_rejection() -> None:
    fields, rule = inspect_crf(
        "Validade: 01/11/2026 a 30/11/2026\nValidade: 01/12/2026 a 30/12/2026",
        date(2026, 12, 15),
    )
    assert "data_validade" not in fields
    assert rule["status"] == "NON_COMPLIANT"
    assert rule["evidence"]["expired_dates"] == ["30/11/2026"]
