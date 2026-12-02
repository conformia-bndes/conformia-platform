import json

import httpx
import pytest

from app.services.government_connectors import CguConnector, RfbConnector, SourceUnavailable


def test_cgu_checks_both_registries_and_returns_only_an_observation(caplog):
    paths = []

    def handler(request):
        paths.append(request.url.path)
        assert request.url.params["pagina"] == "1"
        assert request.headers["chave-api-dados"] == "fixture-only"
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
        assert CguConnector(client, "fixture-only").lookup(cnpj) == "records_reported"
    assert paths == ["/api-de-dados/ceis", "/api-de-dados/cnep"]
    assert cnpj not in caplog.text


def test_unavailable_cgu_is_never_an_empty_result(monkeypatch):
    monkeypatch.setattr("app.services.government_connectors.sleep", lambda _: None)

    def handler(request):
        code = 503 if request.url.path.endswith("cnep") else 200
        return httpx.Response(code, json=[])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceUnavailable):
            CguConnector(client, "fixture-only").lookup("12345678000190")


def test_rfb_does_not_retry_a_post_that_may_issue_a_certificate():
    calls = []

    def handler(request):
        if request.url.path.endswith("jwt-token"):
            return httpx.Response(200, json={"access_token": "fixture-only"})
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
            return httpx.Response(200, json={"access_token": "fixture-only"})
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
            CguConnector(client, "fixture-only").lookup("12345678000190")
