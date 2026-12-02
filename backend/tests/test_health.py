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


@pytest.mark.parametrize("allow_anonymous", [True, False])
def test_health_reports_anonymous_access_policy(client, monkeypatch, allow_anonymous):
    monkeypatch.setattr("app.core.config.settings.ALLOW_ANONYMOUS_ACCESS", allow_anonymous)
    data = client.get("/api/v1/health").json()
    assert data["allow_anonymous_access"] is allow_anonymous
