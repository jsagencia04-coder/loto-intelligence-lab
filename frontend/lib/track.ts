"use client";

import { readConsent } from "./consent";

// Eventos de funil. Só são enviados (para o backend, GA4 e Meta) com consentimento de métricas.
export type FunnelEvent =
  | "landing_view" | "demo_opened" | "pricing_viewed" | "plan_selected" | "signup_started" | "signup_completed"
  | "checkout_started" | "subscription_activated" | "subscription_renewed" | "subscription_canceled";

const UTM_KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"] as const;
const UTM_STORE = "lil_utm";

/** Guarda as UTMs da visita (sessionStorage, 1ª parte) para atribuir o cadastro/checkout. */
export function captureUtm() {
  try {
    const p = new URLSearchParams(window.location.search);
    const u: Record<string, string> = {};
    for (const k of UTM_KEYS) {
      const v = p.get(k);
      if (v) u[k] = v.slice(0, 80);
    }
    if (Object.keys(u).length) sessionStorage.setItem(UTM_STORE, JSON.stringify(u));
  } catch {}
}

export function getUtm(): Record<string, string> | undefined {
  try {
    const raw = sessionStorage.getItem(UTM_STORE);
    return raw ? JSON.parse(raw) : undefined;
  } catch {
    return undefined;
  }
}

function anonId(): string {
  try {
    let id = localStorage.getItem("lil_anon");
    if (!id) {
      id = Math.random().toString(36).slice(2, 12) + Date.now().toString(36);
      localStorage.setItem("lil_anon", id);
    }
    return id;
  } catch {
    return "anon";
  }
}

type W = Window & { gtag?: (...a: unknown[]) => void; fbq?: (...a: unknown[]) => void };

export function track(name: FunnelEvent, extra: { plan?: string; value?: number } = {}) {
  if (typeof window === "undefined" || !readConsent()?.analytics) return;
  const utm = getUtm() || {};
  fetch("/api/public/events", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    keepalive: true,
    body: JSON.stringify({ name, anon_id: anonId(), plan: extra.plan, path: window.location.pathname.slice(0, 200),
      utm_source: utm.utm_source, utm_medium: utm.utm_medium, utm_campaign: utm.utm_campaign }),
  }).catch(() => {});
  const w = window as W;
  w.gtag?.("event", name, { plan: extra.plan, value: extra.value, currency: extra.value ? "BRL" : undefined });
  const meta: Partial<Record<FunnelEvent, string>> = { signup_completed: "CompleteRegistration", checkout_started: "InitiateCheckout",
    subscription_activated: "Subscribe", pricing_viewed: "ViewContent", landing_view: "PageView" };
  if (meta[name]) w.fbq?.("track", meta[name], extra.value ? { value: extra.value, currency: "BRL" } : {});
}
