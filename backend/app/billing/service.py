"""Ciclo de vida das assinaturas.

Estados: PENDING → ACTIVE → PAST_DUE → SUSPENDED; ACTIVE → CANCEL_SCHEDULED → CANCELED; PENDING → EXPIRED.
Regras:
- A URL de retorno do checkout NÃO comprova pagamento: o acesso só é liberado por evento validado do provedor.
- Webhooks: idempotentes (provedor + id do evento) e tolerantes à ordem (eventos mais antigos que o último aplicado à
  fatura não regridem o estado).
- Cancelamento: interrompe cobranças futuras no provedor imediatamente; acesso até o fim do período pago.
- Arrependimento (art. 49 CDC): dentro do prazo, cancelamento imediato com reembolso integral.
- Inadimplência não apaga dados.
"""
from __future__ import annotations

import calendar
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.billing import catalog
from app.billing.entitlements import ACCESS_STATUSES, _aware, active_subscription
from app.billing.providers import NormalizedEvent, ProviderError, get_provider, sandbox_sign
from app.comms import email as mail
from app.config import get_settings
from app.models import (AuditLog, CheckoutSession, Coupon, Customer, Feature, Invoice, PaymentEvent, Plan, PlanEntitlement,
                        PlanPrice, PlanVersion, Refund, Subscription, SubscriptionEvent, UsageRecord, User)

log = logging.getLogger("loto.billing")
TRANSITIONS = {
    "PENDING": {"ACTIVE", "EXPIRED", "CANCELED"},
    "ACTIVE": {"PAST_DUE", "CANCEL_SCHEDULED", "CANCELED", "SUSPENDED"},
    "PAST_DUE": {"ACTIVE", "SUSPENDED", "CANCELED", "CANCEL_SCHEDULED"},
    "SUSPENDED": {"ACTIVE", "CANCELED"},
    "CANCEL_SCHEDULED": {"ACTIVE", "CANCELED", "SUSPENDED", "PAST_DUE"},
    "CANCELED": set(), "EXPIRED": set(),
}
INVOICE_RANK = {"pending": 0, "overdue": 1, "refused": 1, "paid": 2, "partially_refunded": 3, "refunded": 4, "chargeback": 5}


def now() -> datetime:
    return datetime.now(timezone.utc)


def brl(cents: int) -> str:
    s = f"{cents / 100:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def add_period(t: datetime, interval: str) -> datetime:
    if interval == "year":
        try:
            return t.replace(year=t.year + 1)
        except ValueError:
            return t.replace(year=t.year + 1, day=28)
    m = t.month + 1
    y = t.year + (m > 12)
    m = 1 if m > 12 else m
    return t.replace(year=y, month=m, day=min(t.day, calendar.monthrange(y, m)[1]))


def audit(db: Session, actor_id: int | None, action: str, target_type: str | None = None, target_id: str | None = None,
          data: dict | None = None, ip_hash: str | None = None) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, target_type=target_type, target_id=str(target_id) if target_id else None,
                    data=data, ip_hash=ip_hash))


def _transition(db: Session, sub: Subscription, to: str, kind: str, data: dict | None = None, actor: str = "sistema") -> bool:
    if sub.status == to:
        return False
    if to not in TRANSITIONS.get(sub.status, set()):
        db.add(SubscriptionEvent(subscription_id=sub.id, kind=f"transição_ignorada:{kind}", from_status=sub.status, to_status=to,
                                 data=data, actor=actor))
        return False
    db.add(SubscriptionEvent(subscription_id=sub.id, kind=kind, from_status=sub.status, to_status=to, data=data, actor=actor))
    sub.status = to
    sub.updated_at = now()
    return True


# ---------------- catálogo ----------------

def seed_catalog(db: Session) -> dict:
    n_f = n_p = 0
    for i, (key, label, module, desc) in enumerate(catalog.FEATURES):
        if not db.get(Feature, key):
            db.add(Feature(key=key, label=label, module=module, description=desc, available=True, sort=i))
            n_f += 1
    db.flush()
    for p in catalog.PLANS:
        if db.scalar(select(Plan).where(Plan.code == p["code"])):
            continue
        plan = Plan(code=p["code"], name=p["name"], tagline=p["tagline"], sort=p["sort"], highlighted=p["highlighted"], active=True)
        db.add(plan)
        db.flush()
        create_version(db, plan, p["month"], p["year"], p["features"], catalog.LIMITS.get(p["code"], {}), None,
                       "Parâmetros comerciais iniciais (Fase 12), sujeitos à aprovação administrativa.", commit=False)
        n_p += 1
    db.commit()
    return {"features": n_f, "plans": n_p}


def create_version(db: Session, plan: Plan, month_cents: int, year_cents: int, features: list[str], limits: dict,
                   actor_id: int | None, notes: str = "", commit: bool = True) -> PlanVersion:
    v = (db.scalar(select(func.max(PlanVersion.version)).where(PlanVersion.plan_id == plan.id)) or 0) + 1
    for old in db.scalars(select(PlanVersion).where(PlanVersion.plan_id == plan.id, PlanVersion.status == "active")):
        old.status = "retired"  # assinantes existentes continuam na versão que contrataram
    pv = PlanVersion(plan_id=plan.id, version=v, status="active", created_by=actor_id, notes=notes)
    db.add(pv)
    db.flush()
    db.add_all([PlanPrice(plan_version_id=pv.id, interval="month", amount_cents=int(month_cents)),
                PlanPrice(plan_version_id=pv.id, interval="year", amount_cents=int(year_cents))])
    for k in features:
        db.add(PlanEntitlement(plan_version_id=pv.id, feature_key=k, enabled=True, limits={}))
    db.flush()
    if limits:
        first = db.scalar(select(PlanEntitlement).where(PlanEntitlement.plan_version_id == pv.id).order_by(PlanEntitlement.id).limit(1))
        if first:
            first.limits = dict(limits)
    if commit:
        db.commit()
    return pv


def current_version(db: Session, plan: Plan) -> PlanVersion | None:
    return db.scalar(select(PlanVersion).where(PlanVersion.plan_id == plan.id, PlanVersion.status == "active")
                     .order_by(PlanVersion.version.desc()).limit(1))


def plan_dict(db: Session, plan: Plan, pv: PlanVersion | None = None) -> dict:
    pv = pv or current_version(db, plan)
    prices = {p.interval: p for p in db.scalars(select(PlanPrice).where(PlanPrice.plan_version_id == pv.id))} if pv else {}
    ents = db.scalars(select(PlanEntitlement).where(PlanEntitlement.plan_version_id == pv.id)).all() if pv else []
    feats = {f.key: f for f in db.scalars(select(Feature))}
    limits = {}
    for e in ents:
        limits.update(e.limits or {})
    unavailable = [e.feature_key for e in ents if e.enabled and not feats[e.feature_key].available]
    m, y = prices.get("month"), prices.get("year")
    return {"code": plan.code, "name": plan.name, "tagline": plan.tagline, "highlighted": plan.highlighted, "active": plan.active,
            "version": pv.version if pv else None, "version_id": pv.id if pv else None,
            "prices": {"month": {"id": m.id, "amount_cents": m.amount_cents} if m else None,
                       "year": {"id": y.id, "amount_cents": y.amount_cents,
                                "monthly_equivalent_cents": round(y.amount_cents / 12)} if y else None},
            "features": [{"key": e.feature_key, "label": feats[e.feature_key].label, "module": feats[e.feature_key].module,
                          "available": feats[e.feature_key].available} for e in ents if e.enabled],
            "limits": limits, "purchasable": bool(plan.active and pv and not unavailable), "unavailable_features": unavailable}


def public_catalog(db: Session) -> dict:
    s = get_settings()
    plans = [plan_dict(db, p) for p in db.scalars(select(Plan).where(Plan.active.is_(True)).order_by(Plan.sort))]
    feats = [{"key": f.key, "label": f.label, "module": f.module, "description": f.description, "available": f.available}
             for f in db.scalars(select(Feature).order_by(Feature.sort))]
    return {"plans": plans, "features": feats, "environment": billing_environment(), "currency": "BRL",
            "terms": {"renewal": "Renovação automática ao fim de cada período até o cancelamento.",
                      "cancellation": "Cancelamento online a qualquer momento em Minha assinatura; acesso até o fim do período pago.",
                      "withdrawal": f"Direito de arrependimento: até {s.withdrawal_days} dias da contratação, com reembolso integral.",
                      "annual": "No plano anual o valor total é cobrado de uma vez, a cada 12 meses."},
            "public_demo": catalog.PUBLIC_DEMO}


def billing_environment() -> dict:
    s = get_settings()
    live = bool(s.billing_live_approved and s.payment_provider != "sandbox" and s.asaas_environment == "production")
    return {"enabled": s.billing_enabled, "provider": s.payment_provider, "live": live, "sandbox": not live,
            "label": "PRODUÇÃO" if live else "AMBIENTE DE TESTES (SANDBOX) — NENHUMA COBRANÇA REAL",
            "entitlements_enforced": s.entitlements_enforced}


# ---------------- checkout ----------------

def _coupon(db: Session, code: str | None, plan_code: str) -> Coupon | None:
    if not code:
        return None
    c = db.scalar(select(Coupon).where(func.upper(Coupon.code) == code.upper(), Coupon.active.is_(True)))
    if not c or (c.valid_until and _aware(c.valid_until) < now()) or (c.max_redemptions and c.redeemed >= c.max_redemptions) \
            or (c.plans and plan_code not in c.plans):
        raise HTTPException(422, "Cupom inválido ou expirado")
    return c


def start_checkout(db: Session, user: User, plan_code: str, interval: str, coupon_code: str | None = None,
                   utm: dict | None = None) -> dict:
    s = get_settings()
    if not s.billing_enabled:
        raise HTTPException(409, "Contratação temporariamente indisponível")
    if interval not in ("month", "year"):
        raise HTTPException(422, "Periodicidade deve ser month ou year")
    if s.email_verification_required and not user.email_verified_at:
        raise HTTPException(403, {"code": "email_not_verified", "message": "Confirme seu e-mail antes de contratar."})
    plan = db.scalar(select(Plan).where(Plan.code == plan_code, Plan.active.is_(True)))
    if not plan:
        raise HTTPException(404, "Plano não encontrado")
    pd = plan_dict(db, plan)
    if not pd["purchasable"]:
        raise HTTPException(409, {"code": "plan_unavailable", "message": "Plano com funcionalidades pendentes não pode ser contratado.",
                                  "unavailable": pd["unavailable_features"]})
    if active_subscription(db, user.id):
        raise HTTPException(409, {"code": "already_subscribed", "message": "Você já tem uma assinatura ativa. Use 'Alterar plano'."})
    price = db.get(PlanPrice, pd["prices"][interval]["id"])
    c = _coupon(db, coupon_code, plan_code)
    amount = price.amount_cents if not c else round(price.amount_cents * (100 - c.percent_off) / 100)
    provider = get_provider()
    for old in db.scalars(select(Subscription).where(Subscription.user_id == user.id, Subscription.status == "PENDING")):
        _transition(db, old, "EXPIRED", "substituida_por_novo_checkout")
    sub = Subscription(id=str(uuid.uuid4()), user_id=user.id, plan_version_id=pd["version_id"], price_id=price.id, status="PENDING",
                       provider=provider.name, livemode=provider.livemode, amount_cents=amount, interval=interval,
                       coupon_code=c.code if c else None)
    db.add(sub)
    db.flush()
    try:
        cust = db.scalar(select(Customer).where(Customer.user_id == user.id, Customer.provider == provider.name))
        ref = provider.ensure_customer(user, cust.provider_customer_id if cust else None)
        if not cust:
            db.add(Customer(user_id=user.id, provider=provider.name, provider_customer_id=ref))
        session_id = str(uuid.uuid4())
        psub, url = provider.create_subscription(customer_ref=ref, sub=sub, plan_name=plan.name,
                                                 success_url=f"{s.public_base_url}/checkout/retorno?sessao={session_id}")
    except ProviderError as e:
        db.rollback()
        raise HTTPException(502, {"code": "provider_error", "message": str(e)}) from e
    sub.provider_subscription_id = psub
    cs = CheckoutSession(id=session_id, user_id=user.id, subscription_id=sub.id, provider=provider.name, status="open",
                         checkout_url=url.replace("{session}", session_id), utm=utm,
                         expires_at=now() + timedelta(hours=s.checkout_ttl_hours))
    db.add(cs)
    db.add(SubscriptionEvent(subscription_id=sub.id, kind="checkout_iniciado", to_status="PENDING",
                             data={"plan": plan.code, "interval": interval, "amount_cents": amount, "coupon": sub.coupon_code}))
    audit(db, user.id, "checkout_started", "subscription", sub.id, {"plan": plan.code, "interval": interval})
    db.commit()
    return {"session_id": cs.id, "checkout_url": cs.checkout_url, "subscription_id": sub.id, "amount_cents": amount,
            "environment": billing_environment()}


# ---------------- eventos do provedor ----------------

def _invoice_for(db: Session, sub: Subscription, ev: NormalizedEvent) -> Invoice:
    inv = db.scalar(select(Invoice).where(Invoice.provider_payment_id == ev.provider_payment_id)) if ev.provider_payment_id else None
    if not inv:
        inv = Invoice(subscription_id=sub.id, provider_payment_id=ev.provider_payment_id, amount_cents=ev.amount_cents or sub.amount_cents,
                      status="pending", method=ev.method, due_date=ev.due_date, livemode=sub.livemode)
        db.add(inv)
        db.flush()
    return inv


def handle_event(db: Session, provider_name: str, ev: NormalizedEvent, raw: dict) -> dict:
    """Processa um evento normalizado. Idempotente e tolerante a eventos fora de ordem."""
    db.execute(text("SELECT pg_advisory_xact_lock(7401)"))
    if db.scalar(select(PaymentEvent.id).where(PaymentEvent.provider == provider_name, PaymentEvent.event_id == ev.event_id)):
        db.rollback()
        return {"status": "duplicate"}
    pe = PaymentEvent(provider=provider_name, event_id=ev.event_id, kind=ev.kind, occurred_at=ev.occurred_at,
                      payload=_sanitize(raw), status="received")
    db.add(pe)
    db.flush()
    sub = db.scalar(select(Subscription).where(Subscription.provider == provider_name,
                                               Subscription.provider_subscription_id == ev.provider_subscription_id)) \
        if ev.provider_subscription_id else None
    if not sub:
        pe.status, pe.detail = "ignored", "assinatura desconhecida"
        db.commit()
        return {"status": "ignored", "reason": "unknown_subscription"}
    user = db.get(User, sub.user_id)
    pname = _plan_name(db, sub)
    out = {"status": "processed", "subscription": sub.id}
    if ev.kind == "SUBSCRIPTION_CANCELED":
        if sub.status not in ("CANCELED", "EXPIRED"):
            sub.cancel_at_period_end = True
            _transition(db, sub, "CANCEL_SCHEDULED" if sub.status in ("ACTIVE", "PAST_DUE") else "CANCELED",
                        "cancelada_no_provedor", {"event": ev.event_id})
        pe.status = "processed"
        db.commit()
        return out
    inv = _invoice_for(db, sub, ev)
    # fora de ordem: evento mais antigo que o último aplicado à fatura não regride o estado
    if inv.last_event_at and _aware(inv.last_event_at) > ev.occurred_at and \
            INVOICE_RANK.get(_target_status(ev.kind), 0) <= INVOICE_RANK.get(inv.status, 0):
        pe.status, pe.detail = "ignored", "evento anterior ao estado atual da fatura (fora de ordem)"
        db.commit()
        return {"status": "ignored", "reason": "out_of_order"}
    if ev.kind == "PAYMENT_CONFIRMED":
        if inv.status in ("paid", "refunded", "partially_refunded", "chargeback"):
            pe.status, pe.detail = "ignored", "fatura já liquidada"
            db.commit()
            return {"status": "ignored", "reason": "already_paid"}
        start = now() if not sub.current_period_end or _aware(sub.current_period_end) < now() else _aware(sub.current_period_end)
        renewal = sub.first_paid_at is not None
        if sub.scheduled_plan_version_id and renewal:  # troca de plano agendada entra no novo ciclo
            sub.plan_version_id, sub.price_id = sub.scheduled_plan_version_id, sub.scheduled_price_id
            sub.amount_cents = db.get(PlanPrice, sub.price_id).amount_cents
            sub.interval = db.get(PlanPrice, sub.price_id).interval
            sub.scheduled_plan_version_id = sub.scheduled_price_id = None
            db.add(SubscriptionEvent(subscription_id=sub.id, kind="troca_de_plano_aplicada", from_status=sub.status, to_status=sub.status))
        end = add_period(start, sub.interval)
        inv.status, inv.paid_at, inv.method = "paid", now(), ev.method or inv.method
        inv.period_start, inv.period_end, inv.receipt_url = start, end, ev.receipt_url
        sub.current_period_start, sub.current_period_end, sub.grace_until = start, end, None
        sub.first_paid_at = sub.first_paid_at or now()
        if sub.status == "PENDING":
            sub.activated_at = now()
            cs = db.scalar(select(CheckoutSession).where(CheckoutSession.subscription_id == sub.id, CheckoutSession.status == "open"))
            if cs:
                cs.status, cs.completed_at = "completed", now()
            if sub.coupon_code:
                c = db.scalar(select(Coupon).where(Coupon.code == sub.coupon_code))
                if c:
                    c.redeemed += 1
        prev = sub.status
        if sub.status in ("PENDING", "PAST_DUE", "SUSPENDED"):
            _transition(db, sub, "ACTIVE", "pagamento_confirmado", {"invoice": inv.id})
        else:
            db.add(SubscriptionEvent(subscription_id=sub.id, kind="renovacao", from_status=prev, to_status=sub.status,
                                     data={"invoice": inv.id}))
        tpl = "renewal" if renewal else "subscription_activated"
        ctx = dict(name=user.name, plan=pname, amount=brl(inv.amount_cents), period_end=end.strftime("%d/%m/%Y"))
        mail.queue(db, tpl, user.email, user.id, dedup_key=f"{tpl}:{inv.id}", **ctx)
        mail.queue(db, "payment_confirmed", user.email, user.id, dedup_key=f"paid:{inv.id}", **ctx)
        out["event"] = "renewal" if renewal else "activated"
    elif ev.kind in ("PAYMENT_OVERDUE", "PAYMENT_REFUSED"):
        inv.status = "overdue" if ev.kind == "PAYMENT_OVERDUE" else "refused"
        if sub.status in ("ACTIVE", "CANCEL_SCHEDULED") and sub.first_paid_at:
            sub.grace_until = now() + timedelta(days=get_settings().grace_days)
            _transition(db, sub, "PAST_DUE", "pagamento_nao_confirmado", {"invoice": inv.id, "kind": ev.kind})
            mail.queue(db, "payment_failed", user.email, user.id, dedup_key=f"failed:{inv.id}", name=user.name, plan=pname,
                       grace_until=sub.grace_until.strftime("%d/%m/%Y"))
        out["event"] = "failed"
    elif ev.kind in ("PAYMENT_REFUNDED", "PAYMENT_PARTIALLY_REFUNDED"):
        amount = ev.amount_cents or inv.amount_cents
        full = ev.kind == "PAYMENT_REFUNDED"
        inv.refunded_cents = inv.amount_cents if full else min(inv.amount_cents, inv.refunded_cents + amount)
        inv.status = "refunded" if full else "partially_refunded"
        r = db.scalar(select(Refund).where(Refund.invoice_id == inv.id, Refund.status == "requested"))
        if r:
            r.status = "completed"
        if full and sub.status not in ("CANCELED", "EXPIRED"):
            sub.canceled_at = now()
            _transition(db, sub, "CANCELED", "reembolso_integral", {"invoice": inv.id})
        mail.queue(db, "refund", user.email, user.id, dedup_key=f"refund:{ev.event_id}", name=user.name, amount=brl(amount))
        out["event"] = "refunded"
    elif ev.kind == "PAYMENT_CHARGEBACK":
        inv.status = "chargeback"
        _transition(db, sub, "SUSPENDED", "chargeback", {"invoice": inv.id})
        audit(db, None, "chargeback", "subscription", sub.id, {"invoice": inv.id})
        out["event"] = "chargeback"
    inv.last_event_at = ev.occurred_at
    sub.last_event_at = max(_aware(sub.last_event_at) or ev.occurred_at, ev.occurred_at)
    pe.status = "processed"
    db.commit()
    return out


def _target_status(kind: str) -> str:
    return {"PAYMENT_CONFIRMED": "paid", "PAYMENT_OVERDUE": "overdue", "PAYMENT_REFUSED": "refused",
            "PAYMENT_REFUNDED": "refunded", "PAYMENT_PARTIALLY_REFUNDED": "partially_refunded",
            "PAYMENT_CHARGEBACK": "chargeback"}.get(kind, "pending")


def _sanitize(raw: dict) -> dict:
    """Remove qualquer dado de cartão ou token do payload antes de gravar."""
    bad = {"creditCard", "creditCardNumber", "creditCardToken", "cardNumber", "ccv", "cvv", "access_token", "holderInfo"}

    def walk(o):
        if isinstance(o, dict):
            return {k: ("[removido]" if k in bad else walk(v)) for k, v in o.items()}
        if isinstance(o, list):
            return [walk(v) for v in o]
        return o
    return walk(raw)


def _plan_name(db: Session, sub: Subscription) -> str:
    pv = db.get(PlanVersion, sub.plan_version_id)
    return db.get(Plan, pv.plan_id).name


def process_webhook(db: Session, provider_name: str, headers: dict, body: bytes) -> dict:
    provider = get_provider(provider_name)
    if not provider.verify_webhook({k.lower(): v for k, v in headers.items()}, body):
        raise HTTPException(401, "Webhook não autenticado")
    try:
        raw = json.loads(body)
        events = provider.parse_webhook(body)
    except (ValueError, KeyError) as e:
        raise HTTPException(400, "Payload inválido") from e
    return {"results": [handle_event(db, provider_name, ev, raw) for ev in events]}


# ---------------- sandbox (somente ambiente de testes) ----------------

def sandbox_event(db: Session, subscription: Subscription, kind: str, amount_cents: int | None = None,
                  payment_id: str | None = None, occurred_at: datetime | None = None) -> dict:
    """Gera um webhook ASSINADO do sandbox e o processa pelo mesmo caminho dos webhooks reais."""
    if subscription.provider != "sandbox":
        raise HTTPException(409, "Simulação disponível apenas no ambiente de testes")
    body = json.dumps({"id": f"sbx_evt_{uuid.uuid4().hex}", "event": kind, "subscription": subscription.provider_subscription_id,
                       "payment": payment_id or f"sbx_pay_{uuid.uuid4().hex[:16]}", "amount_cents": amount_cents or subscription.amount_cents,
                       "method": "sandbox", "occurred_at": (occurred_at or now()).isoformat()}).encode()
    return process_webhook(db, "sandbox", {"x-sandbox-signature": sandbox_sign(body)}, body)


# ---------------- ações do assinante ----------------

def _get_sub(db: Session, user: User) -> Subscription:
    s = db.scalar(select(Subscription).where(Subscription.user_id == user.id, Subscription.status.in_(ACCESS_STATUSES + ("SUSPENDED",)))
                  .order_by(Subscription.created_at.desc()).limit(1))
    if not s:
        raise HTTPException(404, "Nenhuma assinatura vigente")
    return s


def within_withdrawal(sub: Subscription) -> bool:
    return bool(sub.first_paid_at and now() - _aware(sub.first_paid_at) <= timedelta(days=get_settings().withdrawal_days))


def cancel(db: Session, user: User, reason: str | None = None, withdrawal: bool = False) -> dict:
    sub = _get_sub(db, user)
    provider = get_provider(sub.provider)
    if sub.provider_subscription_id:
        try:
            provider.cancel_subscription(sub.provider_subscription_id)  # interrompe cobranças futuras já
        except ProviderError as e:
            raise HTTPException(502, {"code": "provider_error", "message": str(e)}) from e
    sub.cancel_reason = (reason or "")[:200] or None
    sub.canceled_at = now()
    pname = _plan_name(db, sub)
    if withdrawal:
        if not within_withdrawal(sub):
            raise HTTPException(409, "Prazo de arrependimento encerrado")
        inv = db.scalar(select(Invoice).where(Invoice.subscription_id == sub.id, Invoice.status == "paid").order_by(Invoice.id).limit(1))
        _transition(db, sub, "CANCELED", "arrependimento", {"reason": reason}, actor="assinante")
        if inv:
            request_refund(db, inv, inv.amount_cents, "Direito de arrependimento (art. 49 do CDC)", user.id, commit=False)
        detail = "Como está no prazo de arrependimento, o acesso foi encerrado e o reembolso integral foi solicitado."
    else:
        sub.cancel_at_period_end = True
        _transition(db, sub, "CANCEL_SCHEDULED" if sub.status in ("ACTIVE", "PAST_DUE") else "CANCELED", "cancelamento_solicitado",
                    {"reason": reason}, actor="assinante")
        detail = f"O acesso continua até {sub.current_period_end.strftime('%d/%m/%Y') if sub.current_period_end else 'o fim do período'}."
    mail.queue(db, "cancellation", user.email, user.id, dedup_key=f"cancel:{sub.id}", name=user.name, plan=pname, detail=detail)
    audit(db, user.id, "subscription_canceled", "subscription", sub.id, {"withdrawal": withdrawal})
    db.commit()
    return {"status": sub.status, "detail": detail}


def reactivate(db: Session, user: User) -> dict:
    sub = _get_sub(db, user)
    if sub.status != "CANCEL_SCHEDULED" or not sub.current_period_end or _aware(sub.current_period_end) < now():
        raise HTTPException(409, "Só é possível reativar uma assinatura com cancelamento agendado e período vigente")
    provider = get_provider(sub.provider)
    cust = db.scalar(select(Customer).where(Customer.user_id == user.id, Customer.provider == sub.provider))
    try:
        psub, _ = provider.create_subscription(customer_ref=cust.provider_customer_id if cust else "", sub=sub,
                                               plan_name=_plan_name(db, sub), success_url="")
    except ProviderError as e:
        raise HTTPException(502, {"code": "provider_error", "message": str(e)}) from e
    sub.provider_subscription_id, sub.cancel_at_period_end, sub.canceled_at = psub, False, None
    _transition(db, sub, "ACTIVE", "reativada", actor="assinante")
    audit(db, user.id, "subscription_reactivated", "subscription", sub.id)
    db.commit()
    return {"status": sub.status}


def change_plan(db: Session, user: User, plan_code: str, interval: str) -> dict:
    """A troca vale a partir do próximo ciclo (sem cobrança proporcional); o provedor é atualizado já."""
    sub = _get_sub(db, user)
    plan = db.scalar(select(Plan).where(Plan.code == plan_code, Plan.active.is_(True)))
    if not plan:
        raise HTTPException(404, "Plano não encontrado")
    pd = plan_dict(db, plan)
    if not pd["purchasable"] or interval not in ("month", "year"):
        raise HTTPException(409, "Plano indisponível")
    price = db.get(PlanPrice, pd["prices"][interval]["id"])
    if price.id == sub.price_id:
        raise HTTPException(409, "Este já é o seu plano")
    if price.interval != sub.interval:
        raise HTTPException(409, "Para mudar a periodicidade, cancele e contrate novamente ao fim do período")
    sub.scheduled_plan_version_id, sub.scheduled_price_id = pd["version_id"], price.id
    try:
        get_provider(sub.provider).update_subscription_value(sub.provider_subscription_id, price.amount_cents)
    except ProviderError as e:
        raise HTTPException(502, {"code": "provider_error", "message": str(e)}) from e
    db.add(SubscriptionEvent(subscription_id=sub.id, kind="troca_de_plano_agendada", from_status=sub.status, to_status=sub.status,
                             data={"plan": plan_code, "price_id": price.id}, actor="assinante"))
    mail.queue(db, "contract_change", user.email, user.id, dedup_key=f"change:{sub.id}:{price.id}", name=user.name,
               document=f"Plano {plan.name}", version=pd["version"], path="/lab/assinatura")
    audit(db, user.id, "plan_change_scheduled", "subscription", sub.id, {"plan": plan_code})
    db.commit()
    return {"scheduled_plan": plan_code, "effective_from": sub.current_period_end.isoformat() if sub.current_period_end else None}


def request_refund(db: Session, inv: Invoice, amount_cents: int, reason: str, actor_id: int | None, commit: bool = True) -> Refund:
    if amount_cents <= 0 or amount_cents > inv.amount_cents - inv.refunded_cents:
        raise HTTPException(422, "Valor de reembolso inválido")
    if inv.status not in ("paid", "partially_refunded"):
        raise HTTPException(409, "Fatura não está paga")
    sub = db.get(Subscription, inv.subscription_id)
    try:
        ref = get_provider(sub.provider).refund(inv.provider_payment_id, amount_cents)
    except ProviderError as e:
        raise HTTPException(502, {"code": "provider_error", "message": str(e)}) from e
    r = Refund(invoice_id=inv.id, amount_cents=amount_cents, reason=reason[:200], status="requested", provider_ref=ref, requested_by=actor_id)
    db.add(r)
    audit(db, actor_id, "refund_requested", "invoice", inv.id, {"amount_cents": amount_cents})
    if commit:
        db.commit()
    if sub.provider == "sandbox":  # no sandbox, o "provedor" confirma o estorno na hora (webhook assinado)
        kind = "PAYMENT_REFUNDED" if amount_cents + inv.refunded_cents >= inv.amount_cents else "PAYMENT_PARTIALLY_REFUNDED"
        db.commit()
        sandbox_event(db, sub, kind, amount_cents, payment_id=inv.provider_payment_id)
    return r


# ---------------- rotina periódica e reconciliação ----------------

def housekeeping(db: Session) -> dict:
    """Vencimentos, tolerância, fim de período e checkouts expirados (idempotente)."""
    t = now()
    out = {"suspended": 0, "canceled": 0, "expired": 0, "past_due": 0}
    for s in db.scalars(select(Subscription).where(Subscription.status == "PAST_DUE")):
        if s.grace_until and _aware(s.grace_until) < t:
            out["suspended"] += _transition(db, s, "SUSPENDED", "tolerancia_encerrada")
    for s in db.scalars(select(Subscription).where(Subscription.status == "CANCEL_SCHEDULED")):
        if s.current_period_end and _aware(s.current_period_end) < t:
            out["canceled"] += _transition(db, s, "CANCELED", "fim_do_periodo_pago")
    for s in db.scalars(select(Subscription).where(Subscription.status == "ACTIVE")):
        if s.current_period_end and _aware(s.current_period_end) + timedelta(days=1) < t:
            s.grace_until = t + timedelta(days=get_settings().grace_days)
            out["past_due"] += _transition(db, s, "PAST_DUE", "renovacao_nao_confirmada")
    for cs in db.scalars(select(CheckoutSession).where(CheckoutSession.status == "open")):
        if _aware(cs.expires_at) < t:
            cs.status = "expired"
            s = db.get(Subscription, cs.subscription_id)
            if s and s.status == "PENDING":
                out["expired"] += _transition(db, s, "EXPIRED", "checkout_expirado")
    db.commit()
    return out


# ---------------- métricas executivas ----------------

def monthly_equivalent(s: Subscription) -> float:
    return s.amount_cents / (12 if s.interval == "year" else 1)


def metrics(db: Session, livemode: bool | None = None) -> dict:
    t = now()
    d30 = t - timedelta(days=30)
    q = select(Subscription)
    if livemode is not None:
        q = q.where(Subscription.livemode.is_(livemode))
    subs = db.scalars(q).all()
    paying = [s for s in subs if s.status in ACCESS_STATUSES]
    mrr = sum(monthly_equivalent(s) for s in paying)
    new = [s for s in subs if s.activated_at and _aware(s.activated_at) >= d30]
    canceled = [s for s in subs if s.canceled_at and _aware(s.canceled_at) >= d30]
    active_start = len([s for s in subs if s.activated_at and _aware(s.activated_at) < d30 and
                        (not s.canceled_at or _aware(s.canceled_at) >= d30)])
    inv_q = select(Invoice).where(Invoice.paid_at >= d30)
    if livemode is not None:
        inv_q = inv_q.where(Invoice.livemode.is_(livemode))
    paid = db.scalars(inv_q).all()
    sessions = db.scalars(select(CheckoutSession).where(CheckoutSession.created_at >= d30)).all()
    ai_cost = db.scalar(select(func.coalesce(func.sum(UsageRecord.cost_micro_usd), 0)).where(
        UsageRecord.metric == "ai_requests", UsageRecord.period == t.strftime("%Y-%m"))) or 0
    by_plan = {}
    for s in paying:
        pn = _plan_name(db, s)
        by_plan.setdefault(pn, {"subscribers": 0, "mrr_cents": 0})
        by_plan[pn]["subscribers"] += 1
        by_plan[pn]["mrr_cents"] += round(monthly_equivalent(s))
    return {
        "mode": "todas" if livemode is None else ("produção" if livemode else "sandbox"),
        "mrr_cents": round(mrr), "arr_cents": round(mrr * 12), "active_subscribers": len(paying),
        "new_subscribers_30d": len(new), "cancellations_30d": len(canceled),
        "past_due": len([s for s in subs if s.status == "PAST_DUE"]), "suspended": len([s for s in subs if s.status == "SUSPENDED"]),
        "arpu_cents": round(mrr / len(paying)) if paying else None,
        "churn_30d": round(len(canceled) / active_start, 4) if active_start else None,
        "checkout_sessions_30d": len(sessions), "checkout_conversion_30d": round(len([c for c in sessions if c.status == "completed"]) / len(sessions), 4) if sessions else None,
        "revenue_30d_cents": sum(i.amount_cents - i.refunded_cents for i in paid),
        "refunds_30d_cents": sum(i.refunded_cents for i in paid),
        "ai_cost_month_usd": round(ai_cost / 1e6, 4), "by_plan": by_plan,
        "note": "Valores calculados a partir dos registros reais; assinaturas de sandbox não movimentam dinheiro.",
    }


def subscription_dict(db: Session, s: Subscription, full: bool = False) -> dict:
    pv = db.get(PlanVersion, s.plan_version_id)
    plan = db.get(Plan, pv.plan_id)
    d = {"id": s.id, "plan": plan.code, "plan_name": plan.name, "plan_version": pv.version, "status": s.status,
         "interval": s.interval, "amount_cents": s.amount_cents, "provider": s.provider, "livemode": s.livemode,
         "coupon": s.coupon_code, "created_at": s.created_at.isoformat(),
         "activated_at": s.activated_at.isoformat() if s.activated_at else None,
         "current_period_end": s.current_period_end.isoformat() if s.current_period_end else None,
         "next_charge_at": s.current_period_end.isoformat() if s.current_period_end and s.status == "ACTIVE" else None,
         "grace_until": s.grace_until.isoformat() if s.grace_until else None, "cancel_at_period_end": s.cancel_at_period_end,
         "canceled_at": s.canceled_at.isoformat() if s.canceled_at else None,
         "within_withdrawal": within_withdrawal(s),
         "scheduled_plan": db.get(Plan, db.get(PlanVersion, s.scheduled_plan_version_id).plan_id).code if s.scheduled_plan_version_id else None}
    if full:
        d["invoices"] = [{"id": i.id, "amount_cents": i.amount_cents, "status": i.status, "method": i.method,
                          "paid_at": i.paid_at.isoformat() if i.paid_at else None, "period_end": i.period_end.isoformat() if i.period_end else None,
                          "refunded_cents": i.refunded_cents, "receipt_url": i.receipt_url, "livemode": i.livemode}
                         for i in db.scalars(select(Invoice).where(Invoice.subscription_id == s.id).order_by(Invoice.id.desc()))]
        d["events"] = [{"kind": e.kind, "from": e.from_status, "to": e.to_status, "actor": e.actor, "at": e.created_at.isoformat()}
                       for e in db.scalars(select(SubscriptionEvent).where(SubscriptionEvent.subscription_id == s.id).order_by(SubscriptionEvent.id))]
    return d
