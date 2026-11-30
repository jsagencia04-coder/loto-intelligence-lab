"use client";

import { useEffect, useState } from "react";
import { readConsent } from "./consent";

// Experimentos A/B preparados. Desativados por padrão (NEXT_PUBLIC_AB_ENABLED=1 para ativar).
// Nenhuma variante é declarada vencedora sem métricas reais coletadas com consentimento.
export const EXPERIMENTS = {
  hero_title: {
    A: "Pare de escolher números no escuro. Comece a analisar com inteligência.",
    B: "Entenda o acaso antes de apostar nele.",
  },
  hero_cta: {
    A: "EXPLORAR O LABORATÓRIO",
    B: "VER AS PROBABILIDADES REAIS",
  },
} as const;

type Exp = keyof typeof EXPERIMENTS;
const ENABLED = process.env.NEXT_PUBLIC_AB_ENABLED === "1";

export function track(experiment: string, variant: string, event: "exposure" | "conversion") {
  if (!ENABLED || !readConsent()?.analytics) return;
  fetch("/api/events", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ experiment, variant, event }),
  }).catch(() => {});
}

export function useVariant<E extends Exp>(exp: E): { variant: keyof (typeof EXPERIMENTS)[E]; text: string } {
  const [variant, setVariant] = useState<string>("A");
  useEffect(() => {
    if (!ENABLED) return;
    const key = `lil_ab_${exp}`;
    let v = "A";
    try {
      v = localStorage.getItem(key) || (Math.random() < 0.5 ? "A" : "B");
      localStorage.setItem(key, v);
    } catch {}
    setVariant(v);
    track(exp, v, "exposure");
  }, [exp]);
  const variants = EXPERIMENTS[exp] as Record<string, string>;
  return { variant: variant as keyof (typeof EXPERIMENTS)[E], text: variants[variant] ?? variants.A };
}
