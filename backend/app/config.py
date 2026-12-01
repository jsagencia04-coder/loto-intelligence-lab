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

    # O portal oficial usa hoje o servicebus3 (verificado em 01/12/2026); configurável.
    caixa_api_base: str = "https://servicebus3.caixa.gov.br/portaldeloterias/api"
    caixa_timeout_s: float = 20.0
    caixa_max_retries: int = 3
    caixa_backoff_base_s: float = 2.0
    caixa_retry_after_max_s: float = 300.0
    caixa_403_cooldown_hours: float = 6.0  # suspensão automática após HTTP 403
    caixa_fetch_delay_s: float = 0.3
    external_provider_enabled: bool = False
    external_provider_name: str | None = None
    external_provider_url: str | None = None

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
