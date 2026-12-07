"""Migracoes 004, 005, 010 e 012 toleram tabelas ja existentes (banco criado fora das migrations).

Roda em SQLite sempre; a variante PostgreSQL usa MIGRATION_TEST_DATABASE_URL (descartavel).
"""

import os

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text

from app.core.config import _with_explicit_postgres_driver
from app.db.migrate import alembic_config

POSTGRES_URL = os.environ.get("MIGRATION_TEST_DATABASE_URL")
requires_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="defina MIGRATION_TEST_DATABASE_URL com um PostgreSQL descartavel",
)
BEFORE_004 = "003_immutable_audit_and_checks"


def _tables(engine):
    return set(inspect(engine).get_table_names())


def _run(engine, revision, direction):
    config = alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        getattr(command, direction)(config, revision)


def _reset_postgres(engine):
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))


@pytest.fixture(params=["sqlite", pytest.param("postgres", marks=requires_postgres)])
def engine(request, tmp_path):
    if request.param == "sqlite":
        engine = create_engine(f"sqlite:///{tmp_path / 'idempotencia.db'}")
    else:
        engine = create_engine(_with_explicit_postgres_driver(POSTGRES_URL))
        _reset_postgres(engine)
    yield engine
    engine.dispose()


def _upgrade_to_before_portfolio(engine):
    _run(engine, BEFORE_004, "upgrade")


def test_004_upgrade_tolerates_preexisting_credit_operations(engine):
    _upgrade_to_before_portfolio(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE credit_operations (reference VARCHAR(64) PRIMARY KEY, active BOOLEAN)"
            )
        )

    _run(engine, "004_portfolio_monitoring", "upgrade")

    assert {"credit_operations", "portfolio_documents", "expiry_deliveries"} <= _tables(engine)


def test_005_upgrade_tolerates_preexisting_revalidation_table(engine):
    _upgrade_to_before_portfolio(engine)
    _run(engine, "004_portfolio_monitoring", "upgrade")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE portfolio_revalidations (document_id VARCHAR(36), "
                "reference_date DATE, PRIMARY KEY (document_id, reference_date))"
            )
        )

    _run(engine, "005_portfolio_revalidation", "upgrade")

    assert "portfolio_revalidations" in _tables(engine)


def test_010_upgrade_tolerates_preexisting_eval_runs(engine):
    _upgrade_to_before_portfolio(engine)
    _run(engine, "005_portfolio_revalidation", "upgrade")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE eval_runs (id VARCHAR(36) PRIMARY KEY)"))

    _run(engine, "010_eval_runs", "upgrade")

    assert "eval_runs" in _tables(engine)


def test_012_upgrade_creates_only_the_missing_harness_table(engine):
    _run(engine, "011_processing_attempt", "upgrade")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE harness_runs (id VARCHAR(36) PRIMARY KEY)"))

    _run(engine, "012_harness_runs", "upgrade")

    tables = _tables(engine)
    assert {"harness_runs", "harness_run_events"} <= tables
    columns = {column["name"] for column in inspect(engine).get_columns("harness_runs")}
    assert columns == {"id"}


def test_012_downgrade_and_upgrade_round_trip_after_partial_creation(engine):
    _run(engine, "011_processing_attempt", "upgrade")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE harness_runs (id VARCHAR(36) PRIMARY KEY)"))
    _run(engine, "012_harness_runs", "upgrade")

    _run(engine, "011_processing_attempt", "downgrade")
    assert "harness_run_events" not in _tables(engine)
    _run(engine, "012_harness_runs", "upgrade")

    assert {"harness_runs", "harness_run_events"} <= _tables(engine)
