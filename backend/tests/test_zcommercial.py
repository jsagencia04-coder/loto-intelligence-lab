"""Fase 12 — Commercial Edition: autenticação, MFA, catálogo, checkout sandbox, webhooks, ciclo de vida, limites e admin.
Nome com 'z' para rodar por último (semeia documentos legais, que passam a exigir aceite no cadastro)."""
import json
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.security import hash_password

S = get_settings()


@pytest.fixture(scope="module")
def seeded(client, db):
    from app.billing import service as billing
    from app.legal import docs as legal

    billing.seed_catalog(db)
    legal.seed(db)
    yield True
    from app.models import LegalAcceptance, LegalDocument

    db.rollback()
    db.query(LegalAcceptance).delete()
    db.query(LegalDocument).delete()
    db.commit()


def _set(monkeypatch, **kw):
    """Aplica a todas as instâncias de Settings em uso (algum teste anterior pode ter limpado o cache)."""
    import app.api.auth as auth_mod
    import app.main as main_mod

    for obj in {id(o): o for o in (get_settings(), S, main_mod.S, auth_mod.S)}.values():
        for k, v in kw.items():
            monkeypatch.setattr(obj, k, v)


@pytest.fixture
def enforced(monkeypatch):
    _set(monkeypatch, entitlements_enforced=True)
    yield


def _new(client, email=None, verify=True):
    c = TestClient(client.app)
    email = email or f"u{uuid.uuid4().hex[:10]}@test.dev"
    r = c.post("/api/auth/register", json={"email": email, "password": "senha-forte-123", "name": "Teste",
                                           "accept_terms": True, "utm": {"utm_source": "teste", "x": "y"}})
    assert r.status_code == 201, r.text
    link = r.json()["sandbox_verification_link"]
    if verify:
        tok = link.split("token=")[1]
        assert c.post("/api/auth/verify-email", json={"token": tok}).json()["verified"]
    return c, email


def _subscribe(c, plan="pro", interval="month"):
    r = c.post("/api/billing/checkout", json={"plan": plan, "interval": interval, "accept_terms": True})
    assert r.status_code == 201, r.text
    sid = r.json()["session_id"]
    assert r.json()["checkout_url"].endswith(f"/checkout/sandbox/{sid}")
    p = c.post(f"/api/billing/sandbox/{sid}/pay", json={"outcome": "approved"})
    assert p.status_code == 200 and p.json()["subscription_status"] == "ACTIVE", p.text
    return r.json()["subscription_id"]


def _admin(client, db):
    from app.models import User

    u = db.query(User).filter_by(email="admin@test.dev").first()
    if not u:
        db.add(User(email="admin@test.dev", password_hash=hash_password("admin-password-123"), role="admin"))
        db.commit()
    c = TestClient(client.app)
    assert c.post("/api/auth/login", json={"email": "admin@test.dev", "password": "admin-password-123"}).status_code == 200
    return c


# ---------------- catálogo e documentos ----------------

def test_public_catalog_prices_and_environment(client, seeded):
    r = client.get("/api/billing/plans").json()
    plans = {p["code"]: p for p in r["plans"]}
    assert plans["essential"]["prices"]["month"]["amount_cents"] == 2990
    assert plans["pro"]["prices"]["year"]["amount_cents"] == 59900
    assert plans["elite_ai"]["prices"]["month"]["amount_cents"] == 9990
    assert plans["pro"]["highlighted"] and all(p["purchasable"] for p in plans.values())
    assert r["environment"]["sandbox"] and not r["environment"]["live"]
    legal = client.get("/api/legal/termos").json()
    assert legal["status"] == "rascunho" and "RASCUNHO" in legal["body_md"].upper()
    assert "a configurar" in legal["body_md"]  # dados da empresa não inventados
    m = client.get("/api/public/metrics").json()
    assert "draws" in m and "last_update" in m


def test_register_requires_terms_and_records_utm(client, seeded, db):
    c = TestClient(client.app)
    r = c.post("/api/auth/register", json={"email": f"n{uuid.uuid4().hex[:6]}@test.dev", "password": "senha-forte-123"})
    assert r.status_code == 422
    c, email = _new(client, verify=False)
    from app.models import User

    u = db.query(User).filter_by(email=email).first()
    db.refresh(u)
    assert u.signup_utm == {"utm_source": "teste"} and u.email_verified_at is None


def test_checkout_requires_verified_email(client, seeded):
    c, _ = _new(client, verify=False)
    r = c.post("/api/billing/checkout", json={"plan": "pro", "interval": "month", "accept_terms": True})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "email_not_verified"
    assert c.post("/api/billing/checkout", json={"plan": "pro", "interval": "month"}).status_code == 422


# ---------------- autenticação ----------------

def test_lockout_after_failures(client, seeded):
    c, email = _new(client)
    c2 = TestClient(client.app)
    for _ in range(get_settings().login_max_failures):
        assert c2.post("/api/auth/login", json={"email": email, "password": "errada-errada"}).status_code == 401
    assert c2.post("/api/auth/login", json={"email": email, "password": "senha-forte-123"}).status_code == 429
    hist = c.get("/api/auth/history").json()
    assert any(e["kind"] == "login_failed" for e in hist) and any(e["kind"] == "login_blocked" for e in hist)


def test_password_reset_flow_single_use(client, seeded):
    _c, email = _new(client)
    r = TestClient(client.app).post("/api/auth/forgot-password", json={"email": email}).json()
    tok = r["sandbox_reset_link"].split("token=")[1]
    assert client.post("/api/auth/reset-password", json={"token": tok, "password": "nova-senha-segura-1"}).status_code == 200
    assert client.post("/api/auth/reset-password", json={"token": tok, "password": "outra-senha-segura"}).status_code == 400
    assert TestClient(client.app).post("/api/auth/login", json={"email": email, "password": "nova-senha-segura-1"}).status_code == 200
    # e-mail inexistente: mesma resposta (sem enumeração)
    r2 = client.post("/api/auth/forgot-password", json={"email": "ninguem@test.dev"}).json()
    assert r2["ok"] and "sandbox_reset_link" not in r2


def test_admin_mfa_required(client, db, seeded, monkeypatch):
    from app import totp

    _set(monkeypatch, admin_mfa_required=True)
    a = _admin(client, db)
    r = a.get("/api/admin/dashboard")
    assert r.status_code == 403 and r.json()["detail"]["code"] == "mfa_setup_required"
    sec = a.post("/api/auth/mfa/setup").json()["secret"]
    assert a.post("/api/auth/mfa/enable", json={"code": "000000" if totp.code_at(sec) != "000000" else "111111"}).status_code == 401
    assert a.post("/api/auth/mfa/enable", json={"code": totp.code_at(sec)}).status_code == 200
    assert a.get("/api/admin/dashboard").status_code == 200  # sessão atual elevada
    # novo login: exige código
    b = TestClient(client.app)
    r = b.post("/api/auth/login", json={"email": "admin@test.dev", "password": "admin-password-123"}).json()
    assert r == {"mfa_required": True}
    assert b.get("/api/admin/dashboard").status_code == 401
    assert b.post("/api/auth/login", json={"email": "admin@test.dev", "password": "admin-password-123",
                                           "mfa_code": totp.code_at(sec)}).status_code == 200
    assert b.get("/api/admin/dashboard").status_code == 200
    assert b.post("/api/auth/mfa/disable", json={"code": totp.code_at(sec)}).status_code == 409  # obrigatório p/ admin
    # limpa para os demais testes
    from app.models import User

    u = db.query(User).filter_by(email="admin@test.dev").first()
    db.refresh(u)
    u.mfa_enabled, u.mfa_secret_enc = False, None
    db.commit()


# ---------------- funcionalidades e limites ----------------

def test_paywall_then_access_after_confirmed_payment(client, seeded, enforced):
    c, _ = _new(client)
    sim = {"lottery": "lotofacil", "games": [list(range(1, 16))], "simulations": 500, "seed": 1}
    r = c.post("/api/simulator", json=sim)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "plan_required"
    assert TestClient(client.app).post("/api/simulator", json=sim).status_code == 401
    # checkout aberto (PENDING) não libera acesso — só o evento do provedor
    r = c.post("/api/billing/checkout", json={"plan": "pro", "interval": "month", "accept_terms": True}).json()
    assert c.post("/api/simulator", json=sim).status_code == 402
    st = c.get(f"/api/billing/checkout/{r['session_id']}").json()
    assert st["access_granted"] is False
    c.post(f"/api/billing/sandbox/{r['session_id']}/pay", json={"outcome": "approved"})
    assert c.post("/api/simulator", json=sim).status_code == 200
    me = c.get("/api/billing/me").json()
    assert me["entitlements"]["plan"] == "pro" and me["subscription"]["status"] == "ACTIVE"
    assert me["usage"]["simulations"]["day"] == 1
    # PRO não inclui IA nem arena
    assert c.post("/api/ai/chat", json={"message": "oi"}).status_code == 402
    assert c.get("/api/science/lotofacil/arena").status_code == 402
    # limite por execução
    big = {**sim, "simulations": 200_000}
    assert c.post("/api/simulator", json=big).status_code == 402
    # público continua público
    assert TestClient(client.app).get("/api/stats/lotofacil/overview").status_code in (200, 404, 409, 422)


def test_usage_limit_blocks_with_429(client, seeded, enforced, db, monkeypatch):
    from app.billing import entitlements as ent

    c, email = _new(client)
    _subscribe(c, "essential")
    from app.models import User

    u = db.query(User).filter_by(email=email).first()
    for _ in range(20):
        ent.record_usage(db, u.id, "exports")
    r = c.get("/api/results/lotofacil/export.csv")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "usage_limit"


def test_refused_payment_keeps_pending_without_access(client, seeded, enforced):
    c, _ = _new(client)
    r = c.post("/api/billing/checkout", json={"plan": "pro", "interval": "month", "accept_terms": True}).json()
    p = c.post(f"/api/billing/sandbox/{r['session_id']}/pay", json={"outcome": "refused"}).json()
    assert p["subscription_status"] == "PENDING"
    assert c.get("/api/billing/me").json()["entitlements"]["plan"] is None


# ---------------- webhooks ----------------

def test_webhook_signature_idempotency_and_order(client, seeded, db):
    from app.billing.providers import sandbox_sign
    from app.models import Invoice, Subscription

    c, _ = _new(client)
    sid = _subscribe(c)
    sub = db.get(Subscription, sid)
    db.refresh(sub)
    body = json.dumps({"id": "evt-dup-1", "event": "PAYMENT_CONFIRMED", "subscription": sub.provider_subscription_id,
                       "payment": "pay-x1", "amount_cents": sub.amount_cents, "occurred_at": "2030-01-01T00:00:00+00:00"}).encode()
    assert client.post("/api/billing/webhook/sandbox", content=body, headers={"x-sandbox-signature": "bad"}).status_code == 401
    h = {"x-sandbox-signature": sandbox_sign(body), "content-type": "application/json"}
    r1 = client.post("/api/billing/webhook/sandbox", content=body, headers=h).json()["results"][0]
    r2 = client.post("/api/billing/webhook/sandbox", content=body, headers=h).json()["results"][0]
    assert r1["status"] == "processed" and r1["event"] == "renewal" and r2["status"] == "duplicate"
    # evento mais antigo (vencido) para a mesma fatura paga: não regride
    old = json.dumps({"id": "evt-old-1", "event": "PAYMENT_OVERDUE", "subscription": sub.provider_subscription_id,
                      "payment": "pay-x1", "occurred_at": "2029-12-01T00:00:00+00:00"}).encode()
    r3 = client.post("/api/billing/webhook/sandbox", content=old, headers={"x-sandbox-signature": sandbox_sign(old),
                                                                          "content-type": "application/json"}).json()["results"][0]
    assert r3 == {"status": "ignored", "reason": "out_of_order"}
    db.expire_all()
    assert db.get(Subscription, sid).status == "ACTIVE"
    assert db.query(Invoice).filter_by(provider_payment_id="pay-x1").one().status == "paid"
    # payload com dado de cartão é saneado
    card = json.dumps({"id": "evt-card", "event": "PAYMENT_CONFIRMED", "subscription": "desconhecida",
                       "creditCard": {"number": "4111"}}).encode()
    client.post("/api/billing/webhook/sandbox", content=card, headers={"x-sandbox-signature": sandbox_sign(card),
                                                                      "content-type": "application/json"})
    from app.models import PaymentEvent

    pe = db.query(PaymentEvent).filter_by(event_id="evt-card").one()
    assert pe.payload["creditCard"] == "[removido]" and pe.status == "ignored"


# ---------------- ciclo de vida ----------------

def test_past_due_grace_suspension_and_recovery(client, seeded, db, enforced):
    from app.billing import service as billing
    from app.models import Subscription

    c, _ = _new(client)
    sid = _subscribe(c)
    sub = db.get(Subscription, sid)
    db.refresh(sub)
    billing.sandbox_event(db, sub, "PAYMENT_OVERDUE")
    db.refresh(sub)
    assert sub.status == "PAST_DUE" and sub.grace_until
    assert c.post("/api/simulator", json={"lottery": "lotofacil", "games": [list(range(1, 16))], "simulations": 200}).status_code == 200
    sub.grace_until = billing.now() - timedelta(minutes=1)
    db.commit()
    billing.housekeeping(db)
    db.refresh(sub)
    assert sub.status == "SUSPENDED"
    assert c.post("/api/simulator", json={"lottery": "lotofacil", "games": [list(range(1, 16))], "simulations": 200}).status_code == 402
    assert c.get("/api/my-games").status_code in (402,)  # dados preservados, acesso suspenso
    billing.sandbox_event(db, sub, "PAYMENT_CONFIRMED")
    db.refresh(sub)
    assert sub.status == "ACTIVE"


def test_cancel_keeps_access_until_period_end_and_reactivate(client, seeded, db):
    from app.billing import service as billing
    from app.models import Subscription

    c, _ = _new(client)
    sid = _subscribe(c)
    # fora do prazo de arrependimento
    sub = db.get(Subscription, sid)
    db.refresh(sub)
    sub.first_paid_at = billing.now() - timedelta(days=10)
    db.commit()
    r = c.post("/api/billing/cancel", json={"reason": "teste", "withdrawal": True})
    assert r.status_code == 409
    r = c.post("/api/billing/cancel", json={"reason": "teste"}).json()
    assert r["status"] == "CANCEL_SCHEDULED"
    assert c.get("/api/billing/me").json()["entitlements"]["plan"] == "pro"
    assert c.post("/api/billing/reactivate").json()["status"] == "ACTIVE"
    c.post("/api/billing/cancel", json={})
    db.expire_all()
    sub = db.get(Subscription, sid)
    sub.current_period_end = billing.now() - timedelta(minutes=1)
    db.commit()
    billing.housekeeping(db)
    db.refresh(sub)
    assert sub.status == "CANCELED"


def test_withdrawal_refund_and_chargeback(client, seeded, db):
    from app.billing import service as billing
    from app.models import Invoice, Subscription

    c, _ = _new(client)
    sid = _subscribe(c, "elite_ai", "year")
    r = c.post("/api/billing/cancel", json={"withdrawal": True}).json()
    db.expire_all()
    assert db.get(Subscription, sid).status == "CANCELED"
    inv = db.query(Invoice).filter_by(subscription_id=sid).one()
    assert inv.status == "refunded" and inv.refunded_cents == 99900 and "reembolso" in r["detail"]
    # chargeback suspende
    c2, _ = _new(client)
    sid2 = _subscribe(c2)
    sub2 = db.get(Subscription, sid2)
    inv2 = db.query(Invoice).filter_by(subscription_id=sid2).one()
    billing.sandbox_event(db, sub2, "PAYMENT_CHARGEBACK", payment_id=inv2.provider_payment_id)
    db.expire_all()
    assert db.get(Subscription, sid2).status == "SUSPENDED"


def test_plan_change_applies_on_next_cycle(client, seeded, db):
    from app.billing import service as billing
    from app.models import Subscription

    c, _ = _new(client)
    sid = _subscribe(c, "essential")
    assert c.post("/api/billing/change-plan", json={"plan": "essential", "interval": "month"}).status_code == 409
    assert c.post("/api/billing/change-plan", json={"plan": "pro", "interval": "year"}).status_code == 409
    assert c.post("/api/billing/change-plan", json={"plan": "pro", "interval": "month"}).status_code == 200
    assert c.get("/api/billing/me").json()["entitlements"]["plan"] == "essential"
    sub = db.get(Subscription, sid)
    db.refresh(sub)
    billing.sandbox_event(db, sub, "PAYMENT_CONFIRMED")
    assert c.get("/api/billing/me").json()["entitlements"]["plan"] == "pro"


def test_plan_versioning_keeps_existing_subscribers(client, seeded, db):
    from app.models import Subscription

    c, _ = _new(client)
    sid = _subscribe(c, "essential")
    a = _admin(client, db)
    r = a.post("/api/admin/plans", json={"code": "essential", "name": "Essential", "month_cents": 3490, "year_cents": 34900,
                                         "features": ["history_full", "dashboard", "probability_calculator", "historical_indicators",
                                                      "my_games", "auto_check", "notifications"], "limits": {"exports_day": 20},
                                         "notes": "teste de reajuste"})
    assert r.status_code == 200 and r.json()["prices"]["month"]["amount_cents"] == 3490
    db.expire_all()
    assert db.get(Subscription, sid).amount_cents == 2990  # contratado mantém
    assert client.get("/api/billing/plans").json()["plans"][0]["prices"]["month"]["amount_cents"] == 3490
    assert a.post("/api/admin/plans", json={"code": "x_bad", "name": "Ruim", "month_cents": 100, "year_cents": 100,
                                            "features": ["nao_existe"]}).status_code == 422
    # restaura preço original para não afetar outros testes
    a.post("/api/admin/plans", json={"code": "essential", "name": "Essential", "month_cents": 2990, "year_cents": 29900,
                                     "features": ["history_full", "dashboard", "probability_calculator", "historical_indicators",
                                                  "my_games", "auto_check", "notifications"], "limits": {"exports_day": 20}})


def test_unavailable_feature_blocks_purchase(client, seeded, db):
    a = _admin(client, db)
    assert a.post("/api/admin/features/arena", json={"available": False}).status_code == 200
    plans = {p["code"]: p for p in client.get("/api/billing/plans").json()["plans"]}
    assert not plans["elite_ai"]["purchasable"]
    c, _ = _new(client)
    r = c.post("/api/billing/checkout", json={"plan": "elite_ai", "interval": "month", "accept_terms": True})
    assert r.status_code == 409
    a.post("/api/admin/features/arena", json={"available": True})


# ---------------- isolamento, admin e LGPD ----------------

def test_isolation_and_admin_only(client, seeded, db):
    c1, _ = _new(client)
    c2, _ = _new(client)
    r = c1.post("/api/billing/checkout", json={"plan": "pro", "interval": "month", "accept_terms": True}).json()
    assert c2.get(f"/api/billing/checkout/{r['session_id']}").status_code == 404
    assert c2.post(f"/api/billing/sandbox/{r['session_id']}/pay", json={"outcome": "approved"}).status_code == 404
    for path in ("/api/admin/dashboard", "/api/admin/customers", "/api/admin/finance", "/api/admin/settings"):
        assert c1.get(path).status_code == 403
    a = _admin(client, db)
    d = a.get("/api/admin/dashboard").json()
    assert d["sandbox"]["active_subscribers"] >= 1 and d["production"]["active_subscribers"] == 0
    assert a.get("/api/admin/customers?q=test.dev").json()["total"] >= 2
    fin = a.get("/api/admin/finance").json()
    assert fin["invoices"] and fin["webhooks"]
    s = a.get("/api/admin/settings").json()
    assert s["gateway"]["provider"] == "sandbox" and "asaas_api_key" not in json.dumps(s).replace('"asaas_key"', "")
    assert a.post("/api/admin/settings/company", json={"legal_name": "", "cnpj": ""}).status_code == 200
    assert a.post("/api/admin/legal/termos", json={"title": "Termos", "body_md": "x" * 30, "status": "aprovado"}).status_code == 422
    assert a.get("/api/admin/marketing").status_code == 200 and a.get("/api/admin/audit").status_code == 200
    assert a.get("/api/admin/emails").json()["items"]


def test_funnel_events_and_demo(client, seeded):
    assert client.post("/api/public/events", json={"name": "pricing_viewed", "utm_source": "google"}).status_code == 202
    assert client.post("/api/public/events", json={"name": "hack"}).status_code == 422
    r = client.post("/api/public/demo/simulate", json={"numbers": list(range(1, 16)), "simulations": 300})
    assert r.status_code == 200 and "EDUCACIONAL" in r.json()["label"]


def test_lgpd_export_and_delete(client, seeded, db):
    from app.models import User

    c, email = _new(client)
    _subscribe(c)
    ex = c.get("/api/auth/export").json()
    assert ex["account"]["email"] == email and ex["subscriptions"] and ex["legal_acceptances"]
    assert "card" not in json.dumps(ex["invoices"]).lower()
    assert c.delete("/api/auth/me").json()["deleted"]
    db.expire_all()
    assert not db.query(User).filter_by(email=email).first()
    assert TestClient(client.app).post("/api/auth/login", json={"email": email, "password": "senha-forte-123"}).status_code == 401


def test_ai_limits_enforced(client, seeded, db, enforced):
    from app.billing import entitlements as ent
    from app.models import User

    c, email = _new(client)
    _subscribe(c, "elite_ai")
    u = db.query(User).filter_by(email=email).first()
    for _ in range(40):
        ent.record_usage(db, u.id, "ai_requests")
    r = c.post("/api/ai/chat", json={"message": "qual a probabilidade de 15 acertos?"})
    assert r.status_code == 429


def test_totp_rfc6238_vector():
    import base64

    from app import totp

    sec = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
    assert totp.code_at(sec, 59, digits=8) == "94287082"  # RFC 6238 apêndice B (SHA1)
    assert totp.verify(sec, totp.code_at(sec)) and not totp.verify(sec, "abc")
    assert totp.decrypt(totp.encrypt(sec)) == sec
