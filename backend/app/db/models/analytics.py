"""Versioned evaluation runs. Contains aggregate counts and no document data."""

from sqlalchemy import Column, Date, DateTime, JSON, String

from app.db.session import Base


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id = Column(String(36), primary_key=True)
    executed_at = Column(DateTime, nullable=False, index=True)
    reference_date = Column(Date, nullable=False)
    origin = Column(String(20), nullable=False)
    app_commit = Column(String(40), nullable=False)
    corpus_sha256 = Column(String(64), nullable=False)
    metrics = Column(JSON, nullable=False)
