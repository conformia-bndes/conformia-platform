"""Emissao dos eventos operacionais do harness (execucoes do pipeline).

Garantias:
- Sessao propria e curta por operacao: nunca reutiliza a sessao de negocio.
- Emissao nunca propaga excecao: falhas viram um aviso de log sem dados sensiveis.
- `sequence` e alocado com UPDATE ... RETURNING na mesma transacao do evento; a linha da
  execucao fica bloqueada ate o commit, entao a ordem de sequence segue a ordem de gravacao.
- Teto de MAX_EVENTS_PER_RUN por execucao: o ultimo slot registra EVENT_LIMIT e a emissao para.
- `metrics` aceita apenas chaves da lista permitida, com numeros, booleanos ou codigos curtos.
  Nenhum texto de documento ou prompt e gravado.
"""

import logging
import math
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.document import Document
from app.db.models.harness import (
    HARNESS_EVENT_STATUSES,
    HARNESS_RUN_STATUSES,
    HARNESS_STAGES,
    HARNESS_TRIGGERS,
    HarnessRun,
    HarnessRunEvent,
)

logger = logging.getLogger(__name__)

MAX_EVENTS_PER_RUN = 500
RETENTION_DAYS = 30
RETENTION_BATCH_SIZE = 50
RUNS_LISTED = 20
EVENT_LIMIT_CODE = "EVENT_LIMIT"

# Codigo curto: maiusculas, digitos e underscore (ex.: LLM_TIMEOUT). Nunca texto livre.
CODE_PATTERN = re.compile(r"[A-Z][A-Z0-9_]{0,59}")

ALLOWED_METRIC_KEYS = frozenset(
    {
        "bytes",
        "chunks_evaluated",
        "document_type",
        "grounded",
        "http_status",
        "identified",
        "ocr_attempted_pages",
        "ocr_failed_pages",
        "ocr_pages",
        "pages",
        "parsed",
        "related",
        "result",
        "approved",
        "http_attempt",
        "http_attempts",
    }
)


def _now() -> datetime:
    """Relogio de gravacao: UTC sem tzinfo, como as demais colunas de data."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def sanitize_metrics(metrics: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Mantem apenas chaves permitidas com valores numericos, booleanos ou codigos curtos."""
    if not metrics:
        return None
    clean: Dict[str, Any] = {}
    for key, value in metrics.items():
        if key not in ALLOWED_METRIC_KEYS:
            continue
        if isinstance(value, bool):
            clean[key] = value
        elif isinstance(value, int):
            clean[key] = value
        elif isinstance(value, float) and math.isfinite(value):
            clean[key] = round(value, 3)
        elif isinstance(value, str) and CODE_PATTERN.fullmatch(value):
            clean[key] = value
    return clean or None


def _clean_code(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    return value if CODE_PATTERN.fullmatch(value) else None


def http_message_code(http_status: int) -> str:
    """Codigo curto de uma resposta HTTP de falha transitoria do provedor."""
    if http_status == 429:
        return "LLM_HTTP_429"
    if http_status >= 500:
        return "LLM_HTTP_5XX"
    return "LLM_UNAVAILABLE"


def _llm_identity() -> Tuple[Optional[str], Optional[str]]:
    """Provedor (somente o host) e modelo do settings; sem chave, o LLM nao esta em uso."""
    if not settings.OPENAI_API_KEY:
        return None, None
    host = urlsplit(settings.LLM_BASE_URL).hostname
    return (host[:100] if host else None), settings.LLM_MODEL[:200]


def _prune_expired_runs(db: Session) -> None:
    """Remove execucoes de documentos criados ha mais de RETENTION_DAYS (lote pequeno)."""
    cutoff = _now() - timedelta(days=RETENTION_DAYS)
    run_ids: List[str] = list(
        db.scalars(
            select(HarnessRun.id)
            .join(Document, Document.id == HarnessRun.document_id)
            .where(Document.created_at < cutoff)
            .limit(RETENTION_BATCH_SIZE)
        ).all()
    )
    if not run_ids:
        return
    db.execute(delete(HarnessRunEvent).where(HarnessRunEvent.run_id.in_(run_ids)))
    db.execute(delete(HarnessRun).where(HarnessRun.id.in_(run_ids)))
    db.commit()


def _prune_safely(db: Session) -> None:
    try:
        _prune_expired_runs(db)
    except Exception as exc:
        db.rollback()
        logger.warning("Retencao do harness adiada: %s", type(exc).__name__, exc_info=True)


def start_run(
    document_id: str, trigger: str, *, task_id: Optional[str] = None, attempt: int = 1
) -> Optional[str]:
    """Cria a execucao de um documento. Retorna o id, ou None se a gravacao falhar."""
    if trigger not in HARNESS_TRIGGERS:
        logger.warning("Gatilho de execucao do harness invalido: %s", trigger)
        return None
    try:
        from app.db.session import SessionLocal

        provider, model = _llm_identity()
        with SessionLocal() as db:
            _prune_safely(db)
            run = HarnessRun(
                id=str(uuid.uuid4()),
                document_id=document_id,
                trigger=trigger,
                task_id=task_id,
                attempt=attempt,
                status="RUNNING",
                started_at=_now(),
                provider=provider,
                model=model,
                next_sequence=0,
                created_at=_now(),
            )
            db.add(run)
            db.commit()
            return run.id
    except Exception as exc:
        logger.warning("Execucao do harness nao iniciada: %s", type(exc).__name__, exc_info=True)
        return None


def find_or_start_worker_run(
    document_id: str, task_id: Optional[str], attempt: int
) -> Optional[str]:
    """
    Execucao do processamento assincrono: reutiliza a execucao de upload ainda em andamento
    (criada pela API) e atualiza tentativa e task; sem ela, abre uma nova.
    """
    try:
        from app.db.session import SessionLocal

        with SessionLocal() as db:
            run = (
                db.query(HarnessRun)
                .filter(
                    HarnessRun.document_id == document_id,
                    HarnessRun.trigger == "UPLOAD",
                    HarnessRun.status == "RUNNING",
                )
                .order_by(HarnessRun.started_at.desc())
                .first()
            )
            if run is not None:
                run.attempt = attempt
                if task_id:
                    run.task_id = task_id
                db.commit()
                return run.id
    except Exception as exc:
        logger.warning("Execucao do harness nao localizada: %s", type(exc).__name__, exc_info=True)
        return None
    return start_run(document_id, "UPLOAD", task_id=task_id, attempt=attempt)


def finish_run(run_id: Optional[str], status: str) -> None:
    """Encerra uma execucao em andamento com o estado final do documento."""
    if run_id is None or status not in HARNESS_RUN_STATUSES:
        return
    try:
        from app.db.session import SessionLocal

        with SessionLocal() as db:
            db.execute(
                update(HarnessRun.__table__)
                .where(HarnessRun.id == run_id, HarnessRun.status == "RUNNING")
                .values(status=status, finished_at=_now())
            )
            db.commit()
    except Exception as exc:
        logger.warning("Execucao do harness nao encerrada: %s", type(exc).__name__, exc_info=True)


def close_open_runs(db: Session, document_id: str, status: str) -> None:
    """
    Encerra as execucoes em andamento do documento na transacao do chamador (watchdog e
    expiracao): o estado da execucao acompanha o estado do documento, sem commit proprio.
    """
    if status not in HARNESS_RUN_STATUSES:
        return
    db.execute(
        update(HarnessRun.__table__)
        .where(HarnessRun.document_id == document_id, HarnessRun.status == "RUNNING")
        .values(status=status, finished_at=_now())
    )


def set_run_task(run_id: Optional[str], task_id: Optional[str]) -> None:
    if run_id is None or not task_id:
        return
    try:
        from app.db.session import SessionLocal

        with SessionLocal() as db:
            db.execute(
                update(HarnessRun.__table__).where(HarnessRun.id == run_id).values(task_id=task_id)
            )
            db.commit()
    except Exception as exc:
        logger.warning(
            "Task da execucao do harness nao gravada: %s", type(exc).__name__, exc_info=True
        )


def load_latest_run(db: Session, document_id: str) -> Optional[HarnessRun]:
    """Execucao mais recente do documento (qualquer gatilho), ou None."""
    return db.scalars(
        select(HarnessRun)
        .where(HarnessRun.document_id == document_id)
        .order_by(HarnessRun.started_at.desc())
        .limit(1)
    ).first()


def load_recent_runs(db: Session, document_id: str) -> List[HarnessRun]:
    """Ate RUNS_LISTED execucoes do documento, da mais recente para a mais antiga."""
    return list(
        db.scalars(
            select(HarnessRun)
            .where(HarnessRun.document_id == document_id)
            .order_by(HarnessRun.started_at.desc())
            .limit(RUNS_LISTED)
        ).all()
    )


def load_run_events(db: Session, run_id: str, after_seq: int = 0) -> List[HarnessRunEvent]:
    """Eventos da execucao com sequence maior que `after_seq`, em ordem de sequence."""
    return list(
        db.scalars(
            select(HarnessRunEvent)
            .where(HarnessRunEvent.run_id == run_id, HarnessRunEvent.sequence > after_seq)
            .order_by(HarnessRunEvent.sequence)
            .limit(MAX_EVENTS_PER_RUN)
        ).all()
    )


@dataclass
class _StageContext:
    stage: str
    rule_id: Optional[str]
    chunk_index: Optional[int]
    chunk_total: Optional[int]
    started: float
    retries: int = 0
    last_http_status: Optional[int] = None


class HarnessRecorder:
    """
    Emissor de uma execucao. Com `run_id` None (execucao nao criada), todas as chamadas sao
    no-op: o pipeline nao precisa de ramificacoes para o caso sem harness.

    Implementa o protocolo EvaluationObserver de app.ai.llm_client: `stage_started`,
    `llm_retry` e `stage_finished` agrupam as chamadas LLM de um estagio (MAKER/CHECKER).
    """

    def __init__(self, run_id: Optional[str], attempt: int = 1) -> None:
        self._run_id = run_id
        self._attempt = attempt
        self._closed = run_id is None
        self._context: Optional[_StageContext] = None

    @property
    def run_id(self) -> Optional[str]:
        return self._run_id

    def emit(
        self,
        stage: str,
        status: str,
        *,
        rule_id: Optional[str] = None,
        chunk_index: Optional[int] = None,
        chunk_total: Optional[int] = None,
        message_code: Optional[str] = None,
        metrics: Optional[Dict[str, Any]] = None,
        duration_ms: Optional[float] = None,
    ) -> None:
        if self._closed:
            return
        try:
            self._write(
                stage,
                status,
                rule_id=rule_id,
                chunk_index=chunk_index,
                chunk_total=chunk_total,
                message_code=message_code,
                metrics=metrics,
                duration_ms=duration_ms,
            )
        except Exception as exc:
            logger.warning(
                "Evento do harness nao gravado (stage=%s, status=%s): %s",
                stage,
                status,
                type(exc).__name__,
                exc_info=True,
            )

    def _write(
        self,
        stage: str,
        status: str,
        *,
        rule_id: Optional[str],
        chunk_index: Optional[int],
        chunk_total: Optional[int],
        message_code: Optional[str],
        metrics: Optional[Dict[str, Any]],
        duration_ms: Optional[float],
    ) -> None:
        from app.db.session import SessionLocal

        if stage not in HARNESS_STAGES or status not in HARNESS_EVENT_STATUSES:
            logger.warning("Evento do harness descartado: estagio ou estado desconhecido.")
            return
        ended = _now()
        duration = int(round(duration_ms)) if duration_ms is not None else None
        started = ended - timedelta(milliseconds=duration) if duration is not None else ended
        values = {
            "stage": stage,
            "status": status,
            "rule_id": rule_id[:100] if rule_id else None,
            "chunk_index": chunk_index,
            "chunk_total": chunk_total,
            "attempt": self._attempt,
            "started_at": started,
            "ended_at": ended,
            "duration_ms": duration,
            "message_code": _clean_code(message_code),
            "metrics": sanitize_metrics(metrics),
            "created_at": ended,
        }
        with SessionLocal() as db:
            sequence = db.execute(
                update(HarnessRun.__table__)
                .where(HarnessRun.id == self._run_id)
                .values(next_sequence=HarnessRun.__table__.c.next_sequence + 1)
                .returning(HarnessRun.__table__.c.next_sequence)
            ).scalar_one_or_none()
            if sequence is None or sequence > MAX_EVENTS_PER_RUN:
                db.rollback()
                self._closed = True
                return
            if sequence == MAX_EVENTS_PER_RUN:
                values["status"] = "SKIPPED"
                values["message_code"] = EVENT_LIMIT_CODE
                values["metrics"] = None
                self._closed = True
            db.add(HarnessRunEvent(run_id=self._run_id, sequence=sequence, **values))
            db.commit()

    def stage_started(
        self,
        stage: str,
        *,
        rule_id: Optional[str] = None,
        chunk_index: Optional[int] = None,
        chunk_total: Optional[int] = None,
    ) -> None:
        self._context = _StageContext(
            stage=stage,
            rule_id=rule_id,
            chunk_index=chunk_index,
            chunk_total=chunk_total,
            started=time.monotonic(),
        )
        self.emit(
            stage,
            "STARTED",
            rule_id=rule_id,
            chunk_index=chunk_index,
            chunk_total=chunk_total,
        )

    def llm_retry(self, http_status: int, attempt: int) -> None:
        """Nova tentativa HTTP dentro do estagio corrente (ex.: 429 seguido de sucesso)."""
        context = self._context
        if context is None:
            return
        context.retries += 1
        context.last_http_status = http_status
        self.emit(
            context.stage,
            "RETRYING",
            rule_id=context.rule_id,
            chunk_index=context.chunk_index,
            chunk_total=context.chunk_total,
            message_code=http_message_code(http_status),
            metrics={"http_status": http_status, "http_attempt": attempt},
        )

    def stage_finished(
        self,
        status: str,
        *,
        message_code: Optional[str] = None,
        metrics: Optional[Dict[str, Any]] = None,
    ) -> None:
        context = self._context
        self._context = None
        if context is None:
            return
        elapsed_ms = (time.monotonic() - context.started) * 1000
        final_metrics: Dict[str, Any] = {"http_attempts": context.retries + 1}
        if context.last_http_status is not None:
            final_metrics["http_status"] = context.last_http_status
        if metrics:
            final_metrics.update(metrics)
        self.emit(
            context.stage,
            status,
            rule_id=context.rule_id,
            chunk_index=context.chunk_index,
            chunk_total=context.chunk_total,
            message_code=message_code,
            metrics=final_metrics,
            duration_ms=elapsed_ms,
        )

    def set_task(self, task_id: Optional[str]) -> None:
        set_run_task(self._run_id, task_id)

    def finish(self, status: str) -> None:
        finish_run(self._run_id, status)
        self._closed = True
