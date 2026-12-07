from fastapi import APIRouter, Depends
from app.api.v1.endpoints import (
    analytics,
    compliance,
    documents,
    government,
    harness,
    health,
    portfolio,
    readiness,
    reviews,
)
from app.core.security import verify_api_key
from app.schemas.error import HTTPErrorResponse

api_router = APIRouter()

# Respostas de erro comuns, declaradas no OpenAPI para todas as rotas protegidas.
PROTECTED_RESPONSES = {
    401: {"model": HTTPErrorResponse, "description": "Chave de API ausente ou invalida."},
    403: {"model": HTTPErrorResponse, "description": "Perfil sem permissao para a operacao."},
    404: {"model": HTTPErrorResponse, "description": "Recurso nao encontrado."},
}

api_router.include_router(
    government.router,
    prefix="/government",
    tags=["Fontes governamentais"],
    dependencies=[Depends(verify_api_key)],
    responses=PROTECTED_RESPONSES,
)

api_router.include_router(
    analytics.router,
    prefix="/analytics",
    tags=["Indicadores"],
    dependencies=[Depends(verify_api_key)],
    responses=PROTECTED_RESPONSES,
)

api_router.include_router(health.router, prefix="/health", tags=["Saude & Diagnosticos"])

api_router.include_router(
    readiness.router,
    prefix="/readiness",
    tags=["Prontidao operacional"],
    responses=PROTECTED_RESPONSES,
)

api_router.include_router(
    portfolio.router,
    prefix="/portfolio",
    tags=["Carteira e monitoramento"],
    dependencies=[Depends(verify_api_key)],
    responses=PROTECTED_RESPONSES,
)

api_router.include_router(
    documents.router,
    prefix="/documents",
    tags=["Documentos & Ingestao IDP"],
    dependencies=[Depends(verify_api_key)],
    responses=PROTECTED_RESPONSES,
)

api_router.include_router(
    harness.router,
    prefix="/documents",
    tags=["Harness observavel"],
    dependencies=[Depends(verify_api_key)],
    responses=PROTECTED_RESPONSES,
)

api_router.include_router(
    reviews.router,
    prefix="/compliance/reviews",
    tags=["Revisao Humana (Maker-Checker)"],
    dependencies=[Depends(verify_api_key)],
    responses=PROTECTED_RESPONSES,
)

api_router.include_router(
    compliance.router,
    prefix="/compliance",
    tags=["Conformidade & Auditoria"],
    dependencies=[Depends(verify_api_key)],
    responses=PROTECTED_RESPONSES,
)
