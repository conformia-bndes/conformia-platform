"""Regressoes da consulta governamental: emissao restrita ao ADMIN e auditada (S5) e erro de
conector tipado sem 500 nem trilha orfa (Y10)."""

from uuid import uuid4

import pytest

from app.core.config import ApiUser, settings
from app.core.security import hash_api_key
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.services import government_connectors

ANALYST_KEY = "ana.gov:segredo-analista-gov-0123456789abcdef0123456789abcdef"
ADMIN_KEY = "adm.gov:segredo-admin-gov-0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def gov_users(monkeypatch):
    monkeypatch.setattr(settings, "ALLOW_ANONYMOUS_ACCESS", False)
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(
                user_id="ana.gov",
                role="ANALISTA",
                key_hash=hash_api_key(ANALYST_KEY.split(":", 1)[1]),
            ),
            ApiUser(
                user_id="adm.gov",
                role="ADMIN",
                key_hash=hash_api_key(ADMIN_KEY.split(":", 1)[1]),
            ),
        ],
    )


@pytest.fixture
def completed_document(db_session):
    document_id = str(uuid4())
    db_session.add(
        Document(
            id=document_id,
            filename="sample.pdf",
            original_filename="sample.pdf",
            content_type="application/pdf",
            file_size=1,
            storage_path="sample.pdf",
            status="COMPLETED",
            extracted_text="CNPJ: 12.345.678/0001-90",
        )
    )
    db_session.commit()
    return document_id


def _lookup(client, document_id, key, **params):
    return client.post(
        f"/api/v1/government/rfb/documents/{document_id}",
        params=params,
        headers={"X-API-Key": key},
    )


def _audit_actions(db_session, document_id):
    rows = db_session.query(AuditLog).filter_by(entity_id=document_id).all()
    return {row.action: row.details for row in rows}


def test_analyst_cannot_authorize_issuance(client, db_session, completed_document, monkeypatch):
    monkeypatch.setattr(settings, "GOVERNMENT_CONNECTOR_MODE", "sandbox")
    response = _lookup(client, completed_document, ANALYST_KEY, authorize_issuance="true")
    assert response.status_code == 403
    assert _audit_actions(db_session, completed_document) == {}


def test_analyst_without_flag_still_gets_a_lookup(
    client, db_session, completed_document, monkeypatch
):
    monkeypatch.setattr(settings, "GOVERNMENT_CONNECTOR_MODE", "sandbox")
    response = _lookup(client, completed_document, ANALYST_KEY)
    assert response.status_code == 200


def test_admin_issuance_is_audited_with_flag_and_actor(
    client, db_session, completed_document, monkeypatch
):
    monkeypatch.setattr(settings, "GOVERNMENT_CONNECTOR_MODE", "sandbox")
    response = _lookup(client, completed_document, ADMIN_KEY, authorize_issuance="true")
    assert response.status_code == 200, response.text

    actions = _audit_actions(db_session, completed_document)
    requested = actions["GOVERNMENT_LOOKUP_REQUESTED"]
    assert requested["authorize_issuance"] is True
    assert requested["actor_role"] == "ADMIN"
    rows = db_session.query(AuditLog).filter_by(entity_id=completed_document).all()
    assert {row.performed_by for row in rows} == {"adm.gov"}


def test_connector_failure_is_typed_503_and_closes_the_audit_trail(
    client, db_session, completed_document, monkeypatch
):
    monkeypatch.setattr(settings, "GOVERNMENT_CONNECTOR_MODE", "sandbox")

    def exploding_lookup(source, cnpj, cpf=None):
        raise RuntimeError("detalhe interno do conector 10.0.0.7")

    monkeypatch.setattr(government_connectors, "lookup", exploding_lookup)
    response = _lookup(client, completed_document, ANALYST_KEY)

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Consulta indisponivel no momento. Tente novamente em instantes."
    )
    assert "10.0.0.7" not in response.text
    actions = _audit_actions(db_session, completed_document)
    assert "GOVERNMENT_LOOKUP_REQUESTED" in actions
    result = actions["GOVERNMENT_LOOKUP_RESULT"]
    assert result["observation"] == "not_available"
    assert result["error"] == "connector_unavailable"
    assert result["request_id"] == actions["GOVERNMENT_LOOKUP_REQUESTED"]["request_id"]
