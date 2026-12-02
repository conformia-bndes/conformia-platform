"""Carteira de operacoes, revalidacoes independentes e caixa de saida de avisos."""

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, JSON, String
from app.db.session import Base


class CreditOperation(Base):
    __tablename__ = "credit_operations"

    reference = Column(String(64), primary_key=True)
    active = Column(Boolean, nullable=False)


class PortfolioDocument(Base):
    __tablename__ = "portfolio_documents"

    operation_ref = Column(String(64), ForeignKey("credit_operations.reference"), primary_key=True)
    document_id = Column(String(36), ForeignKey("documents.id"), primary_key=True, index=True)


class Revalidation(Base):
    __tablename__ = "portfolio_revalidations"

    document_id = Column(String(36), ForeignKey("documents.id"), primary_key=True)
    reference_date = Column(Date, primary_key=True)
    recorded_at = Column(DateTime, nullable=False)
    review_state = Column(String(32), nullable=False)
    report = Column(JSON, nullable=False)


class ExpiryDelivery(Base):
    __tablename__ = "expiry_deliveries"

    # SHA-256 de (documento, validade, estagio, destino); unicidade entre processos e retries.
    id = Column(String(64), primary_key=True)
    document_id = Column(String(36), ForeignKey("documents.id"), nullable=False)
    validity = Column(Date, nullable=False)
    document_type = Column(String(64), nullable=False)
    stage = Column(String(16), nullable=False)
    destination = Column(String(64), nullable=False)
    state = Column(String(16), nullable=False, index=True)
    attempts = Column(Integer, nullable=False)
    available_at = Column(DateTime, nullable=False)
    performed_by = Column(String(100), nullable=False)
