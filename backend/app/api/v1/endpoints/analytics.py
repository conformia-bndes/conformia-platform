"""RF12 quality dashboard and idempotent aggregate report import."""

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import require_read_access, require_role
from app.db.session import get_db
from app.schemas.analytics import AnalyticsResponse, CorpusOrigin, DocumentKind, EvalRunReport
from app.schemas.error import HTTPErrorResponse
from app.services.analytics_service import (
    ConflictingEvalRun,
    eval_history,
    operational_metrics,
    save_eval_run,
)

router = APIRouter()


@router.get(
    "",
    response_model=AnalyticsResponse,
    dependencies=[Depends(require_read_access)],
    responses={400: {"model": HTTPErrorResponse, "description": "Periodo invalido."}},
)
def read_analytics(
    db: Session = Depends(get_db),
    start: date | None = None,
    end: date | None = None,
    origin: CorpusOrigin | None = None,
    document_type: DocumentKind | None = None,
) -> AnalyticsResponse:
    today = datetime.now(timezone.utc).date()
    end = end or today
    start = start or max(date.min, end - timedelta(days=min(end.toordinal() - 1, 89)))
    if start > end or end > today or (end - start).days >= 366:
        raise HTTPException(400, detail="Informe um periodo valido de ate 366 dias em UTC.")
    history, truncated = eval_history(db, start, end, origin, document_type)
    return AnalyticsResponse(
        start=start,
        end=end,
        operational=operational_metrics(db, start, end, document_type),
        evaluations=history,
        history_truncated=truncated,
    )


@router.put(
    "/eval-runs",
    status_code=204,
    dependencies=[Depends(require_role("ADMIN"))],
    responses={409: {"description": "O identificador ja corresponde a outra execucao."}},
)
def import_eval_run(report: EvalRunReport, db: Session = Depends(get_db)) -> None:
    try:
        save_eval_run(db, report)
    except ConflictingEvalRun as exc:
        raise HTTPException(409, detail=str(exc)) from exc
