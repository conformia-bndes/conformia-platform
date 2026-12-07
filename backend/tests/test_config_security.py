"""Regressoes de configuracao: CORS sem curinga e sem credenciais (S8), URLs com segredo
escapado (Y8), erro de JSON com log (Y9) e teto de corpo (Y4)."""

import logging
from urllib.parse import unquote, urlsplit

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings
from app.main import app

VALID = {
    "SECRET_KEY": "s-regressao",
    "API_KEY": "k-regressao",
    "POSTGRES_PASSWORD": "p-regressao",
    "MINIO_ROOT_USER": "u-regressao",
    "MINIO_ROOT_PASSWORD": "mp-regressao",
}


def _settings(**overrides):
    # None explicito isola o teste de DATABASE_URL e REDIS_URL do ambiente (o CI define ambas):
    # os validadores tratam None como nao informado e montam a URL a partir dos campos.
    isolated = {"DATABASE_URL": None, "REDIS_URL": None}
    return Settings(_env_file=None, **{**isolated, **VALID, **overrides})


# S8: CORS


@pytest.mark.parametrize(
    "raw",
    ["*", '["*"]', "https://a.example.gov.br, *", ["https://a.example.gov.br", "*"]],
)
def test_wildcard_origin_is_rejected_at_startup(raw):
    with pytest.raises(ValueError):
        _settings(ALLOWED_ORIGINS=raw)


def test_explicit_origins_are_accepted():
    cfg = _settings(ALLOWED_ORIGINS="https://a.example.gov.br, https://b.example.gov.br")
    assert cfg.ALLOWED_ORIGINS == ["https://a.example.gov.br", "https://b.example.gov.br"]


def test_cors_middleware_does_not_allow_credentials():
    cors = [m for m in app.user_middleware if m.cls is CORSMiddleware]
    assert len(cors) == 1
    assert cors[0].kwargs["allow_credentials"] is False


# Y9: JSON invalido em ALLOWED_ORIGINS nao e engolido em silencio


def test_invalid_json_origins_fall_back_with_a_log(caplog):
    with caplog.at_level(logging.WARNING, logger="app.core.config"):
        cfg = _settings(ALLOWED_ORIGINS="[https://a.example.gov.br]")
    assert cfg.ALLOWED_ORIGINS == ["[https://a.example.gov.br]"]
    assert any("nao e JSON valido" in record.getMessage() for record in caplog.records)


def test_valid_json_origins_are_parsed():
    cfg = _settings(ALLOWED_ORIGINS='["https://a.example.gov.br"]')
    assert cfg.ALLOWED_ORIGINS == ["https://a.example.gov.br"]


# Y8: senha com caracteres reservados nao aponta para outro host


@pytest.mark.parametrize("password", ["p@ss:w/rd#1", "a@b.c:d/e?f=g", "com espaco%20"])
def test_database_url_escapes_reserved_characters_in_password(password):
    cfg = _settings(POSTGRES_PASSWORD=password, POSTGRES_USER="usr@x")
    parsed = make_url(cfg.DATABASE_URL)
    assert parsed.password == password
    assert parsed.username == "usr@x"
    assert parsed.host == "postgres"
    assert parsed.database == "conformia_db"


def test_redis_url_escapes_reserved_characters_in_password():
    cfg = _settings(REDIS_PASSWORD="senha@com:barra/x")
    parts = urlsplit(cfg.REDIS_URL)
    assert parts.hostname == "redis"
    assert unquote(parts.password) == "senha@com:barra/x"


# Y4: teto de corpo configuravel e validado


def test_request_body_limit_has_a_safe_default_and_lower_bound():
    assert _settings().MAX_REQUEST_BODY_BYTES == 52 * 1024 * 1024
    with pytest.raises(ValidationError):
        _settings(MAX_REQUEST_BODY_BYTES=0)
