"""Infraestrutura dos testes de processamento em fases.

- Banco SQLite em arquivo proprio de cada teste, com sessoes rastreadas: permite afirmar que
  nenhuma sessao esta aberta quando o LLM e chamado.
- Cliente LLM falso (`ScriptedLLM`) com gancho `on_call` por chamada.
- Transporte HTTP do LLM bloqueado: qualquer tentativa de rede falha o teste.

Nenhum teste deste modulo contacta provedor externo.
"""

import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, List, Optional

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.ai.llm_client as llm_client_module
from app.db.models.document import Document
from app.db.session import Base
from app.idp.extractor import DocumentExtractor

FAKE_TEXT = (
    "CERTIDAO DE FALENCIA E RECUPERACAO JUDICIAL. NADA CONSTA A RESPEITO DO REU. "
    "Documento ficticio para teste."
)

# Capturado antes de qualquer monkeypatch: permite testar o cliente real com transporte falso.
REAL_LLM_CLASS = llm_client_module.LLMClient


class WorkerLost(BaseException):
    """Interrupcao que o `except Exception` da tarefa nao captura (perda do worker)."""


def _no_network(*args: Any, **kwargs: Any) -> None:
    raise AssertionError("Teste tentou acessar o provedor LLM pela rede.")


class SessionRegistry:
    """Conta sessoes SQLAlchemy abertas (criadas e ainda nao fechadas) em qualquer thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._open: set = set()

    def opened(self, session: Session) -> None:
        with self._lock:
            self._open.add(session)

    def closed(self, session: Session) -> None:
        with self._lock:
            self._open.discard(session)

    def open_count(self) -> int:
        with self._lock:
            return len(self._open)


def tracking_session_class(registry: SessionRegistry) -> type:
    class TrackingSession(Session):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            registry.opened(self)

        def close(self) -> None:
            try:
                super().close()
            finally:
                registry.closed(self)

    return TrackingSession


class ScriptedLLM:
    """Cliente LLM falso: registra cada chamada e as sessoes abertas naquele instante."""

    def __init__(self, registry: SessionRegistry) -> None:
        self._registry = registry
        self.response = "{}"
        self.on_call: Optional[Callable[[int], None]] = None
        self.calls: List[str] = []
        self.open_sessions_during_calls: List[int] = []

    def generate(self, prompt: str, system_prompt: Optional[str] = None, *, budget=None) -> str:
        self.calls.append(system_prompt or "")
        self.open_sessions_during_calls.append(self._registry.open_count())
        if self.on_call is not None:
            self.on_call(len(self.calls))
        return self.response


@dataclass
class ProcessingEnv:
    engine: Any
    session_factory: Any
    registry: SessionRegistry
    llm: ScriptedLLM

    def add_document(
        self,
        document_id: str,
        status: str = "PENDING",
        updated_at: Optional[datetime] = None,
        extracted_text: Optional[str] = None,
        extracted_metadata: Optional[dict] = None,
        processing_attempt: int = 0,
    ) -> None:
        stamp = updated_at or utc_naive_now()
        with self.session_factory() as db:
            db.add(
                Document(
                    id=document_id,
                    filename=f"{document_id}_falencia.pdf",
                    original_filename="falencia.pdf",
                    content_type="application/pdf",
                    file_size=128,
                    storage_path=f"s3://documents/{document_id}_falencia.pdf",
                    status=status,
                    extracted_text=extracted_text,
                    extracted_metadata=extracted_metadata,
                    created_at=stamp,
                    updated_at=stamp,
                    processing_attempt=processing_attempt,
                )
            )
            db.commit()

    def read(self, document_id: str) -> Document:
        with self.session_factory() as db:
            doc = db.get(Document, document_id)
            db.expunge(doc)
            return doc

    def count_checks(self, document_id: str) -> int:
        from app.db.models.compliance import ComplianceCheck

        with self.session_factory() as db:
            return db.query(ComplianceCheck).filter_by(document_id=document_id).count()

    def count_audit(self, document_id: str, action: str) -> int:
        from app.db.models.compliance import AuditLog

        with self.session_factory() as db:
            return db.query(AuditLog).filter_by(entity_id=document_id, action=action).count()


def utc_naive_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def stale_timestamp(seconds_ago: float) -> datetime:
    return utc_naive_now() - timedelta(seconds=seconds_ago)


def _write_pdf(dest: str) -> None:
    with open(dest, "wb") as handle:
        handle.write(b"%PDF-1.4\n")


@pytest.fixture
def processing_env(monkeypatch, tmp_path):
    """Pipeline real (claim, extracao com texto fixo, regras reais) com LLM falso."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'processing.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    registry = SessionRegistry()
    session_factory = sessionmaker(
        bind=engine,
        class_=tracking_session_class(registry),
        autoflush=False,
    )
    llm = ScriptedLLM(registry)

    monkeypatch.setattr("app.db.session.SessionLocal", session_factory)
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(
        "app.core.storage.storage_service.download_file", lambda obj, dest: _write_pdf(dest)
    )
    monkeypatch.setattr(
        DocumentExtractor,
        "extract",
        lambda self, fp, document_id=None: {"full_text": FAKE_TEXT, "metadata": {}, "pages": []},
    )
    monkeypatch.setattr(llm_client_module, "LLMClient", lambda *a, **k: llm)
    monkeypatch.setattr(llm_client_module, "_post_within_deadline", _no_network)

    env = ProcessingEnv(engine=engine, session_factory=session_factory, registry=registry, llm=llm)
    yield env
    engine.dispose()
