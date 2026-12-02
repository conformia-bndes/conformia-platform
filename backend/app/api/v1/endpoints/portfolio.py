"""Carteira operacional, revalidacoes, envios e conciliacao de entregas SMTP."""

from datetime import date, datetime
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.pagination import LimitParam, SkipParam
from app.core.security import Principal, require_read_access, require_role
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.db.models.portfolio import CreditOperation, ExpiryDelivery, PortfolioDocument, Revalidation
from app.db.session import get_db
from app.services.delivery import resolve_delivery
from app.services.portfolio import insert_once

router = APIRouter()
Ref = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
admin = require_role("ADMIN")


class AccessOut(BaseModel):
    administer: bool
    emit: bool


@router.get("/access")
def access(actor: Principal = Depends(require_read_access)) -> AccessOut:
    return AccessOut(
        administer=actor.auth_type == "personal" and actor.role == "ADMIN",
        emit=actor.role in {"ANALISTA", "ADMIN", "SERVICE"},
    )


class OperationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: bool


class OperationOut(OperationInput):
    reference: str
    document_count: int


class OperationPage(BaseModel):
    total: int
    items: list[OperationOut]


class DeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    document_id: str
    stage: str
    state: str
    attempts: int


class RevalidationOut(BaseModel):
    document_id: str
    reference_date: date
    review_state: str
    overall_status: str


class Resolution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["confirm_sent", "retry"]


@router.get("/operations", dependencies=[Depends(require_read_access)])
def list_operations(
    skip: SkipParam = 0, limit: LimitParam = 50, db: Session = Depends(get_db)
) -> OperationPage:
    query = db.query(CreditOperation)
    rows = (
        db.query(
            CreditOperation.reference,
            CreditOperation.active,
            func.count(PortfolioDocument.document_id),
        )
        .outerjoin(PortfolioDocument)
        .group_by(CreditOperation.reference, CreditOperation.active)
        .order_by(CreditOperation.reference)
        .offset(skip)
        .limit(limit)
    )
    return OperationPage(
        total=query.count(),
        items=[
            OperationOut(reference=ref, active=active, document_count=n) for ref, active, n in rows
        ],
    )


@router.put("/operations/{reference}", status_code=204)
def put_operation(
    reference: Ref,
    body: OperationInput,
    db: Session = Depends(get_db),
    actor: Principal = Depends(admin),
) -> Response:
    created = insert_once(db, CreditOperation, {"reference": reference, "active": body.active})
    row = db.query(CreditOperation).filter_by(reference=reference).with_for_update().one()
    if created or row.active != body.active:
        row.active = body.active
        db.add(
            AuditLog(
                entity_type="PORTFOLIO",
                entity_id="operations",
                performed_by=actor.user_id,
                action="PORTFOLIO_OPERATION_CHANGED",
                details={"reference": reference, "active": body.active},
            )
        )
    db.commit()
    return Response(status_code=204)


@router.get("/operations/{reference}/documents", dependencies=[Depends(require_read_access)])
def list_members(
    reference: Ref, skip: SkipParam = 0, limit: LimitParam = 50, db: Session = Depends(get_db)
) -> list[str]:
    if db.get(CreditOperation, reference) is None:
        raise HTTPException(404, "Operacao inexistente.")
    rows = (
        db.query(PortfolioDocument.document_id)
        .filter_by(operation_ref=reference)
        .order_by(PortfolioDocument.document_id)
        .offset(skip)
        .limit(limit)
    )
    return [doc_id for (doc_id,) in rows]


@router.put("/operations/{reference}/documents/{document_id}", status_code=204)
def link_document(
    reference: Ref,
    document_id: str,
    db: Session = Depends(get_db),
    actor: Principal = Depends(admin),
) -> Response:
    if db.get(CreditOperation, reference) is None or db.get(Document, document_id) is None:
        raise HTTPException(404, "Operacao ou documento inexistente.")
    if insert_once(db, PortfolioDocument, {"operation_ref": reference, "document_id": document_id}):
        db.add(
            AuditLog(
                entity_type="DOCUMENT",
                entity_id=document_id,
                action="PORTFOLIO_LINKED",
                performed_by=actor.user_id,
                details={"reference": reference},
            )
        )
    db.commit()
    return Response(status_code=204)


@router.delete("/operations/{reference}/documents/{document_id}", status_code=204)
def unlink_document(
    reference: Ref,
    document_id: str,
    db: Session = Depends(get_db),
    actor: Principal = Depends(admin),
) -> Response:
    removed = (
        db.query(PortfolioDocument)
        .filter_by(operation_ref=reference, document_id=document_id)
        .delete()
    )
    if removed:
        db.add(
            AuditLog(
                entity_type="DOCUMENT",
                entity_id=document_id,
                action="PORTFOLIO_UNLINKED",
                performed_by=actor.user_id,
                details={"reference": reference},
            )
        )
    db.commit()
    return Response(status_code=204)


@router.get("/revalidations", dependencies=[Depends(require_read_access)])
def revalidations(
    skip: SkipParam = 0, limit: LimitParam = 50, db: Session = Depends(get_db)
) -> list[RevalidationOut]:
    rows = (
        db.query(Revalidation)
        .order_by(Revalidation.reference_date.desc(), Revalidation.document_id)
        .offset(skip)
        .limit(limit)
    )
    return [
        RevalidationOut(
            document_id=r.document_id,
            reference_date=r.reference_date,
            review_state=r.review_state,
            overall_status=r.report["overall_status"],
        )
        for r in rows
    ]


@router.get("/deliveries", dependencies=[Depends(require_read_access)])
def deliveries(
    skip: SkipParam = 0, limit: LimitParam = 50, db: Session = Depends(get_db)
) -> list[DeliveryOut]:
    return [
        DeliveryOut.model_validate(row)
        for row in db.query(ExpiryDelivery)
        .order_by(ExpiryDelivery.available_at.desc(), ExpiryDelivery.id)
        .offset(skip)
        .limit(limit)
    ]


@router.post("/deliveries/{delivery_id}/resolve", status_code=204)
def reconcile(
    delivery_id: str,
    body: Resolution,
    db: Session = Depends(get_db),
    actor: Principal = Depends(admin),
) -> Response:
    if db.get(ExpiryDelivery, delivery_id) is None:
        raise HTTPException(404, "Envio inexistente.")
    target = "PENDING" if body.action == "retry" else "SENT"
    sources = ["UNCERTAIN", "FAILED"] if target == "PENDING" else ["UNCERTAIN"]
    if not resolve_delivery(
        db,
        delivery_id,
        sources,
        target,
        actor.user_id,
        {"attempts": 0, "available_at": datetime.utcnow()},
    ):
        raise HTTPException(409, "Estado incompativel com a conciliacao solicitada.")
    db.commit()
    return Response(status_code=204)
