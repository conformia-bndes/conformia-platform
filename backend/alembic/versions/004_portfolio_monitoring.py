"""RF14: carteira e envios idempotentes.

Idempotente por tabela: cria somente as tabelas ausentes (banco criado fora das migrations).
"""

from alembic import op
import sqlalchemy as sa

revision = "004_portfolio_monitoring"
down_revision = "003_immutable_audit_and_checks"
branch_labels = None
depends_on = None


def _existing_tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    existing = _existing_tables()
    if "credit_operations" not in existing:
        op.create_table(
            "credit_operations",
            sa.Column("reference", sa.String(64), primary_key=True),
            sa.Column("active", sa.Boolean(), nullable=False),
        )
    if "portfolio_documents" not in existing:
        op.create_table(
            "portfolio_documents",
            sa.Column(
                "operation_ref",
                sa.String(64),
                sa.ForeignKey("credit_operations.reference"),
                primary_key=True,
            ),
            sa.Column(
                "document_id", sa.String(36), sa.ForeignKey("documents.id"), primary_key=True
            ),
        )
        op.create_index(
            "ix_portfolio_documents_document_id", "portfolio_documents", ["document_id"]
        )
    if "expiry_deliveries" not in existing:
        op.create_table(
            "expiry_deliveries",
            sa.Column("id", sa.String(64), primary_key=True),
            sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id"), nullable=False),
            sa.Column("validity", sa.Date(), nullable=False),
            sa.Column("document_type", sa.String(64), nullable=False),
            sa.Column("stage", sa.String(16), nullable=False),
            sa.Column("destination", sa.String(64), nullable=False),
            sa.Column("state", sa.String(16), nullable=False),
            sa.Column("attempts", sa.Integer(), nullable=False),
            sa.Column("available_at", sa.DateTime(), nullable=False),
            sa.Column("performed_by", sa.String(100), nullable=False),
        )
        op.create_index("ix_expiry_deliveries_state", "expiry_deliveries", ["state"])


def downgrade() -> None:
    existing = _existing_tables()
    for table in (
        "expiry_deliveries",
        "portfolio_documents",
        "credit_operations",
    ):
        if table in existing:
            op.drop_table(table)
