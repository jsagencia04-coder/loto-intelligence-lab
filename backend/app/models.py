import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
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
