"""Application configuration module using pydantic-settings."""

import json
import logging
import re
from functools import lru_cache
from typing import Annotated, List, Literal, Union
from urllib.parse import quote
from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

logger = logging.getLogger(__name__)

UserRole = Literal["ANALISTA", "AUDITOR", "ADMIN"]

# Minimo aceito de iteracoes PBKDF2 para hashes de chave configurados em API_USERS.
MIN_API_KEY_HASH_ITERATIONS = 100_000


class ApiUser(BaseModel):
    """
    Usuario identificado por chave de API pessoal ("<user_id>:<segredo>"). So o hash
    PBKDF2-HMAC-SHA256 do segredo, com sal proprio, e configurado; a chave fica com o
    usuario (gerada por scripts/create_api_user.py).
    """

    user_id: str = Field(pattern=r"^[a-z0-9._-]{3,64}$")
    role: UserRole
    # Formato: pbkdf2_sha256$<iteracoes>$<sal hex 32>$<hash hex 64>
    key_hash: str = Field(pattern=r"^pbkdf2_sha256\$[0-9]{6,7}\$[0-9a-f]{32}\$[0-9a-f]{64}$")

    @field_validator("key_hash")
    @classmethod
    def reject_weak_iterations(cls, value: str) -> str:
        if int(value.split("$")[1]) < MIN_API_KEY_HASH_ITERATIONS:
            raise ValueError(
                f"key_hash com menos de {MIN_API_KEY_HASH_ITERATIONS} iteracoes PBKDF2."
            )
        return value


def _with_explicit_postgres_driver(url: str) -> str:
    """
    Fixa o driver psycopg2 (o instalado pelo projeto) em URLs PostgreSQL sem driver.
    A partir do SQLAlchemy 2.1, "postgresql://" passa a usar o psycopg 3 por padrao, que
    nao e dependencia do backend; a URL explicita independe da versao do SQLAlchemy.
    """
    for scheme in ("postgresql://", "postgres://"):
        if url.startswith(scheme):
            return "postgresql+psycopg2://" + url[len(scheme) :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=True, extra="ignore"
    )

    # Informações do Projeto
    PROJECT_NAME: str = "Conform.IA BNDES Platform"
    VERSION: str = "1.1.3"  # x-release-please-version
    API_V1_STR: str = "/api/v1"
    # Padroes seguros: sem .env explicito a aplicacao sobe como producao, sem DEBUG e sem
    # acesso anonimo. Desenvolvimento local liga cada um deles de forma explicita (.env.example).
    ENVIRONMENT: Literal["development", "test", "production"] = "production"
    DEBUG: bool = False
    # Opt-in para aceitar requisicoes sem chave (sondagem local, testes). A revisao humana
    # nunca aceita acesso anonimo, qualquer que seja este valor.
    ALLOW_ANONYMOUS_ACCESS: bool = False
    # Teto do corpo de qualquer requisicao, aplicado pela propria API (nao apenas pelo proxy).
    MAX_REQUEST_BODY_BYTES: int = Field(default=52 * 1024 * 1024, ge=1024)
    # Segredos: obrigatorios e sem valor default no codigo (definidos via .env / ambiente)
    SECRET_KEY: str
    API_KEY: str
    # Usuarios com chave pessoal (JSON). Necessarios para revisao humana e segregacao.
    API_USERS: Annotated[List[ApiUser], NoDecode] = []

    @field_validator("API_USERS", mode="before")
    @classmethod
    def parse_api_users(cls, v: Union[str, List]) -> List:
        if isinstance(v, str):
            raw = v.strip()
            if len(raw) >= 2 and raw[0] == "'" and raw[-1] == "'":
                raw = raw[1:-1].strip()
            return json.loads(raw) if raw else []
        return v

    @field_validator("API_USERS")
    @classmethod
    def reject_duplicate_api_users(cls, users: List[ApiUser]) -> List[ApiUser]:
        if len({u.user_id for u in users}) != len(users):
            raise ValueError("API_USERS contem user_id duplicado.")
        if len({u.key_hash for u in users}) != len(users):
            raise ValueError("API_USERS contem o mesmo key_hash para mais de um usuario.")
        return users

    # CORS
    ALLOWED_ORIGINS: Union[List[str], str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        origins: List[str] | None = None
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                try:
                    origins = json.loads(v)
                except json.JSONDecodeError:
                    logger.warning(
                        "ALLOWED_ORIGINS comeca com '[' mas nao e JSON valido; "
                        "usando lista separada por virgulas."
                    )
            if origins is None:
                origins = [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, list):
            origins = v
        else:
            origins = []
        # Autenticacao por cabecalho X-API-Key: a origem precisa ser explicita. "*" nao e aceito.
        if any(str(origin).strip() == "*" for origin in origins):
            raise ValueError("ALLOWED_ORIGINS nao aceita '*'; liste as origens explicitamente.")
        return origins

    # Banco de Dados PostgreSQL
    POSTGRES_SERVER: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "conformia_user"
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str = "conformia_db"
    DATABASE_URL: Union[str, None] = None
    # Pool de conexoes POR PROCESSO. O total de conexoes e
    # (workers do uvicorn + processos do Celery) x (DB_POOL_SIZE + DB_MAX_OVERFLOW) e precisa
    # ficar abaixo do max_connections do Postgres (100 por padrao).
    DB_POOL_SIZE: int = Field(default=5, ge=1, le=50)
    DB_MAX_OVERFLOW: int = Field(default=5, ge=0, le=50)
    DB_POOL_TIMEOUT: int = Field(default=5, ge=1, le=60)

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def assemble_db_connection(cls, v: Union[str, None], info) -> str:
        if isinstance(v, str) and v:
            return _with_explicit_postgres_driver(v)
        # Extrai valores para montar a URL caso DATABASE_URL não seja passada explicitamente
        values = info.data
        user = values.get("POSTGRES_USER", "conformia_user")
        password = quote(values.get("POSTGRES_PASSWORD", ""), safe="")
        user = quote(user, safe="")
        server = values.get("POSTGRES_SERVER", "postgres")
        port = values.get("POSTGRES_PORT", 5432)
        db = values.get("POSTGRES_DB", "conformia_db")
        return _with_explicit_postgres_driver(
            f"postgresql://{user}:{password}@{server}:{port}/{db}"
        )

    # Cache e Filas - Redis & Celery
    REDIS_PASSWORD: Union[str, None] = None
    REDIS_URL: Union[str, None] = None
    CELERY_BROKER_URL: Union[str, None] = None
    CELERY_RESULT_BACKEND: Union[str, None] = None
    WEB_CONCURRENCY: int = Field(default=2, ge=1, le=32)
    CELERY_CONCURRENCY: int = Field(default=2, ge=1, le=32)

    @field_validator("REDIS_URL", mode="before")
    @classmethod
    def assemble_redis_url(cls, v: Union[str, None], info) -> str:
        if isinstance(v, str) and v:
            return v
        password = info.data.get("REDIS_PASSWORD")
        if password:
            return f"redis://:{quote(password, safe='')}@redis:6379/0"
        return "redis://redis:6379/0"

    @field_validator("CELERY_BROKER_URL", mode="before")
    @classmethod
    def assemble_broker_url(cls, v: Union[str, None], info) -> str:
        if isinstance(v, str) and v:
            return v
        return info.data.get("REDIS_URL") or "redis://redis:6379/0"

    @field_validator("CELERY_RESULT_BACKEND", mode="before")
    @classmethod
    def assemble_backend_url(cls, v: Union[str, None], info) -> str:
        if isinstance(v, str) and v:
            return v
        return info.data.get("REDIS_URL") or "redis://redis:6379/0"

    # Armazenamento de Objetos - MinIO
    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ROOT_USER: str
    MINIO_ROOT_PASSWORD: str
    MINIO_BUCKET_NAME: str = "documents"
    MINIO_USE_SSL: bool = False
    UPLOAD_TOTAL_TIMEOUT_SECONDS: float = Field(default=8.0, gt=0)

    # Motor de Regras e IDP
    RULES_PATH: str = "/rules/schemas"
    TESSERACT_CMD: Union[str, None] = None
    # Teto de paginas por PDF: acima dele o upload e recusado (413) antes de qualquer OCR.
    MAX_PDF_PAGES: int = Field(default=50, ge=1)
    # Prazo maximo para documento em PROCESSING antes de expirar para EXTRACTION_FAILED
    # (deve superar task_time_limit=600s do worker Celery).
    PROCESSING_TIMEOUT_SECONDS: int = Field(default=900, ge=30)
    # RF14 (#151): antecedencia, em dias, para listar e avisar certidoes proximas do vencimento.
    EXPIRY_ALERT_DAYS: int = Field(default=30, ge=1, le=365)
    PORTFOLIO_BATCH_SIZE: int = Field(default=50, ge=1, le=200)
    EXPIRY_CHANNEL: Literal["log", "smtp"] = "log"
    SMTP_HOST: str = ""
    SMTP_PORT: int = Field(default=465, ge=1, le=65535)
    SMTP_TLS: Literal["ssl", "starttls"] = "ssl"
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    SMTP_FROM: str = ""
    SMTP_TO: str = ""

    @model_validator(mode="after")
    def validate_smtp(self) -> "Settings":
        if self.EXPIRY_CHANNEL == "smtp":
            if not self.SMTP_HOST or any(c.isspace() for c in self.SMTP_HOST):
                raise ValueError("SMTP exige um servidor valido.")
            mailbox = r"[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
            if not all(re.fullmatch(mailbox, v) for v in (self.SMTP_FROM, self.SMTP_TO)):
                raise ValueError("SMTP exige remetente e destinatario institucionais validos.")
            if bool(self.SMTP_USERNAME) != bool(self.SMTP_PASSWORD.get_secret_value()):
                raise ValueError("Configure usuario e senha SMTP em conjunto.")
        return self

    # IA e Avaliações Semânticas (LLM)
    GOVERNMENT_CONNECTOR_MODE: Literal["disabled", "sandbox", "live"] = "disabled"
    CGU_API_KEY: SecretStr = SecretStr("")
    RFB_CND_ENVIRONMENT: Literal["homologation", "production"] = "homologation"
    RFB_CND_OAUTH_HOST: Literal["production", "homologation"] | None = None
    RFB_CND_PATH: Literal["certidao", "ConsultaCnd/certidao"] | None = None
    RFB_CND_AUTHORIZED_USERS: SecretStr = SecretStr("")
    RFB_CND_CLIENT_ID: SecretStr = SecretStr("")
    RFB_CND_CLIENT_SECRET: SecretStr = SecretStr("")

    OPENAI_API_KEY: Union[str, None] = None
    ANTHROPIC_API_KEY: Union[str, None] = None
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0, le=300)
    LLM_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    LLM_TEMPERATURE: float = 0.0
    # Esforco de raciocinio enviado ao endpoint compativel com OpenAI. Ausente (None) nao envia o
    # campo, preservando o comportamento de provedores externos. "none" desliga o raciocinio em
    # modelos como qwen3.5 no Ollama, cuja saida sem isso vem vazia com o limite consumido.
    LLM_REASONING_EFFORT: Union[str, None] = Field(
        default=None, pattern=r"^(none|minimal|low|medium|high)$"
    )
    # Orcamento unico, por documento, de TODAS as chamadas LLM (Maker, Checker, regras HYBRID),
    # contado desde o inicio do processamento. Ver docs/development/llm-budget.md.
    LLM_EVALUATION_BUDGET_SECONDS: float = Field(default=420.0, gt=0)
    # Limites da tarefa Celery de processamento (soft avisa, hard encerra o processo).
    CELERY_SOFT_TIME_LIMIT_SECONDS: int = Field(default=540, gt=0)
    CELERY_HARD_TIME_LIMIT_SECONDS: int = Field(default=600, gt=0)

    @model_validator(mode="after")
    def validate_time_budget_order(self) -> "Settings":
        """Ordem obrigatoria: chamada LLM <= orcamento < soft < hard < watchdog de PROCESSING."""
        if self.LLM_TIMEOUT_SECONDS > self.LLM_EVALUATION_BUDGET_SECONDS:
            raise ValueError("LLM_TIMEOUT_SECONDS nao pode exceder LLM_EVALUATION_BUDGET_SECONDS.")
        chain = (
            self.LLM_EVALUATION_BUDGET_SECONDS,
            self.CELERY_SOFT_TIME_LIMIT_SECONDS,
            self.CELERY_HARD_TIME_LIMIT_SECONDS,
            self.PROCESSING_TIMEOUT_SECONDS,
        )
        if not all(earlier < later for earlier, later in zip(chain, chain[1:])):
            raise ValueError(
                "Orcamento de tempo fora de ordem: exige-se LLM_EVALUATION_BUDGET_SECONDS < "
                "CELERY_SOFT_TIME_LIMIT_SECONDS < CELERY_HARD_TIME_LIMIT_SECONDS < "
                "PROCESSING_TIMEOUT_SECONDS."
            )
        return self

    @model_validator(mode="after")
    def reject_unsafe_production_flags(self) -> "Settings":
        """Producao nunca aceita acesso anonimo nem DEBUG (que expoe str(exc) em erros 500)."""
        if self.ENVIRONMENT == "production":
            unsafe = [
                name
                for name, enabled in (
                    ("ALLOW_ANONYMOUS_ACCESS", self.ALLOW_ANONYMOUS_ACCESS),
                    ("DEBUG", self.DEBUG),
                )
                if enabled
            ]
            if unsafe:
                raise ValueError(
                    f"{', '.join(unsafe)} nao pode ser ativado com ENVIRONMENT=production. "
                    "Para desenvolvimento local use ENVIRONMENT=development."
                )
        return self

    @model_validator(mode="after")
    def reject_placeholder_secrets(self) -> "Settings":
        """Falha cedo se algum segredo ainda for o placeholder do .env.example."""
        secrets = {
            "SECRET_KEY": self.SECRET_KEY,
            "API_KEY": self.API_KEY,
            "POSTGRES_PASSWORD": self.POSTGRES_PASSWORD,
            "MINIO_ROOT_USER": self.MINIO_ROOT_USER,
            "MINIO_ROOT_PASSWORD": self.MINIO_ROOT_PASSWORD,
        }
        if self.REDIS_PASSWORD is not None:
            secrets["REDIS_PASSWORD"] = self.REDIS_PASSWORD
        pending = [name for name, value in secrets.items() if not value or "CHANGE_ME" in value]
        if pending:
            raise ValueError(
                f"Segredos nao configurados: {', '.join(pending)}. "
                "Gere o arquivo .env com 'make env' (ou substitua os CHANGE_ME manualmente)."
            )
        return self


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
