"""Listagem paginada e fila de revisão derivadas dos eventos persistidos."""

from typing import get_args

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, lazyload

from app.db.models.document import Document
from app.db.models.review import ReviewEvent
from app.schemas.document import (
    DocumentFilter,
    DocumentListItem,
    DocumentListResponse,
    DocumentOrder,
    QueueDocument,
    ReviewQueue,
)
from app.services.document_recovery import expire_stale_processing_documents


def list_document_page(
    db: Session,
    skip: int,
    limit: int,
    filter_by: DocumentFilter,
    search: str,
    order: DocumentOrder,
    active_document_id: str | None,
) -> DocumentListResponse:
    # As transições humanas são serializadas por documento e têm timestamps crescentes.
    recent = select(
        ReviewEvent.document_id,
        ReviewEvent.event_type,
        func.row_number()
        .over(
            partition_by=ReviewEvent.document_id,
            order_by=(ReviewEvent.created_at.desc(), ReviewEvent.id.desc()),
        )
        .label("rank"),
    ).subquery()
    state = case(
        (Document.status != "COMPLETED", None),
        (recent.c.event_type == "PROPOSED", "PENDING_CHECK"),
        (recent.c.event_type == "CONFIRMED", "FINAL"),
        (recent.c.event_type == "RETURNED", "RETURNED"),
        else_="NO_REVIEW",
    )
    bucket = case(
        (Document.status.in_(["PENDING", "PROCESSING"]), "PROCESSING"),
        (Document.status.in_(["FAILED", "EXTRACTION_FAILED"]), "FAILED"),
        else_=state,
    )
    base = db.query(
        Document.id,
        Document.original_filename,
        Document.created_at,
        Document.status,
        bucket.label("bucket"),
    ).outerjoin(recent, (Document.id == recent.c.document_id) & (recent.c.rank == 1))
    if search.strip():
        base = base.filter(Document.original_filename.icontains(search.strip(), autoescape=True))
    catalog = base.subquery()
    selected = db.query(catalog)
    if filter_by != "ALL":
        selected = selected.filter(catalog.c.bucket == filter_by)
    order_columns = (catalog.c.created_at, catalog.c.id)
    if order == "newest":
        order_columns = tuple(column.desc() for column in order_columns)
    while True:
        rows = selected.order_by(*order_columns).offset(skip).limit(limit).all()
        docs = {
            d.id: d
            for d in db.query(Document)
            .options(lazyload(Document.compliance_checks))
            .filter(Document.id.in_([row.id for row in rows]))
            .all()
        }
        if not expire_stale_processing_documents(db, list(docs.values())):
            break
        # A recuperação pode mover itens entre os filtros e alterar a página.
    counts = dict.fromkeys(get_args(DocumentFilter), 0)
    for key, count in db.query(catalog.c.bucket, func.count()).group_by(catalog.c.bucket):
        counts[key] = count
        counts["ALL"] += count
    queue = None
    if active_document_id:
        ranked = (
            selected.filter(catalog.c.status == "COMPLETED")
            .with_entities(
                catalog.c.id,
                catalog.c.original_filename,
                (func.row_number().over(order_by=order_columns) - 1).label("position"),
            )
            .subquery()
        )
        position = db.query(ranked.c.position).filter(ranked.c.id == active_document_id).scalar()
        index = position if position is not None else -1
        neighbors = {
            row.position: QueueDocument(id=row.id, original_filename=row.original_filename)
            for row in db.query(ranked).filter(ranked.c.position.in_([index - 1, index + 1]))
        }
        queue = ReviewQueue(
            current_index=index,
            total=db.query(ranked).count(),
            previous_doc=neighbors.get(index - 1),
            next_doc=neighbors.get(index + 1),
        )
    items = []
    for row in rows:
        doc = docs.get(row.id)
        if doc is None:
            continue
        metadata = doc.extracted_metadata if isinstance(doc.extracted_metadata, dict) else {}
        items.append(
            DocumentListItem(
                id=doc.id,
                original_filename=doc.original_filename,
                file_size=doc.file_size,
                status=doc.status,
                created_at=doc.created_at,
                total_pages=metadata.get("total_pages") or 0,
                review_state=row.bucket if doc.status == "COMPLETED" else None,
            )
        )
    return DocumentListResponse(items=items, total=counts[filter_by], counts=counts, queue=queue)
