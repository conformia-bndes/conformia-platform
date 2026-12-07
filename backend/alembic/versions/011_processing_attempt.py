"""Tentativa vigente do processamento: token das gravacoes condicionais de documentos.

Aditiva: acrescenta uma coluna com default 0; documentos existentes ficam na tentativa 0.
Idempotente: bancos legados criados por create_all a partir do modelo atual ja possuem a coluna
e sao apenas carimbados nas revisoes anteriores.
"""

from alembic import op
import sqlalchemy as sa

revision = "011_processing_attempt"
down_revision = "010_eval_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("documents")}
    if "processing_attempt" in columns:
        return
    op.add_column(
        "documents",
        sa.Column("processing_attempt", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_column("processing_attempt")
