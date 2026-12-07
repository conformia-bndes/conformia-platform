"""Celery application configuration and task queue definition."""

from datetime import datetime, timezone
import logging
import os
from time import perf_counter
from pathlib import Path
from typing import Optional, Tuple
from celery import Celery
from celery.exceptions import MaxRetriesExceededError, SoftTimeLimitExceeded
from app.core.config import settings

logger = logging.getLogger(__name__)

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/tmp/conformia_uploads")
FINAL_DOCUMENT_STATUSES = ("COMPLETED", "EXTRACTION_FAILED")


def _get_upload_root() -> Path:
    """Retorna o diretorio base de uploads normalizado."""
    return Path(os.path.abspath(os.getenv("UPLOAD_DIR", UPLOAD_DIR))).resolve()


def _validate_document_id(document_id: str) -> str:
    """Garante que document_id e um identificador simples sem separadores ou traversal."""
    if (
        not isinstance(document_id, str)
        or not document_id.strip()
        or ".." in document_id
        or "/" in document_id
        or "\\" in document_id
        or os.path.basename(document_id) != document_id
    ):
        raise ValueError(f"document_id invalido para processamento: {document_id!r}")
    return document_id


def _belongs_to_document(filename: str, document_id: str) -> bool:
    """Nome gerado pelo upload: '<document_id>_<nome>' (ou '<document_id>.pdf')."""
    return filename.startswith(f"{document_id}_") or filename == f"{document_id}.pdf"


def _validate_and_resolve_task_paths(
    document_id: str,
    file_path: Optional[str] = None,
    doc_filename: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Valida e deriva (file_path, object_name) dentro de UPLOAD_DIR a partir de document_id.

    - Rejeita qualquer file_path com '..' ou que resolva fora de UPLOAD_DIR.
    - Rejeita nomes de arquivo que nao pertencam ao document_id informado.
    - Deriva object_name exclusivamente do registro do documento (ou do nome validado),
      nunca confiando no argumento object_name vindo do broker.
    """
    safe_doc_id = _validate_document_id(document_id)
    upload_root = _get_upload_root()

    derived_name: Optional[str] = None
    if doc_filename:
        base_doc_name = os.path.basename(doc_filename)
        if (
            base_doc_name != doc_filename
            or ".." in base_doc_name
            or not _belongs_to_document(base_doc_name, safe_doc_id)
        ):
            raise ValueError(
                f"Nome de arquivo do documento invalido para {safe_doc_id}: {doc_filename!r}"
            )
        derived_name = base_doc_name

    if file_path is not None:
        raw_path = str(file_path).strip()
        if not raw_path or ".." in Path(raw_path).parts:
            raise ValueError(f"file_path invalido ou fora de UPLOAD_DIR: {file_path!r}")
        if os.path.isabs(raw_path) or raw_path.startswith(("/", "\\")):
            candidate = Path(os.path.abspath(raw_path)).resolve()
        else:
            candidate = (upload_root / raw_path).resolve()

        if candidate == upload_root or candidate.parent != upload_root:
            raise ValueError(f"file_path fora de UPLOAD_DIR rejeitado: {file_path!r}")
        if not _belongs_to_document(candidate.name, safe_doc_id):
            raise ValueError(
                f"file_path ({candidate.name!r}) nao corresponde ao document_id ({safe_doc_id!r})"
            )
        if derived_name is None:
            derived_name = candidate.name
    else:
        if derived_name is None:
            derived_name = f"{safe_doc_id}.pdf"
        candidate = (upload_root / derived_name).resolve()
        if candidate.parent != upload_root:
            raise ValueError(f"Caminho derivado fora de UPLOAD_DIR: {candidate}")

    # Se o documento existe no banco, o caminho local e o object_name seguem o nome derivado.
    safe_target = (upload_root / derived_name).resolve()
    if safe_target.parent != upload_root:
        raise ValueError(f"Caminho final fora de UPLOAD_DIR: {safe_target}")

    return str(safe_target), derived_name


celery = Celery(
    "conformia_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.services.portfolio_tasks"],
)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="America/Sao_Paulo",
    enable_utc=True,
    beat_schedule={
        "portfolio-revalidations": {"task": "portfolio.revalidate", "schedule": 60.0},
        "portfolio-expiry": {"task": "portfolio.expiry", "schedule": 900.0},
        "portfolio-deliveries": {"task": "portfolio.deliver", "schedule": 60.0},
    },
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Soft limit avisa a tarefa para falhar com EXTRACTION_FAILED antes do corte duro.
    task_soft_time_limit=settings.CELERY_SOFT_TIME_LIMIT_SECONDS,
    task_time_limit=settings.CELERY_HARD_TIME_LIMIT_SECONDS,  # rede de seguranca
    worker_concurrency=settings.CELERY_CONCURRENCY,
    # Com o Redis fora do ar, o publicador reconectava indefinidamente e o upload travava por
    # minutos. Falhar rapido deixa a API responder 503; o worker continua reconectando ao
    # broker por conta propria.
    broker_connection_timeout=2,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"socket_connect_timeout": 2},
    # O backend de resultados (tambem Redis) tem politica de reconexao propria.
    redis_socket_connect_timeout=2,
    redis_socket_timeout=5,
    result_backend_always_retry=False,
    result_backend_transport_options={
        "retry_policy": {"max_retries": 1, "interval_start": 0, "interval_step": 0.2}
    },
    task_publish_retry=True,
    task_publish_retry_policy={
        "max_retries": 1,
        "interval_start": 0,
        "interval_step": 0.2,
        "interval_max": 0.5,
    },
)


def _record_extraction_failure(db, document_id: str, exc: Exception) -> Tuple[str, str]:
    """Registra falha definitiva no documento sem expor detalhes internos."""
    from app.db.models.document import Document
    from app.idp.extractor import ExtractionError, GENERIC_EXTRACTION_ERROR

    public_message = str(exc) if isinstance(exc, ExtractionError) else GENERIC_EXTRACTION_ERROR
    error_code = exc.code if isinstance(exc, ExtractionError) else "EXTRACTION_FAILED"
    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc:
        doc.status = "EXTRACTION_FAILED"
        doc.extracted_metadata = {
            "error": public_message,
            "error_detail": {
                "code": error_code,
                "message": public_message,
                "details": {
                    "stage": "celery_worker_idp",
                    "error_class": type(exc).__name__,
                },
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        }
        db.commit()
    return error_code, public_message


@celery.task(
    bind=True,
    name="app.idp.tasks.process_document",
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=3,
)
def process_document_task(
    self, document_id: str, file_path: Optional[str] = None, object_name: Optional[str] = None
):
    """
    Tarefa assincrona para extracao IDP e verificacao de conformidade documental.

    Por seguranca (Issue #164), `file_path` e validado/derivado de `document_id` estritamente
    dentro de `UPLOAD_DIR`, e `object_name` recebido pelo broker nao e confiado (derivado do
    registro persistido do documento).
    """
    # Valida os argumentos antes de qualquer acesso a disco ou storage externo.
    _validate_and_resolve_task_paths(document_id, file_path)
    logger.info("Iniciando processamento IDP do documento doc_id=%s", document_id)
    from app.db.session import SessionLocal
    from app.db.models.document import Document
    from app.idp.extractor import DocumentExtractor, ExtractionError, GENERIC_EXTRACTION_ERROR
    from app.services.compliance_service import evaluate_and_persist
    from app.services.review_service import ReviewConflict
    from app.core.storage import discard_local_copy, storage_service

    # Estouro de tempo nao e reexecutado: repetir o mesmo documento estouraria de novo.
    deterministic_errors = (
        ExtractionError,
        ValueError,
        FileNotFoundError,
        ReviewConflict,
        SoftTimeLimitExceeded,
    )
    db = SessionLocal()
    safe_file_path: Optional[str] = None
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            logger.error(f"Documento {document_id} nao encontrado no banco de dados.")
            return {"error": "Document not found"}

        if doc.status in FINAL_DOCUMENT_STATUSES:
            logger.info(
                "Documento ja em estado final (%s); tarefa ignorada (doc_id=%s).",
                doc.status,
                document_id,
            )
            return {
                "document_id": document_id,
                "status": doc.status,
                "skipped": True,
            }

        safe_file_path, safe_object_name = _validate_and_resolve_task_paths(
            document_id, file_path, doc_filename=doc.filename
        )

        doc.status = "PROCESSING"
        doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()

        processing_started = perf_counter()
        # Baixar do MinIO se nao existir localmente (usando apenas object_name e caminho derivados)
        if not os.path.exists(safe_file_path) and safe_object_name:
            os.makedirs(os.path.dirname(safe_file_path), exist_ok=True)
            storage_service.download_file(safe_object_name, safe_file_path)

        extractor = DocumentExtractor()
        extracted_data = extractor.extract(safe_file_path, document_id=document_id)
        doc.extracted_text = extracted_data.get("full_text")
        doc_metadata = extracted_data.get("metadata") or {}

        from app.idp.parser import extract_fields_and_evidence

        extraction_result = extract_fields_and_evidence(
            text=doc.extracted_text or "",
            pages=extracted_data.get("pages"),
        )
        doc_metadata["pages"] = extracted_data.get("pages", [])
        doc_metadata["extraction"] = extraction_result.model_dump()
        doc.extracted_metadata = doc_metadata

        # Laudo, auditoria e status COMPLETED sao gravados no mesmo commit.
        compliance_results, _ = evaluate_and_persist(
            db, doc, performed_by="CELERY_WORKER", processing_started=processing_started
        )

        doc.status = "COMPLETED"
        db.commit()

        logger.info(
            f"Processamento concluido para {document_id}. "
            f"Status: {compliance_results.get('overall_status')}"
        )
        return {
            "document_id": document_id,
            "status": "COMPLETED",
            "compliance_summary": compliance_results,
        }
    except Exception as exc:
        db.rollback()
        logger.error(f"Erro ao processar documento {document_id}: {str(exc)}", exc_info=True)
        is_deterministic = isinstance(exc, deterministic_errors)
        retries = int(getattr(getattr(self, "request", None), "retries", 0) or 0)
        max_retries = int(getattr(self, "max_retries", 3) or 0)

        if is_deterministic or retries >= max_retries:
            try:
                error_code, public_message = _record_extraction_failure(db, document_id, exc)
            except Exception:
                logger.exception(f"Falha ao registrar EXTRACTION_FAILED para {document_id}")
                error_code, public_message = "EXTRACTION_FAILED", GENERIC_EXTRACTION_ERROR
            return {
                "document_id": document_id,
                "status": "EXTRACTION_FAILED",
                "error_code": error_code,
                "error": public_message,
            }

        # Falha transitoria com tentativas restantes: mantem PROCESSING para nao ser
        # bloqueada pelo guard de status final quando o retry executar.
        try:
            doc = db.query(Document).filter(Document.id == document_id).first()
            if doc and doc.status not in FINAL_DOCUMENT_STATUSES:
                doc.status = "PROCESSING"
                doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                db.commit()
        except Exception:
            logger.exception(f"Falha ao manter status PROCESSING antes do retry para {document_id}")

        try:
            self.retry(exc=exc, countdown=10, max_retries=max_retries)
        except MaxRetriesExceededError:
            try:
                error_code, public_message = _record_extraction_failure(db, document_id, exc)
            except Exception:
                logger.exception(f"Falha ao registrar EXTRACTION_FAILED para {document_id}")
                error_code, public_message = "EXTRACTION_FAILED", GENERIC_EXTRACTION_ERROR
            return {
                "document_id": document_id,
                "status": "EXTRACTION_FAILED",
                "error_code": error_code,
                "error": public_message,
            }
    finally:
        if safe_file_path:
            discard_local_copy(safe_file_path, document_id)
        db.close()
