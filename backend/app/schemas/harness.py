"""Contratos de leitura das execucoes observaveis (harness).

`metrics` aceita somente booleanos, numeros e codigos curtos: nenhum texto livre sai da API.
"""

from typing import Annotated, Dict, List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.types import UTCDateTime

CODE_PATTERN = r"^[A-Z][A-Z0-9_]{0,59}$"
ShortCode = Annotated[str, StringConstraints(pattern=CODE_PATTERN)]
MetricValue = Union[bool, int, float, ShortCode]


class HarnessRunOut(BaseModel):
    """Execucao do pipeline de um documento (sem eventos)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    trigger: str = Field(description="UPLOAD ou VERIFY")
    task_id: Optional[str] = None
    attempt: int
    status: str = Field(description="RUNNING, COMPLETED, FAILED ou EXTRACTION_FAILED")
    started_at: UTCDateTime
    finished_at: Optional[UTCDateTime] = None
    provider: Optional[str] = Field(default=None, description="Somente o host do provedor")
    model: Optional[str] = None


class HarnessEventOut(BaseModel):
    """Evento operacional de uma execucao, na ordem de `sequence`."""

    model_config = ConfigDict(from_attributes=True)

    sequence: int
    stage: str
    status: str
    rule_id: Optional[str] = None
    chunk_index: Optional[int] = None
    chunk_total: Optional[int] = None
    attempt: int
    started_at: Optional[UTCDateTime] = None
    ended_at: Optional[UTCDateTime] = None
    duration_ms: Optional[int] = None
    message_code: Optional[ShortCode] = None
    metrics: Optional[Dict[str, MetricValue]] = None


class LatestRunResponse(BaseModel):
    """Execucao mais recente com os eventos posteriores a `after_seq`."""

    run: Optional[HarnessRunOut] = Field(description="Nulo quando o documento nao tem execucao")
    events: List[HarnessEventOut]
    next_after_seq: int = Field(
        description="Enviar como after_seq na proxima consulta para receber apenas novidades"
    )


class RecentRunsResponse(BaseModel):
    """Ate 20 execucoes mais recentes do documento, sem eventos."""

    runs: List[HarnessRunOut]
