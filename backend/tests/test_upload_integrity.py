"""Regressoes de integridade do upload: PDF estrutural (S6), chave de objeto gerada pelo servidor
(S7), validacao de content_type e pagina (Y1, Y2), compensacao de objeto orfao (Y3) e teto de
corpo (Y4)."""

import io
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from app.api.v1.endpoints import documents
from app.core.config import settings
from app.core.storage import storage_service
from app.db.models.document import Document
from app.db.session import get_db
from app.main import RequestBodyLimitMiddleware, create_app

PDF_OK = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
PDF_TRUNCADO = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n"
PREFIXO_FALSO = b"%PDFX" + b"0" * 2000 + b"\n%%EOF\n"
DETALHE_415 = "Arquivo fornecido nao e um PDF valido."
UPLOAD_URL = "/api/v1/documents/upload"


class Spies:
    def __init__(self):
        self.uploads = []
        self.deletes = []


@pytest.fixture
def spies(monkeypatch):
    spy = Spies()

    def fake_upload(
        file_data, object_name, content_type="application/pdf", cancellation_event=None
    ):
        spy.uploads.append({"object_name": object_name, "content_type": content_type})
        return f"s3://documents/{object_name}"

    monkeypatch.setattr(storage_service, "upload_file", fake_upload)
    monkeypatch.setattr(storage_service, "delete_file", lambda name: spy.deletes.append(name))
    monkeypatch.setattr(
        documents.process_document_task,
        "delay",
        lambda *a, **k: SimpleNamespace(id="task-integridade"),
    )
    return spy


def _upload(client, name, payload, content_type="application/pdf"):
    return client.post(
        UPLOAD_URL,
        files={"file": (name, io.BytesIO(payload), content_type)},
    )


# S6: estrutura do PDF, nao apenas o prefixo


def test_truncated_pdf_without_eof_marker_is_415(client, spies):
    response = _upload(client, "truncado.pdf", PDF_TRUNCADO)
    assert response.status_code == 415
    assert response.json()["detail"] == DETALHE_415
    assert spies.uploads == []


def test_fake_pdf_prefix_without_header_marker_is_415(client, spies):
    response = _upload(client, "falso.pdf", PREFIXO_FALSO)
    assert response.status_code == 415
    assert response.json()["detail"] == DETALHE_415
    assert spies.uploads == []


def test_well_formed_pdf_is_accepted(client, spies):
    response = _upload(client, "valido.pdf", PDF_OK)
    assert response.status_code == 201, response.text


# S7: chave de objeto sem o nome do cliente; nome limitado a 255 caracteres


def test_object_key_is_server_generated_and_omits_client_name(client, spies, db_session):
    name = "CPF_12345678909_Joao_da_Silva_CND.pdf"
    response = _upload(client, name, PDF_OK)
    assert response.status_code == 201, response.text
    doc_id = response.json()["id"]

    assert spies.uploads[0]["object_name"] == f"{doc_id}.pdf"
    assert "Joao" not in spies.uploads[0]["object_name"]
    doc = db_session.get(Document, doc_id)
    assert doc.filename == f"{doc_id}.pdf"
    assert doc.original_filename == name


def test_name_over_255_characters_is_422_before_upload(client, spies, db_session):
    response = _upload(client, "a" * 296 + ".pdf", PDF_OK)
    assert response.status_code == 422
    assert spies.uploads == []
    assert db_session.query(Document).count() == 0


def test_name_of_exactly_255_characters_is_accepted(client, spies):
    response = _upload(client, "b" * 251 + ".pdf", PDF_OK)
    assert response.status_code == 201, response.text


# Y2: content_type validado antes do MinIO


def test_disallowed_content_type_is_422_before_storage(client, spies):
    response = _upload(client, "ok.pdf", PDF_OK, content_type="text/html")
    assert response.status_code == 422
    assert spies.uploads == []


def test_content_type_is_stored_normalized(client, spies, db_session):
    response = _upload(client, "ok.pdf", PDF_OK, content_type="Application/PDF; charset=binary")
    assert response.status_code == 201, response.text
    assert spies.uploads[0]["content_type"] == "application/pdf"


# Y1: resposta assincrona devolve o numero de paginas medido


def test_async_response_reports_measured_page_count(client, spies, monkeypatch):
    monkeypatch.setattr(documents, "count_pdf_pages", lambda content: 3)
    response = _upload(client, "tres_paginas.pdf", PDF_OK)
    assert response.status_code == 201, response.text
    assert response.json()["total_pages"] == 3


# Y3: nenhum objeto orfao no MinIO quando o registro nao e gravado


def test_storage_failure_attempts_cleanup_and_returns_503(client, spies, monkeypatch):
    def broken_upload(*args, **kwargs):
        raise OSError("falha simulada do MinIO")

    monkeypatch.setattr(storage_service, "upload_file", broken_upload)
    response = _upload(client, "ok.pdf", PDF_OK)
    assert response.status_code == 503
    assert len(spies.deletes) == 1 and spies.deletes[0].endswith(".pdf")


@pytest.fixture
def raw_client(db_session):
    """Cliente que nao relanca excecoes do servidor, para observar o 500 real."""

    def override_get_db():
        yield db_session

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    # O contexto inicia o executor de uploads (lifespan), como em producao.
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def test_commit_failure_removes_the_stored_object(raw_client, db_session, spies, monkeypatch):
    def failing_commit():
        raise RuntimeError("falha simulada no commit")

    monkeypatch.setattr(db_session, "commit", failing_commit)
    response = _upload(raw_client, "ok.pdf", PDF_OK)
    assert response.status_code == 500
    assert "falha simulada" not in response.text
    assert len(spies.uploads) == 1
    assert spies.deletes == [spies.uploads[0]["object_name"]]


# Y4: teto de corpo aplicado pela API


def _echo_app(max_bytes):
    async def read_body(request: Request):
        body = await request.body()
        return PlainTextResponse(str(len(body)))

    inner = Starlette(routes=[Route("/", read_body, methods=["POST"])])
    return TestClient(RequestBodyLimitMiddleware(inner, max_bytes=max_bytes))


def test_declared_body_over_limit_is_413():
    client = _echo_app(max_bytes=2048)
    response = client.post("/", content=b"x" * 3000)
    assert response.status_code == 413
    assert "limite de tamanho" in response.json()["detail"]


def test_chunked_body_over_limit_is_413_without_declared_length():
    client = _echo_app(max_bytes=2048)
    chunks = (chunk for chunk in [b"x" * 1500, b"x" * 1500])
    response = client.post("/", content=chunks)
    assert response.status_code == 413


def test_body_within_limit_reaches_the_route():
    client = _echo_app(max_bytes=2048)
    response = client.post("/", content=b"x" * 100)
    assert response.status_code == 200
    assert response.text == "100"


def test_application_enforces_configured_limit(monkeypatch, db_session):
    monkeypatch.setattr(settings, "MAX_REQUEST_BODY_BYTES", 2048)
    app: FastAPI = create_app()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        UPLOAD_URL,
        files={"file": ("grande.pdf", io.BytesIO(PDF_OK + b"0" * 3000), "application/pdf")},
    )
    assert response.status_code == 413
