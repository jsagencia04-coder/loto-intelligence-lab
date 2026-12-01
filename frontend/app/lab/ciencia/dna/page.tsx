"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { qs, useApi, useLab } from "@/components/lab/context";
import { n4, pfmt, SciNav, SourceLine, Stale } from "@/components/lab/science";
import { axis, Ball, btn, Card, chartTooltip, ErrorBox, input, Loading, PageTitle } from "@/components/lab/ui";

type T = { label: string; value: number; theoretical_mean: number; theoretical_sd: number; z: number; percentile: number; two_sided_tail: number };
type Dna = {
  contest: number; date: string | null; numbers: number[]; draw_order: number[] | null; validation_status: string; disclaimer: string;
  descriptive: Record<string, unknown> & { sum: number; mean: number; median: number; variance: number; std: number; odd: number; even: number; primes: number[];
    multiples: Record<string, number[]>; amplitude: number; gaps: number[]; consecutive_runs: number[]; rows: number[]; cols: number[]; row_entropy_bits: number; col_entropy_bits: number };
  repeats_previous?: { count: number; numbers: number[]; expected: number; tail: { two_sided: number } };
  historical_frequency_before?: { draws_before: number; mean_relative: number; note: string };
  theoretical: Record<string, T>; multiple_testing: { features_tested: number; min_two_sided_tail: number; min_tail_bh_adjusted: number; note: string };
};
type Feat = { feature: string; label: string; n: number; mean_observed: number; mean_theoretical: number; mean_ci95: [number, number]; p_value: number | null; p_bh: number; significant_after_correction: boolean;
  observed: Record<string, number>; theoretical: Record<string, number> };
type PeriodPayload = { full: { features: Feat[]; provenance: never; period: never; excluded_redundant: Record<string, string>; disclaimer: string }; first_half?: { features: Feat[] }; second_half?: { features: Feat[] } };

function ContestDna() {
  const { lottery } = useLab();
  const [inp, setInp] = useState("");
  const latest = useApi<{ contest: number }>(`/results/${lottery}/latest`);
  const [contest, setContest] = useState<number | null>(null);
  const c = contest ?? latest.data?.contest ?? null;
  const d = useApi<Dna>(c ? `/science/${lottery}/dna/${c}` : null);
  return (
    <Card title="DNA de um concurso">
      <form className="mb-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (inp) setContest(Number(inp)); }}>
        <input className={`${input} w-40`} inputMode="numeric" placeholder={c ? String(c) : "concurso"} value={inp} onChange={(e) => setInp(e.target.value.replace(/\D/g, ""))} aria-label="Número do concurso" />
        <button className={btn}>Analisar</button>
      </form>
      {d.loading && <Loading label="Calculando perfil…" />}
      {d.error && <ErrorBox error={d.error} />}
      {d.data && (
        <div className="space-y-4">
          <div><p className="text-sm text-slate-300">Concurso <strong className="text-white">{d.data.contest}</strong>{d.data.date ? ` · ${d.data.date.split("-").reverse().join("/")}` : ""}</p>
            <div className="mt-2 flex flex-wrap gap-1">{d.data.numbers.map((n) => <Ball key={n} n={n} small />)}</div></div>
          <dl className="tnum grid grid-cols-2 gap-2 text-xs text-slate-300 sm:grid-cols-4">
            {[["Soma", d.data.descriptive.sum], ["Média", n4(d.data.descriptive.mean, 2)], ["Mediana", d.data.descriptive.median], ["Desvio padrão", n4(d.data.descriptive.std, 2)],
              ["Ímpares / pares", `${d.data.descriptive.odd} / ${d.data.descriptive.even}`], ["Primos", d.data.descriptive.primes.length], ["Múltiplos de 3 / 5", `${d.data.descriptive.multiples["3"].length} / ${d.data.descriptive.multiples["5"].length}`],
              ["Amplitude", d.data.descriptive.amplitude], ["Sequências", d.data.descriptive.consecutive_runs.join("-")], ["Distâncias", d.data.descriptive.gaps.join(" ")],
              ["Linhas", d.data.descriptive.rows.join("-")], ["Colunas", d.data.descriptive.cols.join("-")],
              ["Entropia linhas/colunas", `${n4(d.data.descriptive.row_entropy_bits, 3)} / ${n4(d.data.descriptive.col_entropy_bits, 3)} bits`],
              ["Repetidas do anterior", d.data.repeats_previous ? `${d.data.repeats_previous.count} (esperado 9)` : "—"],
              ["Frequência histórica média", d.data.historical_frequency_before ? `${n4(d.data.historical_frequency_before.mean_relative, 3)} (esperado 0,6)` : "—"]].map(([k, v]) => (
              <div key={String(k)} className="rounded-lg border border-white/5 p-2"><dt className="text-slate-500">{k}</dt><dd className="mt-0.5 text-white">{String(v)}</dd></div>
            ))}
          </dl>
          <div className="overflow-x-auto">
            <table className="tnum w-full text-xs">
              <thead className="text-left text-slate-400"><tr><th className="py-1 pr-3">Característica</th><th className="pr-3">Valor</th><th className="pr-3">Média teórica</th><th className="pr-3">z</th><th className="pr-3">Percentil</th><th>Cauda bilateral</th></tr></thead>
              <tbody>{Object.entries(d.data.theoretical).map(([k, t]) => (
                <tr key={k} className="border-t border-white/5"><td className="py-1 pr-3 text-slate-300">{t.label}</td><td className="pr-3 text-white">{t.value}</td><td className="pr-3">{n4(t.theoretical_mean, 3)}</td>
                  <td className="pr-3">{n4(t.z, 2)}</td><td className="pr-3">{(t.percentile * 100).toFixed(1)}%</td><td>{pfmt(t.two_sided_tail)}</td></tr>))}</tbody>
            </table>
          </div>
          <p className="text-xs text-amber-200/90">{d.data.multiple_testing.note} Menor cauda: {pfmt(d.data.multiple_testing.min_two_sided_tail)}; ajustada (BH): {pfmt(d.data.multiple_testing.min_tail_bh_adjusted)}.</p>
          <p className="text-xs text-slate-500">{d.data.disclaimer}</p>
        </div>
      )}
    </Card>
  );
}

function PeriodDna() {
  const { lottery } = useLab();
  const [f, setF] = useState({ from: "", to: "" });
  const [ap, setAp] = useState({ from: "", to: "" });
  const [sel, setSel] = useState("sum");
  const r = useApi<{ status: string; computed_at?: string; payload: PeriodPayload | null }>(`/science/${lottery}/dna-period${qs({ from_contest: ap.from, to_contest: ap.to })}`);
  const full = r.data?.payload?.full;
  const feat = full?.features.find((x) => x.feature === sel);
  const chart = feat ? Object.keys(feat.theoretical).map((k) => ({ v: k, observado: feat.observed[k] ?? 0, esperado: Math.round(feat.theoretical[k] * feat.n * 10) / 10 })) : [];
  return (
    <Card title="Distribuições do período vs. distribuições teóricas exatas">
      <form className="mb-4 flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); setAp(f); }}>
        <label className="text-xs text-slate-400">Do concurso<input className={`${input} mt-1 w-32`} value={f.from} onChange={(e) => setF({ ...f, from: e.target.value.replace(/\D/g, "") })} /></label>
        <label className="text-xs text-slate-400">Até o concurso<input className={`${input} mt-1 w-32`} value={f.to} onChange={(e) => setF({ ...f, to: e.target.value.replace(/\D/g, "") })} /></label>
        <button className={btn}>Aplicar</button>
      </form>
      {r.loading && <Loading label="Calculando…" />}
      {r.error && <ErrorBox error={r.error} />}
      {r.data && !full && <p className="text-sm text-slate-400">Ainda não calculado pelo worker científico.</p>}
      {full && (
        <>
          <Stale c={r.data ?? undefined} />
          <div className="mt-3 overflow-x-auto">
            <table className="tnum w-full text-xs">
              <thead className="text-left text-slate-400"><tr><th className="py-1 pr-3">Característica</th><th className="pr-3">Média observada (IC 95%)</th><th className="pr-3">Teórica</th><th className="pr-3">p (χ²)</th><th>p ajustado (BH)</th></tr></thead>
              <tbody>{full.features.map((x) => (
                <tr key={x.feature} onClick={() => setSel(x.feature)} className={`cursor-pointer border-t border-white/5 hover:bg-white/[.03] ${sel === x.feature ? "bg-emerald-500/5" : ""}`}>
                  <td className="py-1 pr-3 text-slate-300">{x.label}</td><td className="pr-3">{n4(x.mean_observed, 3)} ({n4(x.mean_ci95?.[0], 3)}–{n4(x.mean_ci95?.[1], 3)})</td><td className="pr-3">{n4(x.mean_theoretical, 3)}</td>
                  <td className="pr-3">{pfmt(x.p_value)}</td><td className={x.significant_after_correction ? "font-semibold text-amber-200" : ""}>{pfmt(x.p_bh)}{x.significant_after_correction ? " · sinal exploratório" : ""}</td></tr>))}</tbody>
            </table>
          </div>
          {feat && (
            <div className="mt-5 h-64">
              <p className="mb-1 text-xs text-slate-400">{feat.label}: frequência observada × esperada (n = {feat.n})</p>
              <ResponsiveContainer><BarChart data={chart}><CartesianGrid stroke="rgba(148,163,184,.1)" /><XAxis dataKey="v" {...axis} /><YAxis {...axis} /><Tooltip {...chartTooltip} /><Legend />
                <Bar dataKey="observado" fill="#10b981" /><Bar dataKey="esperado" fill="#64748b" /></BarChart></ResponsiveContainer>
            </div>
          )}
          <p className="mt-2 text-[11px] text-slate-500">Características redundantes excluídas da família de testes: {Object.entries(full.excluded_redundant || {}).map(([k, v]) => `${k} (${v})`).join("; ")}.</p>
          <SourceLine prov={full.provenance} period={full.period} extra="Distribuições teóricas por enumeração completa das 3.268.760 combinações" />
        </>
      )}
    </Card>
  );
}

export default function DnaPage() {
  return (
    <>
      <PageTitle title="DNA estatístico" subtitle="Perfil de cada concurso e de cada período comparado às distribuições teóricas exatas. Características frequentes não tornam um concurso mais provável." />
      <SciNav />
      <div className="space-y-5"><ContestDna /><PeriodDna /></div>
    </>
  );
}
