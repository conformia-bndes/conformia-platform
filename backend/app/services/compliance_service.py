"""Avaliacao de conformidade de um documento e persistencia do laudo e da auditoria.

Ponto unico usado pelo worker Celery e pela API, para que ambos apliquem as mesmas
regras, o mesmo filtro de tipologia e o mesmo formato de laudo.

A avaliacao (`run_evaluation`) pode chamar o LLM e por isso nao recebe sessao de banco; a
gravacao (`persist_evaluation`) recebe a sessao do chamador e nao faz commit. Assim quem
orquestra as transacoes (worker e endpoint de verificacao) nunca mantem uma transacao aberta
durante uma chamada externa.
"""

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.ai.llm_client import EvaluationBudget
from app.db.models.compliance import AuditLog, ComplianceCheck
from app.db.models.document import Document
from app.idp.parser import extract_fields_and_evidence
from app.services.review_service import ReviewConflict, get_review_state
from app.services.rules_engine import RulesEngine

UNIDENTIFIED_TYPE_REASON = (
    "Tipologia documental nao identificada no texto extraido. "
    "Nenhuma regra foi aplicada; necessita revisao manual por analista BNDES."
)


@dataclass(frozen=True)
class EvaluationInput:
    """Insumos puros de uma avaliacao: texto, metadados e tipologia, sem objeto ORM."""

    full_text: str
    metadata: Dict[str, Any]
    document_type: Optional[str]


def _document_type(text: str, metadata: Dict[str, Any]) -> Optional[str]:
    extraction = metadata.get("extraction")
    if isinstance(extraction, dict) and extraction.get("document_type"):
        return extraction["document_type"]
    return extract_fields_and_evidence(text, pages=metadata.get("pages")).document_type


def evaluation_input(text: Optional[str], metadata: Any) -> EvaluationInput:
    """Copia os insumos do documento para valores puros, antes de qualquer chamada externa."""
    safe_metadata = dict(metadata) if isinstance(metadata, dict) else {}
    full_text = text or ""
    return EvaluationInput(
        full_text=full_text,
        metadata=safe_metadata,
        document_type=_document_type(full_text, safe_metadata),
    )


def resolve_document_type(doc: Document) -> Optional[str]:
    """Tipologia gravada pela extracao; se ausente, e detectada novamente a partir do texto."""
    metadata = doc.extracted_metadata if isinstance(doc.extracted_metadata, dict) else {}
    return _document_type(doc.extracted_text or "", metadata)


def run_evaluation(
    data: EvaluationInput,
    engine: Optional[RulesEngine] = None,
    budget: Optional[EvaluationBudget] = None,
    on_rule_evaluated: Optional[Callable[[], None]] = None,
) -> Dict[str, Any]:
    """Avalia as regras sobre insumos puros. Nao acessa o banco; pode chamar o LLM."""
    engine = engine or RulesEngine()
    if data.document_type is None:
        return engine.not_evaluable(UNIDENTIFIED_TYPE_REASON)
    return engine.evaluate(
        {"full_text": data.full_text, "metadata": data.metadata},
        document_type=data.document_type,
        budget=budget,
        on_rule_evaluated=on_rule_evaluated,
    )


def _resolve_evaluation_actor(
    db: Session,
    document_id: str,
    performed_by: str,
    actor_role: Optional[str] = None,
) -> Tuple[str, Optional[str], Optional[str]]:
    """
    Resolve o executor real da avaliacao para a trilha de auditoria (RF10 / Issue #163).
    Quando acionada pelo worker assincrono (`CELERY_WORKER`), propaga o autor gravado no
    evento `DOCUMENT_UPLOADED` daquele documento e registra `trigger="CELERY_WORKER"`.
    """
    if performed_by != "CELERY_WORKER":
        return performed_by, actor_role, None

    upload_audit = (
        db.query(AuditLog)
        .filter(
            AuditLog.entity_type == "DOCUMENT",
            AuditLog.entity_id == document_id,
            AuditLog.action == "DOCUMENT_UPLOADED",
        )
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    if upload_audit and upload_audit.performed_by:
        upload_role = (
            upload_audit.details.get("actor_role")
            if isinstance(upload_audit.details, dict)
            else None
        )
        return upload_audit.performed_by, upload_role, "CELERY_WORKER"
    return performed_by, actor_role, "CELERY_WORKER"


def ensure_evaluation_allowed(db: Session, document_id: str) -> None:
    """Bloqueia reavaliacao enquanto ha revisao humana pendente ou concluida."""
    review_state = get_review_state(db, document_id)["state"]
    if review_state in ("PENDING_CHECK", "FINAL"):
        raise ReviewConflict(
            f"Reavaliacao bloqueada: documento possui revisao humana em estado {review_state}."
        )


def persist_evaluation(
    db: Session,
    document_id: str,
    evaluation: Dict[str, Any],
    document_type: Optional[str],
    performed_by: str,
    actor_role: Optional[str] = None,
    processing_started: float | None = None,
) -> List[ComplianceCheck]:
    """
    Substitui o laudo vigente e registra a avaliacao na trilha de auditoria, na transacao
    do chamador. Nao faz commit: laudo e auditoria sao gravados juntos ou nao sao gravados.
    """
    ensure_evaluation_allowed(db, document_id)

    # O laudo vigente e substituido (reprocessamentos e retries nao duplicam checagens);
    # o historico de cada avaliacao permanece na trilha de auditoria append-only.
    db.query(ComplianceCheck).filter(ComplianceCheck.document_id == document_id).delete()

    checks = [
        ComplianceCheck(
            document_id=document_id,
            rule_id=result["rule_id"],
            rule_title=result["rule_title"],
            category=result["category"],
            status=result["status"],
            confidence_score=result.get("confidence_score", 1.0),
            checker_type=result.get("checker_type", "DETERMINISTIC"),
            findings=result.get("findings"),
            evidence=result.get("evidence"),
        )
        for result in evaluation["results"]
    ]
    db.add_all(checks)

    resolved_actor, resolved_role, trigger = _resolve_evaluation_actor(
        db, document_id, performed_by, actor_role=actor_role
    )
    audit_details: Dict[str, Any] = {
        "overall_status": evaluation["overall_status"],
        "document_type": document_type,
        "compliance_score": evaluation["compliance_score"],
        "total_rules": evaluation["total_rules"],
        "evaluated_rules": evaluation["evaluated_rules"],
        "compliant_rules": evaluation["compliant_rules"],
    }
    if resolved_role:
        audit_details["actor_role"] = resolved_role
    if trigger:
        audit_details["trigger"] = trigger
    if processing_started is not None:
        audit_details["processing_duration_ms"] = round(
            (perf_counter() - processing_started) * 1000
        )

    should_record_audit = True
    if trigger == "CELERY_WORKER":
        last_worker_eval = (
            db.query(AuditLog)
            .filter(
                AuditLog.entity_type == "DOCUMENT",
                AuditLog.entity_id == document_id,
                AuditLog.action == "COMPLIANCE_EVALUATION",
                AuditLog.performed_by == resolved_actor,
            )
            .order_by(AuditLog.created_at.desc())
            .first()
        )
        if last_worker_eval and isinstance(last_worker_eval.details, dict):
            prior = {**last_worker_eval.details}
            prior_duration = prior.pop("processing_duration_ms", None)
            current = {**audit_details}
            current_duration = current.pop("processing_duration_ms", None)
            if prior == current and (prior_duration is not None or current_duration is None):
                should_record_audit = False

    if should_record_audit:
        db.add(
            AuditLog(
                entity_type="DOCUMENT",
                entity_id=document_id,
                action="COMPLIANCE_EVALUATION",
                performed_by=resolved_actor,
                details=audit_details,
            )
        )
    return checks


def evaluate_and_persist(
    db: Session,
    doc: Document,
    performed_by: str,
    engine: Optional[RulesEngine] = None,
    actor_role: Optional[str] = None,
    processing_started: float | None = None,
) -> Tuple[Dict[str, Any], List[ComplianceCheck]]:
    """
    Avalia e persiste na mesma sessao. Mantido para chamadores simples; a avaliacao acontece
    com a transacao do chamador aberta. Worker e endpoint usam as fases separadas.
    """
    ensure_evaluation_allowed(db, doc.id)
    data = evaluation_input(doc.extracted_text, doc.extracted_metadata)
    evaluation = run_evaluation(data, engine=engine)
    checks = persist_evaluation(
        db,
        doc.id,
        evaluation,
        data.document_type,
        performed_by,
        actor_role=actor_role,
        processing_started=processing_started,
    )
    return evaluation, checks
