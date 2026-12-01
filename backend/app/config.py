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
    # Fase 10 — fonte independente (não oficial), verificada em 01/12/2026 a partir da VPS
    independent_enabled: bool = True
    independent_name: str = "loteriascaixa-api"
    independent_api_base: str = "https://loteriascaixa-api.herokuapp.com/api"
    independent_timeout_s: float = 30.0
    independent_max_retries: int = 3
    independent_backoff_base_s: float = 2.0
    independent_fetch_delay_s: float = 0.5
    circuit_failure_threshold: int = 5
    circuit_open_minutes: float = 30.0
    history_batch_size: int = 500
    notify_recent_contests: int = 3  # só concursos recentes geram aviso de "novo resultado"
    worker_tick_s: float = 30.0
    worker_run_timeout_s: float = 900.0
    frontend_internal_url: str | None = None
    # Fase 11 — Science Engine
    science_max_memory_mb: int = 1536
    science_nice: int = 10
    science_poll_s: float = 15.0
    science_api_max_concurrent: int = 2
    # Fase 12 — Commercial Edition
    billing_enabled: bool = True
    billing_live_approved: bool = False  # cobrança real só após HTTPS, jurídico, gateway e autorização comercial
    payment_provider: str = "sandbox"  # sandbox | asaas
    sandbox_webhook_secret: str | None = None
    asaas_api_key: str | None = None
    asaas_webhook_token: str | None = None
    asaas_environment: str = "sandbox"  # sandbox | production
    entitlements_enforced: bool = False
    grace_days: int = 5
    checkout_ttl_hours: int = 48
    withdrawal_days: int = 7  # direito de arrependimento (art. 49 do CDC)
    email_verification_required: bool = True
    admin_mfa_required: bool = True
    login_max_failures: int = 5
    login_lock_minutes: int = 15
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True
    public_base_url: str = "http://localhost:3000"
    ai_price_input_usd_per_mtok: float | None = None  # configure com a tabela oficial do provedor
    ai_price_output_usd_per_mtok: float | None = None
    ai_daily_budget_usd: float | None = None  # disjuntor global de custo
    ai_max_concurrent: int = 4  # ex.: http://frontend:3000 (verificação de saúde no painel)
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
    rate_limit_checkout: str = "10/hour"
    rate_limit_email: str = "5/hour"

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
