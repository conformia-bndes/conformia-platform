"""Aggregate-only telemetry contracts for the quality dashboard."""

from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

CorpusOrigin = Literal["synthetic", "real_anonymized"]
DocumentKind = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,49}$")]
Count = Annotated[int, Field(ge=0, le=1_000_000_000, strict=True)]
Sha = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Commit = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]


class EvalCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: DocumentKind
    documents: Annotated[Count, Field(gt=0)]
    correct: Count
    false_positives: Count
    fields_expected: Count
    fields_correct: Count
    reference_characters: Count
    edit_distance: Count

    @model_validator(mode="after")
    def check_counts(self) -> Self:
        if self.correct + self.false_positives > self.documents:
            raise ValueError("Acertos e falsos positivos excedem o total de documentos.")
        if self.fields_correct > self.fields_expected:
            raise ValueError("Campos corretos excedem os campos esperados.")
        if self.reference_characters == 0 and self.edit_distance:
            raise ValueError("Distancia de edicao sem transcricao de referencia.")
        return self


class EvalRunReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    executed_at: AwareDatetime
    reference_date: date
    origin: CorpusOrigin
    app_commit: Commit
    corpus_sha256: Sha
    metrics: Annotated[list[EvalCounts], Field(min_length=1, max_length=30)]

    @model_validator(mode="after")
    def unique_document_types(self) -> Self:
        if len({item.document_type for item in self.metrics}) != len(self.metrics):
            raise ValueError("Cada tipologia deve ser informada uma unica vez por execucao.")
        return self


class OperationalMetrics(BaseModel):
    documents: int
    manual_review_documents: int
    manual_review_rate: float | None
    duration_samples: int
    mean_processing_ms: float | None


class EvalHistoryItem(BaseModel):
    run_id: UUID
    executed_at: AwareDatetime
    reference_date: date
    origin: CorpusOrigin
    app_commit: Commit
    corpus_sha256: Sha
    counts: EvalCounts
    accuracy: float
    recall: float | None
    character_error_rate: float | None


class AnalyticsResponse(BaseModel):
    start: date
    end: date
    operational: OperationalMetrics
    evaluations: list[EvalHistoryItem]
    history_truncated: bool
