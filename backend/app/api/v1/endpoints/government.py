"""Authorized, explicit lookup using the company already linked to a document."""

import logging
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import StringConstraints, TypeAdapter
from sqlalchemy.orm import Session

from app.core.security import Principal, require_read_access, require_role
from app.db.models.compliance import AuditLog
from app.db.models.document import Document
from app.db.session import get_db
from app.idp.parser import extract_fields_and_evidence
from app.schemas.error import HTTPErrorResponse
from app.services import government_connectors

router = APIRouter()
logger = logging.getLogger(__name__)
cnpj_format = TypeAdapter(Annotated[str, StringConstraints(pattern=r"^[0-9]{14}$")])


@router.get("", dependencies=[Depends(require_read_access)])
def providers() -> dict[government_connectors.Source, government_connectors.Mode]:
    return {
        source: government_connectors.source_mode(source)
        for source in government_connectors.SOURCES
    }


@router.post(
    "/{source}/documents/{document_id}",
    response_model=government_connectors.LookupResult,
    response_model_exclude_none=True,
    responses={
        400: {"model": HTTPErrorResponse, "description": "CNPJ ausente na extracao."},
        409: {"model": HTTPErrorResponse, "description": "Documento ou solicitacao indisponivel."},
    },
)
def query_document(
    source: government_connectors.Source,
    document_id: UUID,
    response: Response,
    authorize_issuance: bool = False,
    db: Session = Depends(get_db),
    actor: Principal = Depends(require_role("ANALISTA", "ADMIN")),
) -> government_connectors.LookupResult:
    response.headers["Cache-Control"] = "no-store"
    # Emissao de nova CND e decisao restrita ao ADMIN, independentemente do modo do conector.
    if authorize_issuance and actor.role != "ADMIN":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Somente ADMIN pode autorizar a emissao de nova CND.",
        )
    doc = db.get(Document, str(document_id))
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Documento nao encontrado.")
    mode = government_connectors.source_mode(source)
    cpf = None
    if mode == "live":
        if source == "rfb":
            cpf = government_connectors.analyst_cpf(actor.user_id)
            if cpf is None:
                raise HTTPException(
                    403, detail="Analista sem vinculo homologado para consultar CND."
                )
            if not authorize_issuance:
                raise HTTPException(
                    409, detail="Confirme a possibilidade de emissao de uma nova CND."
                )
        if doc.status != "COMPLETED":
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Aguarde a extracao do documento.")
        extracted_text = doc.extracted_text
        parsed = extract_fields_and_evidence(
            extracted_text if isinstance(extracted_text, str) else ""
        )
        field = parsed.fields.get("cnpj")
        try:
            if field is None:
                raise ValueError("Campo ausente.")
            cnpj = cnpj_format.validate_python(field.value.translate(str.maketrans("", "", "./-")))
        except (ValueError, AttributeError) as exc:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, detail="CNPJ ausente na extracao."
            ) from exc
    else:
        cnpj = ""

    request_id = str(uuid4())
    details = {
        "source": source,
        "mode": mode,
        "request_id": request_id,
        "authorize_issuance": authorize_issuance,
        "actor_role": actor.role,
    }
    environment = government_connectors.provider_environment(source, mode)
    if environment is not None:
        details["provider_environment"] = environment
    db.add(
        AuditLog(
            entity_type="DOCUMENT",
            entity_id=doc.id,
            performed_by=actor.user_id,
            action="GOVERNMENT_LOOKUP_REQUESTED",
            details=details,
        )
    )
    db.commit()
    try:
        result = government_connectors.lookup(source, cnpj, cpf)
    except Exception as exc:
        # Falha inesperada do conector: a trilha fecha com RESULT (nunca REQUESTED orfao) e o
        # cliente recebe erro tipado, sem laudo e sem detalhes internos.
        # O log leva apenas o request_id gerado no servidor (correlaciona com a trilha de
        # auditoria), nunca o valor de source vindo da requisicao.
        logger.warning(
            "Consulta governamental falhou: request_id=%s failure_type=%s",
            request_id,
            type(exc).__name__,
        )
        db.add(
            AuditLog(
                entity_type="DOCUMENT",
                entity_id=doc.id,
                performed_by=actor.user_id,
                action="GOVERNMENT_LOOKUP_RESULT",
                details={
                    "source": source,
                    "mode": mode,
                    "observation": "not_available",
                    "error": "connector_unavailable",
                    "request_id": request_id,
                },
            )
        )
        db.commit()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Consulta indisponivel no momento. Tente novamente em instantes.",
        ) from exc
    db.add(
        AuditLog(
            entity_type="DOCUMENT",
            entity_id=doc.id,
            performed_by=actor.user_id,
            action="GOVERNMENT_LOOKUP_RESULT",
            details={**result.model_dump(exclude_none=True), "request_id": request_id},
        )
    )
    db.commit()
    return result
