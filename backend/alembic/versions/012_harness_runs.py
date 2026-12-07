"""Execucoes observaveis do pipeline: harness_runs e harness_run_events.

Aditiva: cria duas tabelas novas e nao altera dados existentes. Os eventos sao operacionais
(nao auditoria) e sao removidos em cascata com a execucao ou pela retencao da aplicacao.
Idempotente por tabela: cria somente a tabela ausente (e os indices dela); uma tabela ja
existente (banco criado fora das migrations) e mantida intacta.
"""

from alembic import op
import sqlalchemy as sa

revision = "012_harness_runs"
down_revision = "011_processing_attempt"
branch_labels = None
depends_on = None

RUN_TRIGGERS = ("UPLOAD", "VERIFY")
RUN_STATUSES = ("RUNNING", "COMPLETED", "FAILED", "EXTRACTION_FAILED")
STAGES = (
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
EVENT_STATUSES = ("STARTED", "SUCCEEDED", "FAILED", "SKIPPED", "RETRYING")


def _in_list(values: tuple) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _existing_tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    tables = _existing_tables()
    if "harness_runs" not in tables:
        _create_harness_runs()
    if "harness_run_events" not in tables:
        _create_harness_run_events()


def _create_harness_runs() -> None:
    op.create_table(
        "harness_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("trigger", sa.String(length=20), nullable=False),
        sa.Column("task_id", sa.String(length=255), nullable=True),
        sa.Column("attempt", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("provider", sa.String(length=100), nullable=True),
        sa.Column("model", sa.String(length=200), nullable=True),
        sa.Column("next_sequence", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            f"trigger IN ({_in_list(RUN_TRIGGERS)})", name="ck_harness_runs_trigger"
        ),
        sa.CheckConstraint(f"status IN ({_in_list(RUN_STATUSES)})", name="ck_harness_runs_status"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_harness_runs_document_id", "harness_runs", ["document_id"], unique=False)
    op.create_index(
        "ix_harness_runs_document_started",
        "harness_runs",
        ["document_id", "started_at"],
        unique=False,
    )


def _create_harness_run_events() -> None:
    op.create_table(
        "harness_run_events",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("rule_id", sa.String(length=100), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=True),
        sa.Column("chunk_total", sa.Integer(), nullable=True),
        sa.Column("attempt", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("message_code", sa.String(length=60), nullable=True),
        sa.Column("metrics", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(f"stage IN ({_in_list(STAGES)})", name="ck_harness_run_events_stage"),
        sa.CheckConstraint(
            f"status IN ({_in_list(EVENT_STATUSES)})", name="ck_harness_run_events_status"
        ),
        sa.ForeignKeyConstraint(["run_id"], ["harness_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "sequence", name="uq_harness_run_events_run_sequence"),
    )


def downgrade() -> None:
    tables = _existing_tables()
    if "harness_run_events" in tables:
        op.drop_table("harness_run_events")
    if "harness_runs" in tables:
        indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("harness_runs")}
        for name in ("ix_harness_runs_document_started", "ix_harness_runs_document_id"):
            if name in indexes:
                op.drop_index(name, table_name="harness_runs")
        op.drop_table("harness_runs")
