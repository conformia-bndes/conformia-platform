"""Government lookup adapters. Observations always require an analyst decision."""

from collections.abc import Callable
from datetime import date, datetime
import json
import logging
import re
from threading import Lock
from time import monotonic, sleep
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel

from app.core.config import settings

Source = Literal["rfb", "fgts", "tst", "juntas", "cgu"]
Mode = Literal["disabled", "sandbox", "live"]
ProviderEnvironment = Literal["homologation", "production"]
Observation = Literal[
    "not_available",
    "records_reported",
    "no_records_reported",
    "demonstration",
    "certificate_reported",
    "certificate_not_issued",
    "pending",
]
SOURCES: tuple[Source, ...] = ("rfb", "fgts", "tst", "juntas", "cgu")
CGU_API = "https://api.portaldatransparencia.gov.br/api-de-dados"
MAX_RESPONSE = 512 * 1024
RFB_GATEWAY = "https://apigateway.conectagov.estaleiro.serpro.gov.br"
RFB_HOMOLOGATION_GATEWAY = "https://h-apigateway.conectagov.estaleiro.serpro.gov.br"


def analyst_cpf(user_id: str) -> str | None:
    """Return only a CPF explicitly linked by the institutional administrator."""
    raw = settings.RFB_CND_AUTHORIZED_USERS.get_secret_value()
    try:
        mapping = json.loads(raw)
    except ValueError:
        return None
    value = mapping.get(user_id) if isinstance(mapping, dict) else None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{11}", value):
        return None
    if len(set(value)) < 2:
        return None
    for length in (9, 10):
        total = sum(int(value[i]) * (length + 1 - i) for i in range(length))
        if (total * 10 % 11) % 10 != int(value[length]):
            return None
    return value


class _PrivateLookupFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return CGU_API not in record.getMessage()


# httpx logs the full URL, including the company identifier in the CGU query string.
logging.getLogger("httpx").addFilter(_PrivateLookupFilter())


class LookupResult(BaseModel):
    source: Source
    mode: Mode
    provider_environment: ProviderEnvironment | None = None
    observation: Observation
    manual_review_required: Literal[True] = True


class Connector(Protocol):
    def lookup(self, cnpj: str) -> Observation: ...


class SandboxConnector:
    def lookup(self, cnpj: str) -> Observation:
        return "demonstration"


class SourceUnavailable(RuntimeError):
    pass


class Circuit:
    """A per-process circuit. No network call occurs while the lock is held."""

    def __init__(self) -> None:
        self.failures = 0
        self.opened_until = 0.0
        self.probe_running = False
        self.lock = Lock()

    def execute(self, query: Callable[[], Observation]) -> Observation:
        with self.lock:
            if self.opened_until > monotonic() or self.probe_running:
                raise SourceUnavailable("Circuito aberto.")
            if self.opened_until:
                self.probe_running = True
        try:
            result = query()
        except SourceUnavailable:
            with self.lock:
                self.failures += 1
                if self.failures >= 3:
                    self.opened_until = monotonic() + 60
            raise
        else:
            with self.lock:
                self.failures = 0
                self.opened_until = 0
            return result
        finally:
            with self.lock:
                self.probe_running = False


def _response_data(response: httpx.Response) -> object:
    body = bytearray()
    for chunk in response.iter_bytes(chunk_size=32768):
        body.extend(chunk)
        if len(body) > MAX_RESPONSE:
            raise SourceUnavailable("Resposta acima do limite permitido.")
    return json.loads(body)


class RfbConnector:
    def __init__(self, client: httpx.Client, cpf: str) -> None:
        self.client = client
        self.cpf = cpf

    def _query(self, url: str, token: str, data: dict[str, object]) -> object:
        with self.client.stream(
            "POST",
            url,
            headers={"Authorization": f"Bearer {token}", "x-cpf-usuario": self.cpf},
            json=data,
        ) as response:
            if response.status_code not in (200, 201, 202):
                raise SourceUnavailable("Consulta CND rejeitada.")
            return _response_data(response)

    def lookup(self, cnpj: str) -> Observation:
        try:
            oauth_host = (
                RFB_HOMOLOGATION_GATEWAY
                if settings.RFB_CND_OAUTH_HOST == "homologation"
                else RFB_GATEWAY
            )
            with self.client.stream(
                "POST",
                f"{oauth_host}/oauth2/jwt-token",
                data={"grant_type": "client_credentials"},
                auth=(
                    settings.RFB_CND_CLIENT_ID.get_secret_value(),
                    settings.RFB_CND_CLIENT_SECRET.get_secret_value(),
                ),
            ) as response:
                if response.status_code != 200:
                    raise SourceUnavailable("Autorizacao RFB rejeitada.")
                grant = _response_data(response)
            token = grant.get("access_token") if isinstance(grant, dict) else None
            if not isinstance(token, str) or not token or len(token) > 8192 or not token.isascii():
                raise SourceUnavailable("Autorizacao fora do contrato.")
            base = "api-cnd-hom" if settings.RFB_CND_ENVIRONMENT == "homologation" else "api-cnd"
            route = settings.RFB_CND_PATH
            url = f"{RFB_GATEWAY}/{base}/v1/{route}"
            data = {
                "TipoContribuinte": 1,
                "ContribuinteConsulta": cnpj,
                "CodigoIdentificacao": "9201",
                "GerarCertidaoPdf": False,
            }
            # The initial POST may issue a certificate. Only resume a known pending request.
            payload = self._query(url, token, data)
            if isinstance(payload, dict) and payload.get("Status") == 7:
                continuation = payload.get("Chave")
                if not isinstance(continuation, str) or not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,256}", continuation
                ):
                    raise SourceUnavailable("Chave de continuacao invalida.")
                sleep(0.5)
                payload = self._query(url, token, {**data, "Chave": continuation})
            if not isinstance(payload, dict):
                raise SourceUnavailable("Resposta CND fora do contrato.")
            code = payload.get("Status")
            if type(code) is not int:
                raise SourceUnavailable("Resposta CND fora do contrato.")
            if code in (1, 2):
                certificate = payload.get("Certidao")
                if not isinstance(certificate, dict):
                    raise SourceUnavailable("Metadados de certidao ausentes.")
                identifier = certificate.get("ContribuinteCertidao")
                if not isinstance(identifier, str) or not re.fullmatch(r"[0-9]{14}", identifier):
                    raise SourceUnavailable("Identificacao da certidao invalida.")
                if identifier[:8] != cnpj[:8]:
                    raise SourceUnavailable("Certidao de outro contribuinte.")
                validity = certificate["DataValidade"]
                try:
                    date.fromisoformat(validity)
                except ValueError:
                    datetime.fromisoformat(validity)
                return "certificate_reported"
            if code in (3, 4):
                return "certificate_not_issued"
            if code == 7:
                return "pending"
            raise SourceUnavailable("Resultado CND indisponivel.")
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise SourceUnavailable("Resposta RFB indisponivel ou invalida.") from exc


class CguConnector:
    def __init__(self, client: httpx.Client, api_key: str) -> None:
        self.client = client
        self.api_key = api_key

    def _page(self, registry: Literal["ceis", "cnep"], cnpj: str) -> bool:
        for attempt in range(2):
            try:
                with self.client.stream(
                    "GET",
                    f"{CGU_API}/{registry}",
                    params={"codigoSancionado": cnpj, "pagina": 1},
                    headers={"chave-api-dados": self.api_key},
                ) as response:
                    if response.status_code in (429, 502, 503, 504):
                        raise httpx.ConnectError("Falha transitoria.")
                    if response.status_code != 200:
                        raise SourceUnavailable("Consulta nao autorizada ou rejeitada.")
                    payload = _response_data(response)
                    if not isinstance(payload, list) or any(
                        not isinstance(item, dict)
                        or type(item.get("id")) is not int
                        or not self._same_entity(item, cnpj)
                        for item in payload
                    ):
                        raise SourceUnavailable("Resposta fora do contrato oficial.")
                    return bool(payload)
            except (httpx.TransportError, httpx.DecodingError, ValueError) as exc:
                if attempt or not isinstance(exc, httpx.TransportError):
                    raise SourceUnavailable("Falha de transporte ou resposta ilegivel.") from exc
                sleep(0.25)
        raise SourceUnavailable("Tentativas esgotadas.")

    @staticmethod
    def _same_entity(item: dict, cnpj: str) -> bool:
        entity = item.get("sancionado")
        if not isinstance(entity, dict):
            entity = item.get("pessoa")
        if not isinstance(entity, dict):
            return False
        identifier = entity.get("codigoFormatado") or entity.get("cnpjFormatado")
        return isinstance(identifier, str) and re.sub(r"[./-]", "", identifier) == cnpj

    def lookup(self, cnpj: str) -> Observation:
        ceis = self._page("ceis", cnpj)
        cnep = self._page("cnep", cnpj)
        return "records_reported" if ceis or cnep else "no_records_reported"


_circuits = {"cgu": Circuit(), "rfb": Circuit()}


def source_mode(source: Source) -> Mode:
    if settings.GOVERNMENT_CONNECTOR_MODE == "sandbox":
        return "sandbox"
    if settings.GOVERNMENT_CONNECTOR_MODE == "live":
        if source == "cgu" and settings.CGU_API_KEY.get_secret_value():
            return "live"
        if source == "rfb" and all(
            (
                settings.RFB_CND_CLIENT_ID.get_secret_value(),
                settings.RFB_CND_CLIENT_SECRET.get_secret_value(),
                settings.RFB_CND_OAUTH_HOST,
                settings.RFB_CND_PATH,
                settings.RFB_CND_AUTHORIZED_USERS.get_secret_value(),
            )
        ):
            return "live"
    return "disabled"


def provider_environment(source: Source, mode: Mode) -> ProviderEnvironment | None:
    if source == "rfb" and mode == "live":
        return settings.RFB_CND_ENVIRONMENT
    return None


def lookup(source: Source, cnpj: str, cpf: str | None = None) -> LookupResult:
    mode = source_mode(source)
    environment = provider_environment(source, mode)
    observation: Observation = "not_available"
    if mode == "sandbox":
        observation = SandboxConnector().lookup(cnpj)
    elif mode == "live" and (source != "rfb" or cpf is not None):
        timeout = 8 if source == "rfb" else 3
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=2), trust_env=False) as client:
            gateway: Connector = (
                RfbConnector(client, cpf)
                if source == "rfb" and cpf is not None
                else CguConnector(client, settings.CGU_API_KEY.get_secret_value())
            )
            try:
                observation = _circuits[source].execute(lambda: gateway.lookup(cnpj))
            except SourceUnavailable:
                observation = "not_available"
    return LookupResult(
        source=source, mode=mode, provider_environment=environment, observation=observation
    )
