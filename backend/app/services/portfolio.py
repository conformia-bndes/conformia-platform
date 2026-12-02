"""Operacoes de carteira, data de negocio e reservas idempotentes."""

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.db.models.portfolio import CreditOperation, PortfolioDocument


def business_date() -> date:
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def insert_once(db: Session, model: type, values: dict[str, Any]) -> bool:
    """A chave primaria arbitra concorrencia sem abortar a transacao do chamador."""
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    stmt = insert(model).values(**values).on_conflict_do_nothing()
    return db.execute(stmt).rowcount == 1


def active_documents() -> Select:
    return select(PortfolioDocument.document_id).join(CreditOperation).where(CreditOperation.active)
