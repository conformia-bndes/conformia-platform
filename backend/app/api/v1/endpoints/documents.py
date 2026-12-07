"""Document ingestion, status query and retrieval endpoints with MinIO and Celery."""

from datetime import date, datetime, timezone
import hashlib
import logging
import os
import threading
import time
from typing import Annotated, Any, Dict, Optional
from urllib.parse import quote
import uuid

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.celery_app import celery, process_document_task
from app.core.config import settings
from app.core.security import Principal, require_read_access, require_write_access
from app.core.storage import discard_local_copy, storage_service
from app.core.upload_timeout import UploadDependencyTimeout, upload_operation_runner
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.db.session import get_db
from app.idp.extractor import (
    GENERIC_EXTRACTION_ERROR,
    DocumentExtractor,
    ExtractionError,
    count_pdf_pages,
)
from app.idp.parser import (
    build_processing_status_response,
    extract_fields_and_evidence,
)
from app.services import expiry_service
from app.services import harness_events
from app.services.document_listing import list_document_page
from app.services.portfolio import business_date
from app.services.notifications import LogExpiryNotifier
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentFilter,
    DocumentOrder,
    DocumentListResponse,
    DocumentUploadResponse,
)
from app.schemas.enums import ProcessingStatus
from app.schemas.expiry import ExpiringDocumentsResponse, ExpiryAlertsResponse
from app.api.v1.pagination import LimitParam, SkipParam
from app.schemas.error import HTTPErrorResponse
from app.schemas.processing import ProcessingStatusResponse

router = APIRouter()
logger = logging.getLogger(__name__)

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/tmp/conformia_uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB
MAX_FILENAME_LENGTH = 255  # limite de original_filename em documents (String(255))
ALLOWED_UPLOAD_CONTENT_TYPES = frozenset(
    {"application/pdf", "application/x-pdf", "application/octet-stream"}
)
PDF_HEADER_WINDOW = 1024  # "%PDF-" deve aparecer nos primeiros bytes
PDF_TRAILER_WINDOW = 1024  # "%%EOF" deve aparecer nos ultimos bytes
INVALID_PDF_DETAIL = "Arquivo fornecido nao e um PDF valido."


def _has_pdf_structure(content: bytes) -> bool:
    """Cabecalho e marcador final do PDF; um prefixo "%PDF" isolado nao basta."""
    return b"%PDF-" in content[:PDF_HEADER_WINDOW] and b"%%EOF" in content[-PDF_TRAILER_WINDOW:]


def _normalize_upload_content_type(raw: str | None) -> str:
    if not raw:
        return "application/pdf"
    media_type = raw.split(";", 1)[0].strip().lower()
    if media_type not in ALLOWED_UPLOAD_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Tipo de conteudo nao suportado para upload de PDF.",
        )
    return media_type


def _discard_stored_object_in_background(object_name: str, doc_id: str) -> None:
    """Compensacao sem atrasar a resposta: a remocao roda em thread daemon (best-effort)."""
    threading.Thread(
        target=_discard_stored_object,
        args=(object_name, doc_id),
        name="upload-cleanup",
        daemon=True,
    ).start()


def _discard_stored_object(object_name: str, doc_id: str) -> None:
    """Compensacao: remove do MinIO o objeto cujo registro nao foi gravado (best-effort)."""
    try:
        storage_service.delete_file(object_name)
    except Exception as exc:
        logger.error(
            "Objeto de upload orfao nao removido (doc_id=%s): failure_type=%s",
            doc_id,
            type(exc).__name__,
        )


def _log_upload_dependency_failure(dependency: str, exc: Exception, started_at: float) -> None:
    failure_type = type(exc).__name__
    is_timeout = isinstance(exc, (TimeoutError, UploadDependencyTimeout)) or "Timeout" in (
        failure_type
    )
    if is_timeout:
        logger.warning(
            "Upload dependency timeout: dependency=%s elapsed_seconds=%.3f "
            "timeout_seconds=%.3f failure_type=%s",
            dependency,
            time.monotonic() - started_at,
            settings.UPLOAD_TOTAL_TIMEOUT_SECONDS,
            failure_type,
        )
    else:
        logger.warning(
            "Upload dependency unavailable: dependency=%s failure_type=%s",
            dependency,
            failure_type,
        )


PROCESSING_EXAMPLES: Dict[str, Dict[str, Any]] = {
    "sucesso": {
        "summary": "Processamento concluido com sucesso",
        "description": "Documento processado com payload e evidencias textuais e de pagina.",
        "value": {
            "document_id": "550e8400-e29b-41d4-a716-446655440000",
            "filename": "cnd_receita_federal.pdf",
            "status": "COMPLETED",
            "progress": 1.0,
            "message": "Processamento e extracao concluidos com sucesso.",
            "extraction": {
                "document_type": "CND_FEDERAL",
                "fields": {
                    "cnpj": {
                        "name": "cnpj",
                        "value": "12.345.678/0001-90",
                        "raw_value": "12.345.678/0001-90",
                        "confidence": 1.0,
                        "evidence": {
                            "text": "CNPJ: 12.345.678/0001-90",
                            "page": 1,
                            "confidence": 1.0,
                            "bounding_box": None,
                        },
                    },
                    "data_validade": {
                        "name": "data_validade",
                        "value": "2026-12-31",
                        "raw_value": "31/12/2026",
                        "confidence": 1.0,
                        "evidence": {
                            "text": "Valida ate: 31/12/2026",
                            "page": 1,
                            "confidence": 1.0,
                            "bounding_box": None,
                        },
                    },
                },
                "evidences": [
                    {
                        "text": "CERTIDAO NEGATIVA DE DEBITOS RELATIVOS AOS TRIBUTOS FEDERAIS",
                        "page": 1,
                        "confidence": 1.0,
                        "bounding_box": None,
                    },
                    {
                        "text": "CNPJ: 12.345.678/0001-90",
                        "page": 1,
                        "confidence": 1.0,
                        "bounding_box": None,
                    },
                ],
                "total_pages": 1,
                "tables": [],
                "full_text_preview": "REPUBLICA FEDERATIVA DO BRASIL - MINISTERIO DA FAZENDA...",
            },
            "error": None,
            "created_at": "2026-10-12T19:00:00Z",
            "updated_at": "2026-10-12T19:00:05Z",
        },
    },
    "em_processamento": {
        "summary": "Documento em processamento",
        "description": "Documento em fila ou em execucao na esteira IDP e OCR.",
        "value": {
            "document_id": "550e8400-e29b-41d4-a716-446655440000",
            "filename": "certidao_fgts_crf.pdf",
            "status": "PROCESSING",
            "progress": 0.5,
            "message": "Documento em processamento na esteira de extracao IDP e OCR.",
            "extraction": None,
            "error": None,
            "created_at": "2026-10-12T19:00:00Z",
            "updated_at": "2026-10-12T19:00:02Z",
        },
    },
    "falha": {
        "summary": "Falha no processamento",
        "description": "Detalhes estruturados do erro ocorrido durante a extracao.",
        "value": {
            "document_id": "550e8400-e29b-41d4-a716-446655440000",
            "filename": "arquivo_danificado.pdf",
            "status": "EXTRACTION_FAILED",
            "progress": 0.0,
            "message": "Falha durante o processamento documental.",
            "extraction": None,
            "error": {
                "code": "EXTRACTION_FAILED",
                "message": "Falha ao extrair conteudo do documento.",
                "details": {
                    "stage": "pdfplumber_parsing",
                    "error_class": "RuntimeError",
                },
                "timestamp": "2026-10-12T19:00:03Z",
            },
            "created_at": "2026-10-12T19:00:00Z",
            "updated_at": "2026-10-12T19:00:03Z",
        },
    },
}


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload de Documento PDF para Ingestao",
)
def upload_document(
    file: UploadFile = File(...),
    async_process: bool = Query(
        True,
        description=(
            "Despacha o processamento ao worker Celery (padrao) e retorna 'task_id'. "
            "Use false apenas para depuracao: executa a extracao dentro da requisicao. "
            "Indisponivel com ENVIRONMENT=production."
        ),
    ),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_write_access),
) -> DocumentUploadResponse:
    """
    Recebe um arquivo PDF, valida assinatura binaria (%PDF-), persiste no MinIO
    e despacha o processamento IDP ao worker via Celery (ou executa inline com
    async_process=false). O estado pode ser consultado em GET /documents/{id} ou
    GET /documents/tasks/{task_id}.
    """
    # O modo sincrono roda o OCR dentro da requisicao: so para depuracao, nunca em producao.
    if not async_process and settings.ENVIRONMENT == "production":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Processamento sincrono (async_process=false) indisponivel em producao.",
        )

    deadline_started = time.monotonic()
    deadline = deadline_started + settings.UPLOAD_TOTAL_TIMEOUT_SECONDS

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Apenas arquivos no formato PDF sao suportados pelo Conform.IA BNDES.",
        )
    # Validado antes de qualquer gravacao (disco, MinIO, banco).
    if len(file.filename) > MAX_FILENAME_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Nome do arquivo excede o limite de {MAX_FILENAME_LENGTH} caracteres.",
        )
    content_type = _normalize_upload_content_type(file.content_type)

    # Leitura limitada: nunca mais que MAX_FILE_SIZE + 1 bytes em memoria
    try:
        content = file.file.read(MAX_FILE_SIZE + 1)
    except Exception:
        logger.exception("Falha ao ler conteudo do upload")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nao foi possivel ler o arquivo enviado.",
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Arquivo excede o limite maximo de {MAX_FILE_SIZE // (1024 * 1024)}MB.",
        )

    if not _has_pdf_structure(content):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=INVALID_PDF_DETAIL,
        )

    # Contagem barata (sem renderizar) antes de disco, MinIO e fila. Se o PDF nao puder
    # ser contado, segue: o extrator tambem aplica o limite antes de qualquer OCR.
    total_pages = count_pdf_pages(content)
    if total_pages is not None and total_pages > settings.MAX_PDF_PAGES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=(
                f"Documento com {total_pages} paginas excede o limite de "
                f"{settings.MAX_PDF_PAGES} paginas."
            ),
        )

    # Chave do objeto e nome local geram-se no servidor: o nome do cliente nao entra no MinIO.
    doc_id = str(uuid.uuid4())
    object_name = f"{doc_id}.pdf"
    destination_path = os.path.join(UPLOAD_DIR, object_name)

    # Gravacao local para processamento imediato
    try:
        with open(destination_path, "wb") as buffer:
            buffer.write(content)
        file_size = len(content)
    except Exception:
        logger.exception("Falha ao gravar upload em disco (doc_id=%s)", doc_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Falha ao processar o upload.",
        )

    ingest_ms = (time.monotonic() - deadline_started) * 1000
    storage_started = time.monotonic()
    try:
        # Upload para o MinIO / S3: a unica copia duravel do original.
        try:
            storage_path = upload_operation_runner.run(
                lambda cancellation_event: storage_service.upload_file(
                    file_data=content,
                    object_name=object_name,
                    content_type=content_type,
                    cancellation_event=cancellation_event,
                ),
                deadline,
            )
        except Exception as storage_err:
            _log_upload_dependency_failure("minio", storage_err, deadline_started)
            # Timeout pode ocorrer depois da escrita concluida: a limpeza do eventual objeto
            # orfao roda em segundo plano para nao atrasar a resposta de erro.
            _discard_stored_object_in_background(object_name, doc_id)
            # A copia local e descartada (finally abaixo): sem o MinIO o documento ficaria
            # sem nenhum original, entao os dois modos recusam o upload.
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Servico temporariamente indisponivel. Tente novamente em instantes.",
            )

        storage_ms = (time.monotonic() - storage_started) * 1000
        if async_process:
            # O worker baixa o original do MinIO; a copia local ja nao e necessaria.
            discard_local_copy(destination_path, doc_id)

        # Criacao do registro no banco
        initial_status = (
            ProcessingStatus.PROCESSING.value if async_process else ProcessingStatus.PENDING.value
        )
        doc = Document(
            id=doc_id,
            filename=object_name,
            original_filename=file.filename,
            content_type=content_type,
            file_size=file_size,
            storage_path=storage_path,
            status=initial_status,
        )
        db.add(doc)
        # RF10: o hash fixa a identidade do arquivo e o executor real fica na trilha.
        file_sha256 = hashlib.sha256(content).hexdigest()
        actor_id = principal.user_id if isinstance(principal, Principal) else "API_UPLOAD"
        actor_role = principal.role if isinstance(principal, Principal) else None
        upload_details: Dict[str, Any] = {
            "sha256": file_sha256,
            "file_size": file_size,
            "content_type": doc.content_type,
        }
        if actor_role:
            upload_details["actor_role"] = actor_role
        db.add(
            AuditLog(
                entity_type="DOCUMENT",
                entity_id=doc_id,
                action="DOCUMENT_UPLOADED",
                performed_by=actor_id,
                details=upload_details,
            )
        )
        try:
            db.commit()
        except Exception:
            db.rollback()
            _discard_stored_object(object_name, doc_id)
            raise
        db.refresh(doc)

        task_id = None
        # Execucao do harness: so o modo assincrono e registrado (o sincrono e so depuracao).
        recorder = harness_events.HarnessRecorder(None)
        if async_process:
            recorder = harness_events.HarnessRecorder(harness_events.start_run(doc.id, "UPLOAD"))
            recorder.emit(
                "INGEST",
                "SUCCEEDED",
                duration_ms=ingest_ms,
                metrics={"bytes": file_size, "pages": total_pages},
            )
            recorder.emit(
                "STORE", "SUCCEEDED", duration_ms=storage_ms, metrics={"bytes": file_size}
            )
            queue_started = time.monotonic()
            try:
                # The worker does not guard EXTRACTION_FAILED; a publish may arrive after timeout.
                def dispatch_task(cancellation_event):
                    if cancellation_event.is_set():
                        raise UploadDependencyTimeout
                    return process_document_task.delay(doc.id, destination_path, object_name)

                recorder.emit("QUEUE", "STARTED")
                task_id = upload_operation_runner.run(dispatch_task, deadline).id
                recorder.emit(
                    "QUEUE", "SUCCEEDED", duration_ms=(time.monotonic() - queue_started) * 1000
                )
                recorder.set_task(task_id)
            except Exception as task_err:
                _log_upload_dependency_failure("redis", task_err, deadline_started)
                recorder.emit(
                    "QUEUE",
                    "FAILED",
                    message_code="QUEUE_UNAVAILABLE",
                    duration_ms=(time.monotonic() - queue_started) * 1000,
                )
                recorder.finish("EXTRACTION_FAILED")
                doc.status = "EXTRACTION_FAILED"
                doc.extracted_metadata = {"error": "Fila de processamento indisponivel."}
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Servico temporariamente indisponivel. Tente novamente em instantes.",
                )
        else:
            try:
                extractor = DocumentExtractor()
                extracted = extractor.extract(destination_path, document_id=doc.id)
                doc.extracted_text = extracted.get("full_text")
                doc_metadata = extracted.get("metadata") or {}

                # Processamento de entidades tipadas e evidencias ancoradas
                extraction_res = extract_fields_and_evidence(
                    text=doc.extracted_text or "",
                    pages=extracted.get("pages"),
                )
                doc_metadata["pages"] = extracted.get("pages", [])
                doc_metadata["extraction"] = extraction_res.model_dump()
                doc.extracted_metadata = doc_metadata
                doc.status = ProcessingStatus.COMPLETED.value
            except Exception as ex:
                # Detalhe tecnico so no log; metadados e respostas recebem mensagem publica.
                logger.exception("Falha na extracao sincrona (doc_id=%s)", doc.id)
                public_message = (
                    str(ex) if isinstance(ex, ExtractionError) else GENERIC_EXTRACTION_ERROR
                )
                doc.status = ProcessingStatus.EXTRACTION_FAILED.value
                doc.extracted_metadata = {
                    "error": public_message,
                    "error_detail": {
                        "code": ProcessingStatus.EXTRACTION_FAILED.value,
                        "message": public_message,
                        "details": {"stage": "idp_extraction", "error_class": type(ex).__name__},
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                }
            db.commit()
            db.refresh(doc)

        return DocumentUploadResponse(
            id=doc.id,
            task_id=task_id,
            filename=doc.original_filename,
            original_filename=doc.original_filename,
            status=ProcessingStatus(doc.status),
            file_size=doc.file_size,
            sha256=file_sha256,
            total_pages=total_pages or 0,
            created_at=doc.created_at,
        )
    finally:
        # Rede de seguranca: nenhuma saida (sucesso, 503, erro inesperado) deixa a copia
        # local em disco. No modo sincrono roda apos a extracao, com o arquivo ja fechado.
        discard_local_copy(destination_path, doc_id)


@router.get(
    "/tasks/{task_id}",
    summary="Consultar Estado de uma Tarefa de Processamento",
    dependencies=[Depends(require_read_access)],
)
def get_task_status(task_id: str):
    """
    Retorna o estado Celery da tarefa: PENDING, STARTED, RETRY, SUCCESS ou FAILURE.

    Atencao: o Celery nao diferencia um id inexistente de uma tarefa ainda na fila
    (ambos aparecem como PENDING). Use o task_id devolvido pelo upload.
    """
    try:
        result = AsyncResult(task_id, app=celery)
        state = result.state
        payload = {"task_id": task_id, "state": state}
        if state == "SUCCESS" and isinstance(result.result, dict):
            summary = result.result.get("compliance_summary") or {}
            payload["result"] = {
                "document_id": result.result.get("document_id"),
                "status": result.result.get("status"),
                "overall_status": summary.get("overall_status"),
                "compliance_score": summary.get("compliance_score"),
            }
        # O resultado traz a excecao do worker (ja registrada no log dele): nao repassar.
        elif state == "FAILURE":
            payload["error"] = "Falha no processamento do documento."
        elif state == "RETRY":
            payload["error"] = "Falha no processamento; nova tentativa agendada."
        return payload
    except Exception as exc:
        logger.error(f"Falha ao consultar backend de resultados: {str(exc)}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backend de resultados (Redis) indisponivel.",
        )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="Listar Documentos Ingeridos",
    dependencies=[Depends(require_read_access)],
)
def list_documents(
    skip: SkipParam = 0,
    limit: LimitParam = 50,
    filter_by: DocumentFilter = "ALL",
    search: Annotated[str, Query(max_length=255)] = "",
    order: DocumentOrder = "newest",
    active_document_id: Annotated[str | None, Query(max_length=36)] = None,
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """Filtra o acervo antes da paginação e inclui o estado atual da revisão humana."""
    return list_document_page(db, skip, limit, filter_by, search, order, active_document_id)


# RF14 (#151): as rotas /expiring ficam antes de /{document_id}, que capturaria "expiring".
ExpiryDaysParam = Query(
    None,
    ge=1,
    le=365,
    description="Antecedencia em dias (padrao: EXPIRY_ALERT_DAYS, inicialmente 30)",
)


def get_reference_date() -> date:
    """'Hoje' do calculo de vencimento (mesmo criterio do motor de regras); substituivel."""
    return business_date()


@router.get(
    "/expiring",
    response_model=ExpiringDocumentsResponse,
    summary="Listar Certidoes Proximas do Vencimento (RF14)",
    dependencies=[Depends(require_read_access)],
)
def list_expiring_documents(
    days: Optional[int] = ExpiryDaysParam,
    include_expired: bool = Query(True, description="Inclui certidoes ja vencidas"),
    active_only: bool = Query(False, description="Filtrar carteira ativa"),
    skip: SkipParam = 0,
    limit: LimitParam = 50,
    today: date = Depends(get_reference_date),
    db: Session = Depends(get_db),
) -> ExpiringDocumentsResponse:
    """
    Lista certidoes processadas cuja validade vence ate `days` dias a partir de hoje (e as ja
    vencidas, salvo `include_expired=false`), ordenadas pela validade mais proxima. Entram
    apenas as tipologias cujas regras do checklist exigem validade. Certidoes sem data de
    validade inequivoca nao sao listadas e sao contadas em `undetermined_count`.
    Consulta somente leitura: nao emite avisos.
    """
    window_days = days or settings.EXPIRY_ALERT_DAYS
    total, undetermined_count, items = expiry_service.list_expiring(
        db,
        today=today,
        days=window_days,
        include_expired=include_expired,
        active_only=active_only,
        skip=skip,
        limit=limit,
    )
    return ExpiringDocumentsResponse(
        reference_date=today,
        days=window_days,
        total=total,
        undetermined_count=undetermined_count,
        items=items,
    )


@router.post(
    "/expiring/alerts",
    response_model=ExpiryAlertsResponse,
    response_model_exclude_none=True,
    summary="Emitir avisos locais ou enfileirar alertas SMTP (RF14)",
)
def emit_expiring_alerts(
    days: Optional[int] = ExpiryDaysParam,
    active_only: bool = Query(False, description="Restringir avisos locais a carteira ativa"),
    today: date = Depends(get_reference_date),
    db: Session = Depends(get_db),
    principal: Principal = Depends(require_write_access),
) -> ExpiryAlertsResponse:
    """
    No canal local, registra avisos no log. Em SMTP, reserva os avisos da carteira ativa para
    despacho apos o commit. A resposta distingue reservas de avisos emitidos localmente.
    A chave documento, validade, estagio e destino evita duplicacao entre chamadas concorrentes.
    """
    window_days = days or settings.EXPIRY_ALERT_DAYS
    emitted, already_emitted = expiry_service.emit_expiry_alerts(
        db,
        LogExpiryNotifier() if settings.EXPIRY_CHANNEL == "log" else None,
        active_only=active_only,
        today=today,
        days=window_days,
        performed_by=principal.user_id,
        actor_role=principal.role,
    )
    db.commit()
    return ExpiryAlertsResponse(
        reference_date=today,
        days=window_days,
        emitted=emitted if settings.EXPIRY_CHANNEL == "log" else 0,
        queued=emitted if settings.EXPIRY_CHANNEL == "smtp" else None,
        already_emitted=already_emitted,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentDetailResponse,
    summary="Obter Detalhes do Documento e Texto Extraido",
    dependencies=[Depends(require_read_access)],
)
def get_document(document_id: str, db: Session = Depends(get_db)) -> DocumentDetailResponse:
    """Retorna dados detalhados do documento pelo identificador unico."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento nao encontrado.",
        )
    return DocumentDetailResponse(
        id=doc.id,
        original_filename=doc.original_filename,
        status=ProcessingStatus(doc.status),
        file_size=doc.file_size,
        created_at=doc.created_at,
        metadata=doc.extracted_metadata,
        extracted_text_preview=((doc.extracted_text[:1000] + "...") if doc.extracted_text else ""),
    )


@router.get(
    "/{document_id}/processing",
    response_model=ProcessingStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Consultar Estado Atual e Resultado da Extracao",
    dependencies=[Depends(require_read_access)],
    description=(
        "Consulta o estado atual do processamento e o resultado detalhado da extracao IDP "
        "para um documento especifico atraves de seu identificador unico (UUID). "
        "Retorna o payload completo com evidencias para processamentos concluidos, "
        "indicador de progresso para documentos em processamento, "
        "ou estrutura de erro detalhada em casos de falha."
    ),
    responses={
        200: {
            "description": "Estado e resultado da extracao retornados com sucesso.",
            "content": {
                "application/json": {
                    "examples": PROCESSING_EXAMPLES,
                }
            },
        },
        404: {
            "description": "Documento nao encontrado.",
            "model": HTTPErrorResponse,
        },
    },
)
@router.get(
    "/{document_id}/status",
    response_model=ProcessingStatusResponse,
    include_in_schema=False,
    dependencies=[Depends(require_read_access)],
)
@router.get(
    "/{document_id}/extraction",
    response_model=ProcessingStatusResponse,
    include_in_schema=False,
    dependencies=[Depends(require_read_access)],
)
def get_document_processing_status(
    document_id: str, db: Session = Depends(get_db)
) -> ProcessingStatusResponse:
    """
    Retorna o estado atual e o resultado da extracao por identificador unico.
    """
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento nao encontrado.",
        )
    return build_processing_status_response(doc)


def _extract_object_name(storage_path: str) -> str:
    if storage_path.startswith("s3://"):
        _, _, object_name = storage_path.removeprefix("s3://").partition("/")
        return object_name
    return storage_path


@router.get(
    "/{document_id}/file",
    status_code=status.HTTP_200_OK,
    summary="Visualizar Arquivo PDF Original",
    dependencies=[Depends(require_read_access)],
    description=(
        "Retorna o arquivo PDF original armazenado no MinIO para visualizacao "
        "inline lado a lado com o laudo de conformidade."
    ),
    responses={
        200: {
            "description": "Arquivo PDF retornado com sucesso.",
            "content": {"application/pdf": {}},
        },
        404: {
            "description": "Documento ou arquivo nao encontrado.",
            "model": HTTPErrorResponse,
        },
        503: {
            "description": "Armazenamento de objetos indisponivel.",
            "model": HTTPErrorResponse,
        },
    },
)
def get_document_file(document_id: str, db: Session = Depends(get_db)) -> Response:
    """Retorna os bytes do PDF original armazenado no MinIO para exibicao inline."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento nao encontrado.",
        )

    object_name = _extract_object_name(doc.storage_path)
    if not object_name:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Arquivo PDF nao encontrado no armazenamento.",
        )

    try:
        pdf_bytes = storage_service.get_file_bytes(object_name)
    except Exception as exc:
        logger.warning(
            "Falha ao recuperar PDF do MinIO: failure_type=%s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Nao foi possivel recuperar o arquivo PDF no momento.",
        ) from exc

    filename = (doc.original_filename or "documento.pdf").replace("\\", "/").rsplit("/", 1)[-1]
    encoded_name = quote(filename, safe="")
    disposition = (
        f'inline; filename="{filename}"'
        if encoded_name == filename
        else f"inline; filename*=UTF-8''{encoded_name}"
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": disposition,
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
