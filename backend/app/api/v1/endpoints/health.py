"""Health check and system diagnostics endpoint."""

import logging
from datetime import datetime
from functools import lru_cache
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.security import Principal, require_role
from app.db.session import get_db
from app.schemas.error import HTTPErrorResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@lru_cache(maxsize=1)
def _redis_client():
    """Cliente do Redis reaproveitado entre chamadas (pool interno de conexoes)."""
    import redis

    return redis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)


def _collect_service_status(db: Session) -> dict:
    """Estado de cada dependencia, sem detalhes de configuracao."""
    db_status = "healthy"
    try:
        db.execute(text("SELECT 1"))
    except Exception as e:
        logger.warning(f"Database health check failed: {e}")
        db_status = "degraded"

    redis_status = "healthy"
    try:
        _redis_client().ping()
    except Exception as e:
        logger.warning(f"Redis health check failed: {e}")
        redis_status = "degraded"

    from app.core.storage import storage_service

    minio_status = "healthy" if storage_service.ping() else "degraded"

    overall_status = (
        "healthy"
        if db_status == "healthy" and redis_status == "healthy" and minio_status == "healthy"
        else "degraded"
    )

    return {
        "status": overall_status,
        "services": {"database": db_status, "redis": redis_status, "minio": minio_status},
    }


@router.get("", summary="Verificação de Saúde da API e Dependências")
def get_health(db: Session = Depends(get_db)):
    """
    Endpoint publico de sondagem: retorna apenas o estado geral e o estado de cada dependencia
    (PostgreSQL, Redis, MinIO). Versao, ambiente e configuracao ficam em /health/details.
    """
    return _collect_service_status(db)


@router.get(
    "/details",
    summary="Diagnostico Detalhado de Configuracao (ADMIN)",
    responses={
        401: {"model": HTTPErrorResponse, "description": "Chave de API ausente ou invalida."},
        403: {"model": HTTPErrorResponse, "description": "Perfil sem permissao para a operacao."},
        404: {"model": HTTPErrorResponse, "description": "Recurso nao encontrado."},
    },
)
def get_health_details(
    db: Session = Depends(get_db),
    actor: Principal = Depends(require_role("ADMIN")),
):
    """
    Estado das dependencias e configuracao operacional. Exige chave pessoal de perfil ADMIN.
    """
    return {
        **_collect_service_status(db),
        "app_name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT,
        "allow_anonymous_access": settings.ALLOW_ANONYMOUS_ACCESS,
        "timestamp": datetime.utcnow().isoformat(),
    }
