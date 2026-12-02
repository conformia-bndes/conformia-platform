"""Certidoes proximas do vencimento e avisos provisorios (RF14 / #151).

- A data de validade vem do campo `data_validade` gravado pelo parser IDP em
  `extracted_metadata["extraction"]` (ISO 8601, preenchido somente quando a data e inequivoca).
- Entram apenas as tipologias cujas regras do checklist exigem validade
  (`rule_requires_validity`), o mesmo criterio do motor de regras.
- O filtro e feito no proprio banco sobre o JSON (SQLite nos testes, PostgreSQL em producao),
  sem coluna dedicada: ordenacao, paginacao e contagem nao leem a tabela em Python.
- "Hoje" e sempre recebido por parametro (mesmo criterio injetavel do motor de regras).

As funcoes nao fazem commit: o chamador controla a transacao.
"""

from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from pydantic import ValidationError
from sqlalchemy.orm import Query, Session, defer, lazyload

from app.services.portfolio import active_documents, insert_once
from app.db.models.portfolio import ExpiryDelivery
from app.services.delivery import delivery_values

from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.schemas.enums import ProcessingStatus
from app.schemas.evidence import PageEvidence
from app.schemas.expiry import ExpiringDocumentItem
from app.services.notifications import (
    STAGE_EXPIRED,
    STAGE_EXPIRING,
    ExpiryAlert,
    ExpiryNotifier,
)
from app.services.rules_engine import RulesEngine, rule_requires_validity

EXPIRY_ALERT_ACTION = "EXPIRY_ALERT_EMITTED"
# Lote de ids por consulta IN (o SQLite limita a quantidade de parametros por instrucao).
_ID_BATCH_SIZE = 500


def validity_document_types(engine: Optional[RulesEngine] = None) -> List[str]:
    """Tipologias (`code`) cujas regras do checklist exigem data de validade."""
    rules = (engine or RulesEngine()).rules
    return sorted({r["code"] for r in rules if r.get("code") and rule_requires_validity(r)})


def _validity_expr():
    return Document.extracted_metadata["extraction"]["fields"]["data_validade"]["value"].as_string()


def _document_type_expr():
    return Document.extracted_metadata["extraction"]["document_type"].as_string()


def _base_query(db: Session, document_types: Sequence[str]) -> Query:
    """Documentos processados com sucesso cuja tipologia exige validade."""
    return (
        db.query(Document)
        .options(defer(Document.extracted_text), lazyload(Document.compliance_checks))
        .filter(
            Document.status == ProcessingStatus.COMPLETED.value,
            _document_type_expr().in_(list(document_types)),
        )
    )


def _window_query(
    db: Session,
    document_types: Sequence[str],
    today: date,
    days: int,
    include_expired: bool,
) -> Query:
    validity = _validity_expr()
    # Comparacao textual segura: o parser grava `date.isoformat()` (YYYY-MM-DD).
    query = _base_query(db, document_types).filter(
        validity.is_not(None),
        validity <= (today + timedelta(days=days)).isoformat(),
    )
    if not include_expired:
        query = query.filter(validity >= today.isoformat())
    return query


def _to_item(doc: Document, today: date) -> Optional[ExpiringDocumentItem]:
    """Converte o documento no item publico; None se a data gravada nao for uma data ISO."""
    metadata: Dict[str, Any] = (
        doc.extracted_metadata if isinstance(doc.extracted_metadata, dict) else {}
    )
    extraction = metadata.get("extraction") or {}
    fields = extraction.get("fields") or {}
    validity_field = fields.get("data_validade") or {}
    try:
        validity = date.fromisoformat(validity_field.get("value"))
    except (TypeError, ValueError):
        return None

    evidence: Optional[PageEvidence] = None
    raw_evidence = validity_field.get("evidence")
    if raw_evidence:
        try:
            evidence = PageEvidence.model_validate(raw_evidence)
        except ValidationError:
            evidence = None

    cnpj_field = fields.get("cnpj") or {}
    days_remaining = (validity - today).days
    return ExpiringDocumentItem(
        id=doc.id,
        original_filename=doc.original_filename,
        document_type=extraction.get("document_type"),
        cnpj=cnpj_field.get("value"),
        data_validade=validity,
        days_remaining=days_remaining,
        expired=days_remaining < 0,
        validity_evidence=evidence,
    )


def list_expiring(
    db: Session,
    *,
    today: date,
    days: int,
    include_expired: bool = True,
    skip: int = 0,
    limit: int = 50,
    document_types: Optional[Sequence[str]] = None,
    active_only: bool = False,
) -> Tuple[int, int, List[ExpiringDocumentItem]]:
    """
    Retorna (total, undetermined_count, itens da pagina), com os itens ordenados pela
    validade mais proxima. `undetermined_count` conta as certidoes de tipologia que exige
    validade sem data inequivoca: elas nao entram na lista, mas nunca sao tratadas como validas.
    """
    types = list(document_types) if document_types is not None else validity_document_types()
    window = _window_query(db, types, today, days, include_expired)
    undetermined = _base_query(db, types).filter(_validity_expr().is_(None))
    if active_only:
        window = window.filter(Document.id.in_(active_documents()))
        undetermined = undetermined.filter(Document.id.in_(active_documents()))
    total = window.count()
    docs = window.order_by(_validity_expr(), Document.id).offset(skip).limit(limit).all()
    undetermined_count = undetermined.count()
    items = [item for item in (_to_item(doc, today) for doc in docs) if item is not None]
    return total, undetermined_count, items


def _previous_alert_keys(db: Session, document_ids: List[str]) -> Set[Tuple[str, Any, Any]]:
    """Chaves (documento, validade, estagio) ja avisadas, lidas da trilha de auditoria."""
    keys: Set[Tuple[str, Any, Any]] = set()
    for start in range(0, len(document_ids), _ID_BATCH_SIZE):
        batch = document_ids[start : start + _ID_BATCH_SIZE]
        rows = (
            db.query(AuditLog.entity_id, AuditLog.details)
            .filter(
                AuditLog.entity_type == "DOCUMENT",
                AuditLog.action == EXPIRY_ALERT_ACTION,
                AuditLog.entity_id.in_(batch),
            )
            .all()
        )
        for entity_id, details in rows:
            if isinstance(details, dict):
                keys.add((entity_id, details.get("data_validade"), details.get("stage")))
    return keys


def emit_expiry_alerts(
    db: Session,
    notifier: Optional[ExpiryNotifier],
    *,
    today: date,
    days: int,
    performed_by: str,
    actor_role: Optional[str] = None,
    document_types: Optional[Sequence[str]] = None,
    active_only: bool = False,
) -> Tuple[int, int]:
    """
    Avisa as certidoes da janela (inclusive as vencidas) e retorna (emitidos, ja_emitidos).

    Cada certidao recebe no maximo um aviso por estagio (EXPIRING, EXPIRED) para a mesma data
    de validade; o registro `EXPIRY_ALERT_EMITTED` na trilha append-only e a memoria disso.
    Uma chave unica reserva a entrega antes de qualquer contato com o servidor SMTP.
    """
    types = list(document_types) if document_types is not None else validity_document_types()
    window = _window_query(db, types, today, days, include_expired=True)
    if active_only or notifier is None:
        window = window.filter(Document.id.in_(active_documents()))
    docs = window.order_by(_validity_expr(), Document.id).all()
    items = [item for item in (_to_item(doc, today) for doc in docs) if item is not None]
    if not items:
        return 0, 0

    seen = _previous_alert_keys(db, [item.id for item in items])
    emitted = already_emitted = 0
    for item in items:
        stage = STAGE_EXPIRED if item.expired else STAGE_EXPIRING
        validity_iso = item.data_validade.isoformat()
        key = (item.id, validity_iso, stage)
        values = delivery_values(item, stage, performed_by, preview=notifier is not None)
        if (notifier is not None and key in seen) or not insert_once(db, ExpiryDelivery, values):
            already_emitted += 1
            continue

        if notifier is None:
            db.add(
                AuditLog(
                    entity_type="DOCUMENT",
                    entity_id=item.id,
                    action="EXPIRY_ALERT_QUEUED",
                    performed_by=performed_by,
                    details={"delivery_id": values["id"], "stage": stage},
                )
            )
            emitted += 1
            continue
        notifier.notify(
            ExpiryAlert(
                document_id=item.id,
                document_type=item.document_type,
                data_validade=item.data_validade,
                days_remaining=item.days_remaining,
                stage=stage,
            )
        )
        details: Dict[str, Any] = {
            "data_validade": validity_iso,
            "stage": stage,
            "days_remaining": item.days_remaining,
            "threshold_days": days,
            "document_type": item.document_type,
        }
        if actor_role:
            details["actor_role"] = actor_role
        db.add(
            AuditLog(
                entity_type="DOCUMENT",
                entity_id=item.id,
                action=EXPIRY_ALERT_ACTION,
                performed_by=performed_by,
                details=details,
            )
        )
        seen.add(key)
        emitted += 1
    return emitted, already_emitted
