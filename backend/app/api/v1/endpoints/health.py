"""Health check and system diagnostics endpoint."""

import logging
from datetime import datetime
from functools import lru_cache
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter()


@lru_cache(maxsize=1)
def _redis_client():
    """Cliente do Redis reaproveitado entre chamadas (pool interno de conexoes)."""
    import redis

    return redis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)


@router.get("", summary="Verificação de Saúde da API e Dependências")
def get_health(db: Session = Depends(get_db)):
    """
    Retorna o status operacional da plataforma, versão, ambiente e conectividade
    com PostgreSQL e Redis.
    """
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
        "app_name": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "environment": settings.ENVIRONMENT,
        "allow_anonymous_access": settings.ALLOW_ANONYMOUS_ACCESS,
        "timestamp": datetime.utcnow().isoformat(),
        "services": {"database": db_status, "redis": redis_status, "minio": minio_status},
    }
