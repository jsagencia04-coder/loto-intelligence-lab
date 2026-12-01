"""SUPERADMIN comercial (requer administrador com MFA)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.billing import entitlements as ent
from app.billing import service as billing
from app.comms import email as mail
from app.config import get_settings
from app.db import get_db
from app.legal import docs as legal
from app.models import (AuditLog, CheckoutSession, Coupon, Feature, Invoice, Lead, MarketingEvent, OutboxEmail, PaymentEvent, Plan,
                        PlanVersion, Refund, Subscription, UsageRecord, User)
from app.ops import state
from app.security import ip_hash, require_admin

router = APIRouter(prefix="/api/admin", tags=["superadmin"])


def now():
    return datetime.now(timezone.utc)


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return {"production": billing.metrics(db, livemode=True), "sandbox": billing.metrics(db, livemode=False),
            "environment": billing.billing_environment(),
            "users": db.scalar(select(func.count()).select_from(User).where(User.role != "deleted")),
            "leads": db.scalar(select(func.count()).select_from(Lead)),
            "costs": {"ai_month_usd": billing.metrics(db)["ai_cost_month_usd"],
                      "infra": "Custos de infraestrutura não são medidos automaticamente; registre-os em Configurações."}}


@router.get("/customers")
def customers(q: str | None = Query(None, max_length=80), limit: int = Query(50, le=200), offset: int = 0,
              db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    s = select(User).where(User.role != "deleted")
    if q:
        s = s.where(or_(User.email.ilike(f"%{q}%"), User.name.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(s.subquery()))
    out = []
    for u in db.scalars(s.order_by(User.id.desc()).offset(offset).limit(limit)):
        e = ent.user_entitlements(db, u)
        cost = db.scalar(select(func.coalesce(func.sum(UsageRecord.cost_micro_usd), 0)).where(
            UsageRecord.user_id == u.id, UsageRecord.metric == "ai_requests", UsageRecord.period == now().strftime("%Y-%m"))) or 0
        out.append({"id": u.id, "email": u.email, "name": u.name, "role": u.role, "created_at": u.created_at.isoformat(),
                    "email_verified": bool(u.email_verified_at), "mfa": u.mfa_enabled, "plan": e.get("plan"), "status": e.get("status"),
                    "ai_cost_month_usd": round(cost / 1e6, 4)})
    return {"total": total, "items": out}


@router.get("/customers/{uid}")
def customer(uid: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Cliente não encontrado")
    subs = db.scalars(select(Subscription).where(Subscription.user_id == uid).order_by(Subscription.created_at.desc())).all()
    usage = db.scalars(select(UsageRecord).where(UsageRecord.user_id == uid).order_by(UsageRecord.period.desc()).limit(60)).all()
    audits = db.scalars(select(AuditLog).where(or_(AuditLog.actor_id == uid, AuditLog.target_id.in_([s.id for s in subs] or ["-"])))
                        .order_by(AuditLog.id.desc()).limit(50)).all()
    return {"user": {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "created_at": u.created_at.isoformat(),
                     "email_verified": bool(u.email_verified_at), "mfa": u.mfa_enabled, "marketing_opt_in": u.marketing_opt_in,
                     "signup_utm": u.signup_utm},
            "entitlements": ent.user_entitlements(db, u), "subscriptions": [billing.subscription_dict(db, s, full=True) for s in subs],
            "usage": [{"metric": r.metric, "period": r.period, "value": r.value, "cost_usd": r.cost_micro_usd / 1e6} for r in usage],
            "audit": [{"action": a.action, "target": a.target_id, "at": a.created_at.isoformat(), "data": a.data} for a in audits]}


# ---------------- planos ----------------

@router.get("/plans")
def admin_plans(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    out = []
    for p in db.scalars(select(Plan).order_by(Plan.sort)):
        versions = db.scalars(select(PlanVersion).where(PlanVersion.plan_id == p.id).order_by(PlanVersion.version.desc())).all()
        out.append({**billing.plan_dict(db, p), "versions": [{"id": v.id, "version": v.version, "status": v.status,
                                                               "created_at": v.created_at.isoformat(), "notes": v.notes,
                                                               "subscribers": db.scalar(select(func.count()).select_from(Subscription).where(
                                                                   Subscription.plan_version_id == v.id, Subscription.status.in_(ent.ACCESS_STATUSES)))}
                                                              for v in versions]})
    feats = [{"key": f.key, "label": f.label, "module": f.module, "available": f.available} for f in db.scalars(select(Feature).order_by(Feature.sort))]
    return {"plans": out, "features": feats}


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[a-z0-9_]{3,40}$")
    name: str = Field(min_length=2, max_length=80)
    tagline: str = Field("", max_length=200)
    month_cents: int = Field(ge=100, le=10_000_000)
    year_cents: int = Field(ge=100, le=100_000_000)
    features: list[str]
    limits: dict = Field(default_factory=dict)
    highlighted: bool = False
    active: bool = True
    notes: str = Field("", max_length=500)


@router.post("/plans")
def upsert_plan(request: Request, body: PlanIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Cria o plano ou publica NOVA VERSÃO (preços/limites/funcionalidades). Assinantes atuais mantêm a versão contratada."""
    known = set(db.scalars(select(Feature.key)))
    bad = set(body.features) - known
    if bad:
        raise HTTPException(422, f"Funcionalidades desconhecidas: {sorted(bad)}")
    for k, v in body.limits.items():
        if not isinstance(v, (int, float)) or v < 0:
            raise HTTPException(422, f"Limite inválido: {k}")
    p = db.scalar(select(Plan).where(Plan.code == body.code))
    if not p:
        p = Plan(code=body.code, name=body.name, sort=10)
        db.add(p)
        db.flush()
    p.name, p.tagline, p.highlighted, p.active = body.name, body.tagline, body.highlighted, body.active
    pv = billing.create_version(db, p, body.month_cents, body.year_cents, body.features, body.limits, admin.id, body.notes, commit=False)
    billing.audit(db, admin.id, "plan_version_published", "plan", p.code, {"version": pv.version, "month": body.month_cents,
                                                                           "year": body.year_cents}, ip_hash(request))
    db.commit()
    return billing.plan_dict(db, p)


class FeatureIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    available: bool


@router.post("/features/{key}")
def set_feature(key: str, body: FeatureIn, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    f = db.get(Feature, key)
    if not f:
        raise HTTPException(404, "Funcionalidade não encontrada")
    f.available = body.available
    billing.audit(db, admin.id, "feature_availability", "feature", key, {"available": body.available}, ip_hash(request))
    db.commit()
    return {"key": key, "available": f.available}


# ---------------- financeiro ----------------

@router.get("/finance")
def finance(status: str | None = None, limit: int = Query(100, le=500), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    q = select(Invoice)
    if status:
        q = q.where(Invoice.status == status)
    inv = db.scalars(q.order_by(Invoice.id.desc()).limit(limit)).all()
    events = db.scalars(select(PaymentEvent).order_by(PaymentEvent.id.desc()).limit(50)).all()
    refunds = db.scalars(select(Refund).order_by(Refund.id.desc()).limit(50)).all()
    return {"invoices": [{"id": i.id, "subscription_id": i.subscription_id, "amount_cents": i.amount_cents, "status": i.status,
                          "method": i.method, "paid_at": i.paid_at.isoformat() if i.paid_at else None, "refunded_cents": i.refunded_cents,
                          "livemode": i.livemode} for i in inv],
            "webhooks": [{"id": e.id, "provider": e.provider, "event_id": e.event_id, "kind": e.kind, "status": e.status,
                          "detail": e.detail, "received_at": e.received_at.isoformat()} for e in events],
            "refunds": [{"id": r.id, "invoice_id": r.invoice_id, "amount_cents": r.amount_cents, "status": r.status, "reason": r.reason,
                         "at": r.created_at.isoformat()} for r in refunds],
            "chargebacks": [i.id for i in inv if i.status == "chargeback"]}


class RefundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_cents: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=200)


@router.post("/invoices/{iid}/refund")
def refund(iid: int, body: RefundIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    inv = db.get(Invoice, iid)
    if not inv:
        raise HTTPException(404, "Fatura não encontrada")
    r = billing.request_refund(db, inv, body.amount_cents, body.reason, admin.id)
    return {"refund_id": r.id, "status": db.get(Refund, r.id).status}


@router.post("/reconcile")
def reconcile(_: dict | None = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    out = billing.housekeeping(db)
    billing.audit(db, admin.id, "reconcile_run", data=out)
    db.commit()
    return out


class SandboxEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(pattern=r"^(PAYMENT_CONFIRMED|PAYMENT_OVERDUE|PAYMENT_REFUSED|PAYMENT_CHARGEBACK|SUBSCRIPTION_CANCELED)$")


@router.post("/sandbox/subscriptions/{sid}/event")
def sandbox_event(sid: str, body: SandboxEventIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Simula eventos do intermediador no AMBIENTE DE TESTES (renovação, inadimplência, chargeback)."""
    sub = db.get(Subscription, sid)
    if not sub:
        raise HTTPException(404, "Assinatura não encontrada")
    return billing.sandbox_event(db, sub, body.kind)


# ---------------- marketing ----------------

class CouponIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{3,40}$")
    percent_off: int = Field(ge=1, le=100)
    plans: list[str] = Field(default_factory=list)
    max_redemptions: int | None = Field(None, ge=1)
    valid_until: datetime | None = None
    campaign: str | None = Field(None, max_length=80)
    active: bool = True


@router.get("/marketing")
def marketing(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    since = now() - timedelta(days=days)
    funnel = dict(db.execute(select(MarketingEvent.name, func.count()).where(MarketingEvent.created_at >= since)
                             .group_by(MarketingEvent.name)).all())
    utm = [{"source": s, "medium": m, "campaign": c, "events": n} for s, m, c, n in db.execute(
        select(MarketingEvent.utm_source, MarketingEvent.utm_medium, MarketingEvent.utm_campaign, func.count())
        .where(MarketingEvent.created_at >= since, MarketingEvent.utm_source.is_not(None))
        .group_by(MarketingEvent.utm_source, MarketingEvent.utm_medium, MarketingEvent.utm_campaign)).all()]
    from app.models import AnalyticsEvent

    ab = [{"experiment": e, "variant": v, "event": ev, "count": n} for e, v, ev, n in db.execute(
        select(AnalyticsEvent.experiment, AnalyticsEvent.variant, AnalyticsEvent.event, func.count())
        .group_by(AnalyticsEvent.experiment, AnalyticsEvent.variant, AnalyticsEvent.event)).all()]
    coupons = [{"code": c.code, "percent_off": c.percent_off, "plans": c.plans, "redeemed": c.redeemed, "max": c.max_redemptions,
                "valid_until": c.valid_until.isoformat() if c.valid_until else None, "active": c.active, "campaign": c.campaign}
               for c in db.scalars(select(Coupon).order_by(Coupon.id.desc()))]
    sessions = db.scalars(select(CheckoutSession).where(CheckoutSession.created_at >= since)).all()
    return {"period_days": days, "funnel": funnel, "utm": utm, "ab_tests": ab, "coupons": coupons,
            "checkout": {"started": len(sessions), "completed": len([s for s in sessions if s.status == "completed"])},
            "leads": db.scalar(select(func.count()).select_from(Lead)),
            "note": "Somente eventos de visitantes que consentiram com métricas. Taxas exibidas são medidas, não estimadas."}


@router.post("/coupons")
def coupon(request: Request, body: CouponIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    c = db.scalar(select(Coupon).where(func.upper(Coupon.code) == body.code.upper()))
    if c:
        for k, v in body.model_dump().items():
            setattr(c, k, v)
    else:
        c = Coupon(**body.model_dump())
        db.add(c)
    billing.audit(db, admin.id, "coupon_saved", "coupon", body.code, body.model_dump(mode="json"), ip_hash(request))
    db.commit()
    return {"code": c.code, "active": c.active}


# ---------------- configurações, e-mails, documentos, auditoria ----------------

class CompanyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    legal_name: str = Field("", max_length=200)
    trade_name: str = Field("", max_length=200)
    cnpj: str = Field("", max_length=20)
    address: str = Field("", max_length=300)
    contact_email: str = Field("", max_length=254)
    support_email: str = Field("", max_length=254)
    dpo_name: str = Field("", max_length=160)
    dpo_email: str = Field("", max_length=254)
    phone: str = Field("", max_length=40)


@router.get("/settings")
def settings_get(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    s = get_settings()
    return {"company": {**legal.company(), **(state.get(db, "company", {}) or {})}, "environment": billing.billing_environment(),
            "maintenance": state.get(db, "maintenance", {"enabled": False}),
            "commercial": state.get(db, "commercial_policy", {}),
            "operational_costs": state.get(db, "operational_costs", {}),
            "email": {"smtp_configured": mail.smtp_configured(), "from": s.smtp_from},
            "domain": {"public_base_url": s.public_base_url, "https": s.public_base_url.startswith("https://"), "cookie_secure": s.cookie_secure},
            "ai": {"price_input_usd_per_mtok": s.ai_price_input_usd_per_mtok, "price_output_usd_per_mtok": s.ai_price_output_usd_per_mtok,
                   "daily_budget_usd": s.ai_daily_budget_usd, "configured": bool(s.anthropic_api_key)},
            "gateway": {"provider": s.payment_provider, "asaas_key": bool(s.asaas_api_key), "asaas_webhook_token": bool(s.asaas_webhook_token),
                        "asaas_environment": s.asaas_environment, "live_approved": s.billing_live_approved}}


@router.post("/settings/company")
def settings_company(request: Request, body: CompanyIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    v = state.put(db, "company", body.model_dump())
    billing.audit(db, admin.id, "company_settings_saved", data={"fields": [k for k, x in v.items() if x]}, ip_hash=ip_hash(request))
    db.commit()
    return v


@router.post("/settings/{key}")
def settings_generic(key: str, body: dict, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if key not in ("maintenance", "commercial_policy", "operational_costs"):
        raise HTTPException(404, "Configuração desconhecida")
    v = state.put(db, key, body)
    billing.audit(db, admin.id, f"settings_{key}", data=body, ip_hash=ip_hash(request))
    db.commit()
    return v


@router.get("/emails")
def emails(limit: int = Query(50, le=200), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    rows = db.scalars(select(OutboxEmail).order_by(OutboxEmail.id.desc()).limit(limit)).all()
    return {"smtp_configured": mail.smtp_configured(),
            "items": [{"id": m.id, "to": m.to_email, "template": m.template, "category": m.category, "subject": m.subject,
                       "status": m.status, "created_at": m.created_at.isoformat(), "error": m.error} for m in rows]}


class LegalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=160)
    body_md: str = Field(min_length=20, max_length=100_000)
    status: str = Field(pattern=r"^(rascunho|aprovado)$")
    approved_by: str | None = Field(None, max_length=160)


@router.post("/legal/{slug}")
def legal_publish(slug: str, body: LegalIn, request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    if slug not in legal.DOCS:
        raise HTTPException(404, "Documento desconhecido")
    if body.status == "aprovado" and not body.approved_by:
        raise HTTPException(422, "Informe quem aprovou juridicamente o documento")
    d = legal.publish(db, slug, body.title, body.body_md, body.status, body.approved_by)
    billing.audit(db, admin.id, "legal_document_published", "legal", f"{slug}:v{d.version}", {"status": body.status}, ip_hash(request))
    db.commit()
    return {"slug": slug, "version": d.version, "status": d.status}


@router.get("/audit")
def audit_logs(limit: int = Query(100, le=500), db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return [{"id": a.id, "actor_id": a.actor_id, "action": a.action, "target_type": a.target_type, "target_id": a.target_id,
             "data": a.data, "at": a.created_at.isoformat()} for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))]


@router.get("/ai-costs")
def ai_costs(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    month = now().strftime("%Y-%m")
    rows = db.execute(select(UsageRecord.user_id, UsageRecord.metric, UsageRecord.value, UsageRecord.cost_micro_usd)
                      .where(UsageRecord.period == month, UsageRecord.metric.in_(("ai_requests", "ai_tokens")))).all()
    per_user: dict[int, dict] = {}
    for uid, metric, value, cost in rows:
        d = per_user.setdefault(uid, {"user_id": uid, "requests": 0, "tokens": 0, "cost_usd": 0.0})
        if metric == "ai_requests":
            d["requests"], d["cost_usd"] = value, cost / 1e6
        else:
            d["tokens"] = value
    by_plan: dict[str, dict] = {}
    for d in per_user.values():
        u = db.get(User, d["user_id"])
        plan = ent.user_entitlements(db, u).get("plan") or "sem plano"
        d["plan"] = plan
        b = by_plan.setdefault(plan, {"users": 0, "requests": 0, "tokens": 0, "cost_usd": 0.0})
        b["users"] += 1
        b["requests"] += d["requests"]
        b["tokens"] += d["tokens"]
        b["cost_usd"] += d["cost_usd"]
    s = get_settings()
    return {"month": month, "per_user": sorted(per_user.values(), key=lambda x: -x["cost_usd"]), "by_plan": by_plan,
            "pricing_configured": s.ai_price_input_usd_per_mtok is not None and s.ai_price_output_usd_per_mtok is not None,
            "daily_budget_usd": s.ai_daily_budget_usd,
            "note": "Custos estimados a partir dos tokens registrados e dos preços configurados (AI_PRICE_*)."}
