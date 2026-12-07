"""Pipeline observavel: cada processamento grava eventos reais do harness.

Nenhum teste contacta provedor LLM: o transporte HTTP do cliente real e substituido por um
roteiro (`_post_within_deadline`), e o caso deterministico nao chama LLM algum.
"""

import json
import os
import shutil
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.ai.llm_client as llm_client_module
from app.ai.llm_client import EvaluationBudget
from app.core.config import settings
from app.core.celery_app import process_document_task
from app.db.models.compliance import ComplianceCheck
from app.db.models.document import Document
from app.db.models.harness import HarnessRun, HarnessRunEvent
from app.db.session import Base, get_db
from app.idp.extractor import DocumentExtractor
from app.main import app
from app.services import harness_events
from app.services.rules_engine import RulesEngine
from tests.processing_harness import FAKE_TEXT, utc_naive_now
from tests.verify_auth import VERIFY_HEADERS, install_verify_analyst


@pytest.fixture(autouse=True)
def _verify_analyst(monkeypatch):
    install_verify_analyst(monkeypatch)


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CND_SAMPLE = os.path.join(REPO_ROOT, "docs", "samples", "cnd_federal_valida.pdf")
HYBRID_TEXT = FAKE_TEXT + " Trecho de controle SENHA-DE-TESTE-7731."

MAKER_OK = {
    "assessment": "COMPLIANT",
    "extracted_value": "CERTIDAO DE FALENCIA E RECUPERACAO JUDICIAL",
    "confidence": 0.9,
    "reasoning": "Certidao negativa identificada.",
}
CHECKER_OK = {
    "validation": "APPROVED",
    "critique": "Citacao literal e pertinente.",
    "hallucination_detected": False,
    "evidence_supports_assessment": True,
    "independent_assessment": "COMPLIANT",
    "confidence": 0.9,
}


def _chat_body(payload: dict) -> bytes:
    return json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]}).encode()


class ScriptedTransport:
    """Transporte HTTP falso: respostas por estagio (MAKER/CHECKER), na ordem roteirizada."""

    def __init__(self) -> None:
        self.maker: list = []
        self.checker: list = []
        self.calls: list = []

    def __call__(self, url, headers, payload, deadline):
        system = payload["messages"][0]["content"]
        # O prompt do Checker tambem cita o MAKER: a identificacao usa o papel proprio.
        stage = "CHECKER" if "Voce e o CHECKER" in system else "MAKER"
        queue = self.checker if stage == "CHECKER" else self.maker
        self.calls.append(stage)
        step = queue.pop(0)
        if isinstance(step, BaseException):
            raise step
        return step


@pytest.fixture
def pipeline(monkeypatch, tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'pipeline.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr("app.db.session.SessionLocal", factory)
    monkeypatch.setattr(
        "app.core.storage.storage_service.download_file",
        lambda obj, dest: shutil.copyfile(CND_SAMPLE, dest),
    )
    monkeypatch.setattr(
        "app.core.storage.storage_service.upload_file",
        lambda *a, **k: "s3://documents/harness-test.pdf",
    )
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "chave-de-teste-sem-rede")
    monkeypatch.setattr(llm_client_module.time, "sleep", lambda seconds: None)
    transport = ScriptedTransport()
    monkeypatch.setattr(llm_client_module, "_post_within_deadline", transport)
    env = SimpleNamespace(factory=factory, transport=transport)
    yield env
    engine.dispose()


def _seed_document(factory, document_id: str, text: str) -> None:
    stamp = utc_naive_now()
    with factory() as db:
        db.add(
            Document(
                id=document_id,
                filename=f"{document_id}_falencia.pdf",
                original_filename="falencia.pdf",
                content_type="application/pdf",
                file_size=128,
                storage_path=f"s3://documents/{document_id}_falencia.pdf",
                status="PENDING",
                created_at=stamp,
                updated_at=stamp,
            )
        )
        db.commit()


def _stub_extractor(monkeypatch, text: str) -> None:
    monkeypatch.setattr(
        DocumentExtractor,
        "extract",
        lambda self, fp, document_id=None: {
            "full_text": text,
            "metadata": {},
            "pages": [],
            "ocr_duration_ms": 0,
        },
    )


def _run_events(factory, document_id: str):
    with factory() as db:
        runs = db.scalars(
            select(HarnessRun)
            .where(HarnessRun.document_id == document_id)
            .order_by(HarnessRun.started_at)
        ).all()
        assert runs, "o processamento deveria gerar uma execucao"
        run = runs[-1]
        events = db.scalars(
            select(HarnessRunEvent)
            .where(HarnessRunEvent.run_id == run.id)
            .order_by(HarnessRunEvent.sequence)
        ).all()
        return run.status, [
            (
                event.stage,
                event.status,
                event.rule_id,
                event.message_code,
                event.metrics,
                event.duration_ms,
                event.sequence,
            )
            for event in events
        ]


def _document_status(factory, document_id: str) -> str:
    with factory() as db:
        return db.get(Document, document_id).status


def _stages(events) -> list:
    """Sequencia de (estagio, estado) sem repeticoes consecutivas de estagio+estado."""
    ordered = []
    for stage, status, *_ in events:
        if not ordered or ordered[-1] != (stage, status):
            ordered.append((stage, status))
    return ordered


def test_deterministic_cnd_upload_produces_full_ordered_run(pipeline, monkeypatch):
    """Upload real de CND: INGEST→STORE→QUEUE→EXTRACT→CLASSIFY→RULES→VALIDATE→PERSIST, sem LLM."""
    dispatched: list = []

    def fake_delay(document_id, file_path, object_name):
        dispatched.append((document_id, file_path, object_name))
        return SimpleNamespace(id="task-cnd-1")

    monkeypatch.setattr(process_document_task, "delay", fake_delay)

    def _no_llm(*args, **kwargs):
        raise AssertionError("O caso deterministico nao pode chamar o LLM.")

    monkeypatch.setattr(llm_client_module, "_post_within_deadline", _no_llm)

    def override_get_db():
        db = pipeline.factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            with open(CND_SAMPLE, "rb") as handle:
                response = client.post(
                    "/api/v1/documents/upload",
                    files={"file": ("cnd_federal_valida.pdf", handle, "application/pdf")},
                )
            assert response.status_code == 201, response.text
            document_id = response.json()["id"]
            assert len(dispatched) == 1
            process_document_task.run(*dispatched[0])
    finally:
        app.dependency_overrides.clear()

    run_status, events = _run_events(pipeline.factory, document_id)
    assert run_status == "COMPLETED"
    assert _document_status(pipeline.factory, document_id) == "COMPLETED"
    assert _stages(events) == [
        ("INGEST", "SUCCEEDED"),
        ("STORE", "SUCCEEDED"),
        ("QUEUE", "STARTED"),
        ("QUEUE", "SUCCEEDED"),
        ("EXTRACT", "SUCCEEDED"),
        ("OCR", "SKIPPED"),
        ("CLASSIFY", "SUCCEEDED"),
        ("RULES_DETERMINISTIC", "SUCCEEDED"),
        ("VALIDATE", "SUCCEEDED"),
        ("PERSIST", "SUCCEEDED"),
    ]
    stages = {stage for stage, *_ in events}
    assert "MAKER" not in stages and "CHECKER" not in stages
    assert pipeline.transport.calls == []
    persist = [event for event in events if event[0] == "PERSIST"][0]
    assert persist[6] == max(event[6] for event in events)
    with pipeline.factory() as db:
        checks = db.scalars(
            select(ComplianceCheck).where(ComplianceCheck.document_id == document_id)
        ).all()
        assert len(checks) >= 1


def test_hybrid_maker_checker_records_retry_then_success(pipeline, monkeypatch):
    _stub_extractor(monkeypatch, HYBRID_TEXT)
    _seed_document(pipeline.factory, "doc-hibrido-1", HYBRID_TEXT)
    retry_after_429 = (429, b'{"error": "rate"}')
    pipeline.transport.maker = [retry_after_429, (200, _chat_body(MAKER_OK))]
    pipeline.transport.checker = [(200, _chat_body(CHECKER_OK))]

    process_document_task.run("doc-hibrido-1")

    run_status, events = _run_events(pipeline.factory, "doc-hibrido-1")
    assert run_status == "COMPLETED"
    maker = [e for e in events if e[0] == "MAKER"]
    assert [(e[1], e[3]) for e in maker] == [
        ("STARTED", None),
        ("RETRYING", "LLM_HTTP_429"),
        ("SUCCEEDED", None),
    ]
    assert maker[1][4] == {"http_status": 429, "http_attempt": 1}
    assert maker[2][4]["http_attempts"] == 2
    assert maker[2][5] is not None
    checker = [e for e in events if e[0] == "CHECKER"]
    assert [e[1] for e in checker] == ["STARTED", "SUCCEEDED"]
    validate = [e for e in events if e[0] == "VALIDATE"]
    assert validate and validate[-1][1] == "SUCCEEDED"
    assert validate[-1][4] == {"grounded": True, "related": True}
    rule_stage = [e for e in events if e[0] == "RULES_DETERMINISTIC"]
    assert [e[3] for e in rule_stage] == ["LLM_REQUIRED"]
    assert [e[1] for e in events if e[0] == "PERSIST"] == ["SUCCEEDED"]


def test_hybrid_timeout_records_llm_timeout_and_manual_review(pipeline, monkeypatch):
    _stub_extractor(monkeypatch, HYBRID_TEXT)
    _seed_document(pipeline.factory, "doc-timeout-1", HYBRID_TEXT)
    pipeline.transport.maker = [httpx.ReadTimeout("tempo esgotado")]

    process_document_task.run("doc-timeout-1")

    run_status, events = _run_events(pipeline.factory, "doc-timeout-1")
    assert run_status == "COMPLETED"
    maker_failed = [e for e in events if e[0] == "MAKER" and e[1] == "FAILED"]
    assert len(maker_failed) == 1
    assert maker_failed[0][3] == "LLM_TIMEOUT"
    assert [e[1] for e in events if e[0] == "CHECKER"] == []
    validate = [e for e in events if e[0] == "VALIDATE"]
    assert validate[-1][1] == "SKIPPED"
    with pipeline.factory() as db:
        check = db.scalars(
            select(ComplianceCheck).where(
                ComplianceCheck.document_id == "doc-timeout-1",
                ComplianceCheck.rule_id == "RULE-BNDES-004",
            )
        ).one()
        assert check.status == "MANUAL_REVIEW_REQUIRED"


def test_budget_exhaustion_marks_remaining_hybrid_rules_budget_exhausted(pipeline):
    """Orcamento ja esgotado: a regra HYBRID nao chama o LLM e registra BUDGET_EXHAUSTED."""
    with pipeline.factory() as db:
        db.add(
            Document(
                id="doc-orcamento-1",
                filename="doc-orcamento-1_falencia.pdf",
                original_filename="falencia.pdf",
                content_type="application/pdf",
                file_size=1,
                storage_path="s3://documents/doc-orcamento-1.pdf",
                status="PROCESSING",
            )
        )
        db.commit()
    run_id = harness_events.start_run("doc-orcamento-1", "UPLOAD")
    recorder = harness_events.HarnessRecorder(run_id)
    expired = EvaluationBudget(0.5, started_at=0.0, observer=recorder)

    result = RulesEngine().evaluate(
        {"full_text": HYBRID_TEXT, "metadata": {}},
        document_type="FALENCIA_RECUPERACAO",
        budget=expired,
    )

    hybrid = [r for r in result["results"] if r["checker_type"] == "MAKER_CHECKER"]
    assert hybrid and hybrid[0]["evidence"]["error"] == "LLM_BUDGET_EXHAUSTED"
    assert pipeline.transport.calls == []
    _, events = _run_events(pipeline.factory, "doc-orcamento-1")
    maker = [e for e in events if e[0] == "MAKER"]
    assert [(e[1], e[3]) for e in maker] == [("SKIPPED", "BUDGET_EXHAUSTED")]
    validate = [e for e in events if e[0] == "VALIDATE"]
    assert validate[-1][1] == "SKIPPED" and validate[-1][3] == "LLM_BUDGET_EXHAUSTED"


def test_failed_business_commit_leaves_run_failed_and_document_not_completed(pipeline, monkeypatch):
    _stub_extractor(monkeypatch, FAKE_TEXT)
    _seed_document(pipeline.factory, "doc-commit-1", FAKE_TEXT)

    def broken_persist(*args, **kwargs):
        raise ValueError("falha forcada na gravacao do laudo")

    monkeypatch.setattr("app.services.processing_lifecycle.persist_evaluation", broken_persist)

    process_document_task.run("doc-commit-1")

    run_status, events = _run_events(pipeline.factory, "doc-commit-1")
    assert run_status == "FAILED"
    persist = [e for e in events if e[0] == "PERSIST"]
    assert [(e[1], e[3]) for e in persist] == [("FAILED", "PERSIST_ERROR")]
    assert not any(e[0] == "PERSIST" and e[1] == "SUCCEEDED" for e in events)
    assert _document_status(pipeline.factory, "doc-commit-1") != "COMPLETED"


def test_persisted_events_never_contain_document_text(pipeline, monkeypatch):
    secret = "TRECHO-SIGILOSO-DO-DOCUMENTO-42"
    text = HYBRID_TEXT + " " + secret
    _stub_extractor(monkeypatch, text)
    _seed_document(pipeline.factory, "doc-vazamento-1", text)
    pipeline.transport.maker = [(200, _chat_body(MAKER_OK))]
    pipeline.transport.checker = [(200, _chat_body(CHECKER_OK))]

    process_document_task.run("doc-vazamento-1")

    with pipeline.factory() as db:
        dumped = json.dumps(
            [
                {
                    "stage": e.stage,
                    "status": e.status,
                    "rule_id": e.rule_id,
                    "message_code": e.message_code,
                    "metrics": e.metrics,
                }
                for e in db.scalars(select(HarnessRunEvent)).all()
            ],
            ensure_ascii=False,
        )
    assert secret not in dumped
    assert "CERTIDAO" not in dumped.upper()
    assert "SENHA-DE-TESTE" not in dumped


def test_model_free_text_is_never_persisted_in_compliance_checks(pipeline, monkeypatch):
    """Texto livre do Maker e do Checker nao vai para findings nem para evidence gravados."""
    marker = "MARCADOR-RACIOCINIO-PRIVADO-9731"
    _stub_extractor(monkeypatch, HYBRID_TEXT)
    _seed_document(pipeline.factory, "doc-raciocinio-1", HYBRID_TEXT)
    pipeline.transport.maker = [
        (200, _chat_body({**MAKER_OK, "reasoning": marker, "notas_livres": marker}))
    ]
    pipeline.transport.checker = [
        (200, _chat_body({**CHECKER_OK, "critique": marker, "observacao": marker}))
    ]

    process_document_task.run("doc-raciocinio-1")

    with pipeline.factory() as db:
        checks = db.scalars(
            select(ComplianceCheck).where(ComplianceCheck.document_id == "doc-raciocinio-1")
        ).all()
    hybrid = [c for c in checks if c.checker_type == "MAKER_CHECKER"]
    assert hybrid, "a regra hibrida deve ter sido avaliada pelo Maker-Checker"
    for check in hybrid:
        assert check.findings.startswith("Avaliacao Maker-Checker: ")
        assert "Criterio atendido" in check.findings
        assert check.evidence["reasoning"].startswith("Criterio atendido")
    dumped = json.dumps(
        [{"findings": c.findings, "evidence": c.evidence} for c in checks],
        ensure_ascii=False,
    )
    assert marker not in dumped
    assert "raciocinio" not in dumped.lower()


def test_manual_verification_records_verify_run_with_persist_after_commit(pipeline):
    _seed_document(pipeline.factory, "doc-verify-1", HYBRID_TEXT)
    with pipeline.factory() as db:
        doc = db.get(Document, "doc-verify-1")
        doc.status = "COMPLETED"
        doc.extracted_text = HYBRID_TEXT
        doc.extracted_metadata = {"pages": []}
        db.commit()
    pipeline.transport.maker = [(200, _chat_body(MAKER_OK))]
    pipeline.transport.checker = [(200, _chat_body(CHECKER_OK))]

    def override_get_db():
        db = pipeline.factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/compliance/verify/doc-verify-1", headers=VERIFY_HEADERS)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200, response.text
    with pipeline.factory() as db:
        runs = db.scalars(select(HarnessRun).where(HarnessRun.document_id == "doc-verify-1")).all()
    assert [(run.trigger, run.status) for run in runs] == [("VERIFY", "COMPLETED")]
    _, events = _run_events(pipeline.factory, "doc-verify-1")
    assert [e[0] for e in events if e[0] == "PERSIST"] == ["PERSIST"]
    assert events[-1][0] == "PERSIST" and events[-1][1] == "SUCCEEDED"
    assert _document_status(pipeline.factory, "doc-verify-1") == "COMPLETED"


def test_watchdog_closes_running_execution_with_document(pipeline):
    from app.services.document_recovery import reconcile_stale_processing

    stale = utc_naive_now() - __import__("datetime").timedelta(days=2)
    with pipeline.factory() as db:
        db.add(
            Document(
                id="doc-travado-1",
                filename="doc-travado-1_cnd.pdf",
                original_filename="cnd.pdf",
                content_type="application/pdf",
                file_size=1,
                storage_path="s3://documents/doc-travado-1.pdf",
                status="PROCESSING",
                processing_attempt=1,
                created_at=stale,
                updated_at=stale,
            )
        )
        db.commit()
    run_id = harness_events.find_or_start_worker_run("doc-travado-1", "task-x", attempt=1)
    assert run_id is not None

    recovered = reconcile_stale_processing(pipeline.factory)

    assert recovered == 1
    assert _document_status(pipeline.factory, "doc-travado-1") == "EXTRACTION_FAILED"
    with pipeline.factory() as db:
        assert db.get(HarnessRun, run_id).status == "EXTRACTION_FAILED"
