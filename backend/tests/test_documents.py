"""Tests for document upload, validation and retrieval endpoints."""

import io
import os
from types import SimpleNamespace

from app.api.v1.endpoints import documents
from app.db.models.document import Document
from app.idp.extractor import DocumentExtractor

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"


class _FakeStorage:
    """Substitui o MinIO nos testes de upload."""

    def upload_file(
        self, file_data, object_name, content_type="application/pdf", cancellation_event=None
    ):
        return f"s3://documents/{object_name}"


def _patch_storage_ok(monkeypatch):
    monkeypatch.setattr("app.api.v1.endpoints.documents.storage_service", _FakeStorage())


def test_upload_invalid_extension(client):
    """Rejeita arquivos que nao possuam extensao .pdf."""
    fake_file = io.BytesIO(b"conteudo de texto simples")
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("documento.txt", fake_file, "text/plain")},
    )
    assert response.status_code == 400
    assert "PDF" in response.json()["detail"]


def test_upload_invalid_magic_bytes(client):
    """Rejeita arquivos .pdf sem assinatura binaria %PDF-."""
    fake_file = io.BytesIO(b"MALFORMED_HEADER_NOT_A_REAL_PDF")
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("documento_falso.pdf", fake_file, "application/pdf")},
    )
    assert response.status_code == 415
    assert response.json()["detail"] == "Arquivo fornecido nao e um PDF valido."


def test_upload_valid_pdf_file(client, monkeypatch):
    """Aceita arquivo PDF com assinatura valida e processa (modo sincrono explicito)."""
    _patch_storage_ok(monkeypatch)
    fake_file = io.BytesIO(VALID_PDF)

    response = client.post(
        "/api/v1/documents/upload?async_process=false",
        files={"file": ("certidao_teste.pdf", fake_file, "application/pdf")},
    )
    assert response.status_code == 201
    data = response.json()
    assert "id" in data
    assert data["task_id"] is None
    assert data["filename"] == "certidao_teste.pdf"
    assert data["file_size"] == len(VALID_PDF)


def test_upload_dispatches_task_to_worker_by_default(client, db_session, monkeypatch):
    """O upload padrao despacha a tarefa ao worker e devolve o task_id."""
    _patch_storage_ok(monkeypatch)
    dispatched = {}

    def fake_delay(document_id, file_path, object_name):
        dispatched.update(document_id=document_id, object_name=object_name)
        return SimpleNamespace(id="task-123")

    monkeypatch.setattr("app.api.v1.endpoints.documents.process_document_task.delay", fake_delay)

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["task_id"] == "task-123"
    assert data["status"] == "PROCESSING"
    assert dispatched["document_id"] == data["id"]
    # S7: a chave do objeto e gerada pelo servidor, sem o nome enviado pelo cliente.
    assert dispatched["object_name"] == f"{data['id']}.pdf"

    # O estado do documento tambem e consultavel pela API
    detail = client.get(f"/api/v1/documents/{data['id']}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "PROCESSING"
    assert "storage_path" not in detail.json()  # AUD-15: URI interna nao sai na resposta


def test_upload_returns_503_when_queue_is_down(client, monkeypatch):
    """Broker indisponivel deve virar erro explicito, sem fallback silencioso."""
    _patch_storage_ok(monkeypatch)

    def broken_delay(*args, **kwargs):
        raise ConnectionError("redis fora do ar")

    monkeypatch.setattr("app.api.v1.endpoints.documents.process_document_task.delay", broken_delay)
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )
    assert response.status_code == 503
    assert (
        response.json()["detail"]
        == "Servico temporariamente indisponivel. Tente novamente em instantes."
    )


def test_upload_returns_503_when_storage_is_down(client, monkeypatch):
    """Sem MinIO o worker nao enxerga o arquivo: o upload assincrono deve falhar."""

    class BrokenStorage:
        def upload_file(self, *args, **kwargs):
            raise ConnectionError("minio fora do ar")

    monkeypatch.setattr("app.api.v1.endpoints.documents.storage_service", BrokenStorage())
    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )
    assert response.status_code == 503


def test_task_status_success(client, monkeypatch):
    """Consulta o estado de uma tarefa concluida e resume o resultado."""
    fake_result = SimpleNamespace(
        state="SUCCESS",
        result={
            "document_id": "doc-1",
            "status": "COMPLETED",
            "compliance_summary": {"overall_status": "MANUAL_REVIEW", "compliance_score": 0.5},
        },
    )
    monkeypatch.setattr(
        "app.api.v1.endpoints.documents.AsyncResult", lambda task_id, app=None: fake_result
    )
    response = client.get("/api/v1/documents/tasks/task-123")
    assert response.status_code == 200
    data = response.json()
    assert data["state"] == "SUCCESS"
    assert data["result"]["document_id"] == "doc-1"
    assert data["result"]["overall_status"] == "MANUAL_REVIEW"


def test_task_status_failure_hides_error(client, monkeypatch):
    # AUD-15: antes este teste exigia o texto da excecao do worker na resposta ("boom"),
    # que e justamente o vazamento proibido. Agora a resposta traz so mensagem neutra.
    fake_result = SimpleNamespace(state="FAILURE", result=RuntimeError("boom /tmp/segredo.pdf"))
    monkeypatch.setattr(
        "app.api.v1.endpoints.documents.AsyncResult", lambda task_id, app=None: fake_result
    )
    data = client.get("/api/v1/documents/tasks/task-x").json()
    assert data["state"] == "FAILURE"
    assert data["error"] == "Falha no processamento do documento."
    assert "boom" not in data["error"]


def test_task_status_retry_hides_error(client, monkeypatch):
    fake_result = SimpleNamespace(state="RETRY", result=RuntimeError("boom /tmp/segredo.pdf"))
    monkeypatch.setattr(
        "app.api.v1.endpoints.documents.AsyncResult", lambda task_id, app=None: fake_result
    )
    data = client.get("/api/v1/documents/tasks/task-x").json()
    assert data["state"] == "RETRY"
    assert "boom" not in data["error"]
    assert "segredo" not in data["error"]


def test_failed_sync_extraction_does_not_expose_internal_details(client, monkeypatch, caplog):
    """AUD-15: detalhe, /processing e metadados sem storage_path nem str(exc)."""
    _patch_storage_ok(monkeypatch)

    def broken_extract(self, file_path, document_id=None):
        raise RuntimeError("SEGREDO_TECNICO em /tmp/interno/x.pdf")

    monkeypatch.setattr(DocumentExtractor, "extract", broken_extract)

    response = client.post(
        "/api/v1/documents/upload?async_process=false",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )
    assert response.status_code == 201
    doc_id = response.json()["id"]
    assert response.json()["status"] == "EXTRACTION_FAILED"

    detail = client.get(f"/api/v1/documents/{doc_id}")
    processing = client.get(f"/api/v1/documents/{doc_id}/processing")
    for resp in (response, detail, processing):
        assert resp.status_code in (200, 201)
        for forbidden in ("SEGREDO_TECNICO", "/tmp", "s3://", "storage_path"):
            assert forbidden not in resp.text

    assert "storage_path" not in detail.json()
    error = processing.json()["error"]
    assert error["message"] == "Falha ao extrair conteudo do documento."
    assert error["details"]["error_class"] == "RuntimeError"
    assert "SEGREDO_TECNICO" in caplog.text  # o detalhe ficou so no log


def test_list_documents(client, db_session):
    """Lista documentos paginados do banco de dados."""
    doc = Document(
        id="doc-list-test-01",
        filename="teste.pdf",
        original_filename="teste.pdf",
        content_type="application/pdf",
        file_size=2048,
        storage_path="/tmp/teste.pdf",
        status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    response = client.get("/api/v1/documents")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    assert any(item["id"] == "doc-list-test-01" for item in data["items"])


def test_list_documents_tolerates_completion_between_queries(client, db_session):
    """Regressao: o worker conclui o documento entre a consulta da pagina e a leitura dos itens.

    O bucket (PROCESSING) nao pode vazar como review_state, que aceita apenas estados de revisao.
    """
    from sqlalchemy import event

    from tests.conftest import engine

    db_session.add(
        Document(
            id="doc-race-01",
            filename="corrida.pdf",
            original_filename="corrida.pdf",
            content_type="application/pdf",
            file_size=1024,
            storage_path="/tmp/corrida.pdf",
            status="PROCESSING",
        )
    )
    db_session.commit()

    fired: list[str] = []

    def _complete_between_queries(conn, cursor, statement, parameters, context, executemany):
        if fired or "documents.id IN" not in statement:
            return
        fired.append(statement)
        conn.exec_driver_sql("UPDATE documents SET status = 'COMPLETED' WHERE id = 'doc-race-01'")

    event.listen(engine, "before_cursor_execute", _complete_between_queries)
    try:
        response = client.get("/api/v1/documents")
    finally:
        event.remove(engine, "before_cursor_execute", _complete_between_queries)

    assert fired, "a corrida nao foi simulada"
    assert response.status_code == 200
    item = next(entry for entry in response.json()["items"] if entry["id"] == "doc-race-01")
    assert item["status"] == "COMPLETED"
    assert item["review_state"] is None


def test_get_document_not_found(client):
    """Retorna 404 para documento inexistente."""
    response = client.get("/api/v1/documents/non-existent-uuid")
    assert response.status_code == 404


def test_upload_records_sha256_in_audit_trail(client, db_session, monkeypatch):
    """RF10: o hash do arquivo recebido fica na trilha de auditoria."""
    import hashlib

    from app.db.models.compliance import AuditLog

    _patch_storage_ok(monkeypatch)
    response = client.post(
        "/api/v1/documents/upload?async_process=false",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )
    data = response.json()
    expected = hashlib.sha256(VALID_PDF).hexdigest()

    assert data["sha256"] == expected
    audit = db_session.query(AuditLog).filter_by(entity_id=data["id"]).one()
    assert audit.action == "DOCUMENT_UPLOADED"
    assert audit.details["sha256"] == expected


# ---------------------------------------------------------------------------
# AUD-15: a copia local do upload nao fica em disco
# ---------------------------------------------------------------------------


def _upload_dir_contents():
    return os.listdir(documents.UPLOAD_DIR)


def test_sync_success_removes_local_copy(client, monkeypatch):
    _patch_storage_ok(monkeypatch)
    seen = {}

    def fake_extract(self, file_path, document_id=None):
        seen["existed_during_extraction"] = os.path.exists(file_path)
        return {"full_text": "CNPJ: 12.345.678/0001-90", "metadata": {}, "pages": []}

    monkeypatch.setattr(DocumentExtractor, "extract", fake_extract)

    response = client.post(
        "/api/v1/documents/upload?async_process=false",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "COMPLETED"
    assert seen["existed_during_extraction"] is True
    assert _upload_dir_contents() == []


def test_sync_failure_removes_local_copy(client, monkeypatch):
    _patch_storage_ok(monkeypatch)

    def broken_extract(self, file_path, document_id=None):
        raise RuntimeError("falha qualquer")

    monkeypatch.setattr(DocumentExtractor, "extract", broken_extract)

    response = client.post(
        "/api/v1/documents/upload?async_process=false",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "EXTRACTION_FAILED"
    assert _upload_dir_contents() == []


def test_async_removes_local_copy_before_dispatch(client, monkeypatch):
    _patch_storage_ok(monkeypatch)
    seen = {}

    def fake_delay(document_id, file_path, object_name):
        seen["existed_at_dispatch"] = os.path.exists(file_path)
        return SimpleNamespace(id="task-1")

    monkeypatch.setattr("app.api.v1.endpoints.documents.process_document_task.delay", fake_delay)

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )

    assert response.status_code == 201
    assert seen["existed_at_dispatch"] is False  # o worker baixa do MinIO
    assert _upload_dir_contents() == []


def test_async_queue_down_removes_local_copy(client, monkeypatch):
    _patch_storage_ok(monkeypatch)

    def broken_delay(*args, **kwargs):
        raise ConnectionError("redis fora do ar")

    monkeypatch.setattr("app.api.v1.endpoints.documents.process_document_task.delay", broken_delay)

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )

    assert response.status_code == 503
    assert _upload_dir_contents() == []


def test_sync_storage_down_returns_503_without_extracting(client, db_session, monkeypatch):
    """Sem MinIO nao ha original duravel: o modo sincrono recusa, como o assincrono."""

    class BrokenStorage:
        def upload_file(self, *args, **kwargs):
            raise ConnectionError("minio fora do ar")

    monkeypatch.setattr("app.api.v1.endpoints.documents.storage_service", BrokenStorage())
    extractor_calls = []
    monkeypatch.setattr(
        DocumentExtractor,
        "extract",
        lambda self, file_path, document_id=None: extractor_calls.append(file_path),
    )

    response = client.post(
        "/api/v1/documents/upload?async_process=false",
        files={"file": ("certidao.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )

    assert response.status_code == 503
    assert "minio" not in response.text.lower()
    assert extractor_calls == []
    assert db_session.query(Document).count() == 0
    assert _upload_dir_contents() == []


def test_local_copy_removal_failure_does_not_break_upload(client, monkeypatch, caplog):
    _patch_storage_ok(monkeypatch)
    monkeypatch.setattr(
        "app.api.v1.endpoints.documents.process_document_task.delay",
        lambda *a, **k: SimpleNamespace(id="task-1"),
    )

    def locked(path):
        raise PermissionError(f"arquivo em uso: {path}")

    monkeypatch.setattr(documents.os, "remove", locked)

    response = client.post(
        "/api/v1/documents/upload",
        files={"file": ("certidao_sigilosa.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )

    assert response.status_code == 201
    doc_id = response.json()["id"]
    assert f"doc_id={doc_id}" in caplog.text
    assert "PermissionError" in caplog.text
    assert "certidao_sigilosa" not in caplog.text  # o caminho nao vai ao log


def test_worker_removes_local_copy_after_success(db_session, monkeypatch):
    """AUD-15 (worker): copia baixada do MinIO em UPLOAD_DIR e removida apos sucesso."""
    from app.core.celery_app import process_document_task
    from tests.conftest import TestingSessionLocal
    from tests.synthetic_pdfs import build_native_pdf

    doc_id = "doc-worker-clean-ok"
    filename = f"{doc_id}_cnd.pdf"
    doc = Document(
        id=doc_id,
        filename=filename,
        original_filename="cnd.pdf",
        content_type="application/pdf",
        file_size=128,
        storage_path=f"s3://documents/{filename}",
        status="PROCESSING",
    )
    db_session.add(doc)
    db_session.commit()
    monkeypatch.setattr("app.db.session.SessionLocal", TestingSessionLocal)

    pdf_bytes = build_native_pdf(
        [
            [
                "SECRETARIA ESPECIAL DA RECEITA FEDERAL DO BRASIL",
                "CERTIDAO NEGATIVA DE DEBITOS RELATIVOS AOS TRIBUTOS FEDERAIS "
                "E A DIVIDA ATIVA DA UNIAO",
                "CNPJ: 12.345.678/0001-90",
                "Valida ate: 31/12/2099",
            ]
        ]
    )

    def fake_download(object_name, destination_path):
        with open(destination_path, "wb") as fh:
            fh.write(pdf_bytes)

    monkeypatch.setattr("app.core.storage.storage_service.download_file", fake_download)

    result = process_document_task.run(doc_id)
    assert result["status"] == "COMPLETED"
    assert os.listdir(os.environ["UPLOAD_DIR"]) == []


def test_worker_failure_removes_local_copy_and_hides_internal_details(
    client, db_session, monkeypatch, caplog
):
    """AUD-15 (worker): falha no worker limpa copia local e nao grava str(exc) nos metadados."""
    from app.core.celery_app import process_document_task
    from app.idp.extractor import GENERIC_EXTRACTION_ERROR
    from tests.conftest import TestingSessionLocal

    doc_id = "doc-worker-clean-fail"
    filename = f"{doc_id}_cnd.pdf"
    doc = Document(
        id=doc_id,
        filename=filename,
        original_filename="cnd.pdf",
        content_type="application/pdf",
        file_size=128,
        storage_path=f"s3://documents/{filename}",
        status="PROCESSING",
    )
    db_session.add(doc)
    db_session.commit()
    monkeypatch.setattr("app.db.session.SessionLocal", TestingSessionLocal)

    def fake_download(object_name, destination_path):
        with open(destination_path, "wb") as fh:
            fh.write(VALID_PDF)

    def broken_extract(self, file_path, document_id=None):
        raise RuntimeError("SEGREDO_WORKER em /tmp/interno/worker.pdf")

    monkeypatch.setattr("app.core.storage.storage_service.download_file", fake_download)
    monkeypatch.setattr(DocumentExtractor, "extract", broken_extract)
    monkeypatch.setattr(process_document_task, "max_retries", 0)

    result = process_document_task.run(doc_id)
    assert result["status"] == "EXTRACTION_FAILED"

    assert os.listdir(os.environ["UPLOAD_DIR"]) == []

    detail = client.get(f"/api/v1/documents/{doc_id}")
    processing = client.get(f"/api/v1/documents/{doc_id}/processing")
    for resp in (detail, processing):
        assert resp.status_code == 200
        for forbidden in ("SEGREDO_WORKER", "/tmp", "s3://", "storage_path"):
            assert forbidden not in resp.text

    err = processing.json()["error"]
    assert err["message"] == GENERIC_EXTRACTION_ERROR
    assert err["details"]["error_class"] == "RuntimeError"
    assert "SEGREDO_WORKER" in caplog.text


def test_get_document_file_returns_pdf_inline(client, db_session, monkeypatch):
    """Endpoint /file retorna os bytes do PDF original com Content-Disposition inline."""
    doc_id = "doc-file-ok"
    doc = Document(
        id=doc_id,
        filename=f"{doc_id}_cnd.pdf",
        original_filename="cnd_federal.pdf",
        content_type="application/pdf",
        file_size=len(VALID_PDF),
        storage_path=f"s3://documents/{doc_id}_cnd.pdf",
        status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    class StorageWithFile(_FakeStorage):
        def get_file_bytes(self, object_name):
            assert object_name == f"{doc_id}_cnd.pdf"
            return VALID_PDF

    monkeypatch.setattr("app.api.v1.endpoints.documents.storage_service", StorageWithFile())

    response = client.get(f"/api/v1/documents/{doc_id}/file")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'inline; filename="cnd_federal.pdf"'
    assert response.content == VALID_PDF


def test_get_document_file_returns_404_for_missing_doc(client):
    """Documento inexistente retorna 404 ao solicitar /file."""
    response = client.get("/api/v1/documents/doc-inexistente/file")
    assert response.status_code == 404


def test_get_document_file_returns_503_when_storage_fails(client, db_session, monkeypatch, caplog):
    """Falha do MinIO ao buscar /file retorna 503 sem vazar detalhes internos."""
    doc_id = "doc-file-minio-fail"
    doc = Document(
        id=doc_id,
        filename=f"{doc_id}_cnd.pdf",
        original_filename="cnd.pdf",
        content_type="application/pdf",
        file_size=len(VALID_PDF),
        storage_path=f"s3://documents/{doc_id}_cnd.pdf",
        status="COMPLETED",
    )
    db_session.add(doc)
    db_session.commit()

    class BrokenStorage(_FakeStorage):
        def get_file_bytes(self, object_name):
            raise ConnectionError("minio_interno_indisponivel")

    monkeypatch.setattr("app.api.v1.endpoints.documents.storage_service", BrokenStorage())

    response = client.get(f"/api/v1/documents/{doc_id}/file")
    assert response.status_code == 503
    assert "minio_interno_indisponivel" not in response.text
    assert [
        record.getMessage()
        for record in caplog.records
        if record.name == "app.api.v1.endpoints.documents"
    ] == ["Falha ao recuperar PDF do MinIO: failure_type=ConnectionError"]
