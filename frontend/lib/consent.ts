"use client";

import { useEffect, useState } from "react";

const KEY = "lil_consent_v1";
export type Consent = { analytics: boolean; decidedAt: string };

export function readConsent(): Consent | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Consent) : null;
  } catch {
    return null;
  }
}

export function saveConsent(analytics: boolean) {
  const c: Consent = { analytics, decidedAt: new Date().toISOString() };
  try {
    localStorage.setItem(KEY, JSON.stringify(c));
  } catch {}
  window.dispatchEvent(new CustomEvent("lil-consent", { detail: c }));
}

export function useConsent() {
  const [c, setC] = useState<Consent | null | undefined>(undefined);
  useEffect(() => {
    setC(readConsent());
    const h = (e: Event) => setC((e as CustomEvent<Consent>).detail);
    window.addEventListener("lil-consent", h);
    return () => window.removeEventListener("lil-consent", h);
  }, []);
  return c;
}
