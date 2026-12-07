"""Tests for health and root endpoints."""

import pytest


def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "Bem-vindo" in data["message"]
    assert "version" in data


def test_health_endpoint(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "services" in data
    assert data["services"]["database"] == "healthy"


def test_health_reports_minio_state(client, monkeypatch):
    monkeypatch.setattr("app.core.storage.storage_service.ping", lambda: False)
    data = client.get("/api/v1/health").json()
    assert data["services"]["minio"] == "degraded"
    assert data["status"] == "degraded"


DETAIL_FIELDS = ("environment", "allow_anonymous_access", "version", "app_name", "timestamp")
DETAILS_KEY = "adm.health:segredo-admin-health-0123456789abcdef0123456789abcdef"
ANALYST_HEALTH_KEY = "ana.health:segredo-analista-health-0123456789abcdef0123456789abcdef"


@pytest.fixture
def health_users(monkeypatch):
    from app.core.config import ApiUser, settings
    from app.core.security import hash_api_key

    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(
                user_id="adm.health",
                role="ADMIN",
                key_hash=hash_api_key(DETAILS_KEY.split(":", 1)[1]),
            ),
            ApiUser(
                user_id="ana.health",
                role="ANALISTA",
                key_hash=hash_api_key(ANALYST_HEALTH_KEY.split(":", 1)[1]),
            ),
        ],
    )


def test_public_health_exposes_only_status_and_services(client):
    # Regra S4: o endpoint publico nao revela ambiente, politica de acesso nem versao.
    data = client.get("/api/v1/health").json()
    assert set(data) == {"status", "services"}
    for field in DETAIL_FIELDS:
        assert field not in data


def test_health_details_is_admin_only(client, health_users):
    url = "/api/v1/health/details"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"X-API-Key": ANALYST_HEALTH_KEY}).status_code == 403
    assert client.get(url, headers={"X-API-Key": "chave-invalida"}).status_code == 401


@pytest.mark.parametrize("allow_anonymous", [True, False])
def test_health_details_reports_anonymous_access_policy(
    client, monkeypatch, health_users, allow_anonymous
):
    monkeypatch.setattr("app.core.config.settings.ALLOW_ANONYMOUS_ACCESS", allow_anonymous)
    response = client.get("/api/v1/health/details", headers={"X-API-Key": DETAILS_KEY})
    assert response.status_code == 200
    assert response.json()["allow_anonymous_access"] is allow_anonymous
    assert response.json()["services"]["database"] == "healthy"
