"""Rotas comerciais: catálogo público, checkout, webhooks, Minha assinatura, sandbox, documentos legais,
métricas públicas, demonstração e eventos de funil."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.billing import entitlements as ent
from app.billing import service as billing
from app.config import get_settings
from app.db import get_db
from app.legal import docs as legal
from app.limiter import limiter
from app.models import (CheckoutSession, Draw, LegalAcceptance, MarketingEvent, ScienceExperiment, Subscription, User,
                        UserGame)
from app.ops import state
from app.security import current_user, ip_hash, optional_user

router = APIRouter(prefix="/api", tags=["comercial"])


# ---------------- catálogo e ambiente ----------------

@router.get("/billing/plans")
def plans(db: Session = Depends(get_db)):
    return billing.public_catalog(db)


@router.get("/billing/me")
def my_billing(db: Session = Depends(get_db), user: User = Depends(current_user)):
    e = ent.user_entitlements(db, user)
    subs = db.scalars(select(Subscription).where(Subscription.user_id == user.id).order_by(Subscription.created_at.desc()).limit(10)).all()
    current = next((s for s in subs if s.status in ent.ACCESS_STATUSES + ("SUSPENDED", "PENDING")), None)
    usage = {m: {"day": ent.usage(db, user.id, m, "day"), "month": ent.usage(db, user.id, m, "month")}
             for m in ("ai_requests", "ai_tokens", "simulations", "backtests", "reports", "exports", "hypotheses", "science_ondemand")}
    return {"entitlements": e, "subscription": billing.subscription_dict(db, current, full=True) if current else None,
            "history": [billing.subscription_dict(db, s) for s in subs], "usage": usage,
            "environment": billing.billing_environment(), "email_verified": bool(user.email_verified_at)}


class CheckoutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: str = Field(max_length=40)
    interval: Literal["month", "year"]
    coupon: str | None = Field(None, max_length=40)
    accept_terms: bool = False
    tax_id: str | None = Field(None, max_length=20)
    utm: dict | None = None


@router.post("/billing/checkout", status_code=201)
@limiter.limit(get_settings().rate_limit_checkout)
def checkout(request: Request, body: CheckoutIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if not body.accept_terms:
        raise HTTPException(422, "Aceite os Termos de uso, a Política de cancelamento e a Política de reembolso para contratar")
    if body.tax_id:
        digits = "".join(c for c in body.tax_id if c.isdigit())
        if len(digits) not in (11, 14):
            raise HTTPException(422, "CPF/CNPJ inválido")
        user.tax_id = digits
    for slug in ("termos", "cancelamento", "reembolso"):
        d = legal.latest(db, slug)
        if d:
            db.add(LegalAcceptance(user_id=user.id, document_id=d.id, context="checkout", ip_hash=ip_hash(request)))
    db.commit()
    return billing.start_checkout(db, user, body.plan, body.interval, body.coupon, body.utm)


@router.get("/billing/checkout/{sid}")
def checkout_status(sid: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    cs = db.get(CheckoutSession, sid)
    if not cs or cs.user_id != user.id:
        raise HTTPException(404, "Sessão não encontrada")
    sub = db.get(Subscription, cs.subscription_id)
    return {"session": {"id": cs.id, "status": cs.status, "expires_at": cs.expires_at.isoformat(), "provider": cs.provider},
            "subscription": billing.subscription_dict(db, sub),
            "access_granted": sub.status in ent.ACCESS_STATUSES,
            "note": "O acesso é liberado somente após a confirmação do pagamento pelo provedor, não pela página de retorno."}


@router.post("/billing/webhook/{provider}")
async def webhook(provider: str, request: Request, db: Session = Depends(get_db)):
    if provider not in ("asaas", "sandbox"):
        raise HTTPException(404, "Provedor desconhecido")
    body = await request.body()
    if len(body) > 256_000:
        raise HTTPException(413, "Payload muito grande")
    return billing.process_webhook(db, provider, dict(request.headers), body)


class SandboxPayIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["approved", "refused"]


@router.post("/billing/sandbox/{sid}/pay")
def sandbox_pay(sid: str, body: SandboxPayIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Checkout hospedado do AMBIENTE DE TESTES: simula a decisão do intermediador (nenhum dinheiro é movimentado)."""
    if get_settings().payment_provider != "sandbox":
        raise HTTPException(404, "Indisponível fora do ambiente de testes")
    cs = db.get(CheckoutSession, sid)
    if not cs or cs.user_id != user.id or cs.provider != "sandbox":
        raise HTTPException(404, "Sessão não encontrada")
    if cs.status != "open":
        raise HTTPException(409, "Sessão encerrada")
    sub = db.get(Subscription, cs.subscription_id)
    out = billing.sandbox_event(db, sub, "PAYMENT_CONFIRMED" if body.outcome == "approved" else "PAYMENT_REFUSED")
    db.refresh(sub)
    return {"result": out, "subscription_status": sub.status}


# ---------------- Minha assinatura ----------------

class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(None, max_length=200)
    withdrawal: bool = False


@router.post("/billing/cancel")
def cancel(body: CancelIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return billing.cancel(db, user, body.reason, body.withdrawal)


@router.post("/billing/reactivate")
def reactivate(_: dict | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return billing.reactivate(db, user)


class ChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: str = Field(max_length=40)
    interval: Literal["month", "year"]


@router.post("/billing/change-plan")
def change(body: ChangeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return billing.change_plan(db, user, body.plan, body.interval)


# ---------------- documentos legais ----------------

@router.get("/legal")
def legal_list(db: Session = Depends(get_db)):
    out = []
    for slug in legal.DOCS:
        d = legal.latest(db, slug)
        if d:
            out.append({"slug": slug, "title": d.title, "version": d.version, "status": d.status, "published_at": d.published_at.isoformat()})
    return out


@router.get("/legal/{slug}")
def legal_doc(slug: str, db: Session = Depends(get_db)):
    d = legal.latest(db, slug)
    if not d:
        raise HTTPException(404, "Documento não encontrado")
    return {"slug": slug, "title": d.title, "version": d.version, "status": d.status, "approved_by": d.approved_by,
            "published_at": d.published_at.isoformat(), "content_hash": d.content_hash, "body_md": legal.render(db, d.body_md)}


@router.get("/public/company")
def company(db: Session = Depends(get_db)):
    c = {**legal.company(), **(state.get(db, "company", {}) or {})}
    return {"company": c, "configured": bool(c.get("legal_name") and c.get("cnpj")), "fields": legal.COMPANY_FIELDS}


# ---------------- métricas públicas (sem números estáticos) ----------------

CI_REPORT = Path(__file__).resolve().parents[1] / "ci_report.json"


@router.get("/public/metrics")
def public_metrics(lottery: str = "lotofacil", db: Session = Depends(get_db)):
    n, first, last, d0, d1, upd = db.execute(select(func.count(), func.min(Draw.contest), func.max(Draw.contest), func.min(Draw.draw_date),
                                                    func.max(Draw.draw_date), func.max(Draw.imported_at)).where(Draw.lottery == lottery)).one()
    by_status = dict(db.execute(select(Draw.validation_status, func.count()).where(Draw.lottery == lottery).group_by(Draw.validation_status)).all())
    exps = db.scalar(select(func.count()).select_from(ScienceExperiment).where(ScienceExperiment.is_public.is_(True))) or 0
    ci = None
    if CI_REPORT.exists():
        try:
            ci = json.loads(CI_REPORT.read_text())
        except ValueError:
            ci = None
    from app.api.analysis import ANALYSES
    from app.science.hypotheses import TEMPLATES

    return {"draws": n, "first_contest": first, "last_contest": last, "first_date": str(d0) if d0 else None,
            "last_date": str(d1) if d1 else None, "coverage": {"missing": (last - n) if last else None, "complete": bool(last and last == n)},
            "last_update": upd.isoformat() if upd else None, "by_status": by_status,
            "analyses_available": len(ANALYSES) + len(TEMPLATES) + 7, "public_experiments": exps, "ci": ci}


# ---------------- demonstração (sem cadastro, ambiente isolado) ----------------

class DemoSimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    numbers: list[int] = Field(min_length=15, max_length=15)
    simulations: int = Field(2000, ge=100, le=5000)


@router.post("/public/demo/simulate")
@limiter.limit("20/minute")
def demo_simulate(request: Request, body: DemoSimIn):
    """Simulação EDUCACIONAL limitada: sorteios sintéticos uniformes (não são resultados reais)."""
    from app.engine import montecarlo
    from app.lotteries.registry import get_rules

    rules = get_rules("lotofacil")
    nums = sorted(set(body.numbers))
    if len(nums) != 15 or any(not 1 <= n <= 25 for n in nums):
        raise HTTPException(422, "Escolha 15 dezenas distintas entre 1 e 25")
    r = montecarlo.simulate(rules, [nums], body.simulations, seed=7, compare_random=0)
    return {"simulated": True, "label": "SIMULAÇÃO EDUCACIONAL — sorteios sintéticos, não são resultados reais", "result": r}


# ---------------- eventos do funil (somente com consentimento) ----------------

FUNNEL = {"landing_view", "demo_opened", "pricing_viewed", "plan_selected", "signup_started", "signup_completed", "checkout_started",
          "subscription_activated", "subscription_renewed", "subscription_canceled"}


class FunnelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=40)
    anon_id: str | None = Field(None, max_length=40)
    plan: str | None = Field(None, max_length=40)
    utm_source: str | None = Field(None, max_length=80)
    utm_medium: str | None = Field(None, max_length=80)
    utm_campaign: str | None = Field(None, max_length=80)
    path: str | None = Field(None, max_length=200)


@router.post("/public/events", status_code=202)
@limiter.limit("120/minute")
def funnel_event(request: Request, body: FunnelIn, db: Session = Depends(get_db), me: User | None = Depends(optional_user)):
    if body.name not in FUNNEL:
        raise HTTPException(422, "Evento desconhecido")
    db.add(MarketingEvent(**body.model_dump(), user_id=me.id if me else None))
    db.commit()
    return {"ok": True}


@router.get("/public/demo/summary")
def demo_summary(db: Session = Depends(get_db)):
    """Contagens agregadas e anônimas usadas pela demonstração (nenhum dado de cliente)."""
    return {"my_games_feature": True, "records_in_platform": None,
            "note": "A demonstração não expõe dados de clientes; usa apenas resultados históricos e cálculos matemáticos."}


_ = UserGame  # importado para manter a referência explícita de isolamento (não exposto)
