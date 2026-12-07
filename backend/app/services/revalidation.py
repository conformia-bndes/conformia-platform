"""Revalidacao diaria da carteira ativa, com snapshots e sem orcamento de LLM."""

import hashlib
import json
from datetime import date, datetime
from typing import Optional

from sqlalchemy import and_, exists
from sqlalchemy.orm import Session

from app.ai.llm_client import EvaluationBudget
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.db.models.portfolio import Revalidation
from app.idp.parser import extract_fields_and_evidence
from app.services.portfolio import active_documents, insert_once
from app.services.compliance_service import UNIDENTIFIED_TYPE_REASON, resolve_document_type
from app.services.review_service import get_review_state
from app.services.rules_engine import RulesEngine


class ScheduledChecker:
    """Encaminha regras semanticas para revisao humana sem recorrer a servico externo."""

    def evaluate_rule(
        self,
        rule_definition: dict,
        document_text: str,
        budget: Optional[EvaluationBudget] = None,
    ) -> dict:
        return {
            "status": "MANUAL_REVIEW_REQUIRED",
            "final_confidence": 0.0,
            "reasoning": "Analise semantica requer revisao humana na revalidacao periodica.",
        }


def revalidate_batch(db: Session, today: date, limit: int) -> int:
    seen = exists().where(
        and_(Revalidation.document_id == Document.id, Revalidation.reference_date == today)
    )
    documents = (
        db.query(Document)
        .filter(Document.id.in_(active_documents()), Document.status == "COMPLETED", ~seen)
        .order_by(Document.id)
        .limit(limit)
        .with_for_update(skip_locked=True, of=Document)
        .all()
    )
    if not documents:
        return 0
    engine = RulesEngine(maker_checker=ScheduledChecker(), today=lambda: today)
    rules_digest = hashlib.sha256(
        json.dumps(engine.rules, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    recorded = 0
    for doc in documents:
        metadata = doc.extracted_metadata if isinstance(doc.extracted_metadata, dict) else {}
        if doc.extracted_text and not isinstance(metadata.get("extraction"), dict):
            parsed = extract_fields_and_evidence(doc.extracted_text, pages=metadata.get("pages"))
            doc.extracted_metadata = {**metadata, "extraction": parsed.model_dump(mode="json")}
        kind = resolve_document_type(doc)
        report = (
            engine.evaluate(
                {"full_text": doc.extracted_text or "", "metadata": doc.extracted_metadata or {}},
                document_type=kind,
            )
            if kind
            else engine.not_evaluable(UNIDENTIFIED_TYPE_REASON)
        )
        report["rules_sha256"] = rules_digest
        review_state = get_review_state(db, doc.id)["state"]
        if insert_once(
            db,
            Revalidation,
            {
                "document_id": doc.id,
                "reference_date": today,
                "recorded_at": datetime.utcnow(),
                "review_state": review_state,
                "report": report,
            },
        ):
            db.add(
                AuditLog(
                    entity_type="DOCUMENT",
                    entity_id=doc.id,
                    action="PORTFOLIO_REVALIDATED",
                    performed_by="CELERY_BEAT",
                    details={
                        "reference_date": today.isoformat(),
                        "review_state": review_state,
                        "overall_status": report["overall_status"],
                        "llm_calls": 0,
                    },
                )
            )
            recorded += 1
    return recorded
