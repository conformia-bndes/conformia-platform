"""Regressoes de seguranca da autenticacao por chave (S1, S2, S3)."""

import hashlib

import pytest
from fastapi import HTTPException

from app.core import security
from app.core.config import ApiUser, settings
from app.core.security import authenticate_principal, hash_api_key, resolve_principal

SECRET_ANA = "segredo-regressao-ana-0123456789abcdef0123456789abcdef"
SECRET_ERRADO = "segredo-regressao-errado-0123456789abcdef0123456789abcdef"
RULES_URL = "/api/v1/compliance/rules"


@pytest.fixture(autouse=True)
def api_users(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_ANONYMOUS_ACCESS", False)
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [ApiUser(user_id="ana", role="ANALISTA", key_hash=hash_api_key(SECRET_ANA))],
    )


@pytest.fixture
def pbkdf2_calls(monkeypatch):
    """Conta as chamadas ao PBKDF2 feitas pela aplicacao durante o teste."""
    calls = []
    real = hashlib.pbkdf2_hmac

    def counting(*args, **kwargs):
        calls.append(args[0])
        return real(*args, **kwargs)

    monkeypatch.setattr(security.hashlib, "pbkdf2_hmac", counting)
    return calls


# S1: formato invalido nao pode custar PBKDF2.


@pytest.mark.parametrize(
    "token",
    ["x:y", "ana:", "ana:segredo-curto", "ana:" + "a" * 129, "ana:segredo com espaco 0123456789"],
)
def test_invalid_format_is_rejected_without_pbkdf2(pbkdf2_calls, token):
    assert resolve_principal(token) is None
    assert pbkdf2_calls == []


def test_invalid_format_over_http_returns_401_without_pbkdf2(client, pbkdf2_calls):
    response = client.get(RULES_URL, headers={"X-API-Key": "x:y"})
    assert response.status_code == 401
    assert pbkdf2_calls == []


def test_unknown_user_with_valid_format_still_pays_one_dummy_pbkdf2(pbkdf2_calls):
    # Mantem o tempo comparavel ao de usuario existente com segredo errado.
    assert resolve_principal(f"desconhecido:{SECRET_ERRADO}") is None
    assert len(pbkdf2_calls) == 1


def test_wrong_secret_for_existing_user_runs_one_pbkdf2(pbkdf2_calls):
    assert resolve_principal(f"ana:{SECRET_ERRADO}") is None
    assert len(pbkdf2_calls) == 1


def test_valid_key_still_authenticates(pbkdf2_calls):
    principal = resolve_principal(f"ana:{SECRET_ANA}")
    assert (principal.user_id, principal.role) == ("ana", "ANALISTA")


# S2: chave com caractere nao-ASCII nao pode virar 500.


def test_non_ascii_service_candidate_is_401_not_500(client):
    response = client.get(RULES_URL, headers={"X-API-Key": "chave-ç-nao-ascii".encode("latin-1")})
    assert response.status_code == 401


def test_non_ascii_candidate_is_rejected_by_authenticate_principal():
    with pytest.raises(HTTPException) as exc:
        authenticate_principal(api_key="chave-ç", credentials=None)
    assert exc.value.status_code == 401


def test_non_ascii_configured_service_key_matches_only_itself(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "servico-ç-0123456789")
    principal = authenticate_principal(api_key="servico-ç-0123456789", credentials=None)
    assert principal.auth_type == "service"
    with pytest.raises(HTTPException):
        authenticate_principal(api_key="servico-ç-outro", credentials=None)


# S3: nenhum segredo em claro mantido em memoria pelo modulo de seguranca.


def test_secret_validation_keeps_no_cache_of_secrets():
    assert not hasattr(security._secret_matches, "cache_info")


def test_no_module_state_holds_the_plain_secret_after_auth_and_failures():
    assert resolve_principal(f"ana:{SECRET_ANA}") is not None
    assert resolve_principal(f"ana:{SECRET_ERRADO}") is None
    for name, value in vars(security).items():
        assert SECRET_ANA not in repr(value), name
        assert SECRET_ERRADO not in repr(value), name
