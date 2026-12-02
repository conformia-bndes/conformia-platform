"""Schemas da listagem e dos avisos de certidoes proximas do vencimento (RF14 / #151).

Os campos sao explicitos: caminho interno de armazenamento, nome interno do arquivo, texto
extraido, metadados brutos e mensagens de erro nao fazem parte destas respostas (AUD-15).
"""

from datetime import date
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.evidence import PageEvidence


class ExpiringDocumentItem(BaseModel):
    """Certidao com data de validade dentro da janela de antecedencia (ou ja vencida)."""

    model_config = ConfigDict(from_attributes=True)

    id: str = Field(..., description="Identificador unico (UUID) do documento")
    original_filename: str = Field(..., description="Nome original do arquivo enviado")
    document_type: str = Field(..., description="Tipologia identificada (ex.: CND_FEDERAL)")
    cnpj: Optional[str] = Field(default=None, description="CNPJ extraido do documento")
    data_validade: date = Field(..., description="Data de validade extraida (ISO 8601)")
    days_remaining: int = Field(
        ...,
        description="Dias ate o vencimento a partir da data de referencia (negativo se vencido)",
    )
    expired: bool = Field(..., description="Verdadeiro quando a validade e anterior a referencia")
    validity_evidence: Optional[PageEvidence] = Field(
        default=None, description="Pagina e trecho literal de onde a validade foi extraida"
    )


class ExpiringDocumentsResponse(BaseModel):
    """Resposta paginada da consulta de certidoes proximas do vencimento."""

    reference_date: date = Field(..., description="Data de referencia ('hoje') usada no calculo")
    days: int = Field(..., ge=1, description="Antecedencia aplicada, em dias")
    total: int = Field(..., ge=0, description="Total de certidoes que atendem ao filtro")
    undetermined_count: int = Field(
        ...,
        ge=0,
        description=(
            "Certidoes de tipologia que exige validade, processadas, mas sem data de validade "
            "inequivoca (ausente, ambigua ou invalida). Nunca sao tratadas como validas."
        ),
    )
    items: List[ExpiringDocumentItem] = Field(
        default_factory=list, description="Pagina de certidoes ordenada pela validade mais proxima"
    )


class ExpiryAlertsResponse(BaseModel):
    """Resultado de uma emissao de avisos provisorios de vencimento."""

    reference_date: date = Field(..., description="Data de referencia ('hoje') usada no calculo")
    days: int = Field(..., ge=1, description="Antecedencia aplicada, em dias")
    queued: Optional[int] = Field(default=None, ge=0, description="Avisos reservados para SMTP")
    emitted: int = Field(..., ge=0, description="Avisos locais emitidos nesta chamada")
    already_emitted: int = Field(
        ..., ge=0, description="Certidoes da janela ja avisadas anteriormente (nao repetidas)"
    )
