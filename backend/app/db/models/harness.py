"""Execucoes observaveis do pipeline (harness) e seus eventos operacionais.

Nao e trilha de auditoria: estes registros nao entram em `audit_logs` e podem ser removidos
pela retencao. Nenhum campo guarda texto de documento, prompt ou credencial.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)

from app.db.session import Base

HARNESS_TRIGGERS = ("UPLOAD", "VERIFY")
HARNESS_RUN_STATUSES = ("RUNNING", "COMPLETED", "FAILED", "EXTRACTION_FAILED")
HARNESS_STAGES = (
    "INGEST",
    "STORE",
    "QUEUE",
    "EXTRACT",
    "OCR",
    "CLASSIFY",
    "RULES_DETERMINISTIC",
    "MAKER",
    "CHECKER",
    "VALIDATE",
    "PERSIST",
)
HARNESS_EVENT_STATUSES = ("STARTED", "SUCCEEDED", "FAILED", "SKIPPED", "RETRYING")


def _utc_now() -> datetime:
    """Relogio de gravacao: UTC sem tzinfo, como as demais colunas de data."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _in_list(column: str, values: tuple) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


class HarnessRun(Base):
    __tablename__ = "harness_runs"
    __table_args__ = (
        CheckConstraint(_in_list("trigger", HARNESS_TRIGGERS), name="ck_harness_runs_trigger"),
        CheckConstraint(_in_list("status", HARNESS_RUN_STATUSES), name="ck_harness_runs_status"),
        Index("ix_harness_runs_document_started", "document_id", "started_at"),
    )

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trigger = Column(String(20), nullable=False)
    task_id = Column(String(255), nullable=True)
    attempt = Column(Integer, nullable=False, default=0, server_default="0")
    status = Column(String(30), nullable=False, default="RUNNING")
    started_at = Column(DateTime, nullable=False, default=_utc_now)
    finished_at = Column(DateTime, nullable=True)
    provider = Column(String(100), nullable=True)
    model = Column(String(200), nullable=True)
    # Ultimo sequence alocado: a alocacao e um UPDATE ... RETURNING (atomica por linha).
    next_sequence = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime, nullable=False, default=_utc_now)


class HarnessRunEvent(Base):
    __tablename__ = "harness_run_events"
    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="uq_harness_run_events_run_sequence"),
        CheckConstraint(_in_list("stage", HARNESS_STAGES), name="ck_harness_run_events_stage"),
        CheckConstraint(
            _in_list("status", HARNESS_EVENT_STATUSES), name="ck_harness_run_events_status"
        ),
    )

    id = Column(BigInteger().with_variant(Integer(), "sqlite"), primary_key=True)
    run_id = Column(
        String(36),
        ForeignKey("harness_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    sequence = Column(Integer, nullable=False)
    stage = Column(String(30), nullable=False)
    status = Column(String(20), nullable=False)
    rule_id = Column(String(100), nullable=True)
    chunk_index = Column(Integer, nullable=True)
    chunk_total = Column(Integer, nullable=True)
    attempt = Column(Integer, nullable=False, default=0, server_default="0")
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    message_code = Column(String(60), nullable=True)
    metrics = Column(JSON, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utc_now)
