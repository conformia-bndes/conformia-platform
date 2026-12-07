#!/usr/bin/env python3
"""Driver de ensaio ponta a ponta da demonstracao Conform.IA.

Executa contra a stack `conformia-demo` ja em execucao o roteiro: preflight, ingestao dos PDFs
de docs/samples, espera por estado terminal, leitura de laudo e harness, revisao em 4 olhos para
MANUAL_REVIEW_REQUIRED, exportacao do PDF do laudo, trilha de auditoria e endpoints complementares
de leitura. Nao reinicia, nao para e nao remove containers, volumes ou dados.

Credenciais: lidas somente de variaveis de ambiente, nunca de argumentos ou logs:
    CONFORMIA_REHEARSAL_KEY_ANALISTA1   chave "<user_id>:<segredo>" de demo.analista1
    CONFORMIA_REHEARSAL_KEY_ANALISTA2   chave "<user_id>:<segredo>" de demo.analista2

Uso, a partir da raiz do repositorio (stdlib; grounding usa pypdf quando disponivel):
    python scripts/demo_rehearsal.py --run-id rehearsal-1
    python scripts/demo_rehearsal.py --run-id rehearsal-1 --preflight-only

Evidencias gravadas em reports/demo-readiness/evidence/<run-id>/:
    summary.json   metricas, checks, decisoes por documento (sem segredos nem texto integral)
    report.md      tabela legivel do ensaio
A pasta de evidencias e ignorada pelo git.

Codigos de saida:
    0  todos os checks PASS ou NOT RUN
    1  BLOCKED: pre-requisito ausente (chave de analista, stack inacessivel ou nao autenticada)
    2  FAIL: ao menos um check reprovado
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.client
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = REPO_ROOT / "docs" / "samples"
EVIDENCE_ROOT = REPO_ROOT / "reports" / "demo-readiness" / "evidence"
DEFAULT_BASE_URL = "http://127.0.0.1:8000"
API_PREFIX = "/api/v1"
HTTP_TIMEOUT_S = 60.0
UPLOAD_TIMEOUT_S = 180.0
DEFAULT_DOC_TIMEOUT_S = 900.0
POLL_INTERVAL_S = 5.0
MAX_HARNESS_PAGES = 200
MAX_AUDIT_PAGES = 60
AUDIT_PAGE_SIZE = 100
PRIORITY_SAMPLES = (
    "cnd_federal_valida.pdf",
    "licenca_ambiental_hibrida.pdf",
    "licenca_ambiental_revisao_manual.pdf",
)
TERMINAL_STATUSES = frozenset({"COMPLETED", "FAILED", "EXTRACTION_FAILED"})
LLM_STAGES = ("MAKER", "CHECKER")
KEY_ENV_VARS = {
    "analista1": "CONFORMIA_REHEARSAL_KEY_ANALISTA1",
    "analista2": "CONFORMIA_REHEARSAL_KEY_ANALISTA2",
}
REVIEW_DECISION = "REJECT"
JUSTIFICATION = (
    "Ensaio de QA com documento ficticio: proposta de rejeicao (fail-closed) "
    "para verificar a segregacao de funcoes do Maker-Checker."
)
SELF_CONFIRM_COMMENT = "Autoconfirmacao de teste: a API deve recusar com 403."
CHECKER_COMMENT = "Parecer do segundo analista no ensaio de QA com documento ficticio."
RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SENSITIVE_KEY = re.compile(r"key|secret|pass|token|dsn|url|credential", re.IGNORECASE)
MAKER_FIELDS = frozenset({"assessment", "extracted_value", "confidence", "reasoning"})
VALID_ASSESSMENTS = frozenset({"COMPLIANT", "NON_COMPLIANT", "MANUAL_REVIEW_REQUIRED"})
SYSTEM_REASONING = re.compile(
    r"^(Maker propos veredito (COMPLIANT|NON_COMPLIANT|MANUAL_REVIEW_REQUIRED|fora do dominio); "
    r"citacao (literal ancorada no documento|nao localizada no documento|literal ausente)\.|"
    r"Resposta do Maker nao deserializada\.)$"
)
READ_ONLY_ENDPOINTS = (
    ("portfolio/access", None),
    ("portfolio/operations", {"limit": 10}),
    ("portfolio/revalidations", {"limit": 10}),
    ("portfolio/deliveries", {"limit": 10}),
    ("government", None),
    ("analytics", None),
    ("documents/expiring", None),
    ("compliance/rules", None),
    ("documents", {"limit": 5}),
)
PASS, FAIL, NOT_RUN = "PASS", "FAIL", "NOT RUN"
EXIT_PASS, EXIT_FAIL, EXIT_BLOCKED = 0, 2, 1
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000.0, 1)


def parse_ts(value: Any) -> Optional[datetime]:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def scalars_only(value: Any, depth: int = 3) -> Any:
    """Mantem apenas escalares de respostas de sistema; descarta chaves sensiveis."""
    if depth == 0:
        return "<omitido>"
    if isinstance(value, dict):
        return {
            str(k): scalars_only(v, depth - 1)
            for k, v in value.items()
            if not SENSITIVE_KEY.search(str(k))
        }
    if isinstance(value, list):
        return [scalars_only(v, depth - 1) for v in value[:20]]
    if isinstance(value, str):
        return value[:200]
    return value


def build_multipart(filename: str, payload: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("ascii")
    return head + payload + tail, f"multipart/form-data; boundary={boundary}"


@dataclass(frozen=True)
class Analyst:
    label: str
    user_id: str
    key: str = field(repr=False)


@dataclass
class Response:
    status: int
    body: bytes
    elapsed_ms: float
    headers: Dict[str, str] = field(default_factory=dict)
    error: Optional[str] = None

    def json(self) -> Any:
        if not self.body:
            return None
        try:
            return json.loads(self.body)
        except ValueError:
            return None

    def detail(self) -> str:
        data = self.json()
        if isinstance(data, dict) and isinstance(data.get("detail"), str):
            return data["detail"][:160]
        if isinstance(data, dict) and isinstance(data.get("detail"), list):
            return "erro de validacao"
        return self.error or ""


class Api:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def call(
        self,
        method: str,
        path: str,
        *,
        analyst: Optional[Analyst] = None,
        query: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        raw_body: Optional[bytes] = None,
        content_type: Optional[str] = None,
        timeout: float = HTTP_TIMEOUT_S,
    ) -> Response:
        url = f"{self.base_url}{API_PREFIX}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        headers = {"Accept": "application/json"}
        if analyst is not None:
            headers["X-API-Key"] = analyst.key
        data = raw_body
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if content_type is not None:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(url, data=data, method=method, headers=headers)
        start = time.perf_counter()
        try:
            with OPENER.open(request, timeout=timeout) as response:
                return Response(
                    response.status,
                    response.read(),
                    elapsed_ms(start),
                    {k.lower(): v for k, v in response.headers.items()},
                )
        except urllib.error.HTTPError as exc:
            return Response(
                exc.code,
                exc.read(),
                elapsed_ms(start),
                {k.lower(): v for k, v in exc.headers.items()},
            )
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            return Response(0, b"", elapsed_ms(start), error=type(exc).__name__)


def load_analysts() -> tuple[Dict[str, Analyst], List[str]]:
    analysts: Dict[str, Analyst] = {}
    missing: List[str] = []
    for label, env_name in KEY_ENV_VARS.items():
        raw = os.environ.get(env_name, "").strip()
        user_id, sep, secret = raw.partition(":")
        if not sep or not user_id or not secret:
            missing.append(env_name)
            continue
        analysts[label] = Analyst(label=label, user_id=user_id, key=raw)
    return analysts, missing


def load_text_extractor() -> Optional[Callable[[bytes], str]]:
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]
    except ImportError:
        return None

    def extract(payload: bytes) -> str:
        reader = PdfReader(io.BytesIO(payload))
        return "\n".join((page.extract_text() or "") for page in reader.pages)

    return extract


def summarize_harness(
    events: List[Dict[str, Any]], latest: Optional[Dict[str, Any]], runs: List[Dict[str, Any]]
) -> Dict[str, Any]:
    by_stage: Dict[str, Dict[str, int]] = {}
    for event in events:
        counts = by_stage.setdefault(event.get("stage", "?"), {})
        status = event.get("status", "?")
        counts[status] = counts.get(status, 0) + 1
    llm_events = [
        {
            "sequence": e.get("sequence"),
            "stage": e.get("stage"),
            "rule_id": e.get("rule_id"),
            "chunk_index": e.get("chunk_index"),
            "attempt": e.get("attempt"),
            "status": e.get("status"),
            "duration_ms": e.get("duration_ms"),
            "message_code": e.get("message_code"),
        }
        for e in events
        if e.get("stage") in LLM_STAGES
    ]
    llm_calls = [
        e
        for e in events
        if e.get("stage") in LLM_STAGES
        and e.get("status") in ("SUCCEEDED", "FAILED")
        and e.get("duration_ms") is not None
    ]
    llm_by_stage: Dict[str, Dict[str, Any]] = {}
    for stage in LLM_STAGES:
        durations = [e["duration_ms"] for e in llm_calls if e.get("stage") == stage]
        llm_by_stage[stage] = {
            "calls": len(durations),
            "total_ms": sum(durations),
            "max_ms": max(durations, default=0),
        }
    # Cadeia real exige sucesso em cada estagio: uma chamada FAILED (ex.: 429) nao conta.
    real = {
        stage: any(e.get("stage") == stage and e.get("status") == "SUCCEEDED" for e in llm_calls)
        for stage in LLM_STAGES
    }
    chain = "real" if all(real.values()) else ("parcial" if any(real.values()) else "ausente")
    failures = [
        {
            "stage": e.get("stage"),
            "status": e.get("status"),
            "rule_id": e.get("rule_id"),
            "message_code": e.get("message_code"),
        }
        for e in events
        if e.get("stage") in LLM_STAGES and e.get("status") in ("FAILED", "SKIPPED")
    ]
    stage_ms: Dict[str, float] = {}
    for event in events:
        if event.get("status") in ("SUCCEEDED", "FAILED") and event.get("duration_ms") is not None:
            stage = event.get("stage", "?")
            stage_ms[stage] = stage_ms.get(stage, 0) + event["duration_ms"]
    return {
        "provider": latest.get("provider") if latest else None,
        "model": latest.get("model") if latest else None,
        "latest_run_status": latest.get("status") if latest else None,
        "latest_run_attempt": latest.get("attempt") if latest else None,
        "runs": runs,
        "events_total": len(events),
        "events_by_stage": by_stage,
        "stage_duration_ms": stage_ms,
        "llm_chain": chain,
        "llm_by_stage": llm_by_stage,
        "llm_ms_total": sum(e["duration_ms"] for e in llm_calls),
        "llm_events": llm_events,
        "llm_failures": failures,
        "retrying_events": sum(1 for e in events if e.get("status") == "RETRYING"),
        "max_attempt": max((e.get("attempt") or 1 for e in events), default=0),
    }


@dataclass
class DocRun:
    name: str
    payload: bytes
    sha256: str
    doc_id: Optional[str] = None
    task_id: Optional[str] = None
    upload_status: int = 0
    upload_ms: float = 0.0
    proc_start: float = 0.0
    final_status: str = "NAO_INGERIDO"
    last_status: Optional[str] = None
    terminal_s: Optional[float] = None
    polls: int = 0
    transitions: List[str] = field(default_factory=list)
    processing_errors: List[str] = field(default_factory=list)
    error_code: Optional[str] = None
    celery_state: Optional[str] = None
    harness: Optional[Dict[str, Any]] = None
    harness_ms: float = 0.0
    compliance: Optional[Dict[str, Any]] = None
    maker_check: Optional[Dict[str, Any]] = None
    review: Optional[Dict[str, Any]] = None
    review_ms: float = 0.0
    pdf: Optional[Dict[str, Any]] = None
    audit: Optional[Dict[str, Any]] = None
    errors: List[str] = field(default_factory=list)
    text: Optional[str] = None
    text_loaded: bool = False

    @property
    def size(self) -> int:
        return len(self.payload)

    def decision(self) -> str:
        overall = self.compliance["overall_status"] if self.compliance else None
        if self.review and self.review.get("state_after") == "FINAL":
            return f"REVISAO_FINAL:{self.review.get('final_decision')} (laudo={overall})"
        return overall or self.final_status

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file": self.name,
            "size_bytes": self.size,
            "sha256": self.sha256,
            "document_id": self.doc_id,
            "task_id": self.task_id,
            "upload_http_status": self.upload_status,
            "upload_ms": self.upload_ms,
            "processing_s": self.terminal_s,
            "final_status": self.final_status,
            "last_status": self.last_status,
            "status_transitions": self.transitions,
            "polls": self.polls,
            "processing_http_errors": self.processing_errors[:5],
            "error_code": self.error_code,
            "celery_state": self.celery_state,
            "harness_ms": self.harness_ms,
            "harness": self.harness,
            "compliance": self.compliance,
            "maker_check": self.maker_check,
            "review": self.review,
            "review_ms": self.review_ms,
            "pdf": self.pdf,
            "audit": self.audit,
            "decision": self.decision(),
            "errors": self.errors,
        }


class Rehearsal:
    def __init__(
        self,
        run_id: str,
        api: Api,
        analysts: Dict[str, Analyst],
        extractor: Optional[Callable[[bytes], str]],
        doc_timeout_s: float,
        preflight_only: bool,
    ) -> None:
        self.run_id = run_id
        self.api = api
        self.analysts = analysts
        self.extractor = extractor
        self.doc_timeout_s = doc_timeout_s
        self.preflight_only = preflight_only
        self.started_utc = utc_now()
        self.started_dt = datetime.now(timezone.utc)
        self.t0 = time.perf_counter()
        self.checks: List[Dict[str, str]] = []
        self.timings_s: Dict[str, float] = {}
        self.preflight: Dict[str, Any] = {}
        self.complementares: List[Dict[str, Any]] = []
        self.docs: List[DocRun] = []
        self.audit_pages_error: Optional[int] = None
        self.blocked_reason: Optional[str] = None

    @property
    def a1(self) -> Analyst:
        return self.analysts["analista1"]

    @property
    def a2(self) -> Analyst:
        return self.analysts["analista2"]

    def check(self, check_id: str, name: str, status: str, detail: str) -> None:
        self.checks.append({"id": check_id, "name": name, "status": status, "detail": detail})

    @contextlib.contextmanager
    def step(self, name: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self.timings_s[name] = round(time.perf_counter() - start, 2)

    def run(self, sample_files: List[Path]) -> int:
        with self.step("preflight"):
            self._preflight()
        if self.blocked_reason:
            return self._finish(EXIT_BLOCKED)
        if self.preflight_only:
            return self._finish(EXIT_FAIL if self._any_fail() else EXIT_PASS)
        with self.step("ingestao"):
            self._ingest(sample_files)
        with self.step("processamento"):
            self._wait_processing()
        with self.step("resultados"):
            self._collect_results()
        with self.step("revisao"):
            self._review()
        with self.step("exportacao"):
            self._export_pdfs()
        with self.step("auditoria"):
            self._audit()
        with self.step("complementares"):
            self._complementary()
        self._evaluate()
        return self._finish(EXIT_FAIL if self._any_fail() else EXIT_PASS)

    def _any_fail(self) -> bool:
        return any(c["status"] == FAIL for c in self.checks)

    # 1. Preflight
    def _preflight(self) -> None:
        health = self.api.call("GET", "/health")
        health_body = health.json()
        self.preflight["health"] = {
            "http_status": health.status,
            "elapsed_ms": health.elapsed_ms,
            "error": health.error,
            "body": scalars_only(health_body) if isinstance(health_body, dict) else None,
        }
        self.check(
            "C01",
            "health (GET /api/v1/health)",
            PASS if health.status == 200 else FAIL,
            f"HTTP {health.status}" + (f" ({health.error})" if health.error else ""),
        )
        if health.status == 0:
            self.blocked_reason = "API inacessivel em " + self.api.base_url
            return
        readiness = self.api.call("GET", "/readiness", analyst=self.a1)
        body = readiness.json() if readiness.status == 200 else None
        components = body.get("components", {}) if isinstance(body, dict) else {}
        self.preflight["readiness"] = {
            "http_status": readiness.status,
            "elapsed_ms": readiness.elapsed_ms,
            "overall": body.get("status") if isinstance(body, dict) else None,
            "components": {
                name: {"state": c.get("state"), "reason": str(c.get("reason", ""))[:160]}
                for name, c in components.items()
                if isinstance(c, dict)
            },
            "probe_llm": False,
        }
        self.check(
            "C02",
            "readiness sem probe_llm (GET /api/v1/readiness)",
            PASS if readiness.status == 200 else FAIL,
            f"HTTP {readiness.status}, geral={self.preflight['readiness']['overall']}",
        )
        if readiness.status in (0, 401, 403):
            self.blocked_reason = (
                f"readiness HTTP {readiness.status}: chave de analista nao aceita "
                "ou API inacessivel"
            )

    # 2. Ingestao
    def _ingest(self, sample_files: List[Path]) -> None:
        for path in sample_files:
            payload = path.read_bytes()
            doc = DocRun(
                name=path.name, payload=payload, sha256=hashlib.sha256(payload).hexdigest()
            )
            self.docs.append(doc)
            if not payload.startswith(b"%PDF-"):
                doc.errors.append("arquivo nao comeca com %PDF-")
                continue
            body, content_type = build_multipart(path.name, payload)
            response = self.api.call(
                "POST",
                "/documents/upload",
                analyst=self.a1,
                raw_body=body,
                content_type=content_type,
                query={"async_process": "true"},
                timeout=UPLOAD_TIMEOUT_S,
            )
            doc.upload_status = response.status
            doc.upload_ms = response.elapsed_ms
            doc.proc_start = time.monotonic()
            data = response.json() if response.status == 201 else None
            if isinstance(data, dict) and isinstance(data.get("id"), str):
                doc.doc_id = data["id"]
                doc.task_id = data.get("task_id")
            else:
                doc.errors.append(f"upload HTTP {response.status} {response.detail()}".strip())
        accepted = sum(1 for d in self.docs if d.doc_id)
        self.check(
            "C03",
            "uploads aceitos (201)",
            PASS if accepted == len(self.docs) and self.docs else FAIL,
            f"{accepted}/{len(self.docs)} aceitos",
        )

    # 3. Processamento
    def _wait_processing(self) -> None:
        pending = [d for d in self.docs if d.doc_id]
        while pending:
            for doc in list(pending):
                elapsed = time.monotonic() - doc.proc_start
                response = self.api.call(
                    "GET", f"/documents/{doc.doc_id}/processing", analyst=self.a1
                )
                doc.polls += 1
                status: Optional[str] = None
                data = response.json() if response.status == 200 else None
                if isinstance(data, dict):
                    status = data.get("status")
                    error = data.get("error")
                    if isinstance(error, dict) and isinstance(error.get("code"), str):
                        doc.error_code = error["code"]
                else:
                    if len(doc.processing_errors) < 5:
                        doc.processing_errors.append(f"HTTP {response.status}")
                if status is not None:
                    doc.last_status = status
                    if not doc.transitions or doc.transitions[-1] != status:
                        doc.transitions.append(status)
                if status in TERMINAL_STATUSES:
                    doc.final_status = status
                    doc.terminal_s = round(elapsed, 2)
                    pending.remove(doc)
                elif elapsed >= self.doc_timeout_s:
                    doc.final_status = f"NAO_TERMINAL_EM_{int(self.doc_timeout_s)}S"
                    doc.errors.append("teto de processamento excedido")
                    pending.remove(doc)
            if pending:
                time.sleep(POLL_INTERVAL_S)
        for doc in self.docs:
            if doc.task_id:
                task = self.api.call("GET", f"/documents/tasks/{doc.task_id}", analyst=self.a1)
                data = task.json() if task.status == 200 else None
                doc.celery_state = data.get("state") if isinstance(data, dict) else None
        terminal = [d for d in self.docs if d.final_status in TERMINAL_STATUSES]
        stuck = [d.name for d in self.docs if d.doc_id and d not in terminal]
        self.check(
            "C04",
            "processamento atinge estado terminal (sem PROCESSING travado)",
            PASS if not stuck and any(d.doc_id for d in self.docs) else FAIL,
            f"terminais={len(terminal)}; nao terminais={stuck or 'nenhum'}",
        )

    # 4. Resultado, harness e maker_output
    def _collect_results(self) -> None:
        for doc in self.docs:
            if not doc.doc_id:
                continue
            start = time.perf_counter()
            self._collect_harness(doc)
            doc.harness_ms = elapsed_ms(start)
            self._collect_compliance(doc)
        harness_docs = [d for d in self.docs if d.doc_id and d.final_status in TERMINAL_STATUSES]
        missing = [d.name for d in harness_docs if not d.harness or d.harness["events_total"] == 0]
        self.check(
            "C05",
            "harness com eventos reais por documento terminal",
            PASS if harness_docs and not missing else FAIL,
            f"sem eventos: {missing or 'nenhum'}",
        )
        chains = Counter(d.harness["llm_chain"] for d in self.docs if d.harness)
        self.check(
            "C06",
            "cadeia MAKER->CHECKER real observada",
            PASS if chains.get("real", 0) > 0 else FAIL,
            f"cadeias por documento: {dict(chains)}",
        )
        checked = [d for d in self.docs if d.maker_check and d.maker_check["checked"] > 0]
        violations = [v for d in checked if d.maker_check for v in d.maker_check["violations"]]
        inspected = sum(d.maker_check["checked"] for d in checked if d.maker_check)
        self.check(
            "C07",
            "maker_output tipado (sem texto livre do modelo)",
            NOT_RUN if not checked else (FAIL if violations else PASS),
            f"checks com maker_output={inspected}; violacoes={len(violations)}",
        )
        totals: Dict[str, int] = {"verified": 0, "not_found": 0, "no_text": 0, "unavailable": 0}
        for doc in self.docs:
            if doc.maker_check:
                for key, value in doc.maker_check["grounding"].items():
                    totals[key] += value
        if sum(totals.values()) == 0:
            grounding_status = NOT_RUN
        elif totals["not_found"]:
            grounding_status = FAIL
        elif totals["verified"]:
            grounding_status = PASS
        else:
            grounding_status = NOT_RUN
        self.check(
            "C08",
            "extracted_value ancorado literalmente no documento",
            grounding_status,
            f"verificados={totals['verified']}; nao localizados={totals['not_found']}; "
            f"sem texto={totals['no_text']}; indisponiveis={totals['unavailable']}",
        )
        self._collect_failclosed()

    def _collect_harness(self, doc: DocRun) -> None:
        runs_response = self.api.call(
            "GET", f"/documents/{doc.doc_id}/harness/runs", analyst=self.a1
        )
        runs: List[Dict[str, Any]] = []
        if runs_response.status == 200 and isinstance(runs_response.json(), dict):
            for run in runs_response.json().get("runs", []):
                runs.append(
                    {
                        "trigger": run.get("trigger"),
                        "attempt": run.get("attempt"),
                        "status": run.get("status"),
                        "provider": run.get("provider"),
                        "model": run.get("model"),
                    }
                )
        events: List[Dict[str, Any]] = []
        latest: Optional[Dict[str, Any]] = None
        after = 0
        for _ in range(MAX_HARNESS_PAGES):
            response = self.api.call(
                "GET",
                f"/documents/{doc.doc_id}/harness/runs/latest",
                analyst=self.a1,
                query={"after_seq": after},
            )
            if response.status != 200 or not isinstance(response.json(), dict):
                doc.errors.append(f"harness HTTP {response.status}")
                break
            body = response.json()
            latest = body.get("run") or latest
            batch = body.get("events") or []
            if not batch:
                break
            events.extend(batch)
            after = body.get("next_after_seq", after)
        doc.harness = summarize_harness(events, latest, runs)

    def _collect_compliance(self, doc: DocRun) -> None:
        response = self.api.call("GET", f"/compliance/results/{doc.doc_id}", analyst=self.a1)
        if response.status == 404:
            return
        if response.status != 200 or not isinstance(response.json(), dict):
            doc.errors.append(f"laudo HTTP {response.status}")
            return
        body = response.json()
        checks = body.get("checks") or []
        doc.compliance = {
            "overall_status": body.get("overall_status"),
            "compliance_score": body.get("compliance_score"),
            "total_rules": body.get("total_rules"),
            "evaluated_rules": body.get("evaluated_rules"),
            "compliant_rules": body.get("compliant_rules"),
            "status_counts": dict(Counter(c.get("status") for c in checks)),
            "checker_types": dict(Counter(c.get("checker_type") for c in checks)),
        }
        doc.maker_check = self._inspect_maker(doc, checks)

    def _inspect_maker(self, doc: DocRun, checks: List[Dict[str, Any]]) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "checked": 0,
            "anchored_values": 0,
            "grounding": {"verified": 0, "not_found": 0, "no_text": 0, "unavailable": 0},
            "violations": [],
        }
        for check in checks:
            evidence = check.get("evidence")
            if not isinstance(evidence, dict) or evidence.get("maker_output") is None:
                continue
            rule = str(check.get("rule_id"))
            maker = evidence["maker_output"]
            result["checked"] += 1
            if not isinstance(maker, dict):
                result["violations"].append(f"{rule}: maker_output nao e objeto")
                continue
            extra = sorted(set(maker) - MAKER_FIELDS)
            if extra:
                result["violations"].append(f"{rule}: campos fora do contrato {extra}")
            assessment = maker.get("assessment")
            if assessment is not None and assessment not in VALID_ASSESSMENTS:
                result["violations"].append(f"{rule}: assessment fora do dominio")
            confidence = maker.get("confidence")
            if confidence is not None and (
                isinstance(confidence, bool) or not isinstance(confidence, (int, float))
            ):
                result["violations"].append(f"{rule}: confidence nao numerico")
            reasoning = maker.get("reasoning")
            if not isinstance(reasoning, str) or not SYSTEM_REASONING.match(reasoning):
                result["violations"].append(f"{rule}: reasoning nao e nota do sistema")
            value = maker.get("extracted_value")
            if value is None:
                continue
            if not isinstance(value, str):
                result["violations"].append(f"{rule}: extracted_value nao textual")
                continue
            result["anchored_values"] += 1
            outcome = self._ground(doc, value)
            result["grounding"][outcome] += 1
            if outcome == "not_found":
                result["violations"].append(f"{rule}: extracted_value nao localizado no documento")
        return result

    def _ground(self, doc: DocRun, value: str) -> str:
        if self.extractor is None:
            return "unavailable"
        if not doc.text_loaded:
            doc.text_loaded = True
            response = self.api.call("GET", f"/documents/{doc.doc_id}/file", analyst=self.a1)
            if response.status == 200 and response.body.startswith(b"%PDF"):
                doc.text = self.extractor(response.body)
        if doc.text is None:
            return "unavailable"
        text = normalize_text(doc.text)
        if not text:
            return "no_text"
        return "verified" if normalize_text(value) in text else "not_found"

    def _collect_failclosed(self) -> None:
        offenders = [
            d.name
            for d in self.docs
            if d.harness
            and d.harness["llm_failures"]
            and d.compliance
            and d.compliance["overall_status"] == "COMPLIANT"
        ]
        with_compliance = [d for d in self.docs if d.compliance]
        self.check(
            "C09",
            "fail-closed: falha/skip de LLM nunca resulta em COMPLIANT",
            NOT_RUN if not with_compliance else (FAIL if offenders else PASS),
            f"documentos violando={offenders or 'nenhum'}",
        )

    # 5. Revisao humana (4 olhos)
    def _review(self) -> None:
        targets = [
            d
            for d in self.docs
            if d.compliance and d.compliance["overall_status"] == "MANUAL_REVIEW_REQUIRED"
        ]
        for doc in targets:
            start = time.perf_counter()
            doc.review = self._review_one(doc)
            doc.review_ms = elapsed_ms(start)
        if not targets:
            self.check(
                "C10", "revisao em 4 olhos", NOT_RUN, "nenhum documento MANUAL_REVIEW_REQUIRED"
            )
            return
        bad = [d.name for d in targets if not self._review_ok(d.review)]
        self.check(
            "C10",
            "revisao em 4 olhos: autor nao confirma (403) e revisor confirma",
            FAIL if bad else PASS,
            f"{len(targets)} documentos; falhas={bad or 'nenhuma'}",
        )

    @staticmethod
    def _review_ok(review: Optional[Dict[str, Any]]) -> bool:
        return bool(
            review
            and review.get("propose_status") == 201
            and review.get("self_confirm_status") == 403
            and review.get("checker_confirm_status") == 201
            and review.get("state_after") == "FINAL"
        )

    def _review_one(self, doc: DocRun) -> Dict[str, Any]:
        record: Dict[str, Any] = {
            "state_before": None,
            "propose_status": None,
            "self_confirm_status": None,
            "self_confirm_detail": None,
            "checker_confirm_status": None,
            "state_after": None,
            "final_decision": None,
        }
        before = self.api.call("GET", f"/compliance/reviews/{doc.doc_id}", analyst=self.a1)
        if before.status == 200 and isinstance(before.json(), dict):
            record["state_before"] = before.json().get("state")
        proposal = self.api.call(
            "POST",
            f"/compliance/reviews/{doc.doc_id}",
            analyst=self.a1,
            json_body={"decision": REVIEW_DECISION, "justification": JUSTIFICATION},
        )
        record["propose_status"] = proposal.status
        proposal_id = proposal.json().get("id") if proposal.status == 201 else None
        if not isinstance(proposal_id, str):
            record["error"] = f"proposta HTTP {proposal.status} {proposal.detail()}".strip()
            return record
        self_confirm = self.api.call(
            "POST",
            f"/compliance/reviews/{doc.doc_id}/{proposal_id}/confirm",
            analyst=self.a1,
            json_body={"comment": SELF_CONFIRM_COMMENT},
        )
        record["self_confirm_status"] = self_confirm.status
        record["self_confirm_detail"] = self_confirm.detail()
        checker = self.api.call(
            "POST",
            f"/compliance/reviews/{doc.doc_id}/{proposal_id}/confirm",
            analyst=self.a2,
            json_body={"comment": CHECKER_COMMENT},
        )
        record["checker_confirm_status"] = checker.status
        after = self.api.call("GET", f"/compliance/reviews/{doc.doc_id}", analyst=self.a1)
        if after.status == 200 and isinstance(after.json(), dict):
            record["state_after"] = after.json().get("state")
            record["final_decision"] = after.json().get("final_decision")
        return record

    # 6. Exportacao do laudo
    def _export_pdfs(self) -> None:
        targets = [d for d in self.docs if d.compliance is not None]
        for doc in targets:
            response = self.api.call(
                "GET", f"/compliance/results/{doc.doc_id}/pdf", analyst=self.a1
            )
            doc.pdf = {
                "http_status": response.status,
                "elapsed_ms": response.elapsed_ms,
                "content_type": response.headers.get("content-type", ""),
                "size_bytes": len(response.body),
                "magic_pdf_ok": response.body.startswith(b"%PDF"),
                "sha256": hashlib.sha256(response.body).hexdigest() if response.body else None,
                "attachment_header": "attachment"
                in response.headers.get("content-disposition", ""),
            }
        if not targets:
            self.check("C11", "laudo PDF %PDF", NOT_RUN, "nenhum documento com laudo")
            return
        bad = [
            d.name
            for d in targets
            if not (d.pdf and d.pdf["http_status"] == 200 and d.pdf["magic_pdf_ok"])
        ]
        self.check(
            "C11",
            "laudo PDF exportado com cabecalho %PDF",
            FAIL if bad else PASS,
            f"{len(targets)} laudos; falhas={bad or 'nenhuma'}",
        )

    # 7. Auditoria
    def _audit(self) -> None:
        items: List[Dict[str, Any]] = []
        skip = 0
        for _ in range(MAX_AUDIT_PAGES):
            response = self.api.call(
                "GET",
                "/compliance/audit-trail",
                analyst=self.a1,
                query={"skip": skip, "limit": AUDIT_PAGE_SIZE},
            )
            if response.status != 200 or not isinstance(response.json(), dict):
                self.audit_pages_error = response.status
                break
            data = response.json()
            batch = data.get("items") or []
            items.extend(batch)
            skip += len(batch)
            if not batch or skip >= int(data.get("total", 0)):
                break
            oldest = parse_ts(batch[-1].get("timestamp"))
            if oldest is not None and oldest < self.started_dt:
                break
        by_entity: Dict[str, List[Dict[str, Any]]] = {}
        for item in items:
            by_entity.setdefault(str(item.get("entity_id")), []).append(item)
        for doc in self.docs:
            if not doc.doc_id:
                continue
            entries = by_entity.get(doc.doc_id, [])
            doc.audit = {
                "entries": len(entries),
                "actions": sorted({str(e.get("action")) for e in entries}),
                "performed_by": sorted({str(e.get("performed_by")) for e in entries}),
                "by_analyst1": sum(1 for e in entries if e.get("performed_by") == self.a1.user_id),
                "by_analyst2": sum(1 for e in entries if e.get("performed_by") == self.a2.user_id),
            }
        uploaded = [d for d in self.docs if d.doc_id]
        if self.audit_pages_error is not None:
            self.check(
                "C12",
                "trilha de auditoria registra o ensaio",
                FAIL,
                f"HTTP {self.audit_pages_error} ao ler a trilha",
            )
            return
        missing = [d.name for d in uploaded if not d.audit or d.audit["entries"] == 0]
        self.check(
            "C12",
            "trilha de auditoria registra as acoes do ensaio",
            NOT_RUN if not uploaded else (FAIL if missing else PASS),
            f"documentos sem entrada na trilha={missing or 'nenhum'}; "
            f"paginas lidas={skip} de {len(items)} itens",
        )

    # 8. Complementares (somente leitura)
    def _complementary(self) -> None:
        for path, query in READ_ONLY_ENDPOINTS:
            response = self.api.call("GET", f"/{path}", analyst=self.a1, query=query)
            body = response.json() if response.status == 200 else None
            shape: Dict[str, Any] = {}
            if isinstance(body, dict):
                shape["top_level_keys"] = sorted(body.keys())[:20]
                for key in ("items", "rules", "runs"):
                    if key in body and isinstance(body[key], list):
                        shape[f"{key}_count"] = len(body[key])
            elif isinstance(body, list):
                shape["list_count"] = len(body)
            self.complementares.append(
                {
                    "endpoint": path,
                    "http_status": response.status,
                    "elapsed_ms": response.elapsed_ms,
                    "shape": shape,
                }
            )
        bad = [c["endpoint"] for c in self.complementares if c["http_status"] != 200]
        self.check(
            "C13",
            "modulos complementares de leitura (portfolio, governo, indicadores)",
            FAIL if bad else PASS,
            f"{len(self.complementares)} endpoints; nao-200={bad or 'nenhum'}",
        )

    def _evaluate(self) -> None:
        uploaded = [d for d in self.docs if d.doc_id]
        if not uploaded:
            return
        self.check(
            "C14",
            "estado final de cada documento registrado",
            PASS if all(d.final_status for d in uploaded) else FAIL,
            ", ".join(f"{d.name}={d.final_status}" for d in uploaded),
        )

    # 9. Gravacao
    def _finish(self, exit_code: int) -> int:
        finished_utc = utc_now()
        self.timings_s["total"] = round(time.perf_counter() - self.t0, 2)
        if self.blocked_reason:
            overall = "BLOCKED"
            exit_code = EXIT_BLOCKED
        else:
            overall = "FAIL" if exit_code == EXIT_FAIL else "PASS"
        documents = [d.to_dict() for d in self.docs]
        summary = {
            "run_id": self.run_id,
            "status": overall,
            "started_utc": self.started_utc,
            "finished_utc": finished_utc,
            "base_url": self.api.base_url,
            "api_prefix": API_PREFIX,
            "preflight_only": self.preflight_only,
            "blocked_reason": self.blocked_reason,
            "doc_timeout_s": self.doc_timeout_s,
            "timings_s": self.timings_s,
            "preflight": self.preflight,
            "checks": self.checks,
            "documents": documents,
            "complementares": self.complementares,
            "audit_pages_error": self.audit_pages_error,
            "text_grounding_available": self.extractor is not None,
            "limitations": [
                "Documentos ficticios de docs/samples; sem dados reais.",
                "Latencia do LLM = duration_ms dos estagios MAKER/CHECKER, medida no servidor.",
                "Revisao usa decisao REJECT (fail-closed) so para testar a segregacao.",
                "Grounding: normalizacao de espacos e caixa sobre texto extraido com pypdf.",
                "Driver nao reinicia a stack; o ensaio pos-reinicio cabe ao coordenador.",
            ],
        }
        run_dir = EVIDENCE_ROOT / self.run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        text = json.dumps(summary, ensure_ascii=False, indent=2)
        for analyst in self.analysts.values():
            if analyst.key in text:
                raise RuntimeError("segredo detectado na evidencia; gravacao abortada")
        (run_dir / "summary.json").write_text(text, encoding="utf-8")
        (run_dir / "report.md").write_text(render_report(summary), encoding="utf-8")
        print(f"status={overall} exit={exit_code} evidencias={run_dir}")
        for check in self.checks:
            print(f"{check['id']} {check['status']:<8} {check['name']}: {check['detail']}")
        return exit_code


def render_report(summary: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append(f"# Ensaio {summary['run_id']}")
    lines.append("")
    lines.append(f"- Status: **{summary['status']}**")
    lines.append(f"- Inicio (UTC): {summary['started_utc']}; fim (UTC): {summary['finished_utc']}")
    lines.append(f"- Total do ensaio: {summary['timings_s'].get('total', 0)} s")
    if summary["blocked_reason"]:
        lines.append(f"- Bloqueio: {summary['blocked_reason']}")
    lines.append("")
    lines.append("## Etapas (segundos)")
    lines.append("")
    lines.append("| Etapa | s |")
    lines.append("| --- | ---: |")
    for name, seconds in summary["timings_s"].items():
        lines.append(f"| {name} | {seconds} |")
    lines.append("")
    lines.append("## Checks")
    lines.append("")
    lines.append("| ID | Check | Resultado | Detalhe |")
    lines.append("| --- | --- | --- | --- |")
    for check in summary["checks"]:
        lines.append(f"| {check['id']} | {check['name']} | {check['status']} | {check['detail']} |")
    lines.append("")
    lines.append("## Documentos")
    lines.append("")
    lines.append(
        "| Arquivo | Upload (ms) | Processamento (s) | Estado | Decisao | Cadeia LLM | "
        "LLM total (ms) | Chamadas LLM | Retries | Revisao | PDF | Auditoria |"
    )
    lines.append("| --- | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | --- | --- | ---: |")
    for doc in summary["documents"]:
        harness = doc["harness"] or {}
        review = doc["review"]
        review_text = "-"
        if review:
            review_text = (
                f"prop={review.get('propose_status')}, "
                f"auto={review.get('self_confirm_status')}, "
                f"rev={review.get('checker_confirm_status')}"
            )
        pdf = doc["pdf"]
        pdf_text = "-"
        if pdf:
            pdf_text = "ok" if pdf["magic_pdf_ok"] else f"HTTP {pdf['http_status']}"
        audit = doc["audit"]
        audit_text = "-" if not audit else str(audit["entries"])
        calls = sum(v["calls"] for v in harness.get("llm_by_stage", {}).values())
        lines.append(
            f"| {doc['file']} | {doc['upload_ms']} | {doc['processing_s']} | "
            f"{doc['final_status']} | {doc['decision']} | {harness.get('llm_chain', '-')} | "
            f"{harness.get('llm_ms_total', 0)} | {calls} | "
            f"{harness.get('retrying_events', 0)} | {review_text} | {pdf_text} | "
            f"{audit_text} |"
        )
    lines.append("")
    lines.append("## Erros e falhas de processamento")
    lines.append("")
    for doc in summary["documents"]:
        problems = list(doc["errors"])
        if doc["error_code"]:
            problems.append(f"codigo={doc['error_code']}")
        for failure in (doc["harness"] or {}).get("llm_failures", []):
            problems.append(
                f"{failure['stage']} {failure['status']} {failure.get('rule_id')} "
                f"{failure.get('message_code')}"
            )
        if problems:
            lines.append(f"- {doc['file']}: " + "; ".join(str(p) for p in problems))
    if not any(doc["errors"] or doc["error_code"] for doc in summary["documents"]):
        lines.append("- nenhum erro de API registrado")
    lines.append("")
    lines.append("## Limitacoes")
    lines.append("")
    for item in summary["limitations"]:
        lines.append(f"- {item}")
    lines.append("")
    return "\n".join(lines)


def sample_files() -> List[Path]:
    available = sorted(SAMPLES_DIR.glob("*.pdf"))
    priority = [SAMPLES_DIR / name for name in PRIORITY_SAMPLES]
    missing = [p.name for p in priority if not p.is_file()]
    if missing:
        raise FileNotFoundError("amostras prioritarias ausentes: " + ", ".join(missing))
    rest = [p for p in available if p not in priority]
    return priority + rest


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--run-id", required=True, help="identificador do ensaio, ex.: rehearsal-1")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--doc-timeout-s", type=float, default=DEFAULT_DOC_TIMEOUT_S)
    parser.add_argument("--preflight-only", action="store_true")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    if not RUN_ID_PATTERN.match(args.run_id):
        print("run-id invalido", file=sys.stderr)
        return EXIT_BLOCKED
    analysts, missing = load_analysts()
    api = Api(args.base_url)
    rehearsal = Rehearsal(
        run_id=args.run_id,
        api=api,
        analysts=analysts,
        extractor=load_text_extractor(),
        doc_timeout_s=args.doc_timeout_s,
        preflight_only=args.preflight_only,
    )
    if missing:
        rehearsal.blocked_reason = "variaveis de chave ausentes: " + ", ".join(missing)
        return rehearsal._finish(EXIT_BLOCKED)
    try:
        return rehearsal.run(sample_files())
    except Exception as exc:  # grava evidencia parcial; so o tipo da excecao e registrado
        rehearsal.blocked_reason = f"erro interno do driver: {type(exc).__name__}"
        return rehearsal._finish(EXIT_BLOCKED)


if __name__ == "__main__":
    sys.exit(main())
