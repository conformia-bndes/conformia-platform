"""Recuperacao de documentos presos em processamento alem do prazo configuravel."""

from datetime import datetime, timezone
from typing import Optional, Sequence

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models.document import Document
from app.schemas.enums import ProcessingStatus


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def expire_stale_processing_documents(
    db: Session,
    docs: Sequence[Document],
    now: Optional[datetime] = None,
) -> bool:
    """
    Transiciona documentos presos em PROCESSING alem de `PROCESSING_TIMEOUT_SECONDS`
    para EXTRACTION_FAILED com codigo PROCESSING_TIMEOUT e mensagem publica clara.
    Retorna True se algum documento foi atualizado.
    """
    current = _as_utc(now or datetime.now(timezone.utc))
    timeout_seconds = settings.PROCESSING_TIMEOUT_SECONDS
    updated = False

    for doc in docs:
        if doc.status != ProcessingStatus.PROCESSING.value:
            continue
        reference_time = doc.updated_at or doc.created_at
        if reference_time is None:
            continue
        elapsed = (current - _as_utc(reference_time)).total_seconds()
        if elapsed <= timeout_seconds:
            continue

        meta = dict(doc.extracted_metadata) if isinstance(doc.extracted_metadata, dict) else {}
        timeout_msg = (
            f"Processamento excedeu o tempo limite de {timeout_seconds}s e foi encerrado. "
            "Reenvie o documento para tentar novamente."
        )
        meta["error"] = timeout_msg
        meta["error_detail"] = {
            "code": "PROCESSING_TIMEOUT",
            "message": timeout_msg,
            "details": {
                "stage": "celery_worker_idp",
                "timeout_seconds": timeout_seconds,
            },
            "timestamp": current.isoformat(),
        }
        doc.status = ProcessingStatus.EXTRACTION_FAILED.value
        doc.extracted_metadata = meta
        updated = True

    if updated:
        db.commit()
        for doc in docs:
            db.refresh(doc)
    return updated
