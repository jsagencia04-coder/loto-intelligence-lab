"use client";

import Link from "next/link";
import { useApi, useLab } from "@/components/lab/context";
import { EvidenceBadge, OUTCOME_LABEL, SciNav, SourceLine } from "@/components/lab/science";
import { Badge, Card, ErrorBox, Kpi, Loading, PageTitle } from "@/components/lab/ui";
import { fmt } from "@/lib/api";

type Ov = {
  draws: number; period: { first_contest?: number; last_contest?: number; draws?: number }; provenance: { note?: string; by_status?: Record<string, number> };
  algorithm_version: string; caches: Record<string, { status: string; computed_at?: string }>;
  experiment_counts: { class: string; class_label: string; outcome: string; count: number }[];
  randomness_signals: { test: string; label: string; p_bh: number; status: string }[]; randomness_battery_fpr: number | null;
  arena_conclusion: string | null; calibration_approved: boolean | null; worker: { heartbeat_at?: string; last_task?: { kind: string; status: string; at: string } };
  queue: Record<string, number>; disclaimer: string;
};
const ENGINES = [
  ["/lab/ciencia/dna", "STATISTICAL DNA", "Perfil de cada concurso comparado às distribuições teóricas exatas."],
  ["/lab/ciencia/padroes", "PATTERN INTELLIGENCE", "Coocorrência, intervalos, autocorrelação, persistência e mudanças de distribuição contra o modelo nulo."],
  ["/lab/ciencia/hipoteses", "HYPOTHESIS ENGINE", "Hipóteses exploratórias e pré-registradas com descoberta e confirmação em dados disjuntos."],
  ["/lab/ciencia/arena", "SCIENTIFIC ARENA", "Modelos comparados ao uniforme fora da amostra, sem vazamento temporal."],
  ["/lab/ciencia/evidencia", "EVIDENCE SCORE", "Qualidade da evidência com critérios e pesos públicos — não é chance de ganhar."],
  ["/lab/ciencia/aleatoriedade", "RANDOMNESS MONITOR", "Bateria de testes com simulações de referência e calibração de falsos positivos."],
] as const;

export default function ScienceHome() {
  const { lottery } = useLab();
  const o = useApi<Ov>(`/science/${lottery}/overview`);
  const total = o.data?.experiment_counts.reduce((a, b) => a + b.count, 0) ?? 0;
  return (
    <>
      <PageTitle title="Science Lab" subtitle="LOTO SCIENCE ENGINE — investigação estatística reproduzível, documentada e auditável. Ciência de dados para compreender o acaso, não para prevê-lo."
        badge={o.data && <Badge tone="slate">algoritmo {o.data.algorithm_version}</Badge>} />
      <SciNav />
      {o.loading && <Loading label="Carregando…" />}
      {o.error && <ErrorBox error={o.error} />}
      {o.data && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi label="Concursos analisados" value={fmt.int(o.data.draws)} hint={o.data.period.first_contest ? `${o.data.period.first_contest} a ${o.data.period.last_contest}` : undefined} />
            <Kpi label="Experimentos registrados" value={fmt.int(total)} hint="positivos, negativos e inconclusivos" />
            <Kpi label="Sinais do monitor" value={o.data.randomness_signals.length} hint={o.data.randomness_battery_fpr != null ? `falsos positivos da bateria: ${(o.data.randomness_battery_fpr * 100).toFixed(1)}%` : "aguardando cálculo"} />
            <Kpi label="Calibração dos testes" value={o.data.calibration_approved == null ? "—" : o.data.calibration_approved ? "Aprovada" : "Reprovada"} hint="taxa de falsos positivos em dados sintéticos" />
          </div>
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {ENGINES.map(([href, name, desc]) => (
              <Link key={href} href={href} className="card group p-5 transition hover:border-emerald-500/40">
                <p className="font-mono text-[11px] tracking-widest text-emerald-400">{name}</p>
                <p className="mt-2 text-sm text-slate-300">{desc}</p>
                <p className="mt-3 text-xs text-slate-500 group-hover:text-emerald-300">Abrir →</p>
              </Link>
            ))}
          </div>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Registro de experimentos por classificação">
              <ul className="space-y-2 text-sm">
                {o.data.experiment_counts.map((c) => (
                  <li key={c.class + c.outcome} className="flex items-center justify-between gap-2"><span className="flex items-center gap-2"><EvidenceBadge c={c.class} /><span className="text-xs text-slate-400">{OUTCOME_LABEL[c.outcome] ?? c.outcome}</span></span><span className="tnum text-white">{c.count}</span></li>
                ))}
                {!o.data.experiment_counts.length && <li className="text-slate-500">Nenhum experimento ainda.</li>}
              </ul>
              <Link href="/lab/ciencia/experimentos" className="mt-3 inline-block text-xs text-emerald-400 hover:underline">Ver todos os experimentos</Link>
            </Card>
            <Card title="Estado do processamento">
              <ul className="space-y-1 text-sm text-slate-300">
                {Object.entries(o.data.caches).map(([k, v]) => <li key={k} className="flex justify-between"><span>{k}</span><span className="text-xs text-slate-400">{v.status}{v.computed_at ? ` · ${new Date(v.computed_at).toLocaleString("pt-BR")}` : ""}</span></li>)}
              </ul>
              <p className="mt-3 text-xs text-slate-500">Worker científico: {o.data.worker.heartbeat_at ? `último sinal ${new Date(o.data.worker.heartbeat_at).toLocaleString("pt-BR")}` : "sem sinal"} · fila: {Object.entries(o.data.queue).map(([k, v]) => `${k} ${v}`).join(" · ") || "vazia"}</p>
              {o.data.arena_conclusion && <p className="mt-2 text-xs text-slate-300">Arena: {o.data.arena_conclusion}</p>}
            </Card>
          </div>
          {o.data.randomness_signals.length > 0 && (
            <Card title="Sinais que exigem investigação adicional">
              <ul className="text-sm text-amber-100">{o.data.randomness_signals.map((s) => <li key={s.test}>{s.label} (p ajustado {s.p_bh.toFixed(4)})</li>)}</ul>
              <p className="mt-2 text-xs text-slate-400">Sinais estatísticos não indicam manipulação ou fraude. Consulte o Monitor de aleatoriedade para detalhes e limitações.</p>
            </Card>
          )}
          <SourceLine prov={o.data.provenance} period={o.data.period} />
          <p className="text-xs text-slate-500">{o.data.disclaimer}</p>
        </div>
      )}
    </>
  );
}
