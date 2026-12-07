"""Prontidao operacional da demonstracao: GET /api/v1/readiness.

Politica de leitura: a rota exige a mesma autorizacao de leitura das demais rotas protegidas
(require_read_access: perfis ANALISTA, AUDITOR e ADMIN, ou a chave de servico). Diferente de
/health, que e publico e so informa banco, Redis e MinIO, esta rota detalha a infraestrutura e
por isso nao e anonima.

Estados por componente e geral: OPERATIONAL, DEGRADED, UNAVAILABLE, NOT_CONFIGURED e
NOT_VERIFIED. Severidade do geral: UNAVAILABLE > DEGRADED > NOT_CONFIGURED > NOT_VERIFIED >
OPERATIONAL. O componente "llm" so e sondado com ?probe_llm=true e, sem sondagem, fica fora do
calculo do geral (por isso nao bloqueia a demonstracao quando nao foi solicitado).

Nenhuma resposta inclui URLs, credenciais, nomes de chaves, excecoes ou stack traces: os motivos
sao textos fixos. As causas tecnicas vao apenas para o log do servidor, sem valores sensiveis.
"""

import json
import logging
import subprocess
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai.llm_client import LLMClient, LLMUnavailableError
from app.core.config import settings
from app.core.security import Principal, require_read_access
from app.core.storage import storage_service
from app.db.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter()

BACKEND_DIR = Path(__file__).resolve().parents[4]
OCR_LANGUAGE = "por"
OCR_TIMEOUT_SECONDS = 5
WORKER_INSPECT_TIMEOUT_SECONDS = 2.0
BEAT_PROBE_TASK = "portfolio.revalidate"  # agendado pelo beat a cada 60 s
BEAT_STALE_AFTER_SECONDS = 180
BEAT_SNAPSHOT_KEY = "readiness:beat:snapshot"
BEAT_SNAPSHOT_TTL_SECONDS = 86_400
LLM_PROBE_TTL_SECONDS = 60
MIN_DISTINCT_ANALYSTS = 2
ON_DEMAND_COMPONENTS = frozenset({"llm"})


class ComponentState(str, Enum):
    OPERATIONAL = "OPERATIONAL"
    DEGRADED = "DEGRADED"
    UNAVAILABLE = "UNAVAILABLE"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    NOT_VERIFIED = "NOT_VERIFIED"


_SEVERITY = {
    ComponentState.OPERATIONAL: 0,
    ComponentState.NOT_VERIFIED: 1,
    ComponentState.NOT_CONFIGURED: 2,
    ComponentState.DEGRADED: 3,
    ComponentState.UNAVAILABLE: 4,
}


class ComponentStatus(BaseModel):
    state: ComponentState
    reason: str


class ReadinessResponse(BaseModel):
    status: ComponentState
    checked_at: datetime
    components: Dict[str, ComponentStatus]


def _status(state: ComponentState, reason: str) -> ComponentStatus:
    return ComponentStatus(state=state, reason=reason)


@lru_cache(maxsize=1)
def _alembic_head() -> Optional[str]:
    """Revisao unica do repositorio; None quando ha ramificacao (multiplas cabecas)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("version_locations", str(BACKEND_DIR / "alembic" / "versions"))
    heads = ScriptDirectory.from_config(config).get_heads()
    return heads[0] if len(heads) == 1 else None


def _check_database(db: Session) -> ComponentStatus:
    try:
        current = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.warning("Readiness: consulta ao banco falhou (%s).", type(exc).__name__)
        return _status(ComponentState.UNAVAILABLE, "banco indisponivel ou sem esquema")
    head = _alembic_head()
    if head is None:
        return _status(ComponentState.UNAVAILABLE, "repositorio com multiplas revisoes de migracao")
    if current != head:
        return _status(ComponentState.UNAVAILABLE, "esquema fora da revisao esperada")
    return _status(ComponentState.OPERATIONAL, "esquema na revisao esperada")


def _redis_client():
    import redis

    return redis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)


def _check_redis() -> ComponentStatus:
    try:
        with closing(_redis_client()) as client:
            client.ping()
    except Exception as exc:  # Falha de dependencia vira estado; a causa fica no log.
        logger.warning("Readiness: redis falhou (%s).", type(exc).__name__)
        return _status(ComponentState.UNAVAILABLE, "redis nao respondeu")
    return _status(ComponentState.OPERATIONAL, "redis respondendo")


def _check_storage() -> ComponentStatus:
    try:
        reachable = storage_service.ping()
    except Exception as exc:
        logger.warning("Readiness: armazenamento falhou (%s).", type(exc).__name__)
        reachable = False
    if not reachable:
        return _status(ComponentState.UNAVAILABLE, "armazenamento de objetos nao respondeu")
    return _status(ComponentState.OPERATIONAL, "armazenamento de objetos respondendo")


def _inspect_workers() -> Optional[Dict[str, Any]]:
    """Estatisticas dos workers Celery que responderem dentro do prazo (None se nenhum)."""
    from app.core.celery_app import celery

    return celery.control.inspect(timeout=WORKER_INSPECT_TIMEOUT_SECONDS).stats()


def _inspect_workers_safely() -> Optional[Dict[str, Any]]:
    try:
        return _inspect_workers()
    except Exception as exc:  # Broker fora do ar nao pode derrubar a consulta de prontidao.
        logger.warning("Readiness: inspecao dos workers falhou (%s).", type(exc).__name__)
        return None


def _check_worker(stats: Optional[Dict[str, Any]]) -> ComponentStatus:
    if not stats:
        return _status(ComponentState.UNAVAILABLE, "nenhum worker respondeu ao ping")
    return _status(ComponentState.OPERATIONAL, f"{len(stats)} worker(es) respondendo")


def _load_beat_snapshot(client) -> Optional[Dict[str, Any]]:
    raw = client.get(BEAT_SNAPSHOT_KEY)
    return json.loads(raw) if raw else None


def _save_beat_snapshot(client, snapshot: Dict[str, Any]) -> None:
    client.set(BEAT_SNAPSHOT_KEY, json.dumps(snapshot), ex=BEAT_SNAPSHOT_TTL_SECONDS)


def _check_beat(stats: Optional[Dict[str, Any]], now: datetime) -> ComponentStatus:
    """
    O beat nao expoe heartbeat. Observa-se a execucao da tarefa periodica pelo contador
    "total" dos workers: o aumento entre duas consultas prova execucao recente. O estado
    anterior fica no Redis com TTL, entao a primeira consulta responde NOT_VERIFIED.
    """
    if not stats:
        return _status(ComponentState.UNAVAILABLE, "sem worker para observar o agendamento")
    count = sum(int((s.get("total") or {}).get(BEAT_PROBE_TASK, 0)) for s in stats.values())
    try:
        with closing(_redis_client()) as client:
            previous = _load_beat_snapshot(client)
            if previous is None or count < previous["count"]:
                _save_beat_snapshot(client, {"count": count, "last_increase_at": None})
                return _status(
                    ComponentState.NOT_VERIFIED,
                    "primeira observacao do agendamento; consulte novamente apos 60 s",
                )
            if count > previous["count"]:
                _save_beat_snapshot(client, {"count": count, "last_increase_at": now.isoformat()})
                return _status(ComponentState.OPERATIONAL, "execucao periodica observada")
            last_raw = previous.get("last_increase_at")
    except Exception as exc:
        logger.warning("Readiness: observacao do beat falhou (%s).", type(exc).__name__)
        return _status(ComponentState.DEGRADED, "nao foi possivel observar o agendamento")
    if last_raw is None:
        return _status(ComponentState.NOT_VERIFIED, "nenhuma execucao periodica observada ainda")
    last = datetime.fromisoformat(last_raw)
    if now - last <= timedelta(seconds=BEAT_STALE_AFTER_SECONDS):
        return _status(ComponentState.OPERATIONAL, "execucao periodica recente")
    return _status(ComponentState.DEGRADED, "sem execucao periodica recente")


def _check_ocr() -> ComponentStatus:
    command = settings.TESSERACT_CMD or "tesseract"
    try:
        result = subprocess.run(
            [command, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=OCR_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        return _status(ComponentState.NOT_CONFIGURED, "tesseract nao instalado")
    except subprocess.TimeoutExpired:
        return _status(ComponentState.DEGRADED, "tesseract nao respondeu no prazo")
    except OSError as exc:
        logger.warning("Readiness: tesseract falhou (%s).", type(exc).__name__)
        return _status(ComponentState.UNAVAILABLE, "tesseract nao executou")
    languages = (result.stdout + result.stderr).split()
    if OCR_LANGUAGE not in languages:
        return _status(ComponentState.NOT_CONFIGURED, f"idioma OCR '{OCR_LANGUAGE}' ausente")
    return _status(ComponentState.OPERATIONAL, f"tesseract com idioma '{OCR_LANGUAGE}'")


_llm_probe_lock = threading.Lock()
_llm_probe_cache: Dict[str, Any] = {"at": None, "status": None}


def _probe_llm(now: datetime) -> ComponentStatus:
    """Chamada minima ao provedor. Chamada so com ?probe_llm=true; resultado em cache de 60 s."""
    if not settings.OPENAI_API_KEY:
        return _status(ComponentState.NOT_CONFIGURED, "chave do provedor LLM ausente")
    with _llm_probe_lock:
        cached_at = _llm_probe_cache["at"]
        if cached_at and now - cached_at <= timedelta(seconds=LLM_PROBE_TTL_SECONDS):
            return _llm_probe_cache["status"]
        try:
            LLMClient().generate("Responda apenas: ok.")
            status = _status(ComponentState.OPERATIONAL, "provedor LLM respondendo")
        except LLMUnavailableError as exc:
            logger.warning("Readiness: provedor LLM indisponivel (%s).", type(exc).__name__)
            status = _status(ComponentState.UNAVAILABLE, "provedor LLM indisponivel")
        _llm_probe_cache.update({"at": now, "status": status})
        return status


def _check_llm(probe: bool, now: datetime) -> ComponentStatus:
    if not probe:
        return _status(ComponentState.NOT_VERIFIED, "sob demanda; use ?probe_llm=true")
    return _probe_llm(now)


def _check_analysts() -> ComponentStatus:
    analysts = {u.user_id for u in settings.API_USERS if u.role == "ANALISTA"}
    if len(analysts) >= MIN_DISTINCT_ANALYSTS:
        return _status(
            ComponentState.OPERATIONAL, f"{len(analysts)} analistas distintos cadastrados"
        )
    return _status(
        ComponentState.NOT_CONFIGURED,
        f"menos de {MIN_DISTINCT_ANALYSTS} analistas distintos (exigido pelo Maker-Checker)",
    )


def _overall(components: Dict[str, ComponentStatus]) -> ComponentState:
    considered = [
        status.state
        for name, status in components.items()
        if not (name in ON_DEMAND_COMPONENTS and status.state == ComponentState.NOT_VERIFIED)
    ]
    return max(considered, key=lambda state: _SEVERITY[state], default=ComponentState.OPERATIONAL)


@router.get(
    "",
    response_model=ReadinessResponse,
    summary="Prontidao operacional da demonstracao",
)
def get_readiness(
    probe_llm: bool = Query(False, description="Chama o provedor LLM (cache de 60 s)."),
    db: Session = Depends(get_db),
    _principal: Principal = Depends(require_read_access),
) -> ReadinessResponse:
    """
    Estado por componente (banco, Redis, MinIO, worker, beat, OCR, LLM e analistas) e estado
    geral. Sem ?probe_llm=true o provedor LLM nao e chamado.
    """
    now = datetime.now(timezone.utc)
    workers = _inspect_workers_safely()
    components = {
        "database": _check_database(db),
        "redis": _check_redis(),
        "minio": _check_storage(),
        "worker": _check_worker(workers),
        "beat": _check_beat(workers, now),
        "ocr": _check_ocr(),
        "llm": _check_llm(probe_llm, now),
        "analysts": _check_analysts(),
    }
    return ReadinessResponse(
        status=_overall(components),
        checked_at=now,
        components=components,
    )
