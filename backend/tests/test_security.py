"""Tests for personal API key hashing (PBKDF2) and principal resolution."""

import importlib.util
from pathlib import Path

import pytest

from fastapi import HTTPException

from app.core.config import ApiUser, settings
from app.core.security import (
    API_KEY_HASH_ITERATIONS,
    authenticate_principal,
    hash_api_key,
    require_access,
    resolve_principal,
)

SECRET_ANA = "segredo-da-ana-0123456789abcdef0123456789abcdef"
SECRET_BIA = "segredo-da-bia-0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def api_users(monkeypatch):
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(user_id="ana", role="ANALISTA", key_hash=hash_api_key(SECRET_ANA)),
            ApiUser(user_id="bia", role="AUDITOR", key_hash=hash_api_key(SECRET_BIA)),
        ],
    )


def test_hash_uses_pbkdf2_with_random_salt():
    first, second = hash_api_key("mesmo-segredo"), hash_api_key("mesmo-segredo")
    algorithm, iterations, salt, digest = first.split("$")
    assert algorithm == "pbkdf2_sha256"
    assert int(iterations) == API_KEY_HASH_ITERATIONS
    assert len(salt) == 32 and len(digest) == 64
    assert first != second  # sal aleatorio: mesmo segredo, hashes diferentes


def test_valid_key_resolves_user_and_role():
    principal = resolve_principal(f"ana:{SECRET_ANA}")
    assert (principal.user_id, principal.role) == ("ana", "ANALISTA")


@pytest.mark.parametrize(
    "token",
    [
        "ana:segredo-errado",
        f"bia:{SECRET_ANA}",  # segredo de outro usuario
        f"desconhecido:{SECRET_ANA}",
        SECRET_ANA,  # sem prefixo de usuario
        "ana:",
        "",
        None,
    ],
)
def test_invalid_keys_do_not_resolve(token):
    assert resolve_principal(token) is None


def test_create_api_user_script_output_authenticates(monkeypatch):
    """O script (somente biblioteca padrao) gera chaves no formato aceito pelo servidor."""
    path = Path(__file__).resolve().parents[1] / "scripts" / "create_api_user.py"
    spec = importlib.util.spec_from_file_location("create_api_user", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    key, entry = module.build_api_user("carla.souza", "ANALISTA")
    monkeypatch.setattr(settings, "API_USERS", [ApiUser(**entry)])

    principal = resolve_principal(key)
    assert key.startswith("carla.souza:")
    assert (principal.user_id, principal.role) == ("carla.souza", "ANALISTA")


def test_create_api_user_writes_key_to_private_file_only(tmp_path, monkeypatch, capsys):
    """A chave vai para <user_id>.key (sem sobrescrever) e nunca para o terminal."""
    path = Path(__file__).resolve().parents[1] / "scripts" / "create_api_user.py"
    spec = importlib.util.spec_from_file_location("create_api_user", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.chdir(tmp_path)

    assert module.main(["create_api_user.py", "dani", "ANALISTA"]) == 0
    key = (tmp_path / "dani.key").read_text(encoding="utf-8").strip()
    output = capsys.readouterr().out
    assert key.startswith("dani:")
    assert key.split(":", 1)[1] not in output
    assert '"key_hash": "pbkdf2_sha256$' in output

    # Segunda execucao nao sobrescreve a chave existente
    assert module.main(["create_api_user.py", "dani", "ANALISTA"]) == 1
    assert (tmp_path / "dani.key").read_text(encoding="utf-8").strip() == key


def test_authenticate_principal_and_require_access_enforce_service_policy(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_ANONYMOUS_ACCESS", False)

    personal = authenticate_principal(api_key=f"ana:{SECRET_ANA}", credentials=None)
    assert (personal.user_id, personal.role, personal.auth_type) == ("ana", "ANALISTA", "personal")

    service = authenticate_principal(api_key=settings.API_KEY, credentials=None)
    assert (service.user_id, service.role, service.auth_type) == ("service", "SERVICE", "service")

    dep_no_service = require_access("ANALISTA", "ADMIN", allow_service=False)
    with pytest.raises(HTTPException) as exc_svc:
        dep_no_service(api_key=settings.API_KEY, credentials=None)
    assert exc_svc.value.status_code == 403

    with pytest.raises(HTTPException) as exc_role:
        dep_no_service(api_key=f"bia:{SECRET_BIA}", credentials=None)
    assert exc_role.value.status_code == 403

    dep_allow_service = require_access("ANALISTA", allow_service=True)
    assert dep_allow_service(api_key=settings.API_KEY, credentials=None).user_id == "service"
