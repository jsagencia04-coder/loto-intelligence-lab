"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type M = {
  draws: number; first_contest: number | null; last_contest: number | null; first_date: string | null; last_date: string | null;
  coverage: { missing: number | null; complete: boolean }; last_update: string | null; analyses_available: number; public_experiments: number;
  ci: { tests: number; passed: number; generated_at: string } | null;
};

const d = (s: string | null) => (s ? new Date(s.length === 10 ? `${s}T12:00:00` : s).toLocaleDateString("pt-BR") : "—");

/** Métricas vindas do banco no momento da visita — nenhum número estático. */
export function LiveMetrics() {
  const [m, setM] = useState<M | null>(null);
  useEffect(() => {
    api<M>("/public/metrics").then(setM).catch(() => setM(null));
  }, []);
  const items: [string, string, string][] = m ? [
    [m.draws.toLocaleString("pt-BR"), "concursos na base", m.first_contest ? `do nº ${m.first_contest} (${d(m.first_date)}) ao nº ${m.last_contest}` : "aguardando importação"],
    [m.coverage.complete ? "100%" : m.coverage.missing != null ? `${m.coverage.missing} faltantes` : "—", "cobertura do histórico", "sem lacunas entre o primeiro e o último concurso"],
    [d(m.last_update), "última atualização", `último sorteio: ${d(m.last_date)}`],
    [String(m.analyses_available), "análises disponíveis", `${m.public_experiments} experimentos públicos registrados`],
    ...(m.ci ? [[`${m.ci.passed}/${m.ci.tests}`, "testes automatizados", `aprovados na versão publicada (${d(m.ci.generated_at)})`] as [string, string, string]] : []),
  ] : [];
  return (
    <div className="grid gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 sm:grid-cols-2 lg:grid-cols-5" aria-live="polite">
      {(m ? items : Array.from({ length: 5 }, () => ["…", "carregando", ""] as [string, string, string])).map(([v, l, h], i) => (
        <div key={i} className="bg-ink-900 p-6">
          <div className="tnum font-display text-3xl font-extrabold text-white">{v}</div>
          <div className="mt-1 text-sm font-medium text-emerald-300">{l}</div>
          <div className="mt-1 text-xs text-slate-500">{h}</div>
        </div>
      ))}
    </div>
  );
}
