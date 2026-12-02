"""Read measured operational events and persist versioned evaluation aggregates."""

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import Float, case, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.analytics import EvalRun
from app.db.models.compliance import AuditLog
from app.schemas.analytics import (
    CorpusOrigin,
    EvalCounts,
    EvalHistoryItem,
    EvalRunReport,
    OperationalMetrics,
)

HISTORY_LIMIT = 200
VALID_RESULTS = ("COMPLIANT", "NON_COMPLIANT", "MANUAL_REVIEW_REQUIRED")


class ConflictingEvalRun(ValueError):
    pass


def save_eval_run(db: Session, report: EvalRunReport) -> None:
    metrics = sorted(
        (item.model_dump(mode="json") for item in report.metrics),
        key=lambda item: item["document_type"],
    )
    values = {
        "id": str(report.run_id),
        "executed_at": report.executed_at.astimezone(timezone.utc).replace(tzinfo=None),
        "reference_date": report.reference_date,
        "origin": report.origin,
        "app_commit": report.app_commit,
        "corpus_sha256": report.corpus_sha256,
        "metrics": metrics,
    }
    try:
        with db.begin_nested():
            db.add(EvalRun(**values))
            db.flush()
    except IntegrityError as exc:
        prior = db.get(EvalRun, values["id"])
        if prior is None:
            raise
        if any(getattr(prior, key) != value for key, value in values.items()):
            raise ConflictingEvalRun("O identificador ja corresponde a outra execucao.") from exc
    db.commit()


def _utc_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    return (datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min))


def operational_metrics(
    db: Session, start: date, end: date, document_type: str | None
) -> OperationalMetrics:
    lower, upper = _utc_bounds(start, end)
    overall = AuditLog.details["overall_status"].as_string()
    milliseconds = AuditLog.details["processing_duration_ms"].as_integer()
    ranked = (
        db.query(
            AuditLog.details["document_type"].as_string().label("document_type"),
            overall.label("status"),
            milliseconds.label("duration"),
            AuditLog.created_at.label("created_at"),
            func.row_number()
            .over(
                partition_by=AuditLog.entity_id,
                order_by=(AuditLog.created_at, AuditLog.id),
            )
            .label("position"),
        )
        .filter(
            AuditLog.action == "COMPLIANCE_EVALUATION",
            AuditLog.entity_type == "DOCUMENT",
            AuditLog.details["trigger"].as_string() == "CELERY_WORKER",
            overall.in_(VALID_RESULTS),
            AuditLog.created_at < upper,
        )
        .subquery()
    )
    duration = case((ranked.c.duration >= 0, ranked.c.duration))
    query = db.query(
        func.count(),
        func.coalesce(func.sum(case((ranked.c.status == "MANUAL_REVIEW_REQUIRED", 1), else_=0)), 0),
        func.count(duration),
        func.avg(duration.cast(Float)),
    ).filter(ranked.c.position == 1, ranked.c.created_at >= lower)
    if document_type:
        query = query.filter(ranked.c.document_type == document_type)
    documents, reviews, samples, average = query.one()
    return OperationalMetrics(
        documents=documents,
        manual_review_documents=reviews,
        manual_review_rate=reviews / documents if documents else None,
        duration_samples=samples,
        mean_processing_ms=average,
    )


def eval_history(
    db: Session, start: date, end: date, origin: CorpusOrigin | None, document_type: str | None
) -> tuple[list[EvalHistoryItem], bool]:
    lower, upper = _utc_bounds(start, end)
    query = db.query(EvalRun).filter(EvalRun.executed_at >= lower, EvalRun.executed_at < upper)
    if origin:
        query = query.filter(EvalRun.origin == origin)
    history: list[EvalHistoryItem] = []
    for run in query.order_by(EvalRun.executed_at.desc(), EvalRun.id).yield_per(50):
        for raw in run.metrics:
            counts = EvalCounts.model_validate(raw)
            if document_type and counts.document_type != document_type:
                continue
            if len(history) == HISTORY_LIMIT:
                return history, True
            history.append(
                EvalHistoryItem(
                    run_id=run.id,
                    executed_at=run.executed_at.replace(tzinfo=timezone.utc),
                    reference_date=run.reference_date,
                    origin=run.origin,
                    app_commit=run.app_commit,
                    corpus_sha256=run.corpus_sha256,
                    counts=counts,
                    accuracy=counts.correct / counts.documents,
                    recall=(
                        counts.fields_correct / counts.fields_expected
                        if counts.fields_expected
                        else None
                    ),
                    character_error_rate=(
                        counts.edit_distance / counts.reference_characters
                        if counts.reference_characters
                        else None
                    ),
                )
            )
    return history, False
