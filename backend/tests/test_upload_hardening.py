"""Testes de endurecimento do upload"""

import io
import os
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pypdf import PdfWriter

from app.api.v1.endpoints import documents
from app.core.config import settings
from app.idp.extractor import DocumentExtractor

PDF_MINIMO = b"%PDF-1.4\n%conteudo de teste\n%%EOF\n"


class SpyFile(io.BytesIO):
    """Registra o tamanho pedido em cada read()."""

    def __init__(self, data: bytes):
        super().__init__(data)
        self.read_sizes = []

    def read(self, size=-1):
        self.read_sizes.append(size)
        return super().read(size)


class BrokenFile:
    def read(self, size=-1):
        raise OSError("/segredo/interno/caminho.tmp: disco com defeito")


def _fake_upload(file_obj, filename="doc.pdf"):
    return SimpleNamespace(filename=filename, file=file_obj, content_type="application/pdf")


def test_leitura_limitada_a_max_mais_um(monkeypatch):
    """Nunca le mais que MAX_FILE_SIZE + 1 bytes, mesmo com arquivo muito maior."""
    monkeypatch.setattr(documents, "MAX_FILE_SIZE", 1024)
    spy = SpyFile(b"%PDF" + b"0" * 5000)

    with pytest.raises(HTTPException) as exc:
        documents.upload_document(file=_fake_upload(spy), async_process=False, db=None)

    assert exc.value.status_code == 413
    assert spy.read_sizes == [1025]


def test_upload_acima_do_limite_retorna_413(client, monkeypatch):
    monkeypatch.setattr(documents, "MAX_FILE_SIZE", 1024)
    payload = b"%PDF" + b"0" * 1021  # 1025 bytes

    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("grande.pdf", payload, "application/pdf")},
    )
    assert resp.status_code == 413


def test_upload_exatamente_no_limite_nao_e_barrado_por_tamanho(client, monkeypatch):
    monkeypatch.setattr(documents, "MAX_FILE_SIZE", 1024)
    payload = b"X" * 1024  # no limite, mas sem assinatura PDF

    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("limite.pdf", payload, "application/pdf")},
    )
    assert resp.status_code == 415
    assert resp.json()["detail"] == "Arquivo fornecido nao e um PDF valido."  # barrou na assinatura


def test_falha_de_leitura_nao_vaza_detalhe():
    with pytest.raises(HTTPException) as exc:
        documents.upload_document(file=_fake_upload(BrokenFile()), async_process=False, db=None)

    assert exc.value.status_code == 400
    assert "segredo" not in exc.value.detail
    assert "disco com defeito" not in exc.value.detail


def test_falha_de_gravacao_retorna_500_generico(client, monkeypatch, tmp_path, caplog):
    """Diretorio inexistente forca erro de gravacao: cliente recebe frase fixa."""
    monkeypatch.setattr(documents, "UPLOAD_DIR", str(tmp_path / "nao_existe"))

    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("ok.pdf", PDF_MINIMO, "application/pdf")},
    )

    assert resp.status_code == 500
    assert resp.json()["detail"] == "Falha ao processar o upload."
    assert "nao_existe" not in resp.text
    assert "Errno" not in resp.text
    assert "nao_existe" in caplog.text  # o detalhe tecnico ficou no log


# ---------------------------------------------------------------------------
# AUD-15: modo sincrono so fora de producao
# ---------------------------------------------------------------------------


def _spy_extractor(monkeypatch):
    calls = []

    def fake_extract(self, file_path, document_id=None):
        calls.append(file_path)
        raise AssertionError("o extrator nao deveria ser chamado")

    monkeypatch.setattr(DocumentExtractor, "extract", fake_extract)
    return calls


def test_modo_sincrono_recusado_em_producao(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    calls = _spy_extractor(monkeypatch)

    resp = client.post(
        "/api/v1/documents/upload?async_process=false",
        files={"file": ("doc.pdf", PDF_MINIMO, "application/pdf")},
    )

    assert resp.status_code == 400
    assert "producao" in resp.json()["detail"]
    assert calls == []
    assert os.listdir(documents.UPLOAD_DIR) == []


def test_modo_assincrono_continua_aceito_em_producao(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(
        documents.process_document_task, "delay", lambda *a, **k: SimpleNamespace(id="t-1")
    )

    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("doc.pdf", PDF_MINIMO, "application/pdf")},
    )

    assert resp.status_code == 201
    assert resp.json()["task_id"] == "t-1"


# ---------------------------------------------------------------------------
# AUD-15: limite de paginas antes de disco, MinIO, fila e OCR
# ---------------------------------------------------------------------------


def _blank_pdf(pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _spy_storage_and_queue(monkeypatch):
    calls = {"upload": 0, "delay": 0}

    def fake_upload(*args, **kwargs):
        calls["upload"] += 1
        return "s3://documents/x.pdf"

    def fake_delay(*args, **kwargs):
        calls["delay"] += 1
        return SimpleNamespace(id="t-1")

    monkeypatch.setattr(documents.storage_service, "upload_file", fake_upload)
    monkeypatch.setattr(documents.process_document_task, "delay", fake_delay)
    return calls


def test_pdf_acima_do_limite_de_paginas_retorna_413_sem_ocr_modo_sincrono(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_PDF_PAGES", 3)
    extractor_calls = _spy_extractor(monkeypatch)
    calls = _spy_storage_and_queue(monkeypatch)

    resp = client.post(
        "/api/v1/documents/upload?async_process=false",
        files={"file": ("longo.pdf", _blank_pdf(4), "application/pdf")},
    )

    assert resp.status_code == 413
    assert resp.json()["detail"] == "Documento com 4 paginas excede o limite de 3 paginas."
    assert extractor_calls == []
    assert calls == {"upload": 0, "delay": 0}
    assert os.listdir(documents.UPLOAD_DIR) == []


def test_pdf_acima_do_limite_de_paginas_retorna_413_modo_assincrono(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_PDF_PAGES", 3)
    calls = _spy_storage_and_queue(monkeypatch)

    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("longo.pdf", _blank_pdf(4), "application/pdf")},
    )

    assert resp.status_code == 413
    assert calls == {"upload": 0, "delay": 0}
    assert os.listdir(documents.UPLOAD_DIR) == []


def test_pdf_exatamente_no_limite_de_paginas_e_aceito(client, monkeypatch):
    monkeypatch.setattr(settings, "MAX_PDF_PAGES", 3)
    calls = _spy_storage_and_queue(monkeypatch)

    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("limite.pdf", _blank_pdf(3), "application/pdf")},
    )

    assert resp.status_code == 201
    assert calls == {"upload": 1, "delay": 1}


def test_pdf_sem_contagem_de_paginas_segue_e_registra_no_log(client, monkeypatch, caplog):
    """Sem conseguir contar, o upload nao e bloqueado; o extrator aplica o limite depois."""
    calls = _spy_storage_and_queue(monkeypatch)

    resp = client.post(
        "/api/v1/documents/upload",
        files={"file": ("minimo.pdf", PDF_MINIMO, "application/pdf")},
    )

    assert resp.status_code == 201
    assert calls == {"upload": 1, "delay": 1}
    assert "Contagem de paginas indisponivel" in caplog.text
