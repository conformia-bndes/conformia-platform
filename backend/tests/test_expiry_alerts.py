"""RF14 (#151): listagem de certidoes proximas do vencimento e avisos provisorios.

Os documentos de teste recebem `extracted_metadata` gerado pelo proprio parser IDP: se o
formato de `ExtractionResult` mudar, a consulta sobre o JSON reprova aqui, e nao em producao.
"""

from datetime import date
import json
import logging

import pytest

from app.api.v1.endpoints.documents import get_reference_date
from app.core.config import ApiUser, settings
from app.core.security import hash_api_key
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.idp.parser import extract_fields_and_evidence
from app.main import app
from app.services import expiry_service
from app.services.notifications import LogExpiryNotifier

FIXED_TODAY = date(2026, 11, 29)
EXPIRING_URL = f"{settings.API_V1_STR}/documents/expiring"
ALERTS_URL = f"{EXPIRING_URL}/alerts"
CNPJ = "12.345.678/0001-90"
RAZAO = "EMPRESA SIGILOSA DE TESTE LTDA"


def _cnd(validity_line: str) -> str:
    return (
        "CERTIDAO NEGATIVA DE DEBITOS RELATIVOS AOS TRIBUTOS FEDERAIS\n"
        "E A DIVIDA ATIVA DA UNIAO\n"
        f"Razao Social: {RAZAO}\n"
        f"CNPJ: {CNPJ}\n"
        "Emitida em: 01/11/2026\n"
        f"{validity_line}\n"
    )


def _crf(validity_line: str) -> str:
    return (
        "CERTIFICADO DE REGULARIDADE DO FGTS - CRF\n"
        f"CNPJ: {CNPJ}\n"
        "Situacao: REGULAR\n"
        f"{validity_line}\n"
    )


CEIS_WITH_SANCTION_END = (
    "Consulta ao Cadastro CEIS e CNEP\n"
    f"CNPJ: {CNPJ}\n"
    "Sancao: impedimento de licitar vigente ate 10/12/2026\n"
)
FALENCIA_WITH_VALIDITY = (
    "Certidao do Distribuidor - Falencia e Recuperacao Judicial\n"
    f"CNPJ: {CNPJ}\n"
    "Nada consta. Validade: 10/12/2026\n"
)


def _make_doc(db, doc_id: str, text: str, status: str = "COMPLETED") -> Document:
    """Documento com o JSON de extracao gerado pelo parser, como o worker grava."""
    extraction = extract_fields_and_evidence(text)
    doc = Document(
        id=doc_id,
        filename=f"{doc_id}_interno.pdf",
        original_filename=f"{doc_id}.pdf",
        content_type="application/pdf",
        file_size=1024,
        storage_path=f"s3://documents/{doc_id}_interno.pdf",
        status=status,
        extracted_text=f"TEXTO_EXTRAIDO_SIGILOSO {text}",
        extracted_metadata={"total_pages": 1, "pages": [], "extraction": extraction.model_dump()},
    )
    db.add(doc)
    db.commit()
    return doc


@pytest.fixture
def fixed_today():
    """Fixa a data de referencia dos endpoints; o valor pode ser trocado durante o teste."""
    state = {"today": FIXED_TODAY}
    app.dependency_overrides[get_reference_date] = lambda: state["today"]
    yield state
    app.dependency_overrides.pop(get_reference_date, None)


def _ids(response) -> list:
    return [item["id"] for item in response.json()["items"]]


# ------------------------------------------------------------------------------
# Contrato com o parser e tipologias
# ------------------------------------------------------------------------------


def test_query_path_matches_parser_output(db_session):
    """Alarme de schema: a consulta acha a data exatamente onde o parser a grava."""
    _make_doc(db_session, "cnd-parser", _cnd("Valida ate: 15/12/2026"))
    extraction = db_session.get(Document, "cnd-parser").extracted_metadata["extraction"]
    assert extraction["document_type"] == "CND_FEDERAL"
    assert extraction["fields"]["data_validade"]["value"] == "2026-12-15"

    total, undetermined, items = expiry_service.list_expiring(
        db_session, today=FIXED_TODAY, days=30
    )
    assert (total, undetermined) == (1, 0)
    item = items[0]
    assert item.id == "cnd-parser"
    assert item.data_validade == date(2026, 12, 15)
    assert item.days_remaining == 16
    assert item.expired is False
    assert item.cnpj == CNPJ
    assert item.validity_evidence is not None and "15/12/2026" in item.validity_evidence.text


def test_validity_types_are_derived_from_checklist():
    assert expiry_service.validity_document_types() == [
        "CNDT_TRABALHISTA",
        "CND_FEDERAL",
        "CRF_FGTS",
        "LICENCA_AMBIENTAL",
    ]


def test_custom_checklist_changes_the_listed_types(db_session, monkeypatch, tmp_path):
    """Sem lista fixa: um checklist em que so o CRF exige validade exclui a CND."""
    checklist = {
        "rules": [
            {"id": "R1", "code": "CND_FEDERAL", "category": "FISCAL", "requires_validity": False},
            {"id": "R2", "code": "CRF_FGTS", "category": "TRABALHISTA", "requires_validity": True},
        ]
    }
    rules_file = tmp_path / "checklist.json"
    rules_file.write_text(json.dumps(checklist), encoding="utf-8")
    monkeypatch.setenv("RULES_FILE_PATH", str(rules_file))

    _make_doc(db_session, "cnd", _cnd("Valida ate: 10/12/2026"))
    _make_doc(db_session, "crf", _crf("Validade: 12/12/2026"))

    assert expiry_service.validity_document_types() == ["CRF_FGTS"]
    _, _, items = expiry_service.list_expiring(db_session, today=FIXED_TODAY, days=30)
    assert [i.id for i in items] == ["crf"]


def test_types_without_validity_are_excluded_even_with_a_date(client, db_session, fixed_today):
    """CEIS (fim de sancao lido como 'ate') e Falencia ficam fora da lista e da contagem."""
    _make_doc(db_session, "ceis", CEIS_WITH_SANCTION_END)
    _make_doc(db_session, "falencia", FALENCIA_WITH_VALIDITY)
    ceis_meta = db_session.get(Document, "ceis").extracted_metadata["extraction"]
    assert ceis_meta["fields"]["data_validade"]["value"] == "2026-12-10"  # o parser grava

    body = client.get(EXPIRING_URL).json()
    assert body["items"] == []
    assert body["total"] == 0
    assert body["undetermined_count"] == 0


# ------------------------------------------------------------------------------
# Janela, vencidos, indeterminados e status
# ------------------------------------------------------------------------------


def test_lists_documents_inside_window_ordered_by_validity(client, db_session, fixed_today):
    _make_doc(db_session, "cnd-20d", _cnd("Valida ate: 19/12/2026"))
    _make_doc(db_session, "crf-5d", _crf("Validade: 04/12/2026"))
    _make_doc(db_session, "cnd-hoje", _cnd("Valida ate: 29/11/2026"))
    _make_doc(db_session, "cnd-limite", _cnd("Valida ate: 29/12/2026"))  # hoje + 30
    _make_doc(db_session, "cnd-fora", _cnd("Valida ate: 30/12/2026"))  # hoje + 31

    response = client.get(EXPIRING_URL)
    assert response.status_code == 200
    body = response.json()
    assert _ids(response) == ["cnd-hoje", "crf-5d", "cnd-20d", "cnd-limite"]
    assert body["total"] == 4
    assert body["reference_date"] == "2026-11-29"
    assert body["days"] == 30
    hoje = body["items"][0]
    assert hoje["days_remaining"] == 0 and hoje["expired"] is False
    assert hoje["data_validade"] == "2026-11-29"


def test_expired_documents_are_included_by_default(client, db_session, fixed_today):
    _make_doc(db_session, "vencida", _cnd("Valida ate: 01/11/2026"))
    _make_doc(db_session, "a-vencer", _cnd("Valida ate: 10/12/2026"))

    body = client.get(EXPIRING_URL).json()
    assert [i["id"] for i in body["items"]] == ["vencida", "a-vencer"]
    vencida = body["items"][0]
    assert vencida["expired"] is True
    assert vencida["days_remaining"] == -28

    without = client.get(f"{EXPIRING_URL}?include_expired=false").json()
    assert [i["id"] for i in without["items"]] == ["a-vencer"]
    assert without["total"] == 1


def test_documents_without_unambiguous_date_are_counted_as_undetermined(
    client, db_session, fixed_today
):
    _make_doc(db_session, "sem-data", _cnd("Situacao regular."))
    _make_doc(db_session, "duas-datas", _cnd("Valida ate 10/12/2026. Validade 30/06/2027"))
    _make_doc(db_session, "data-impossivel", _cnd("Valida ate: 31/02/2027"))
    _make_doc(db_session, "ok", _cnd("Valida ate: 10/12/2026"))

    body = client.get(EXPIRING_URL).json()
    assert _ids_from(body) == ["ok"]
    assert body["undetermined_count"] == 3


def _ids_from(body: dict) -> list:
    return [item["id"] for item in body["items"]]


def test_only_completed_documents_are_considered(client, db_session, fixed_today):
    _make_doc(db_session, "processando", _cnd("Valida ate: 10/12/2026"), status="PROCESSING")
    _make_doc(db_session, "falhou", _cnd("Valida ate: 10/12/2026"), status="EXTRACTION_FAILED")
    _make_doc(db_session, "pendente", _cnd("Situacao regular."), status="PENDING")
    db_session.add(
        Document(
            id="sem-metadados",
            filename="x.pdf",
            original_filename="x.pdf",
            content_type="application/pdf",
            file_size=1,
            storage_path="s3://documents/x.pdf",
            status="FAILED",
            extracted_metadata={"error": "Falha ao extrair conteudo do documento."},
        )
    )
    db_session.commit()

    body = client.get(EXPIRING_URL).json()
    assert body["items"] == []
    assert body["total"] == 0
    assert body["undetermined_count"] == 0


# ------------------------------------------------------------------------------
# Parametros, paginacao, rota e exposicao de dados
# ------------------------------------------------------------------------------


def test_days_defaults_to_setting_and_can_be_overridden(
    client, db_session, fixed_today, monkeypatch
):
    _make_doc(db_session, "cnd-10d", _cnd("Valida ate: 09/12/2026"))
    _make_doc(db_session, "cnd-40d", _cnd("Valida ate: 08/01/2027"))

    monkeypatch.setattr(settings, "EXPIRY_ALERT_DAYS", 15)
    body = client.get(EXPIRING_URL).json()
    assert body["days"] == 15
    assert _ids_from(body) == ["cnd-10d"]

    body = client.get(f"{EXPIRING_URL}?days=60").json()
    assert body["days"] == 60
    assert _ids_from(body) == ["cnd-10d", "cnd-40d"]


@pytest.mark.parametrize("days", ["0", "-1", "366", "abc"])
def test_days_out_of_range_is_rejected(client, days):
    assert client.get(f"{EXPIRING_URL}?days={days}").status_code == 422


def test_pagination_reports_filtered_total(client, db_session, fixed_today):
    for day in range(1, 6):
        _make_doc(db_session, f"cnd-{day:02d}", _cnd(f"Valida ate: {day:02d}/12/2026"))

    body = client.get(f"{EXPIRING_URL}?skip=1&limit=2").json()
    assert body["total"] == 5
    assert _ids_from(body) == ["cnd-02", "cnd-03"]


def test_expiring_route_is_not_captured_by_document_id(client, db_session, fixed_today):
    response = client.get(EXPIRING_URL)
    assert response.status_code == 200
    assert set(response.json()) == {
        "reference_date",
        "days",
        "total",
        "undetermined_count",
        "items",
    }


def test_response_does_not_expose_internal_data(client, db_session, fixed_today):
    """AUD-15: sem storage_path, nome interno, texto extraido, metadados brutos ou erros."""
    _make_doc(db_session, "cnd-aud15", _cnd("Valida ate: 10/12/2026"))
    response = client.get(EXPIRING_URL)
    assert response.status_code == 200
    for forbidden in (
        "storage_path",
        "s3://",
        "/tmp",
        "_interno",
        "TEXTO_EXTRAIDO_SIGILOSO",
        "extracted_metadata",
        "full_text_preview",
        '"error"',
    ):
        assert forbidden not in response.text
    assert set(response.json()["items"][0]) == {
        "id",
        "original_filename",
        "document_type",
        "cnpj",
        "data_validade",
        "days_remaining",
        "expired",
        "validity_evidence",
    }


def test_listing_does_not_emit_alerts(client, db_session, fixed_today):
    _make_doc(db_session, "cnd", _cnd("Valida ate: 10/12/2026"))
    assert client.get(EXPIRING_URL).status_code == 200
    assert db_session.query(AuditLog).count() == 0


# ------------------------------------------------------------------------------
# Avisos provisorios (POST /documents/expiring/alerts)
# ------------------------------------------------------------------------------


def _alert_rows(db):
    return (
        db.query(AuditLog)
        .filter(AuditLog.action == expiry_service.EXPIRY_ALERT_ACTION)
        .order_by(AuditLog.entity_id)
        .all()
    )


def test_two_consecutive_calls_do_not_duplicate_alerts(client, db_session, fixed_today):
    _make_doc(db_session, "cnd-a", _cnd("Valida ate: 10/12/2026"))
    _make_doc(db_session, "cnd-vencida", _cnd("Valida ate: 01/11/2026"))
    _make_doc(db_session, "cnd-fora", _cnd("Valida ate: 30/06/2027"))
    _make_doc(db_session, "sem-data", _cnd("Situacao regular."))

    first = client.post(ALERTS_URL)
    assert first.status_code == 200
    assert first.json() == {
        "reference_date": "2026-11-29",
        "days": 30,
        "emitted": 2,
        "already_emitted": 0,
    }

    second = client.post(ALERTS_URL)
    assert second.status_code == 200
    assert second.json()["emitted"] == 0
    assert second.json()["already_emitted"] == 2

    rows = _alert_rows(db_session)
    assert [(r.entity_id, r.details["stage"]) for r in rows] == [
        ("cnd-a", "EXPIRING"),
        ("cnd-vencida", "EXPIRED"),
    ]
    assert rows[0].details["data_validade"] == "2026-12-10"
    assert rows[0].details["threshold_days"] == 30
    assert rows[0].performed_by == "dev_default_user"


def test_crossing_the_validity_date_emits_a_new_expired_alert(client, db_session, fixed_today):
    _make_doc(db_session, "cnd", _cnd("Valida ate: 10/12/2026"))
    assert client.post(ALERTS_URL).json()["emitted"] == 1

    fixed_today["today"] = date(2026, 12, 11)
    after = client.post(ALERTS_URL).json()
    assert (after["emitted"], after["already_emitted"]) == (1, 0)
    assert [r.details["stage"] for r in _alert_rows(db_session)] == ["EXPIRING", "EXPIRED"]

    again = client.post(ALERTS_URL).json()
    assert (again["emitted"], again["already_emitted"]) == (0, 1)


def test_alert_log_has_no_personal_or_company_data(client, db_session, fixed_today, caplog):
    _make_doc(db_session, "cnd-log", _cnd("Valida ate: 10/12/2026"))
    with caplog.at_level(logging.WARNING, logger="app.services.notifications"):
        assert client.post(ALERTS_URL).status_code == 200
    assert "doc_id=cnd-log" in caplog.text
    assert "estagio=EXPIRING" in caplog.text
    assert CNPJ not in caplog.text
    assert RAZAO not in caplog.text
    assert "cnd-log.pdf" not in caplog.text


def test_emit_service_does_not_commit(db_session):
    """O chamador controla a transacao: sem commit, o rollback desfaz os registros."""
    _make_doc(db_session, "cnd", _cnd("Valida ate: 10/12/2026"))
    emitted, already = expiry_service.emit_expiry_alerts(
        db_session, LogExpiryNotifier(), today=FIXED_TODAY, days=30, performed_by="teste"
    )
    assert (emitted, already) == (1, 0)
    db_session.rollback()
    assert _alert_rows(db_session) == []


# ------------------------------------------------------------------------------
# RBAC em modo producao
# ------------------------------------------------------------------------------

RBAC_KEYS = {
    "analista": "ana.expiry:segredo-analista-expiry-0123456789abcdef0123456789abcdef",
    "auditor": "aud.expiry:segredo-auditor-expiry-0123456789abcdef0123456789abcdef",
}


@pytest.fixture
def production_mode(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ALLOW_ANONYMOUS_ACCESS", False)
    monkeypatch.setattr(
        settings,
        "API_USERS",
        [
            ApiUser(
                user_id="ana.expiry",
                role="ANALISTA",
                key_hash=hash_api_key(RBAC_KEYS["analista"].split(":", 1)[1]),
            ),
            ApiUser(
                user_id="aud.expiry",
                role="AUDITOR",
                key_hash=hash_api_key(RBAC_KEYS["auditor"].split(":", 1)[1]),
            ),
        ],
    )


def test_alerts_require_credentials(client, production_mode):
    assert client.post(ALERTS_URL).status_code == 401


def test_auditor_cannot_emit_alerts_but_can_list(client, db_session, production_mode, fixed_today):
    _make_doc(db_session, "cnd", _cnd("Valida ate: 10/12/2026"))
    headers = {"X-API-Key": RBAC_KEYS["auditor"]}
    assert client.post(ALERTS_URL, headers=headers).status_code == 403
    assert _alert_rows(db_session) == []
    listing = client.get(EXPIRING_URL, headers=headers)
    assert listing.status_code == 200
    assert _ids(listing) == ["cnd"]


def test_analista_emits_alerts_with_real_executor(client, db_session, production_mode, fixed_today):
    _make_doc(db_session, "cnd", _cnd("Valida ate: 10/12/2026"))
    response = client.post(ALERTS_URL, headers={"X-API-Key": RBAC_KEYS["analista"]})
    assert response.status_code == 200
    assert response.json()["emitted"] == 1
    row = _alert_rows(db_session)[0]
    assert row.performed_by == "ana.expiry"
    assert row.details["actor_role"] == "ANALISTA"
