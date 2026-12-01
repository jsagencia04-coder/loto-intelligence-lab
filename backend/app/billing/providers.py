"""Camada abstrata de provedores de pagamento (sem acoplamento irreversível).

- ``SandboxProvider``: ambiente de TESTES interno. Checkout hospedado em /checkout/sandbox/<id>;
  nenhum dinheiro é movimentado. Webhooks assinados com HMAC-SHA256.
- ``AsaasProvider``: adaptador para a API v3 do Asaas (cliente, assinatura, link da fatura,
  cancelamento, estorno, webhook com token). PRÉ-PRONTO: os endpoints e campos seguem a API v3
  pública e DEVEM ser conferidos com https://docs.asaas.com/ antes de ativar. Começa em sandbox.

Nunca armazenamos dados de cartão: o pagamento é feito na página hospedada do provedor.
Eventos normalizados:
  PAYMENT_CONFIRMED · PAYMENT_OVERDUE · PAYMENT_REFUSED · PAYMENT_REFUNDED · PAYMENT_PARTIALLY_REFUNDED ·
  PAYMENT_CHARGEBACK · SUBSCRIPTION_CANCELED
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone

import httpx

from app.config import get_settings


@dataclass
class NormalizedEvent:
    event_id: str
    kind: str
    occurred_at: datetime
    provider_subscription_id: str | None
    provider_payment_id: str | None
    amount_cents: int | None = None
    method: str | None = None
    due_date: date | None = None
    receipt_url: str | None = None
    raw_kind: str | None = None


class ProviderError(RuntimeError):
    pass


class PaymentProvider:
    name = "base"
    livemode = False

    def ensure_customer(self, user, existing_ref: str | None) -> str: ...
    def create_subscription(self, *, customer_ref: str, sub, plan_name: str, success_url: str) -> tuple[str, str]: ...
    def cancel_subscription(self, provider_subscription_id: str) -> None: ...
    def update_subscription_value(self, provider_subscription_id: str, amount_cents: int) -> None: ...
    def refund(self, provider_payment_id: str, amount_cents: int) -> str: ...
    def verify_webhook(self, headers: dict, body: bytes) -> bool: ...
    def parse_webhook(self, body: bytes) -> list[NormalizedEvent]: ...


# ---------------------------------------------------------------------------
# Sandbox
# ---------------------------------------------------------------------------

def _sandbox_secret() -> bytes:
    s = get_settings()
    return hashlib.sha256(("sandbox-webhook|" + (s.sandbox_webhook_secret or s.secret_key)).encode()).digest()


def sandbox_sign(body: bytes) -> str:
    return hmac.new(_sandbox_secret(), body, hashlib.sha256).hexdigest()


class SandboxProvider(PaymentProvider):
    name = "sandbox"
    livemode = False

    def ensure_customer(self, user, existing_ref):
        return existing_ref or f"sbx_cus_{user.id}"

    def create_subscription(self, *, customer_ref, sub, plan_name, success_url):
        return f"sbx_sub_{sub.id[:12]}", "/checkout/sandbox/{session}"

    def cancel_subscription(self, provider_subscription_id):
        return None

    def update_subscription_value(self, provider_subscription_id, amount_cents):
        return None

    def refund(self, provider_payment_id, amount_cents):
        return f"sbx_ref_{provider_payment_id}_{amount_cents}"

    def verify_webhook(self, headers, body):
        sig = headers.get("x-sandbox-signature", "")
        return hmac.compare_digest(sig, sandbox_sign(body))

    def parse_webhook(self, body):
        d = json.loads(body)
        return [NormalizedEvent(event_id=d["id"], kind=d["event"], occurred_at=datetime.fromisoformat(d["occurred_at"]) if d.get("occurred_at") else datetime.now(timezone.utc),
                                provider_subscription_id=d.get("subscription"), provider_payment_id=d.get("payment"),
                                amount_cents=d.get("amount_cents"), method=d.get("method", "sandbox"),
                                due_date=date.fromisoformat(d["due_date"]) if d.get("due_date") else None, raw_kind=d["event"])]


# ---------------------------------------------------------------------------
# Asaas (API v3) — pré-pronto
# ---------------------------------------------------------------------------

ASAAS_EVENTS = {
    "PAYMENT_CONFIRMED": "PAYMENT_CONFIRMED", "PAYMENT_RECEIVED": "PAYMENT_CONFIRMED",
    "PAYMENT_OVERDUE": "PAYMENT_OVERDUE", "PAYMENT_REFUNDED": "PAYMENT_REFUNDED",
    "PAYMENT_PARTIALLY_REFUNDED": "PAYMENT_PARTIALLY_REFUNDED",
    "PAYMENT_CREDIT_CARD_CAPTURE_REFUSED": "PAYMENT_REFUSED", "PAYMENT_REPROVED_BY_RISK_ANALYSIS": "PAYMENT_REFUSED",
    "PAYMENT_CHARGEBACK_REQUESTED": "PAYMENT_CHARGEBACK", "PAYMENT_CHARGEBACK_DISPUTE": "PAYMENT_CHARGEBACK",
    "SUBSCRIPTION_DELETED": "SUBSCRIPTION_CANCELED", "SUBSCRIPTION_INACTIVATED": "SUBSCRIPTION_CANCELED",
}


class AsaasProvider(PaymentProvider):
    name = "asaas"

    def __init__(self, client: httpx.Client | None = None):
        s = get_settings()
        if not s.asaas_api_key:
            raise ProviderError("ASAAS_API_KEY não configurada")
        self.livemode = s.asaas_environment == "production"
        base = "https://api.asaas.com/v3" if self.livemode else "https://api-sandbox.asaas.com/v3"
        self.http = client or httpx.Client(base_url=base, timeout=30,
                                           headers={"access_token": s.asaas_api_key, "Content-Type": "application/json",
                                                    "User-Agent": "LotoIntelligenceLab/1.0"})
        self.webhook_token = s.asaas_webhook_token

    def _req(self, method: str, path: str, **kw) -> dict:
        r = self.http.request(method, path, **kw)
        if r.status_code >= 400:
            # nunca registrar a chave; só o status e a mensagem de erro do provedor
            raise ProviderError(f"Asaas {method} {path}: HTTP {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else {}

    def ensure_customer(self, user, existing_ref):
        if existing_ref:
            return existing_ref
        if not user.tax_id:
            raise ProviderError("CPF/CNPJ é obrigatório para cobranças pelo Asaas")
        d = self._req("POST", "/customers", json={"name": user.name or user.email, "email": user.email,
                                                  "cpfCnpj": user.tax_id, "externalReference": f"user:{user.id}",
                                                  "notificationDisabled": True})
        return d["id"]

    def create_subscription(self, *, customer_ref, sub, plan_name, success_url):
        d = self._req("POST", "/subscriptions", json={
            "customer": customer_ref, "billingType": "UNDEFINED", "value": round(sub.amount_cents / 100, 2),
            "nextDueDate": date.today().isoformat(), "cycle": "MONTHLY" if sub.interval == "month" else "YEARLY",
            "description": f"LOTO INTELLIGENCE LAB — assinatura do software de análise estatística ({plan_name})",
            "externalReference": f"subscription:{sub.id}"})
        pays = self._req("GET", f"/subscriptions/{d['id']}/payments")
        url = (pays.get("data") or [{}])[0].get("invoiceUrl")
        if not url:
            raise ProviderError("Asaas não retornou o link da fatura (invoiceUrl)")
        return d["id"], url

    def cancel_subscription(self, provider_subscription_id):
        self._req("DELETE", f"/subscriptions/{provider_subscription_id}")

    def update_subscription_value(self, provider_subscription_id, amount_cents):
        self._req("PUT", f"/subscriptions/{provider_subscription_id}",
                  json={"value": round(amount_cents / 100, 2), "updatePendingPayments": False})

    def refund(self, provider_payment_id, amount_cents):
        d = self._req("POST", f"/payments/{provider_payment_id}/refund", json={"value": round(amount_cents / 100, 2)})
        return d.get("id", provider_payment_id)

    def verify_webhook(self, headers, body):
        tok = headers.get("asaas-access-token", "")
        return bool(self.webhook_token) and hmac.compare_digest(tok, self.webhook_token)

    def parse_webhook(self, body):
        d = json.loads(body)
        kind = ASAAS_EVENTS.get(d.get("event", ""))
        if not kind:
            return []
        p = d.get("payment") or {}
        sub_id = p.get("subscription") or (d.get("subscription") or {}).get("id")
        occurred = d.get("dateCreated") or p.get("confirmedDate") or p.get("paymentDate") or p.get("dueDate")
        try:
            occ = datetime.fromisoformat(str(occurred).replace(" ", "T"))
            occ = occ if occ.tzinfo else occ.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            occ = datetime.now(timezone.utc)
        return [NormalizedEvent(event_id=d.get("id") or f"{d.get('event')}:{p.get('id')}", kind=kind, occurred_at=occ,
                                provider_subscription_id=sub_id, provider_payment_id=p.get("id"),
                                amount_cents=int(round(float(p["value"]) * 100)) if p.get("value") is not None else None,
                                method=(p.get("billingType") or "").lower() or None,
                                due_date=date.fromisoformat(p["dueDate"]) if p.get("dueDate") else None,
                                receipt_url=p.get("transactionReceiptUrl") or p.get("invoiceUrl"), raw_kind=d.get("event"))]


def get_provider(name: str | None = None) -> PaymentProvider:
    name = name or get_settings().payment_provider
    if name == "sandbox":
        return SandboxProvider()
    if name == "asaas":
        return AsaasProvider()
    raise ProviderError(f"Provedor de pagamento desconhecido: {name}")
