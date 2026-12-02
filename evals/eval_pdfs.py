"""Measure the offline production PDF pipeline against a versioned, reviewed corpus."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from uuid import uuid4

import pytesseract
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from eval_pipeline import (
    REFERENCE_DATE,
    RULES_FILE,
    BENCHMARK_CASES,
    MakerCheckerValidator,
    RulesEngine,
    _git_commit,
    _LLMDisabledClient,
)
from app.idp.extractor import DocumentExtractor, ExtractionError
from app.idp.parser import extract_fields_and_evidence
from app.schemas.analytics import CorpusOrigin, DocumentKind, EvalCounts, EvalRunReport
from sintetico.gerar_dataset import CASOS_NATIVOS, gerar_pdf_nativo, main as generate_synthetic_pdfs

PdfName = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\.pdf$")]
Status = Literal["COMPLIANT", "NON_COMPLIANT", "MANUAL_REVIEW_REQUIRED"]
RUNNER = Path(__file__).resolve()
REQUIRED_REAL_TYPES = ("CND_FEDERAL", "CRF_FGTS")
TYPE_BY_GROUP = {"CND": "CND_FEDERAL", "CRF": "CRF_FGTS"}
EXTRA_FIXTURES = {
    "CASE-012": ("CNDT_TRABALHISTA", "COMPLIANT"),
    "CASE-013": ("FALENCIA_RECUPERACAO", "NON_COMPLIANT"),
    "CASE-014": ("INTEGRIDADE_CEIS_CNEP", "MANUAL_REVIEW_REQUIRED"),
    "CASE-017": ("CNDT_TRABALHISTA", "NON_COMPLIANT"),
    "CASE-028": ("FALENCIA_RECUPERACAO", "MANUAL_REVIEW_REQUIRED"),
    "CASE-029": ("LICENCA_AMBIENTAL", "MANUAL_REVIEW_REQUIRED"),
}


class PdfCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: PdfName
    document_type: DocumentKind
    expected_status: Status
    expected_fields: dict[Literal["document_type", "cnpj", "data_validade"], str] = Field(
        default_factory=dict
    )
    pages: Annotated[
        list[Annotated[str, Field(max_length=20_000)]], Field(min_length=1, max_length=50)
    ]
    authorization_ref: Annotated[str, Field(min_length=1, max_length=200)] | None = None


class Corpus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference_date: date
    cases: Annotated[list[PdfCase], Field(min_length=1, max_length=1_000)]


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def levenshtein(reference: str, observed: str) -> int:
    """Exact edit distance using bit vectors for one dynamic-programming column."""
    if not reference:
        return len(observed)
    mask = 1 << (len(reference) - 1)
    positions: dict[str, int] = defaultdict(int)
    for offset, char in enumerate(reference):
        positions[char] |= 1 << offset
    positive, negative = ~0, 0
    distance = len(reference)
    for char in observed:
        equal = positions[char]
        x_vertical = equal | negative
        x_horizontal = (((equal & positive) + positive) ^ positive) | equal
        p_horizontal = negative | ~(x_horizontal | positive)
        n_horizontal = positive & x_horizontal
        distance += bool(p_horizontal & mask) - bool(n_horizontal & mask)
        p_horizontal = (p_horizontal << 1) | 1
        n_horizontal <<= 1
        positive = n_horizontal | ~(x_vertical | p_horizontal)
        negative = p_horizontal & x_vertical
    return distance


def _synthetic_corpus(directory: Path) -> Corpus:
    generate_synthetic_pdfs(directory)
    source = json.loads((RUNNER.parent / "sintetico" / "gabarito.json").read_text(encoding="utf-8"))
    transcripts = {case["id"]: case["texto"] for case in CASOS_NATIVOS}
    cases: list[PdfCase] = []
    for item in source:
        fields = item["campos"]
        values = {
            key: fields[source_key]["valor"]
            for key, source_key in (("document_type", "tipo_documento"), ("cnpj", "cnpj"))
            if fields[source_key]["valor"] is not None
        }
        validity = fields["validade"]["valor"]
        if validity is not None:
            values["data_validade"] = datetime.strptime(validity, "%d/%m/%Y").date().isoformat()
        cases.append(
            PdfCase(
                file=item["arquivo"],
                document_type=TYPE_BY_GROUP[item["tipo"]],
                expected_status=item["status_esperado"],
                pages=[transcripts[item.get("origem", item["id"])]],
                expected_fields=values,
            )
        )
    for item in BENCHMARK_CASES:
        if item["id"] in EXTRA_FIXTURES:
            kind, status = EXTRA_FIXTURES[item["id"]]
            filename = item["id"] + ".pdf"
            gerar_pdf_nativo(item["input_text"], directory / filename)
            cases.append(
                PdfCase(
                    file=filename,
                    document_type=kind,
                    expected_status=status,
                    pages=[item["input_text"]],
                    expected_fields={"document_type": kind},
                )
            )
    return Corpus(reference_date=REFERENCE_DATE, cases=cases)


def _load_real_corpus(manifest: Path) -> Corpus:
    try:
        corpus = Corpus.model_validate_json(manifest.read_bytes())
    except ValidationError as exc:
        raise ValueError(f"Gabarito invalido ({exc.error_count()} erros).") from exc
    counts = Counter(case.document_type for case in corpus.cases)
    if any(counts[kind] < 5 for kind in REQUIRED_REAL_TYPES):
        raise ValueError("O acervo real exige pelo menos cinco CND e cinco CRF.")
    if any(not case.authorization_ref or not case.expected_fields for case in corpus.cases):
        raise ValueError("Cada PDF real exige referencia da autorizacao e gabarito de campos.")
    return corpus


def _case_counts(
    case: PdfCase, path: Path, extractor: DocumentExtractor, engine: RulesEngine
) -> Counter:
    try:
        extracted = extractor.extract(str(path))
    except ExtractionError as exc:
        if exc.code != "NO_LEGIBLE_TEXT":
            raise
        extracted = {"pages": [], "full_text": "", "metadata": {}}
    parsed = extract_fields_and_evidence(extracted["full_text"], pages=extracted["pages"])
    if parsed.document_type:
        result = engine.evaluate(extracted, document_type=parsed.document_type)
        status = result["overall_status"]
    else:
        status = "MANUAL_REVIEW_REQUIRED"
    reference = normalize(" ".join(case.pages))
    observed = normalize(" ".join(page["text"] for page in extracted["pages"]))
    return Counter(
        documents=1,
        correct=int(case.expected_status == status),
        false_positives=int(status == "COMPLIANT" and case.expected_status != status),
        fields_expected=len(case.expected_fields),
        fields_correct=sum(
            name in parsed.fields and parsed.fields[name].value == value
            for name, value in case.expected_fields.items()
        ),
        reference_characters=len(reference),
        edit_distance=levenshtein(reference, observed) if reference else 0,
    )


def evaluate(
    directory: Path, corpus: Corpus, origin: CorpusOrigin, app_commit: str | None = None
) -> EvalRunReport:
    if "por" not in pytesseract.get_languages():
        raise ValueError("O benchmark requer Tesseract com o modelo de portugues (por).")
    commit = app_commit or _git_commit()
    if commit is None:
        raise ValueError("O benchmark requer um checkout Git identificavel.")
    if len({case.file.casefold() for case in corpus.cases}) != len(corpus.cases):
        raise ValueError("Nomes duplicados no gabarito.")

    digest = hashlib.sha256(corpus.model_dump_json().encode("utf-8"))
    unique_real_files: set[bytes] = set()
    if origin == "synthetic":
        digest.update((RUNNER.parent / "sintetico" / "gerar_dataset.py").read_bytes())
    extractor = DocumentExtractor(max_pages=50)
    engine = RulesEngine(
        rules_file=RULES_FILE,
        maker_checker=MakerCheckerValidator(_LLMDisabledClient()),
        today=lambda: corpus.reference_date,
    )
    aggregates: dict[str, Counter] = defaultdict(Counter)
    for index, case in enumerate(corpus.cases, start=1):
        path = directory / case.file
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 50 * 1024 * 1024:
            raise ValueError(f"PDF ausente, invalido ou acima do limite no caso {index}.")
        if origin == "real_anonymized":
            file_hash = hashlib.sha256(path.read_bytes()).digest()
            if file_hash in unique_real_files:
                raise ValueError("Arquivos duplicados no acervo real.")
            unique_real_files.add(file_hash)
            digest.update(file_hash)
        aggregates[case.document_type].update(_case_counts(case, path, extractor, engine))
    return EvalRunReport(
        run_id=uuid4(),
        executed_at=datetime.now(timezone.utc),
        reference_date=corpus.reference_date,
        origin=origin,
        app_commit=commit,
        corpus_sha256=digest.hexdigest(),
        metrics=[
            EvalCounts(document_type=kind, **counts) for kind, counts in sorted(aggregates.items())
        ],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", type=Path, help="Gabarito autorizado de PDFs reais anonimizados."
    )
    parser.add_argument("--json-report", type=Path, required=True)
    parser.add_argument("--app-commit", help="SHA do codigo executado fora de um checkout Git.")
    args = parser.parse_args()
    try:
        if args.manifest:
            report = evaluate(
                args.manifest.parent,
                _load_real_corpus(args.manifest),
                "real_anonymized",
                args.app_commit,
            )
        else:
            with TemporaryDirectory(prefix="conformia-eval-") as tmp:
                directory = Path(tmp)
                report = evaluate(
                    directory, _synthetic_corpus(directory), "synthetic", args.app_commit
                )
        args.json_report.parent.mkdir(parents=True, exist_ok=True)
        args.json_report.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, ExtractionError) as exc:
        message = (
            str(exc)
            if isinstance(exc, ValueError) and not isinstance(exc, ValidationError)
            else type(exc).__name__
        )
        print(f"Benchmark PDF interrompido. {message}", file=sys.stderr)
        return 2
    for entry in report.metrics:
        print(
            f"{entry.document_type}: {entry.correct}/{entry.documents}; FP={entry.false_positives}"
        )
    return int(any(entry.false_positives for entry in report.metrics))


if __name__ == "__main__":
    raise SystemExit(main())
