import json
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import ApiUser, settings
from app.core.security import hash_api_key
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.services.government_connectors import CguConnector, RfbConnector, SourceUnavailable


def test_cgu_checks_both_registries_and_returns_only_an_observation(caplog):
    paths = []

    def handler(request):
        paths.append(request.url.path)
        assert request.url.params["pagina"] == "1"
        assert request.headers["chave-api-dados"] == "fixture-only-0123456789abcdef0123456789abcdef"
        return httpx.Response(
            200,
            json=(
                [{"id": 123, "sancionado": {"codigoFormatado": "12.345.678/0001-90"}}]
                if request.url.path.endswith("cnep")
                else []
            ),
        )

    cnpj = "12345678000190"
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert (
            CguConnector(client, "fixture-only-0123456789abcdef0123456789abcdef").lookup(cnpj)
            == "records_reported"
        )
    assert paths == ["/api-de-dados/ceis", "/api-de-dados/cnep"]
    assert cnpj not in caplog.text


def test_unavailable_cgu_is_never_an_empty_result(monkeypatch):
    monkeypatch.setattr("app.services.government_connectors.sleep", lambda _: None)

    def handler(request):
        code = 503 if request.url.path.endswith("cnep") else 200
        return httpx.Response(code, json=[])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceUnavailable):
            CguConnector(client, "fixture-only-0123456789abcdef0123456789abcdef").lookup(
                "12345678000190"
            )


def test_rfb_does_not_retry_a_post_that_may_issue_a_certificate():
    calls = []

    def handler(request):
        if request.url.path.endswith("jwt-token"):
            return httpx.Response(
                200, json={"access_token": "fixture-only-0123456789abcdef0123456789abcdef"}
            )
        calls.append(request)
        assert json.loads(request.content)["GerarCertidaoPdf"] is False
        assert request.headers["x-cpf-usuario"] == "11144477735"
        return httpx.Response(503)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceUnavailable):
            RfbConnector(client, "11144477735").lookup("12345678000190")
    assert len(calls) == 1


def test_rfb_resumes_pending_query_with_same_key_and_matches_company(monkeypatch):
    monkeypatch.setattr("app.services.government_connectors.sleep", lambda _: None)
    requests = []

    def handler(request):
        if request.url.path.endswith("jwt-token"):
            return httpx.Response(
                200, json={"access_token": "fixture-only-0123456789abcdef0123456789abcdef"}
            )
        data = json.loads(request.content)
        requests.append(data)
        if "Chave" not in data:
            return httpx.Response(201, json={"Status": 7, "Chave": "fixture-continuation"})
        return httpx.Response(
            200,
            json={
                "Status": 1,
                "Certidao": {
                    "DataValidade": "2026-12-20T10:30:00",
                    "ContribuinteCertidao": "12345678000190",
                },
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert (
            RfbConnector(client, "11144477735").lookup("12345678000271") == "certificate_reported"
        )
    assert len(requests) == 2
    assert requests[1] == {**requests[0], "Chave": "fixture-continuation"}


def test_cgu_refuses_records_from_another_company():
    def handler(request):
        return httpx.Response(
            200, json=[{"id": 123, "sancionado": {"codigoFormatado": "12.345.678/0002-71"}}]
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceUnavailable):
            CguConnector(client, "fixture-only-0123456789abcdef0123456789abcdef").lookup(
                "12345678000190"
            )


@pytest.mark.parametrize(
    ("mode", "environment", "expected_observation"),
    [
        ("live", "homologation", "certificate_reported"),
        ("live", "production", "certificate_reported"),
        ("sandbox", None, "demonstration"),
    ],
)
def test_lookup_records_provider_environment_in_response_and_audit(
    client, db_session, monkeypatch, mode, environment, expected_observation
):
    key = "fixture-only-0123456789abcdef0123456789abcdef"
    user_id = "admin.fixture"
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [ApiUser(user_id=user_id, role="ADMIN", key_hash=hash_api_key(key))],
    )
    monkeypatch.setattr(settings, "GOVERNMENT_CONNECTOR_MODE", mode)
    if environment is not None:
        monkeypatch.setattr(settings, "RFB_CND_ENVIRONMENT", environment)
    monkeypatch.setattr(
        settings, "RFB_CND_CLIENT_ID", SecretStr("fixture-only-0123456789abcdef0123456789abcdef")
    )
    monkeypatch.setattr(
        settings,
        "RFB_CND_CLIENT_SECRET",
        SecretStr("fixture-only-0123456789abcdef0123456789abcdef"),
    )
    monkeypatch.setattr(settings, "RFB_CND_OAUTH_HOST", "production")
    monkeypatch.setattr(settings, "RFB_CND_PATH", "certidao")
    monkeypatch.setattr(
        settings, "RFB_CND_AUTHORIZED_USERS", SecretStr(json.dumps({user_id: "11144477735"}))
    )

    def fake_lookup(self, cnpj):
        assert cnpj == "12345678000190"
        return "certificate_reported"

    monkeypatch.setattr(RfbConnector, "lookup", fake_lookup)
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
    response = client.post(
        f"/api/v1/government/rfb/documents/{document_id}",
        params={"authorize_issuance": "true"},
        headers={"X-API-Key": f"{user_id}:{key}"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["observation"] == expected_observation
    expected = {} if environment is None else {"provider_environment": environment}
    assert result == {
        "source": "rfb",
        "mode": mode,
        "observation": expected_observation,
        "manual_review_required": True,
        **expected,
    }
    actions = {
        row.action: row.details
        for row in db_session.query(AuditLog).filter_by(entity_id=document_id).all()
    }
    requested = actions["GOVERNMENT_LOOKUP_REQUESTED"]
    assert requested == {
        "source": "rfb",
        "mode": mode,
        "request_id": requested["request_id"],
        "authorize_issuance": True,
        "actor_role": "ADMIN",
        **expected,
    }
    assert actions["GOVERNMENT_LOOKUP_RESULT"] == {**result, "request_id": requested["request_id"]}
