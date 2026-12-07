"""Store aggregate quality metrics from versioned PDF evaluation runs.

Idempotente: cria a tabela e o indice somente se a tabela ainda nao existir.
"""

from alembic import op
import sqlalchemy as sa

revision = "010_eval_runs"
down_revision = "005_portfolio_revalidation"
branch_labels = None
depends_on = None


def _existing_tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if "eval_runs" in _existing_tables():
        return
    op.create_table(
        "eval_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("executed_at", sa.DateTime(), nullable=False),
        sa.Column("reference_date", sa.Date(), nullable=False),
        sa.Column("origin", sa.String(20), nullable=False),
        sa.Column("app_commit", sa.String(40), nullable=False),
        sa.Column("corpus_sha256", sa.String(64), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
    )
    op.create_index("ix_eval_runs_executed_at", "eval_runs", ["executed_at"])


def downgrade() -> None:
    if "eval_runs" not in _existing_tables():
        return
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("eval_runs")}
    if "ix_eval_runs_executed_at" in indexes:
        op.drop_index("ix_eval_runs_executed_at", table_name="eval_runs")
    op.drop_table("eval_runs")
