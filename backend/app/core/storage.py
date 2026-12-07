"""Object storage client wrapper for MinIO / S3 compatible storage."""

import io
import logging
import os
import threading
from typing import Optional

import urllib3
from minio import Minio
from app.core.config import settings

logger = logging.getLogger(__name__)


class UploadCancelled(Exception):
    """Raised when an upload is cancelled before the object write starts."""


# Timeouts e tentativas curtos: com o MinIO fora do ar, a politica padrao de reintentos do
# cliente prende a requisicao (e o healthcheck) por dezenas de segundos. Falhar rapido deixa a
# API responder 503 e o orquestrador decidir.
OPERATION_TIMEOUT = urllib3.Timeout(connect=2.0, read=15.0)
OPERATION_RETRIES = urllib3.Retry(
    total=2, backoff_factor=0.2, status_forcelist=(500, 502, 503, 504)
)
PING_TIMEOUT = urllib3.Timeout(connect=1.0, read=2.0)


class StorageService:
    """Manages document storage with MinIO S3-compatible backend."""

    def __init__(self):
        self.endpoint = settings.MINIO_ENDPOINT
        self.access_key = settings.MINIO_ROOT_USER
        self.secret_key = settings.MINIO_ROOT_PASSWORD
        self.bucket_name = settings.MINIO_BUCKET_NAME
        self.secure = settings.MINIO_USE_SSL
        self._client: Optional[Minio] = None
        self._ping_client: Optional[Minio] = None
        self._cleanup_client: Optional[Minio] = None
        self._bucket_ready = False

    def _build_client(self, timeout: urllib3.Timeout, retries) -> Minio:
        return Minio(
            endpoint=self.endpoint,
            access_key=self.access_key,
            secret_key=self.secret_key,
            secure=self.secure,
            http_client=urllib3.PoolManager(timeout=timeout, retries=retries),
        )

    @property
    def client(self) -> Minio:
        return self._get_client()

    def _get_client(self, cancellation_event: Optional[threading.Event] = None) -> Minio:
        if self._client is None:
            self._client = self._build_client(OPERATION_TIMEOUT, OPERATION_RETRIES)
        if not self._bucket_ready:
            self._ensure_bucket(cancellation_event)
        return self._client

    def _ensure_bucket(self, cancellation_event: Optional[threading.Event] = None) -> None:
        """Verifica se o bucket existe; cria se necessario.

        So marca o bucket como pronto apos sucesso, para tentar de novo caso o MinIO
        ainda estivesse subindo na primeira chamada.
        """
        try:
            bucket_exists = self._client.bucket_exists(self.bucket_name)
            self._raise_if_upload_cancelled(cancellation_event)
            if not bucket_exists:
                self._client.make_bucket(self.bucket_name)
                logger.info("Bucket MinIO criado com sucesso.")
            self._raise_if_upload_cancelled(cancellation_event)
            self._bucket_ready = True
        except UploadCancelled:
            raise
        except Exception as exc:
            logger.warning(
                "Nao foi possivel verificar/criar bucket MinIO: failure_type=%s",
                type(exc).__name__,
            )

    @staticmethod
    def _raise_if_upload_cancelled(
        cancellation_event: Optional[threading.Event],
    ) -> None:
        if cancellation_event is not None and cancellation_event.is_set():
            raise UploadCancelled

    def ping(self) -> bool:
        """Retorna True se o MinIO responde e o bucket esta disponivel."""
        try:
            # Cliente proprio, sem reintentos e com timeout curto: o healthcheck nao pode travar.
            if self._ping_client is None:
                self._ping_client = self._build_client(PING_TIMEOUT, False)
            if not self._ping_client.bucket_exists(self.bucket_name):
                # MinIO novo: o bucket so existe depois da primeira criacao.
                self._ping_client.make_bucket(self.bucket_name)
                logger.info(f"Bucket MinIO '{self.bucket_name}' criado com sucesso.")
            self._bucket_ready = True
            return True
        except Exception as exc:
            logger.warning(f"MinIO indisponivel: {str(exc)}")
            return False

    def upload_file(
        self,
        file_data: bytes,
        object_name: str,
        content_type: str = "application/pdf",
        cancellation_event: Optional[threading.Event] = None,
    ) -> str:
        """Faz upload de arquivo para o MinIO e retorna o storage_path."""
        data_stream = io.BytesIO(file_data)
        client = self._get_client(cancellation_event)
        self._raise_if_upload_cancelled(cancellation_event)
        client.put_object(
            bucket_name=self.bucket_name,
            object_name=object_name,
            data=data_stream,
            length=len(file_data),
            content_type=content_type,
        )
        storage_path = f"s3://{self.bucket_name}/{object_name}"
        logger.info("Arquivo enviado ao MinIO.")
        return storage_path

    def delete_file(self, object_name: str) -> None:
        """
        Remove um objeto usado na compensacao de upload. Usa timeout curto e sem reintentos,
        para que a limpeza nao prolongue a resposta de erro. Excecoes sao propagadas ao chamador.
        """
        if self._cleanup_client is None:
            self._cleanup_client = self._build_client(PING_TIMEOUT, False)
        self._cleanup_client.remove_object(self.bucket_name, object_name)

    def download_file(self, object_name: str, destination_path: str) -> None:
        """Baixa um objeto do MinIO para um arquivo local."""
        self.client.fget_object(
            bucket_name=self.bucket_name,
            object_name=object_name,
            file_path=destination_path,
        )

    def get_file_bytes(self, object_name: str) -> bytes:
        """Recupera os bytes de um objeto diretamente do MinIO."""
        response = None
        try:
            response = self.client.get_object(self.bucket_name, object_name)
            return response.read()
        finally:
            if response:
                response.close()
                response.release_conn()


def discard_local_copy(path: str, doc_id: str) -> None:
    """Remove copia temporaria local de upload/download sem expor o caminho no log."""
    try:
        os.remove(path)
    except FileNotFoundError:
        return
    except OSError as exc:
        logger.warning(
            "Falha ao remover copia local do arquivo (doc_id=%s): failure_type=%s",
            doc_id,
            type(exc).__name__,
        )


storage_service = StorageService()
