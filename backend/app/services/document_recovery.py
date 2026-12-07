"""Recuperacao de documentos presos em processamento alem do prazo de inatividade.

Dois caminhos encerram um documento travado em PROCESSING com o mesmo resultado
(EXTRACTION_FAILED, codigo PROCESSING_TIMEOUT):

- `reconcile_stale_processing`: watchdog periodico (Celery Beat). E o caminho principal.
- `expire_stale_processing_documents`: expiracao preguicosa acionada por consultas. Fallback.

Ambos gravam com UPDATE condicional (status PROCESSING, tentativa vigente e inatividade
vencida): se o worker concluir ao mesmo tempo, exatamente um dos dois efeitos e gravado.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.schemas.enums import ProcessingStatus
from app.services.harness_events import close_open_runs

WATCHDOG_ACTOR = "SYSTEM_WATCHDOG"
TIMEOUT_CODE = "PROCESSING_TIMEOUT"


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _timeout_metadata(existing: Any, timeout_seconds: int, current: datetime) -> Dict[str, Any]:
    meta = dict(existing) if isinstance(existing, dict) else {}
    timeout_msg = (
        f"Processamento excedeu o tempo limite de {timeout_seconds}s e foi encerrado. "
        "Reenvie o documento para tentar novamente."
    )
    meta["error"] = timeout_msg
    meta["error_detail"] = {
        "code": TIMEOUT_CODE,
        "message": timeout_msg,
        "details": {
            "stage": "celery_worker_idp",
            "timeout_seconds": timeout_seconds,
        },
        "timestamp": current.isoformat(),
    }
    return meta


def expire_stale_processing_documents(
    db: Session,
    docs: Sequence[Document],
    now: Optional[datetime] = None,
) -> bool:
    """
    Fallback preguicoso: transiciona documentos presos em PROCESSING alem de
    `PROCESSING_TIMEOUT_SECONDS` de inatividade para EXTRACTION_FAILED (PROCESSING_TIMEOUT).
    Retorna True se algum documento foi atualizado.
    """
    current = _as_utc(now or datetime.now(timezone.utc))
    timeout_seconds = settings.PROCESSING_TIMEOUT_SECONDS
    cutoff = (current - timedelta(seconds=timeout_seconds)).replace(tzinfo=None)
    expired: List[Document] = []

    for doc in docs:
        if doc.status != ProcessingStatus.PROCESSING.value:
            continue
        reference_time = doc.updated_at or doc.created_at
        if reference_time is None:
            continue
        elapsed = (current - _as_utc(reference_time)).total_seconds()
        if elapsed <= timeout_seconds:
            continue
        # UPDATE condicional (status, tentativa e inatividade): se o worker concluiu depois da
        # leitura desta lista, nada e gravado e o resultado do worker prevalece.
        if _expire_one(db, doc.id, doc.processing_attempt, cutoff, current):
            expired.append(doc)

    for doc in expired:
        db.refresh(doc)
    return bool(expired)


def reconcile_stale_processing(
    session_factory: Callable[[], Session],
    now: Optional[datetime] = None,
    batch_size: int = 100,
) -> int:
    """
    Watchdog: encerra documentos cuja ultima atividade e anterior a
    `PROCESSING_TIMEOUT_SECONDS`. Cada documento tem sua propria transacao e a gravacao e
    condicional a status, tentativa e inatividade. Retorna quantos documentos foram encerrados.
    """
    current = _as_utc(now or datetime.now(timezone.utc))
    cutoff = (current - timedelta(seconds=settings.PROCESSING_TIMEOUT_SECONDS)).replace(tzinfo=None)
    with session_factory() as db:
        candidates = (
            db.query(Document.id, Document.processing_attempt)
            .filter(
                Document.status == ProcessingStatus.PROCESSING.value,
                Document.updated_at < cutoff,
            )
            .order_by(Document.updated_at)
            .limit(batch_size)
            .all()
        )

    recovered = 0
    for document_id, attempt in candidates:
        with session_factory() as db:
            if _expire_one(db, document_id, attempt, cutoff, current):
                recovered += 1
    return recovered


def _expire_one(
    db: Session,
    document_id: str,
    attempt: int,
    cutoff: datetime,
    current: datetime,
) -> bool:
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None:
        return False
    timeout_seconds = settings.PROCESSING_TIMEOUT_SECONDS
    metadata = _timeout_metadata(doc.extracted_metadata, timeout_seconds, current)
    updated = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.status == ProcessingStatus.PROCESSING.value,
            Document.processing_attempt == attempt,
            Document.updated_at < cutoff,
        )
        .update(
            {
                Document.status: ProcessingStatus.EXTRACTION_FAILED.value,
                Document.extracted_metadata: metadata,
                Document.updated_at: current.replace(tzinfo=None),
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        return False
    close_open_runs(db, document_id, ProcessingStatus.EXTRACTION_FAILED.value)
    db.add(
        AuditLog(
            entity_type="DOCUMENT",
            entity_id=document_id,
            action="PROCESSING_TIMEOUT",
            performed_by=WATCHDOG_ACTOR,
            details={
                "error_code": TIMEOUT_CODE,
                "attempt": attempt,
                "timeout_seconds": timeout_seconds,
            },
        )
    )
    db.commit()
    return True
