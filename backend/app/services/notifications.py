"""Avisos de vencimento de certidoes (RF14 / #151).

`ExpiryNotifier` e o ponto de troca pelo canal oficial (SMTP, webhook ou mensageria), ainda
nao definido. Enquanto isso, `LogExpiryNotifier` registra o aviso no log da aplicacao.
"""

from dataclasses import dataclass
from datetime import date
import logging
from typing import Protocol

logger = logging.getLogger(__name__)

STAGE_EXPIRING = "EXPIRING"
STAGE_EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class ExpiryAlert:
    """Aviso de uma certidao proxima do vencimento (EXPIRING) ou ja vencida (EXPIRED)."""

    document_id: str
    document_type: str
    data_validade: date
    days_remaining: int
    stage: str


class ExpiryNotifier(Protocol):
    """Canal de entrega de avisos de vencimento."""

    def notify(self, alert: ExpiryAlert) -> None: ...


class LogExpiryNotifier:
    """
    Aviso provisorio no log. Leva apenas identificadores tecnicos: sem CNPJ, razao social
    ou nome de arquivo (LGPD; a razao social de um MEI pode conter o nome de uma pessoa).
    """

    def notify(self, alert: ExpiryAlert) -> None:
        logger.warning(
            "Alerta de vencimento: doc_id=%s tipo=%s validade=%s dias=%d estagio=%s",
            alert.document_id,
            alert.document_type,
            alert.data_validade.isoformat(),
            alert.days_remaining,
            alert.stage,
        )
