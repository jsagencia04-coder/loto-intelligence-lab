import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Index,
    text,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Fase 12
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mfa_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    signup_utm: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(20), nullable=True)  # CPF/CNPJ (exigido pelo gateway ao cobrar)


class Draw(Base):
    """Resultado oficial de um concurso."""

    __tablename__ = "draws"
    __table_args__ = (UniqueConstraint("lottery", "contest", name="uq_draw_lottery_contest"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lottery: Mapped[str] = mapped_column(String(30), index=True)
    contest: Mapped[int] = mapped_column(Integer, index=True)
    draw_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    numbers: Mapped[list] = mapped_column(JSON)
    numbers_draw_order: Mapped[list | None] = mapped_column(JSON, nullable=True)
    source: Mapped[str] = mapped_column(String(40))  # caixa_api | csv_manual
    source_detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    import_log_id: Mapped[int | None] = mapped_column(ForeignKey("import_logs.id"), nullable=True)
    # Fase 10 — classificação da fonte. ``source`` guarda a proveniência ORIGINAL e nunca muda.
    validation_status: Mapped[str] = mapped_column(String(30), default="aguardando_validacao", index=True)
    official_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    official_source: Mapped[str | None] = mapped_column(String(60), nullable=True)
    official_detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    prizes: Mapped[list | None] = mapped_column(JSON, nullable=True)  # [{hits, winners, prize}] tal como informado
    prizes_source: Mapped[str | None] = mapped_column(String(60), nullable=True)
    location: Mapped[str | None] = mapped_column(String(160), nullable=True)
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # time, mês, 2º sorteio, próximo concurso


class DrawRevision(Base):
    """Histórico de alterações: divergências entre fontes nunca sobrescrevem em silêncio."""

    __tablename__ = "draw_revisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    draw_id: Mapped[int] = mapped_column(ForeignKey("draws.id"), index=True)
    old_numbers: Mapped[list] = mapped_column(JSON)
    new_numbers: Mapped[list] = mapped_column(JSON)
    old_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    new_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | applied | rejected
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class ImportLog(Base):
    __tablename__ = "import_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lottery: Mapped[str] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | success | partial | failed
    inserted: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    conflicts: Mapped[int] = mapped_column(Integer, default=0)
    rejected: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Fase 9.1 — proveniência e diagnóstico
    provider: Mapped[str | None] = mapped_column(String(60), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_kind: Mapped[str | None] = mapped_column(String(30), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ignored: Mapped[int] = mapped_column(Integer, default=0)
    dry_run: Mapped[bool] = mapped_column(Boolean, default=False)
    validation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    diagnostics: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Lead(Base):
    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    lottery_interest: Mapped[str] = mapped_column(String(30))
    consent: Mapped[bool] = mapped_column(Boolean)
    consent_version: Mapped[str] = mapped_column(String(30))
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StrategyRecord(Base):
    """Registro imutável (append-only, encadeado por SHA-256)."""

    __tablename__ = "strategy_records"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    id: Mapped[str] = mapped_column(String(36), unique=True, default=lambda: str(uuid.uuid4()))
    version: Mapped[int] = mapped_column(Integer, default=1)
    parent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lottery: Mapped[str] = mapped_column(String(30))
    algorithm: Mapped[str] = mapped_column(String(60))
    parameters: Mapped[dict] = mapped_column(JSON)
    games: Mapped[list] = mapped_column(JSON)
    reference_contest: Mapped[int] = mapped_column(Integer, index=True)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)


class StrategyOutcome(Base):
    """Resultado posterior de um registro, também append-only e encadeado."""

    __tablename__ = "strategy_outcomes"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_id: Mapped[str] = mapped_column(ForeignKey("strategy_records.id"), unique=True)
    contest: Mapped[int] = mapped_column(Integer)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    draw_numbers: Mapped[list] = mapped_column(JSON)
    hits: Mapped[list] = mapped_column(JSON)
    summary: Mapped[dict] = mapped_column(JSON)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)


class AnalyticsEvent(Base):
    """Eventos anônimos de experimento A/B, gravados apenas com consentimento."""

    __tablename__ = "analytics_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment: Mapped[str] = mapped_column(String(60))
    variant: Mapped[str] = mapped_column(String(30))
    event: Mapped[str] = mapped_column(String(30))  # exposure | conversion
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# Proteção na camada ORM (o banco também tem gatilhos — ver migração).
class ImmutableRecordError(Exception):
    pass


@event.listens_for(StrategyRecord, "before_update")
@event.listens_for(StrategyRecord, "before_delete")
@event.listens_for(StrategyOutcome, "before_update")
@event.listens_for(StrategyOutcome, "before_delete")
def _forbid(*_):
    raise ImmutableRecordError("Registros de auditoria são imutáveis")


class RuleVersionRow(Base):
    """Espelho no banco da tabela versionada de regras (app/lotteries/registry.py).
    Imutável: gatilho bloqueia UPDATE/DELETE; mudança de regra = nova versão."""

    __tablename__ = "rule_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[str] = mapped_column(String(80), unique=True)
    lottery: Mapped[str] = mapped_column(String(30), index=True)
    contest_type: Mapped[str] = mapped_column(String(30))
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    from_contest: Mapped[int | None] = mapped_column(Integer, nullable=True)
    to_contest: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_per_combination: Mapped[str] = mapped_column(String(20))
    fixed_prizes: Mapped[dict] = mapped_column(JSON)
    distribution: Mapped[dict] = mapped_column(JSON)
    rollover: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    consulted_on: Mapped[date] = mapped_column(Date)
    confidence: Mapped[str] = mapped_column(String(40))
    notes: Mapped[str] = mapped_column(Text, default="")
    content_hash: Mapped[str] = mapped_column(String(64))
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)



class ProviderState(Base):
    """Estado e disponibilidade de cada fonte de resultados."""

    __tablename__ = "provider_states"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lottery: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(20))
    official: Mapped[bool] = mapped_column(Boolean)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="unknown")  # ok | degraded | blocked | unavailable | disabled | unknown
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error_kind: Mapped[str | None] = mapped_column(String(30), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    suspended_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    records_last_run: Mapped[int] = mapped_column(Integer, default=0)
    latest_contest_seen: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (UniqueConstraint("lottery", "name", name="uq_provider_lottery_name"),)


class DrawObservation(Base):
    """O que cada fonte informou para cada concurso (proveniência e comparação entre fontes)."""

    __tablename__ = "draw_observations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lottery: Mapped[str] = mapped_column(String(30), index=True)
    contest: Mapped[int] = mapped_column(Integer, index=True)
    provider: Mapped[str] = mapped_column(String(60))
    official: Mapped[bool] = mapped_column(Boolean)
    numbers: Mapped[list] = mapped_column(JSON)
    draw_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    import_log_id: Mapped[int | None] = mapped_column(ForeignKey("import_logs.id"), nullable=True)
    draw_order: Mapped[list | None] = mapped_column(JSON, nullable=True)
    prizes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    __table_args__ = (UniqueConstraint("lottery", "contest", "provider", name="uq_observation_source"),)


# ---------------------------------------------------------------------------
# Fase 10 — operação automática, Meus Jogos, conferência e notificações
# ---------------------------------------------------------------------------


class ImportJob(Base):
    """Importação histórica em lotes, com checkpoint e retomada."""

    __tablename__ = "import_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lottery: Mapped[str] = mapped_column(String(30), index=True)
    provider: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(20), default="history")
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | completed | failed | interrupted
    mode: Mapped[str | None] = mapped_column(String(20), nullable=True)  # bulk | per_contest
    expected_first: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expected_last: Mapped[int | None] = mapped_column(Integer, nullable=True)
    batch_size: Mapped[int] = mapped_column(Integer, default=500)
    checkpoint_contest: Mapped[int] = mapped_column(Integer, default=0)  # último concurso processado
    processed: Mapped[int] = mapped_column(Integer, default=0)
    inserted: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    conflicts: Mapped[int] = mapped_column(Integer, default=0)
    rejected: Mapped[int] = mapped_column(Integer, default=0)
    rejections: Mapped[list] = mapped_column(JSON, default=list)
    report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UserGame(Base):
    """Registro em MEUS JOGOS. O registro original é preservado: dezenas e concurso não mudam."""

    __tablename__ = "user_games"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    lottery: Mapped[str] = mapped_column(String(30))
    reference_contest: Mapped[int] = mapped_column(Integer, index=True)
    numbers: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    record_type: Mapped[str] = mapped_column(String(20))  # simulacao | aposta_informada
    method: Mapped[str] = mapped_column(String(60))  # manual | gerador:<modo> | auditoria
    strategy_record_id: Mapped[str | None] = mapped_column(ForeignKey("strategy_records.id"), nullable=True)
    algorithm_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    numbers_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("owner_id", "lottery", "reference_contest", "numbers_hash", "record_type",
                                       name="uq_user_game"),)


class GameCheck(Base):
    """Conferência de um registro contra um resultado. Reprocessamentos criam uma nova linha
    e marcam a anterior como substituída (histórico auditável)."""

    __tablename__ = "game_checks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("user_games.id"), index=True)
    contest: Mapped[int] = mapped_column(Integer)
    draw_numbers: Mapped[list] = mapped_column(JSON)
    draw_status: Mapped[str] = mapped_column(String(30))
    draw_source: Mapped[str] = mapped_column(String(60))
    fingerprint: Mapped[str] = mapped_column(String(64))
    preliminary: Mapped[bool] = mapped_column(Boolean)
    hits: Mapped[int] = mapped_column(Integer)
    matched: Mapped[list] = mapped_column(JSON)
    unmatched: Mapped[list] = mapped_column(JSON)
    combos_by_tier: Mapped[dict] = mapped_column(JSON)
    estimate: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str] = mapped_column(String(120), default="automática")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("game_id", "fingerprint", name="uq_game_check"),)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(200), nullable=True)
    lottery: Mapped[str | None] = mapped_column(String(30), nullable=True)
    contest: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dedup_key: Mapped[str] = mapped_column(String(160))
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "dedup_key", name="uq_notification_dedup"),)


class NotificationPref(Base):
    __tablename__ = "notification_prefs"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    categories: Mapped[dict] = mapped_column(JSON, default=dict)  # categoria -> bool
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SystemState(Base):
    """Estado operacional chave-valor (heartbeat do worker, pausa, agenda)."""

    __tablename__ = "system_state"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


_GAME_FROZEN = ("owner_id", "lottery", "reference_contest", "numbers", "record_type", "created_at", "numbers_hash")


@event.listens_for(UserGame, "before_update")
def _freeze_game(mapper, connection, target):
    from sqlalchemy import inspect

    st = inspect(target)
    for f in _GAME_FROZEN:
        if st.attrs[f].history.has_changes():
            raise ImmutableRecordError("O registro original do jogo é preservado e não pode ser alterado")


# ---------------------------------------------------------------------------
# Fase 11 — LOTO SCIENCE ENGINE
# ---------------------------------------------------------------------------


class ScienceHypothesis(Base):
    """Hipótese cadastrada. A especificação (modelo, parâmetros, janelas) é congelada no registro."""

    __tablename__ = "science_hypotheses"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True)
    lottery: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(160))
    statement: Mapped[str] = mapped_column(Text)
    template: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict] = mapped_column(JSON)
    kind: Mapped[str] = mapped_column(String(20))  # exploratoria | pre_registrada
    alternative: Mapped[str] = mapped_column(String(12), default="two-sided")
    alpha: Mapped[str] = mapped_column(String(10), default="0.05")
    discovery_from: Mapped[int] = mapped_column(Integer)
    discovery_to: Mapped[int] = mapped_column(Integer)
    confirmation_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmation_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confirmation_min_draws: Mapped[int] = mapped_column(Integer, default=100)
    prospective: Mapped[bool] = mapped_column(Boolean, default=False)
    last_contest_at_registration: Mapped[int] = mapped_column(Integer)
    spec_hash: Mapped[str] = mapped_column(String(64))
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="registrada")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ScienceExperiment(Base):
    """Registro imutável (append-only, encadeado por SHA-256) de toda execução, positiva ou não."""

    __tablename__ = "science_experiments"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    id: Mapped[str] = mapped_column(String(36), unique=True, default=lambda: str(uuid.uuid4()))
    lottery: Mapped[str] = mapped_column(String(30), index=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(200))
    hypothesis: Mapped[str] = mapped_column(Text)
    null_hypothesis: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(Text)
    params: Mapped[dict] = mapped_column(JSON)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    algorithm_version: Mapped[str] = mapped_column(String(40))
    sample: Mapped[dict] = mapped_column(JSON)
    period: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    ci: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    effect_size: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    correction: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    limitations: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(String(30))  # rejeita_h0 | nao_rejeita_h0 | inconclusivo | informativo
    evidence_class: Mapped[str] = mapped_column(String(30), index=True)
    evidence_score: Mapped[int] = mapped_column(Integer)
    evidence_breakdown: Mapped[dict] = mapped_column(JSON)
    stage: Mapped[str] = mapped_column(String(20))  # exploratoria | descoberta | confirmacao | monitoramento | arena
    hypothesis_id: Mapped[str | None] = mapped_column(ForeignKey("science_hypotheses.id"), nullable=True, index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True, index=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True)
    data_version: Mapped[str] = mapped_column(String(64))
    result_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)


class ScienceTask(Base):
    """Fila do worker científico (separado do worker de sincronização)."""

    __tablename__ = "science_tasks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    lottery: Mapped[str] = mapped_column(String(30))
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    priority: Mapped[int] = mapped_column(Integer, default=5)  # menor = mais prioritário
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)  # queued|running|done|failed|cancelled
    dedup_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    checkpoint: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    result_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cpu_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    peak_rss_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (Index("uq_science_task_active", "dedup_key", unique=True,
                            postgresql_where=text("status IN ('queued','running') AND dedup_key IS NOT NULL")),)


class ScienceCache(Base):
    __tablename__ = "science_cache"
    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    lottery: Mapped[str] = mapped_column(String(30))
    data_version: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)


@event.listens_for(ScienceExperiment, "before_update")
@event.listens_for(ScienceExperiment, "before_delete")
def _forbid_experiment_change(*_):
    raise ImmutableRecordError("Experimentos científicos registrados são imutáveis")


_HYP_FROZEN = ("owner_id", "lottery", "template", "params", "kind", "alternative", "alpha", "discovery_from", "discovery_to",
               "confirmation_from", "confirmation_to", "confirmation_min_draws", "prospective", "spec_hash", "created_at",
               "last_contest_at_registration")


@event.listens_for(ScienceHypothesis, "before_update")
def _freeze_hypothesis(mapper, connection, target):
    from sqlalchemy import inspect

    st = inspect(target)
    for f in _HYP_FROZEN:
        if st.attrs[f].history.has_changes():
            raise ImmutableRecordError("A especificação de uma hipótese registrada não pode ser alterada")


# ---------------------------------------------------------------------------
# Fase 12 — COMMERCIAL EDITION: planos, assinaturas, pagamentos, conta e conformidade
# ---------------------------------------------------------------------------
from sqlalchemy import BigInteger  # noqa: E402


class Feature(Base):
    """Funcionalidade comercializável. ``available`` = implementada e validada (não se vende o que não existe)."""

    __tablename__ = "features"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    label: Mapped[str] = mapped_column(String(120))
    module: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, default="")
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)


class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    tagline: Mapped[str] = mapped_column(String(200), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    highlighted: Mapped[bool] = mapped_column(Boolean, default=False)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlanVersion(Base):
    """Versão imutável de preços + direitos. Assinantes ficam na versão que contrataram."""

    __tablename__ = "plan_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="active")  # draft | active | retired
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("plan_id", "version", name="uq_plan_version"),)


class PlanPrice(Base):
    __tablename__ = "plan_prices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_version_id: Mapped[int] = mapped_column(ForeignKey("plan_versions.id"), index=True)
    interval: Mapped[str] = mapped_column(String(10))  # month | year
    amount_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="BRL")
    __table_args__ = (UniqueConstraint("plan_version_id", "interval", name="uq_plan_price"),)


class PlanEntitlement(Base):
    __tablename__ = "plan_entitlements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_version_id: Mapped[int] = mapped_column(ForeignKey("plan_versions.id"), index=True)
    feature_key: Mapped[str] = mapped_column(ForeignKey("features.key"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    limits: Mapped[dict] = mapped_column(JSON, default=dict)  # ex.: {"ai_requests_day": 30}
    __table_args__ = (UniqueConstraint("plan_version_id", "feature_key", name="uq_plan_entitlement"),)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    provider: Mapped[str] = mapped_column(String(20))
    provider_customer_id: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "provider", name="uq_customer_user_provider"),)


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    plan_version_id: Mapped[int] = mapped_column(ForeignKey("plan_versions.id"))
    price_id: Mapped[int] = mapped_column(ForeignKey("plan_prices.id"))
    status: Mapped[str] = mapped_column(String(20), index=True)  # PENDING ACTIVE PAST_DUE SUSPENDED CANCEL_SCHEDULED CANCELED EXPIRED
    provider: Mapped[str] = mapped_column(String(20))
    provider_subscription_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    livemode: Mapped[bool] = mapped_column(Boolean, default=False)
    amount_cents: Mapped[int] = mapped_column(Integer)
    interval: Mapped[str] = mapped_column(String(10))
    coupon_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    grace_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    scheduled_plan_version_id: Mapped[int | None] = mapped_column(ForeignKey("plan_versions.id"), nullable=True)
    scheduled_price_id: Mapped[int | None] = mapped_column(ForeignKey("plan_prices.id"), nullable=True)
    first_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SubscriptionEvent(Base):
    __tablename__ = "subscription_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subscription_id: Mapped[str] = mapped_column(ForeignKey("subscriptions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    actor: Mapped[str] = mapped_column(String(40), default="sistema")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subscription_id: Mapped[str] = mapped_column(ForeignKey("subscriptions.id"), index=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(80), nullable=True, unique=True)
    amount_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))  # pending | paid | overdue | refused | refunded | partially_refunded | chargeback | canceled
    method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refunded_cents: Mapped[int] = mapped_column(Integer, default=0)
    receipt_url: Mapped[str | None] = mapped_column(String(400), nullable=True)
    livemode: Mapped[bool] = mapped_column(Boolean, default=False)
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PaymentEvent(Base):
    """Webhook recebido (idempotência por provedor + id do evento). Payload sem dados de cartão."""

    __tablename__ = "payment_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    event_id: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(40))
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="received")  # received | processed | ignored | failed
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("provider", "event_id", name="uq_payment_event"),)


class CheckoutSession(Base):
    __tablename__ = "checkout_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    subscription_id: Mapped[str] = mapped_column(ForeignKey("subscriptions.id"))
    provider: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | completed | expired | failed
    checkout_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    utm: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Refund(Base):
    __tablename__ = "refunds"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), index=True)
    amount_cents: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="requested")  # requested | completed | failed
    provider_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    requested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Coupon(Base):
    __tablename__ = "coupons"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    percent_off: Mapped[int] = mapped_column(Integer, default=0)
    plans: Mapped[list] = mapped_column(JSON, default=list)  # vazio = todos
    max_redemptions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redeemed: Mapped[int] = mapped_column(Integer, default=0)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    campaign: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UsageRecord(Base):
    __tablename__ = "usage_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    metric: Mapped[str] = mapped_column(String(40))
    period: Mapped[str] = mapped_column(String(10))  # AAAA-MM-DD ou AAAA-MM
    value: Mapped[int] = mapped_column(BigInteger, default=0)
    cost_micro_usd: Mapped[int] = mapped_column(BigInteger, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "metric", "period", name="uq_usage"),)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80))
    target_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LegalDocument(Base):
    __tablename__ = "legal_documents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(40))
    version: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(160))
    body_md: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="rascunho")  # rascunho | aprovado
    content_hash: Mapped[str] = mapped_column(String(64))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    approved_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    __table_args__ = (UniqueConstraint("slug", "version", name="uq_legal_version"),)


class LegalAcceptance(Base):
    __tablename__ = "legal_acceptances"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("legal_documents.id"))
    context: Mapped[str] = mapped_column(String(40))  # cadastro | checkout
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailToken(Base):
    __tablename__ = "email_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))  # verify | reset | mfa_login
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuthEvent(Base):
    __tablename__ = "auth_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    email_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(30))
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OutboxEmail(Base):
    __tablename__ = "outbox_emails"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    to_email: Mapped[str] = mapped_column(String(254))
    template: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(20))  # transacional | marketing
    subject: Mapped[str] = mapped_column(String(200))
    body_text: Mapped[str] = mapped_column(Text)
    body_html: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued | sent | failed | skipped
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedup_key: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketingEvent(Base):
    """Eventos do funil (somente com consentimento; sem dados pessoais nem combinações)."""

    __tablename__ = "marketing_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(40), index=True)
    anon_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    plan: Mapped[str | None] = mapped_column(String(40), nullable=True)
    utm_source: Mapped[str | None] = mapped_column(String(80), nullable=True)
    utm_medium: Mapped[str | None] = mapped_column(String(80), nullable=True)
    utm_campaign: Mapped[str | None] = mapped_column(String(80), nullable=True)
    path: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
