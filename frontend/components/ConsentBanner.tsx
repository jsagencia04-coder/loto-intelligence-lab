"use client";

import Link from "next/link";
import { saveConsent, useConsent } from "@/lib/consent";

export function ConsentBanner() {
  const consent = useConsent();
  if (consent !== null) return null; // undefined = carregando; objeto = já decidiu
  return (
    <div role="dialog" aria-live="polite" aria-label="Preferências de privacidade"
      className="fixed inset-x-3 bottom-20 z-50 mx-auto max-w-2xl rounded-2xl border border-white/10 bg-navy-850/95 p-4 shadow-2xl backdrop-blur md:bottom-6">
      <p className="text-sm text-slate-300">
        Usamos apenas cookies essenciais para funcionar. Com sua permissão, também coletamos métricas de uso (incluindo Google Analytics e Meta Pixel, quando configurados) para medir campanhas e melhorar a página.{" "}
        <Link href="/privacidade" className="text-emerald-400 underline underline-offset-2">Política de privacidade</Link> e <Link href="/legal/cookies" className="text-emerald-400 underline underline-offset-2">Política de cookies</Link>.
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button onClick={() => saveConsent(true)} className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-navy-950 hover:bg-emerald-400">
          Aceitar métricas
        </button>
        <button onClick={() => saveConsent(false)} className="rounded-lg border border-white/15 px-4 py-2 text-sm text-slate-200 hover:bg-white/5">
          Somente essenciais
        </button>
      </div>
    </div>
  );
}
