"""Celery application configuration and task queue definition."""

import logging
import math
import os
import time
from time import perf_counter
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple
from celery import Celery
from celery.exceptions import MaxRetriesExceededError, SoftTimeLimitExceeded
from sqlalchemy.orm import Session
from app.core.config import settings

logger = logging.getLogger(__name__)

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/tmp/conformia_uploads")
FINAL_DOCUMENT_STATUSES = ("COMPLETED", "EXTRACTION_FAILED")
# Relogio de parede do prazo de avaliacao: sobrevive a retries e a outros processos do worker.
MAX_FUTURE_SKEW_SECONDS = 60.0


class EvaluationDeadlineExceeded(RuntimeError):
    """O prazo de avaliacao do documento acabou antes de nova tentativa (sem reexecutar LLM)."""

    code = "EXTRACTION_TIMEOUT"


class PersistenceFailure(RuntimeError):
    """Falha ao gravar o laudo: terminal, nunca reexecuta a avaliacao (LLM)."""

    code = "EXTRACTION_FAILED"


def _resolve_evaluation_start(value: Optional[float], now: float) -> float:
    """Inicio (epoch) do prazo de avaliacao: ausente = agora; valor do broker e validado."""
    if value is None:
        return now
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value > now + MAX_FUTURE_SKEW_SECONDS
    ):
        raise ValueError("evaluation_started_at invalido para o prazo de avaliacao.")
    return float(value)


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
        "documents-reconcile-stale-processing": {
            "task": "documents.reconcile_stale_processing",
            "schedule": 60.0,
        },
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


def _record_extraction_failure(
    session_factory: Callable[[], Session],
    document_id: str,
    attempt: Optional[int],
    exc: Exception,
) -> Tuple[str, str]:
    """
    Registra falha definitiva sem expor detalhes internos. A gravacao so ocorre se a tentativa
    ainda for a vigente: uma falha tardia nao sobrescreve um estado ja gravado pelo watchdog.
    """
    from datetime import datetime, timezone

    from app.idp.extractor import ExtractionError, GENERIC_EXTRACTION_ERROR
    from app.services.processing_lifecycle import mark_extraction_failed

    has_public_message = isinstance(exc, (ExtractionError, EvaluationDeadlineExceeded))
    public_message = str(exc) if has_public_message else GENERIC_EXTRACTION_ERROR
    error_code = _extraction_code(exc)
    failure_metadata = {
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
    with session_factory() as db:
        recorded = mark_extraction_failed(db, document_id, attempt, failure_metadata)
    if not recorded:
        logger.warning(
            "Falha de %s nao gravada: a tentativa nao e mais vigente (doc_id=%s).",
            type(exc).__name__,
            document_id,
        )
    return error_code, public_message


def _record_failure_or_generic(
    session_factory: Callable[[], Session],
    document_id: str,
    attempt: Optional[int],
    exc: Exception,
) -> Tuple[str, str]:
    from app.idp.extractor import GENERIC_EXTRACTION_ERROR

    try:
        return _record_extraction_failure(session_factory, document_id, attempt, exc)
    except Exception:
        logger.exception(f"Falha ao registrar EXTRACTION_FAILED para {document_id}")
        return "EXTRACTION_FAILED", GENERIC_EXTRACTION_ERROR


def _task_id(task: Any) -> Optional[str]:
    return getattr(getattr(task, "request", None), "id", None)


def _elapsed_ms(started: float) -> float:
    return (perf_counter() - started) * 1000


def _extraction_code(exc: Exception) -> str:
    from app.idp.extractor import ExtractionError

    if isinstance(exc, (ExtractionError, EvaluationDeadlineExceeded, PersistenceFailure)):
        return exc.code
    return "EXTRACTION_FAILED"


def _record_ocr_stage(recorder: Any, extracted: Dict[str, Any]) -> None:
    """Estagio OCR: SKIPPED quando nenhuma pagina precisou de OCR; senao, contagens reais."""
    pages = extracted.get("pages") or []
    attempted = sum(1 for page in pages if page.get("ocr_attempted"))
    if attempted == 0:
        recorder.emit("OCR", "SKIPPED", message_code="OCR_NOT_NEEDED")
        return
    scanned = sum(1 for page in pages if page.get("is_scanned"))
    failed = sum(1 for page in pages if (page.get("error") or {}).get("code") == "OCR_FAILED")
    succeeded = scanned > 0 or failed == 0
    recorder.emit(
        "OCR",
        "SUCCEEDED" if succeeded else "FAILED",
        message_code=None if succeeded else "OCR_FAILED",
        duration_ms=extracted.get("ocr_duration_ms"),
        metrics={
            "ocr_attempted_pages": attempted,
            "ocr_pages": scanned,
            "ocr_failed_pages": failed,
        },
    )


def _classification_metrics(document_type: Optional[str]) -> Dict[str, Any]:
    if document_type:
        return {"identified": True, "document_type": document_type}
    return {"identified": False}


@celery.task(
    bind=True,
    name="app.idp.tasks.process_document",
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=3,
)
def process_document_task(
    self,
    document_id: str,
    file_path: Optional[str] = None,
    object_name: Optional[str] = None,
    evaluation_started_at: Optional[float] = None,
):
    """
    Tarefa assincrona para extracao IDP e verificacao de conformidade documental.

    Por seguranca (Issue #164), `file_path` e validado/derivado de `document_id` estritamente
    dentro de `UPLOAD_DIR`, e `object_name` recebido pelo broker nao e confiado (derivado do
    registro persistido do documento).

    Cada tentativa com documento reivindicado vira uma execucao do harness; a execucao
    termina com o estado desta tentativa (COMPLETED, EXTRACTION_FAILED ou FAILED).
    """
    # Valida os argumentos antes de qualquer acesso a disco ou storage externo.
    _validate_and_resolve_task_paths(document_id, file_path)
    # Prazo absoluto do documento: o inicio da avaliacao original atravessa os retries.
    evaluation_epoch = _resolve_evaluation_start(evaluation_started_at, time.time())
    task_started = time.monotonic() - max(0.0, time.time() - evaluation_epoch)
    logger.info("Iniciando processamento IDP do documento doc_id=%s", document_id)
    from app.db.session import SessionLocal
    from app.ai.llm_client import EvaluationBudget
    from app.idp.extractor import DocumentExtractor, ExtractionError
    from app.idp.parser import extract_fields_and_evidence
    from app.services import harness_events
    from app.services import processing_lifecycle as lifecycle
    from app.services.compliance_service import evaluation_input, run_evaluation
    from app.services.review_service import ReviewConflict
    from app.core.storage import discard_local_copy, storage_service

    # Estouro de tempo nao e reexecutado: repetir o mesmo documento estouraria de novo.
    deterministic_errors = (
        ExtractionError,
        ValueError,
        FileNotFoundError,
        ReviewConflict,
        SoftTimeLimitExceeded,
        EvaluationDeadlineExceeded,
        PersistenceFailure,
    )
    safe_file_path: Optional[str] = None
    attempt: Optional[int] = None
    celery_attempt = int(getattr(getattr(self, "request", None), "retries", 0) or 0) + 1
    recorder = harness_events.HarnessRecorder(None)
    # Fases em transacoes curtas: nenhuma sessao fica aberta durante a avaliacao (LLM).
    try:
        with SessionLocal() as db:
            claim = lifecycle.claim_for_processing(db, document_id)
        if claim.status is None:
            logger.error(f"Documento {document_id} nao encontrado no banco de dados.")
            return {"error": "Document not found"}
        if not claim.claimed:
            logger.info(
                "Documento ja em estado final (%s); tarefa ignorada (doc_id=%s).",
                claim.status,
                document_id,
            )
            return {
                "document_id": document_id,
                "status": claim.status,
                "skipped": True,
            }
        attempt = claim.attempt
        recorder = harness_events.HarnessRecorder(
            harness_events.find_or_start_worker_run(document_id, _task_id(self), celery_attempt),
            attempt=celery_attempt,
        )
        # Nova tentativa depois do prazo: falha definitiva antes de qualquer chamada LLM.
        is_retry_with_deadline = evaluation_started_at is not None
        if is_retry_with_deadline and (
            time.time() - evaluation_epoch >= settings.LLM_EVALUATION_BUDGET_SECONDS
        ):
            raise EvaluationDeadlineExceeded(
                "Prazo de avaliacao do documento esgotado antes de nova tentativa."
            )

        safe_file_path, safe_object_name = _validate_and_resolve_task_paths(
            document_id, file_path, doc_filename=claim.filename
        )

        processing_started = perf_counter()
        # Baixar do MinIO se nao existir localmente (usando apenas object_name e caminho derivados)
        if not os.path.exists(safe_file_path) and safe_object_name:
            os.makedirs(os.path.dirname(safe_file_path), exist_ok=True)
            storage_service.download_file(safe_object_name, safe_file_path)

        extractor = DocumentExtractor()
        extract_started = perf_counter()
        try:
            extracted_data = extractor.extract(safe_file_path, document_id=document_id)
        except Exception as exc:
            recorder.emit(
                "EXTRACT",
                "FAILED",
                message_code=_extraction_code(exc),
                duration_ms=_elapsed_ms(extract_started),
            )
            raise
        recorder.emit(
            "EXTRACT",
            "SUCCEEDED",
            duration_ms=_elapsed_ms(extract_started),
            metrics={"pages": len(extracted_data.get("pages") or [])},
        )
        _record_ocr_stage(recorder, extracted_data)
        extracted_text = extracted_data.get("full_text")
        doc_metadata = extracted_data.get("metadata") or {}
        extraction_result = extract_fields_and_evidence(
            text=extracted_text or "",
            pages=extracted_data.get("pages"),
        )
        doc_metadata["pages"] = extracted_data.get("pages", [])
        doc_metadata["extraction"] = extraction_result.model_dump()
        with SessionLocal() as db:
            lifecycle.store_extraction(db, document_id, attempt, extracted_text, doc_metadata)

        data = evaluation_input(extracted_text, doc_metadata)
        if data.document_type:
            recorder.emit(
                "CLASSIFY",
                "SUCCEEDED",
                metrics=_classification_metrics(data.document_type),
            )
        else:
            recorder.emit(
                "CLASSIFY",
                "FAILED",
                message_code="TYPE_NOT_IDENTIFIED",
                metrics=_classification_metrics(None),
            )
        budget = EvaluationBudget(
            settings.LLM_EVALUATION_BUDGET_SECONDS,
            started_at=task_started,
            observer=recorder,
        )

        def record_rule_activity() -> None:
            with SessionLocal() as db:
                lifecycle.record_activity(db, document_id, attempt)

        evaluation = run_evaluation(
            data,
            budget=budget,
            on_rule_evaluated=record_rule_activity,
        )
        with SessionLocal() as db:
            try:
                lifecycle.commit_evaluation(
                    db,
                    document_id,
                    attempt,
                    evaluation,
                    data.document_type,
                    performed_by="CELERY_WORKER",
                    processing_started=processing_started,
                )
            except Exception as exc:
                conflict = isinstance(exc, (lifecycle.StaleAttemptError, ReviewConflict))
                recorder.emit(
                    "PERSIST",
                    "FAILED",
                    message_code="PERSIST_CONFLICT" if conflict else "PERSIST_ERROR",
                )
                recorder.finish("FAILED")
                if conflict:
                    raise
                # Falha de gravacao e terminal: a avaliacao (LLM) nao e refeita por retry.
                raise PersistenceFailure("Falha ao gravar o laudo do documento.") from exc
        # PERSIST so e emitido depois do commit de negocio que grava o laudo.
        recorder.emit("PERSIST", "SUCCEEDED")
        recorder.finish("COMPLETED")

        logger.info(
            f"Processamento concluido para {document_id}. "
            f"Status: {evaluation.get('overall_status')}"
        )
        return {
            "document_id": document_id,
            "status": "COMPLETED",
            "compliance_summary": evaluation,
        }
    except lifecycle.StaleAttemptError as exc:
        # Outra execucao ou o watchdog assumiu o documento: nada e gravado por esta tentativa.
        logger.warning("Tentativa obsoleta ignorada (doc_id=%s): %s", document_id, exc)
        recorder.finish("FAILED")
        return {"document_id": document_id, "status": "SUPERSEDED", "skipped": True}
    except Exception as exc:
        logger.error(f"Erro ao processar documento {document_id}: {str(exc)}", exc_info=True)
        is_deterministic = isinstance(exc, deterministic_errors)
        retries = int(getattr(getattr(self, "request", None), "retries", 0) or 0)
        max_retries = int(getattr(self, "max_retries", 3) or 0)

        if is_deterministic or retries >= max_retries:
            error_code, public_message = _record_failure_or_generic(
                SessionLocal, document_id, attempt, exc
            )
            recorder.finish("EXTRACTION_FAILED")
            return {
                "document_id": document_id,
                "status": "EXTRACTION_FAILED",
                "error_code": error_code,
                "error": public_message,
            }

        # Falha transitoria com tentativas restantes: o documento segue em PROCESSING e a
        # nova execucao abre outra tentativa (claim) ao comecar.
        recorder.finish("FAILED")
        try:
            self.retry(
                args=(document_id, file_path, object_name),
                kwargs={"evaluation_started_at": evaluation_epoch},
                exc=exc,
                countdown=10,
                max_retries=max_retries,
            )
        except MaxRetriesExceededError:
            error_code, public_message = _record_failure_or_generic(
                SessionLocal, document_id, attempt, exc
            )
            return {
                "document_id": document_id,
                "status": "EXTRACTION_FAILED",
                "error_code": error_code,
                "error": public_message,
            }
    finally:
        if safe_file_path:
            discard_local_copy(safe_file_path, document_id)


@celery.task(name="documents.reconcile_stale_processing")
def reconcile_stale_processing_task() -> int:
    """Watchdog: encerra documentos presos em PROCESSING sem atividade pelo prazo configurado."""
    from app.db.session import SessionLocal
    from app.services.document_recovery import reconcile_stale_processing

    recovered = reconcile_stale_processing(SessionLocal)
    if recovered:
        logger.warning("Watchdog encerrou %s documento(s) presos em PROCESSING.", recovered)
    return recovered
