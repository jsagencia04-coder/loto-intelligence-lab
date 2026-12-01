"""Controle de funcionalidades e limites no BACKEND (o frontend só reflete).

- Administradores têm acesso total.
- Assinatura em ACTIVE, PAST_DUE (dentro da tolerância) ou CANCEL_SCHEDULED (até o fim do período pago) libera
  os direitos da versão de plano contratada.
- Com ``ENTITLEMENTS_ENFORCED=false`` o controle registra, mas não bloqueia (pré-lançamento/testes).
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Feature, Plan, PlanEntitlement, PlanVersion, Subscription, UsageRecord, User
from app.security import optional_user

ACCESS_STATUSES = ("ACTIVE", "PAST_DUE", "CANCEL_SCHEDULED")


def now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def active_subscription(db: Session, user_id: int) -> Subscription | None:
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user_id, Subscription.status.in_(ACCESS_STATUSES))
                      .order_by(Subscription.created_at.desc())).all()
    t = now()
    for s in subs:
        if s.status == "PAST_DUE" and s.grace_until and _aware(s.grace_until) < t:
            continue
        if s.status == "CANCEL_SCHEDULED" and s.current_period_end and _aware(s.current_period_end) < t:
            continue
        return s
    return None


def user_entitlements(db: Session, user: User | None) -> dict:
    if user is None:
        return {"plan": None, "status": None, "features": {}, "limits": {}, "admin": False}
    if user.role == "admin":
        feats = {f.key: True for f in db.scalars(select(Feature))}
        return {"plan": "admin", "status": "ADMIN", "features": feats, "limits": {}, "admin": True}
    s = active_subscription(db, user.id)
    if not s:
        return {"plan": None, "status": None, "features": {}, "limits": {}, "admin": False}
    pv = db.get(PlanVersion, s.plan_version_id)
    plan = db.get(Plan, pv.plan_id)
    feats, limits = {}, {}
    for e in db.scalars(select(PlanEntitlement).where(PlanEntitlement.plan_version_id == pv.id)):
        feats[e.feature_key] = bool(e.enabled)
        for k, v in (e.limits or {}).items():
            limits[k] = max(limits.get(k, 0), v) if isinstance(v, (int, float)) else v
    return {"plan": plan.code, "plan_name": plan.name, "status": s.status, "subscription_id": s.id, "features": feats,
            "limits": limits, "admin": False, "period_end": s.current_period_end.isoformat() if s.current_period_end else None}


def has_feature(db: Session, user: User | None, key: str) -> bool:
    return bool(user_entitlements(db, user)["features"].get(key))


def require_feature(key: str):
    """Dependência FastAPI: exige login e a funcionalidade no plano (quando o controle está ativo)."""

    def dep(user: User | None = Depends(optional_user), db: Session = Depends(get_db)) -> User | None:
        if not get_settings().entitlements_enforced:
            return user  # pré-lançamento: comportamento anterior (rotas públicas continuam públicas)
        if user is None:
            raise HTTPException(401, "Não autenticado")
        if user.role == "admin":
            return user
        if not has_feature(db, user, key):
            f = db.get(Feature, key)
            raise HTTPException(402, {"code": "plan_required", "feature": key, "label": f.label if f else key,
                                      "message": f"Disponível nos planos que incluem: {f.label if f else key}."})
        return user

    return dep


def _periods(t: datetime) -> dict:
    return {"day": t.strftime("%Y-%m-%d"), "month": t.strftime("%Y-%m")}


def usage(db: Session, user_id: int, metric: str, period: str = "day") -> int:
    p = _periods(now())[period]
    r = db.scalar(select(UsageRecord).where(UsageRecord.user_id == user_id, UsageRecord.metric == metric, UsageRecord.period == p))
    return int(r.value) if r else 0


def record_usage(db: Session, user_id: int | None, metric: str, amount: int = 1, cost_micro_usd: int = 0) -> None:
    if user_id is None:
        return
    t = now()
    for period in _periods(t).values():
        db.execute(pg_insert(UsageRecord).values(user_id=user_id, metric=metric, period=period, value=amount,
                                                 cost_micro_usd=cost_micro_usd, updated_at=t)
                   .on_conflict_do_update(constraint="uq_usage", set_={
                       "value": UsageRecord.value + amount, "cost_micro_usd": UsageRecord.cost_micro_usd + cost_micro_usd,
                       "updated_at": t}))
    db.commit()


def check_limit(db: Session, user: User, limit_key: str, metric: str, period: str, amount: int = 1) -> None:
    """Bloqueia (429) quando o uso do período + amount ultrapassa o limite do plano."""
    if not get_settings().entitlements_enforced or user is None or user.role == "admin":
        return
    lim = user_entitlements(db, user)["limits"].get(limit_key)
    if lim is None:
        return
    used = usage(db, user.id, metric, period)
    if used + amount > lim:
        raise HTTPException(429, {"code": "usage_limit", "limit": limit_key, "used": used, "max": lim,
                                  "message": f"Limite do plano atingido ({used}/{lim} no período). O limite é renovado no próximo período."})


def limit_value(db: Session, user: User, key: str, default):
    if not get_settings().entitlements_enforced or user is None or user.role == "admin":
        return default
    v = user_entitlements(db, user)["limits"].get(key)
    return default if v is None else min(v, default) if isinstance(default, (int, float)) else v
