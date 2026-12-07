"""Transicoes de estado do processamento: transacoes curtas e condicionais.

Invariantes:
- Toda escrita de progresso exige status PROCESSING e a tentativa vigente
  (`processing_attempt`). Se a condicao nao vale, nada e gravado e StaleAttemptError e
  levantado: outra execucao ou o watchdog assumiu o documento.
- Estados finais (COMPLETED, EXTRACTION_FAILED) nunca sao sobrescritos por uma tentativa.
- A chamada ao LLM nunca ocorre dentro destas transacoes: os chamadores abrem uma sessao por
  fase e a fecham antes de avaliar.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.db.models.compliance import ComplianceCheck
from app.db.models.document import Document
from app.services.compliance_service import persist_evaluation

PROCESSING_STATUS = "PROCESSING"
FINAL_DOCUMENT_STATUSES = ("COMPLETED", "EXTRACTION_FAILED")


class StaleAttemptError(RuntimeError):
    """A tentativa deixou de ser a vigente; nada foi gravado."""


def utc_now() -> datetime:
    """Relogio de gravacao: UTC sem tzinfo, como as colunas do banco."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


@dataclass(frozen=True)
class ClaimResult:
    """Resultado da reivindicacao: `status` anterior (None se inexistente) e tentativa."""

    status: Optional[str]
    attempt: Optional[int]
    filename: Optional[str]

    @property
    def claimed(self) -> bool:
        return self.attempt is not None


def claim_for_processing(db: Session, document_id: str) -> ClaimResult:
    """Coloca o documento em PROCESSING e abre uma nova tentativa, salvo se ja for final."""
    updated = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.status.notin_(FINAL_DOCUMENT_STATUSES),
        )
        .update(
            {
                Document.status: PROCESSING_STATUS,
                Document.processing_attempt: Document.processing_attempt + 1,
                Document.updated_at: utc_now(),
            },
            synchronize_session=False,
        )
    )
    if updated == 0:
        current = db.query(Document).filter(Document.id == document_id).first()
        status = current.status if current is not None else None
        db.rollback()
        return ClaimResult(status=status, attempt=None, filename=None)

    doc = db.query(Document).filter(Document.id == document_id).populate_existing().one()
    result = ClaimResult(
        status=PROCESSING_STATUS,
        attempt=doc.processing_attempt,
        filename=doc.filename,
    )
    db.commit()
    return result


def _guarded_progress_update(
    db: Session, document_id: str, attempt: int, values: Dict[Any, Any]
) -> None:
    updated = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.status == PROCESSING_STATUS,
            Document.processing_attempt == attempt,
        )
        .update(values, synchronize_session=False)
    )
    if updated != 1:
        db.rollback()
        raise StaleAttemptError(
            f"Tentativa {attempt} nao e mais vigente para o documento {document_id}."
        )
    db.commit()


def store_extraction(
    db: Session,
    document_id: str,
    attempt: int,
    extracted_text: Optional[str],
    extracted_metadata: Dict[str, Any],
) -> None:
    """Fase de extracao concluida: grava texto e metadados se a tentativa ainda for vigente."""
    _guarded_progress_update(
        db,
        document_id,
        attempt,
        {
            Document.extracted_text: extracted_text,
            Document.extracted_metadata: extracted_metadata,
            Document.updated_at: utc_now(),
        },
    )


def record_activity(db: Session, document_id: str, attempt: int) -> None:
    """Marco de atividade (regra avaliada): mantem o watchdog medindo inatividade."""
    _guarded_progress_update(db, document_id, attempt, {Document.updated_at: utc_now()})


def commit_evaluation(
    db: Session,
    document_id: str,
    attempt: int,
    evaluation: Dict[str, Any],
    document_type: Optional[str],
    performed_by: str,
    processing_started: Optional[float] = None,
) -> List[ComplianceCheck]:
    """Conclui o processamento: status COMPLETED, laudo e auditoria numa unica transacao."""
    updated = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.status == PROCESSING_STATUS,
            Document.processing_attempt == attempt,
        )
        .update(
            {
                Document.status: "COMPLETED",
                Document.processing_attempt: attempt + 1,
                Document.updated_at: utc_now(),
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        raise StaleAttemptError(
            f"Tentativa {attempt} nao e mais vigente para o documento {document_id}."
        )
    try:
        checks = persist_evaluation(
            db,
            document_id,
            evaluation,
            document_type,
            performed_by,
            processing_started=processing_started,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return checks


def commit_verification(
    db: Session,
    document_id: str,
    attempt: int,
    evaluation: Dict[str, Any],
    document_type: Optional[str],
    performed_by: str,
    actor_role: Optional[str] = None,
) -> List[ComplianceCheck]:
    """
    Persiste uma verificacao manual sem alterar o status do documento.

    Recusa a gravacao se o documento entrou em processamento ou se outra avaliacao foi
    persistida depois da leitura da tentativa (a tentativa avanca a cada gravacao).
    """
    updated = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.status != PROCESSING_STATUS,
            Document.processing_attempt == attempt,
        )
        .update(
            {Document.processing_attempt: attempt + 1},
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        raise StaleAttemptError(
            f"Documento {document_id} mudou durante a verificacao; tente novamente."
        )
    try:
        checks = persist_evaluation(
            db,
            document_id,
            evaluation,
            document_type,
            performed_by,
            actor_role=actor_role,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return checks


def mark_extraction_failed(
    db: Session,
    document_id: str,
    attempt: Optional[int],
    failure_metadata: Dict[str, Any],
) -> bool:
    """
    Registra falha definitiva. Com tentativa conhecida, so grava se ela ainda for vigente;
    estados finais nunca sao reescritos. Retorna True quando a falha foi gravada.
    """
    filters = [
        Document.id == document_id,
        Document.status.notin_(FINAL_DOCUMENT_STATUSES),
    ]
    if attempt is not None:
        filters += [
            Document.status == PROCESSING_STATUS,
            Document.processing_attempt == attempt,
        ]
    updated = (
        db.query(Document)
        .filter(*filters)
        .update(
            {
                Document.status: "EXTRACTION_FAILED",
                Document.extracted_metadata: failure_metadata,
                Document.updated_at: utc_now(),
            },
            synchronize_session=False,
        )
    )
    db.commit()
    return updated == 1
