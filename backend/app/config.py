from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"
    database_url: str = "postgresql+psycopg://loto:loto@localhost:5432/loto"
    secret_key: str = Field(default="change-me", min_length=8)
    access_token_minutes: int = 60 * 12
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:3000"
    enable_api_docs: bool = False

    caixa_api_base: str = "https://servicebus2.caixa.gov.br/portaldeloterias/api"
    caixa_timeout_s: float = 20.0

    ai_provider: str = "anthropic"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    anthropic_api_url: str = "https://api.anthropic.com/v1/messages"
    ai_max_tool_rounds: int = 6

    rate_limit_default: str = "120/minute"
    rate_limit_leads: str = "5/minute"
    rate_limit_auth: str = "10/minute"
    rate_limit_ai: str = "20/hour"

    admin_email: str | None = None
    admin_password: str | None = None
    lgpd_consent_version: str = "2026-11-v1"

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and (s.secret_key in ("change-me", "dev-secret-change-me") or len(s.secret_key) < 32):
        raise RuntimeError("Em produção, SECRET_KEY deve ser aleatória e ter ao menos 32 caracteres")
    return s
