"""Prontidao operacional da demonstracao: GET /api/v1/readiness.

Politica de leitura: a rota exige a mesma autorizacao de leitura das demais rotas protegidas
(require_read_access: perfis ANALISTA, AUDITOR e ADMIN, ou a chave de servico). Diferente de
/health, que e publico e so informa banco, Redis e MinIO, esta rota detalha a infraestrutura e
por isso nao e anonima.

Politica de custo: ?probe_llm=true faz uma chamada real ao provedor e exige chave pessoal de
perfil ADMIN (sem anonimo e sem chave de servico). Sondagem: uma unica tentativa, sem retry, com
prazo total curto e cooldown de 60 s por processo; chamadas dentro do cooldown devolvem o ultimo
resultado (probe_cached=true) sem tocar no provedor.

Estados por componente e geral: OPERATIONAL, DEGRADED, UNAVAILABLE, NOT_CONFIGURED e
NOT_VERIFIED. Severidade do geral: UNAVAILABLE > DEGRADED > NOT_CONFIGURED > NOT_VERIFIED >
OPERATIONAL. O componente "llm" so e sondado com ?probe_llm=true e, sem sondagem, fica fora do
calculo do geral (por isso nao bloqueia a demonstracao quando nao foi solicitado).

Nenhuma resposta inclui URLs, credenciais, nomes de chaves, excecoes ou stack traces: os motivos
sao textos fixos e os codigos (campo "code") sao constantes. As causas tecnicas vao apenas para o
log do servidor, sem valores sensiveis.
"""

import json
import logging
import subprocess
import threading
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Depends, Query, Security
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai.llm_client import LLMUnavailableError, _post_within_deadline
from app.core.config import settings
from app.core.security import (
    Principal,
    api_key_header,
    bearer_auth,
    require_read_access,
    require_role,
)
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
LLM_PROBE_COOLDOWN_SECONDS = 60.0
LLM_PROBE_TIMEOUT_CAP_SECONDS = 30.0
LLM_PROBE_MAX_TOKENS = 8
LLM_PROBE_PROMPT = "Responda apenas: ok."  # sintetico: nenhum dado de documento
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
    # Codigo curto e constante (ex.: LLM_TIMEOUT); nunca texto de excecao ou do provedor.
    code: Optional[str] = None


class ReadinessResponse(BaseModel):
    status: ComponentState
    checked_at: datetime
    components: Dict[str, ComponentStatus]
    probe_cached: Optional[bool] = None
    probe_age_s: Optional[float] = None


def _status(state: ComponentState, reason: str, code: Optional[str] = None) -> ComponentStatus:
    return ComponentStatus(state=state, reason=reason, code=code)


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


@dataclass(frozen=True)
class _LLMCheck:
    status: ComponentStatus
    cached: bool = False
    age_s: float = 0.0


# Trava e estado do cooldown sao por processo. O cooldown usa relogio monotonico, imune a
# ajustes do relogio de parede. A trava e mantida durante a chamada: consultas concorrentes
# esperam o resultado e recebem o cache, sem uma segunda chamada ao provedor.
_llm_probe_lock = threading.Lock()
_llm_probe_state: Dict[str, Any] = {"completed_at": None, "status": None}


def _now_monotonic() -> float:
    return time.monotonic()


def _probe_timeout_seconds() -> float:
    return min(settings.LLM_TIMEOUT_SECONDS, LLM_PROBE_TIMEOUT_CAP_SECONDS)


def _send_probe() -> None:
    """
    Uma unica requisicao minima ao provedor: sem retry, prazo total explicito, max_tokens
    minimo e prompt sintetico. Falhas viram LLMUnavailableError com codigo fixo; o texto da
    excecao ou da resposta do provedor nunca sai daqui.
    """
    headers = {
        "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.LLM_MODEL,
        "messages": [{"role": "user", "content": LLM_PROBE_PROMPT}],
        "max_tokens": LLM_PROBE_MAX_TOKENS,
        "temperature": 0,
    }
    url = f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions"
    deadline = time.monotonic() + _probe_timeout_seconds()
    try:
        status_code, raw_body = _post_within_deadline(url, headers, payload, deadline)
    except LLMUnavailableError:
        raise
    except httpx.TimeoutException as exc:
        raise LLMUnavailableError("prazo do provedor esgotado", code="LLM_TIMEOUT") from exc
    except (httpx.HTTPError, OSError) as exc:
        raise LLMUnavailableError("falha de transporte", code="LLM_UNAVAILABLE") from exc
    if status_code == 429:
        raise LLMUnavailableError("limite de taxa do provedor", code="LLM_RATE_LIMITED")
    if status_code >= 400:
        raise LLMUnavailableError("provedor respondeu erro HTTP", code="LLM_HTTP_ERROR")
    try:
        message = json.loads(raw_body)["choices"][0]["message"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMUnavailableError(
            "resposta invalida do provedor", code="LLM_RESPONSE_INVALID"
        ) from exc
    if not isinstance(message, dict):
        raise LLMUnavailableError("resposta invalida do provedor", code="LLM_RESPONSE_INVALID")


def _run_probe_once() -> ComponentStatus:
    try:
        _send_probe()
    except LLMUnavailableError as exc:
        code = exc.code
        if code == "LLM_TIMEOUT":
            logger.warning("Readiness: provedor LLM excedeu o prazo da sondagem.")
            return _status(
                ComponentState.DEGRADED, "provedor LLM nao respondeu no prazo", code="LLM_TIMEOUT"
            )
        logger.warning("Readiness: provedor LLM indisponivel (%s).", code)
        return _status(ComponentState.UNAVAILABLE, "provedor LLM indisponivel", code=code)
    except Exception as exc:  # Falha inesperada vira estado; nunca 500 nem stack trace.
        logger.warning("Readiness: sondagem do provedor LLM falhou (%s).", type(exc).__name__)
        return _status(
            ComponentState.UNAVAILABLE, "falha inesperada na sondagem do provedor LLM", "LLM_ERROR"
        )
    return _status(ComponentState.OPERATIONAL, "provedor LLM respondendo")


def _check_llm(probe: bool) -> _LLMCheck:
    if not probe:
        return _LLMCheck(_status(ComponentState.NOT_VERIFIED, "sob demanda; use ?probe_llm=true"))
    if not settings.OPENAI_API_KEY:
        return _LLMCheck(
            _status(
                ComponentState.NOT_CONFIGURED, "chave do provedor LLM ausente", "LLM_NOT_CONFIGURED"
            )
        )
    with _llm_probe_lock:
        completed_at = _llm_probe_state["completed_at"]
        now = _now_monotonic()
        if completed_at is not None and now - completed_at < LLM_PROBE_COOLDOWN_SECONDS:
            return _LLMCheck(
                _llm_probe_state["status"], cached=True, age_s=round(now - completed_at, 1)
            )
        status = _run_probe_once()
        _llm_probe_state.update(completed_at=_now_monotonic(), status=status)
    return _LLMCheck(status)


_require_probe_admin = require_role("ADMIN")


def require_readiness_access(
    probe_llm: bool = Query(
        False,
        description="Chama o provedor LLM. Exige perfil ADMIN; cooldown de 60 s por processo.",
    ),
    api_key: Optional[str] = Security(api_key_header),
    credentials: Optional[HTTPAuthorizationCredentials] = Security(bearer_auth),
) -> Principal:
    """
    Leitura comum (ANALISTA, AUDITOR, ADMIN ou chave de servico) sem sondagem. Com
    ?probe_llm=true, somente chave pessoal de ADMIN: anonimo e chave de servico recebem 401,
    demais perfis recebem 403.
    """
    if probe_llm:
        return _require_probe_admin(api_key=api_key, credentials=credentials)
    return require_read_access(api_key=api_key, credentials=credentials)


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
    probe_llm: bool = Query(
        False,
        description="Chama o provedor LLM. Exige perfil ADMIN; cooldown de 60 s por processo.",
    ),
    db: Session = Depends(get_db),
    _principal: Principal = Depends(require_readiness_access),
) -> ReadinessResponse:
    """
    Estado por componente (banco, Redis, MinIO, worker, beat, OCR, LLM e analistas) e estado
    geral. Sem ?probe_llm=true o provedor LLM nao e chamado.
    """
    now = datetime.now(timezone.utc)
    workers = _inspect_workers_safely()
    llm = _check_llm(probe_llm)
    components = {
        "database": _check_database(db),
        "redis": _check_redis(),
        "minio": _check_storage(),
        "worker": _check_worker(workers),
        "beat": _check_beat(workers, now),
        "ocr": _check_ocr(),
        "llm": llm.status,
        "analysts": _check_analysts(),
    }
    return ReadinessResponse(
        status=_overall(components),
        checked_at=now,
        components=components,
        probe_cached=llm.cached if probe_llm else None,
        probe_age_s=llm.age_s if probe_llm else None,
    )
