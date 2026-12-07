"""Chave pessoal de ANALISTA para os testes que disparam POST /compliance/verify.

A verificacao grava o laudo com autor humano: a chave de servico nao e aceita (Y6).
"""

import pytest

from app.core.config import ApiUser, settings
from app.core.security import hash_api_key

VERIFY_USER_ID = "ana.verify"
VERIFY_SECRET = "segredo-verify-analista-0123456789abcdef0123456789abcdef"
VERIFY_HEADERS = {"X-API-Key": f"{VERIFY_USER_ID}:{VERIFY_SECRET}"}


def install_verify_analyst(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(
                user_id=VERIFY_USER_ID,
                role="ANALISTA",
                key_hash=hash_api_key(VERIFY_SECRET),
            )
        ],
    )
