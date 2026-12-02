"""RF15: snapshots diarios de revalidacao, preservados de forma append-only."""

from alembic import op
import sqlalchemy as sa

revision = "005_portfolio_revalidation"
down_revision = "004_portfolio_monitoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "portfolio_revalidations",
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id"), primary_key=True),
        sa.Column("reference_date", sa.Date(), primary_key=True),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.Column("review_state", sa.String(32), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
            CREATE TRIGGER trg_portfolio_revalidations_immutable
            BEFORE UPDATE OR DELETE ON portfolio_revalidations
            FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation()
        """)
    elif op.get_bind().dialect.name == "sqlite":
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""
                CREATE TRIGGER trg_revalidation_no_{action.lower()}
                BEFORE {action} ON portfolio_revalidations
                BEGIN SELECT RAISE(ABORT, 'Revalidacoes sao append-only'); END;
            """)


def downgrade() -> None:
    op.drop_table("portfolio_revalidations")
