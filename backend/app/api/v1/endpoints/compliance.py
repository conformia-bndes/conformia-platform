from urllib.parse import quote

from fastapi.responses import Response
from fastapi import APIRouter, Depends, HTTPException, status

from app.api.v1.pagination import LimitParam, SkipParam
from app.core.security import (
    Principal,
    require_audit_access,
    require_read_access,
    require_role,
)
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.db.models.document import Document
from app.db.models.compliance import ComplianceCheck, AuditLog
from app.ai.llm_client import EvaluationBudget
from app.core.config import settings
from app.services.compliance_service import (
    ensure_evaluation_allowed,
    evaluation_input,
    resolve_document_type,
    run_evaluation,
)
from app.services import harness_events
from app.services.document_recovery import expire_stale_processing_documents
from app.services.processing_lifecycle import StaleAttemptError, commit_verification
from app.services.report_pdf import read_report_snapshot, render_report
from app.services.review_service import ReviewConflict
from app.services.rules_engine import RulesEngine, summarize_statuses

router = APIRouter()


@router.post("/verify/{document_id}", summary="Disparar Verificação de Conformidade Documental")
def verify_document_compliance(
    document_id: str,
    db: Session = Depends(get_db),
    # Verificacao gera laudo com autor humano: chave pessoal ANALISTA ou ADMIN; a chave de
    # servico compartilhada nao e aceita (performed_by nao pode ser "service").
    principal: Principal = Depends(require_role("ANALISTA", "ADMIN")),
):
    """
    Executa o motor de regras determinísticas e orquestração Maker-Checker no texto do documento,
    gerando o laudo de conformidade e registrando a trilha de auditoria imutável.
    """
    doc = db.query(Document).filter(Document.id == document_id).with_for_update().first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Documento não encontrado."
        )
    expire_stale_processing_documents(db, [doc])

    if not doc.extracted_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O documento selecionado não possui texto extraído para validação.",
        )

    # Fase 1 (transacao curta): insumos e tentativa lidos sob bloqueio; a transacao termina
    # antes de qualquer chamada ao LLM.
    data = evaluation_input(doc.extracted_text, doc.extracted_metadata)
    attempt = doc.processing_attempt
    document_id = doc.id
    document_filename = doc.original_filename
    try:
        ensure_evaluation_allowed(db, document_id)
    except ReviewConflict as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=exc.message,
        ) from exc
    db.commit()

    # Execucao do harness desta verificacao (gatilho VERIFY).
    recorder = harness_events.HarnessRecorder(
        harness_events.start_run(document_id, "VERIFY", attempt=1), attempt=1
    )
    # Fase 2 (sem transacao aberta): a avaliacao pode chamar o LLM.
    try:
        evaluation = run_evaluation(
            data,
            budget=EvaluationBudget(settings.LLM_EVALUATION_BUDGET_SECONDS, observer=recorder),
        )
    except Exception:
        recorder.finish("FAILED")
        raise

    # Fase 3 (transacao curta): grava somente se o documento nao mudou desde a fase 1.
    try:
        saved_checks = commit_verification(
            db,
            document_id,
            attempt,
            evaluation,
            data.document_type,
            performed_by=principal.user_id,
            actor_role=principal.role,
        )
    except ReviewConflict as exc:
        recorder.emit("PERSIST", "FAILED", message_code="PERSIST_CONFLICT")
        recorder.finish("FAILED")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=exc.message,
        ) from exc
    except StaleAttemptError as exc:
        recorder.emit("PERSIST", "FAILED", message_code="PERSIST_CONFLICT")
        recorder.finish("FAILED")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except Exception:
        recorder.emit("PERSIST", "FAILED", message_code="PERSIST_ERROR")
        recorder.finish("FAILED")
        raise
    # PERSIST so e emitido depois do commit que grava o laudo.
    recorder.emit("PERSIST", "SUCCEEDED")
    recorder.finish("COMPLETED")

    return {
        "document_id": document_id,
        "document_filename": document_filename,
        "document_type": evaluation["document_type"],
        "overall_status": evaluation["overall_status"],
        "compliance_score": evaluation["compliance_score"],
        "total_rules": evaluation["total_rules"],
        "evaluated_rules": evaluation["evaluated_rules"],
        "compliant_rules": evaluation["compliant_rules"],
        "checks": [
            {
                "rule_id": c.rule_id,
                "rule_title": c.rule_title,
                "category": c.category,
                "status": c.status,
                "confidence_score": c.confidence_score,
                "checker_type": c.checker_type,
                "findings": c.findings,
                "evidence": c.evidence,
            }
            for c in saved_checks
        ],
    }


@router.get(
    "/rules",
    summary="Consultar Checklist e Regras Ativas de Conformidade",
    dependencies=[Depends(require_read_access)],
)
def get_active_rules():
    """Retorna o catálogo de regras ativas configuradas no motor de conformidade."""
    engine = RulesEngine()
    return {"total_rules": len(engine.rules), "rules": engine.rules}


@router.get(
    "/results/{document_id}",
    summary="Obter Relatório de Conformidade de um Documento",
    dependencies=[Depends(require_read_access)],
)
def get_compliance_results(document_id: str, db: Session = Depends(get_db)):
    """Retorna os resultados da última verificação de conformidade do documento."""
    checks = db.query(ComplianceCheck).filter(ComplianceCheck.document_id == document_id).all()
    if not checks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nenhuma verificação de conformidade encontrada para este documento.",
        )

    doc = db.get(Document, document_id)
    overall_status, score = summarize_statuses([c.status for c in checks])

    return {
        "document_id": document_id,
        "document_filename": doc.original_filename if doc else None,
        "document_type": resolve_document_type(doc) if doc else None,
        "overall_status": overall_status,
        "total_rules": len(checks),
        "evaluated_rules": sum(1 for c in checks if c.status != "NOT_APPLICABLE"),
        "compliant_rules": sum(1 for c in checks if c.status == "COMPLIANT"),
        "compliance_score": score,
        "checks": [
            {
                "rule_id": c.rule_id,
                "rule_title": c.rule_title,
                "category": c.category,
                "status": c.status,
                "confidence_score": c.confidence_score,
                "checker_type": c.checker_type,
                "findings": c.findings,
                "evidence": c.evidence,
            }
            for c in checks
        ],
    }


@router.get(
    "/results/{document_id}/pdf",
    summary="Exportar laudo técnico de conformidade",
    dependencies=[Depends(require_read_access)],
    response_class=Response,
    responses={
        200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
def export_compliance_report(document_id: str, db: Session = Depends(get_db)) -> Response:
    snapshot = read_report_snapshot(db, document_id)
    if snapshot is None:
        raise HTTPException(
            status_code=404, detail="Laudo vigente não encontrado para este documento."
        )
    # Os dados foram materializados; libera o lock de leitura antes da renderização.
    db.rollback()
    encoded_id = quote(snapshot.document_id, safe="")
    return Response(
        render_report(snapshot),
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f"attachment; filename*=UTF-8''laudo-{encoded_id}.pdf",
        },
    )


@router.get(
    "/audit-trail",
    summary="Consultar Trilha de Auditoria Imutável",
    dependencies=[Depends(require_audit_access)],
)
def get_audit_trail(skip: SkipParam = 0, limit: LimitParam = 50, db: Session = Depends(get_db)):
    """Retorna registros de auditoria em ordem cronológica reversa."""
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).offset(skip).limit(limit).all()
    total = db.query(AuditLog).count()
    return {
        "total": total,
        "items": [
            {
                "id": log_item.id,
                "entity_type": log_item.entity_type,
                "entity_id": log_item.entity_id,
                "action": log_item.action,
                "performed_by": log_item.performed_by,
                "details": log_item.details,
                "timestamp": log_item.created_at.isoformat(),
            }
            for log_item in logs
        ],
    }
