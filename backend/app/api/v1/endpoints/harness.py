"""Consulta somente leitura das execucoes observaveis (harness) de um documento."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import require_read_access
from app.db.models.document import Document
from app.db.session import get_db
from app.schemas.error import HTTPErrorResponse
from app.schemas.harness import (
    HarnessEventOut,
    HarnessRunOut,
    LatestRunResponse,
    RecentRunsResponse,
)
from app.services import harness_events

router = APIRouter()

_NOT_FOUND = {404: {"model": HTTPErrorResponse, "description": "Documento nao encontrado."}}


def _require_document(db: Session, document_id: str) -> None:
    if db.get(Document, document_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento nao encontrado.",
        )


@router.get(
    "/{document_id}/harness/runs/latest",
    response_model=LatestRunResponse,
    summary="Execucao mais recente do documento com eventos incrementais",
    dependencies=[Depends(require_read_access)],
    responses=_NOT_FOUND,
)
def get_latest_harness_run(
    document_id: str,
    after_seq: int = Query(default=0, ge=0, le=harness_events.MAX_EVENTS_PER_RUN),
    db: Session = Depends(get_db),
) -> LatestRunResponse:
    """
    Retorna a execucao mais recente e os eventos com sequence maior que `after_seq`.
    Para acompanhar em tempo quase real, envie `next_after_seq` da resposta anterior.
    """
    _require_document(db, document_id)
    run = harness_events.load_latest_run(db, document_id)
    if run is None:
        return LatestRunResponse(run=None, events=[], next_after_seq=after_seq)
    events = harness_events.load_run_events(db, run.id, after_seq)
    next_after_seq = events[-1].sequence if events else after_seq
    return LatestRunResponse(
        run=HarnessRunOut.model_validate(run),
        events=[HarnessEventOut.model_validate(event) for event in events],
        next_after_seq=next_after_seq,
    )


@router.get(
    "/{document_id}/harness/runs",
    response_model=RecentRunsResponse,
    summary="Execucoes recentes do documento (sem eventos)",
    dependencies=[Depends(require_read_access)],
    responses=_NOT_FOUND,
)
def list_harness_runs(
    document_id: str,
    db: Session = Depends(get_db),
) -> RecentRunsResponse:
    """Lista ate 20 execucoes do documento, da mais recente para a mais antiga."""
    _require_document(db, document_id)
    runs = harness_events.load_recent_runs(db, document_id)
    return RecentRunsResponse(runs=[HarnessRunOut.model_validate(run) for run in runs])
