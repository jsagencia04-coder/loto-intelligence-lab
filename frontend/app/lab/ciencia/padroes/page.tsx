"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { qs, useApi, useLab } from "@/components/lab/context";
import { Heatmap, LIMIT_NOTE, n4, pfmt, SciNav, SourceLine, Stale, type Period, type Prov } from "@/components/lab/science";
import { axis, Badge, btn, Card, chartTooltip, ErrorBox, input, Loading, PageTitle } from "@/components/lab/ui";

const TABS = [["cooccurrence", "Coocorrência"], ["triplets", "Trincas"], ["intervals", "Intervalos"], ["autocorrelation", "Autocorrelação"],
  ["persistence", "Dependência temporal"], ["windows", "Janelas"], ["change_point", "Mudança de distribuição"]] as const;
type R = { status: string; computed_at?: string; payload: any; provenance?: Prov; period?: Period }; // eslint-disable-line @typescript-eslint/no-explicit-any

export default function Patterns() {
  const { lottery } = useLab();
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("cooccurrence");
  const [f, setF] = useState({ from: "", to: "" });
  const [ap, setAp] = useState({ from: "", to: "" });
  const r = useApi<R>(`/science/${lottery}/patterns/${tab}${qs({ from_contest: ap.from, to_contest: ap.to })}`);
  const p = r.data?.payload;
  return (
    <>
      <PageTitle title="Inteligência de padrões" subtitle="Todos os padrões — significativos ou não — comparados ao modelo nulo correto (sorteio sem reposição, concursos independentes), com correção para múltiplos testes." />
      <SciNav />
      <div role="tablist" className="mb-4 flex gap-1 overflow-x-auto">
        {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`whitespace-nowrap rounded-full border px-3 py-1 text-xs ${tab === k ? "border-emerald-500 bg-emerald-500/10 text-emerald-300" : "border-white/10 text-slate-300"}`}>{l}</button>)}
      </div>
      <form className="mb-4 flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); setAp(f); }}>
        <label className="text-xs text-slate-400">Do concurso<input className={`${input} mt-1 w-32`} value={f.from} onChange={(e) => setF({ ...f, from: e.target.value.replace(/\D/g, "") })} /></label>
        <label className="text-xs text-slate-400">Até o concurso<input className={`${input} mt-1 w-32`} value={f.to} onChange={(e) => setF({ ...f, to: e.target.value.replace(/\D/g, "") })} /></label>
        <button className={btn}>Aplicar período</button>
      </form>
      {r.loading && <Loading label="Calculando…" />}
      {r.error && <ErrorBox error={r.error} />}
      {r.data && !p && <p className="text-sm text-slate-400">Ainda não calculado pelo worker científico.</p>}
      {p && (
        <Card>
          <Stale c={r.data ?? undefined} />
          <p className="mb-3 text-xs text-slate-400">{p.method}</p>
          {tab === "cooccurrence" && (
            <>
              <div className="mb-3 flex flex-wrap gap-2 text-xs"><Badge tone="slate">{p.tests} pares testados</Badge><Badge tone={p.significant_bh ? "amber" : "slate"}>{p.significant_bh} significativos (BH, nulo uniforme)</Badge>
                <Badge tone={p.significant_marginal_adjusted_bh ? "amber" : "slate"}>{p.significant_marginal_adjusted_bh} significativos além das marginais</Badge><Badge tone="slate">≈{n4(p.expected_false_positives_at_5pct_uncorrected, 0)} esperados por acaso sem correção</Badge></div>
              <Heatmap z={p.matrix_z} title={`z da coocorrência de cada par (esperado por par: ${n4(p.expected_per_pair, 1)})`} />
              <p className="mt-3 text-xs text-amber-200/90">{p.marginal_note}</p>
              <table className="tnum mt-3 w-full text-xs"><thead className="text-left text-slate-400"><tr><th className="py-1">Par</th><th>Contagem</th><th>z</th><th>p BH</th><th>z ajustado (marginais)</th><th>p BH ajustado</th></tr></thead>
                <tbody>{p.pairs.slice(0, 15).map((x: any) => <tr key={`${x.a}-${x.b}`} className="border-t border-white/5"><td className="py-1">{x.a}–{x.b}</td><td>{x.count}</td><td>{n4(x.z, 2)}</td><td>{pfmt(x.p_bh)}</td><td>{n4(x.z_marginal_adjusted, 2)}</td><td>{pfmt(x.p_marginal_adjusted_bh)}</td></tr>)}</tbody></table>{/* eslint-disable-line @typescript-eslint/no-explicit-any */}
            </>
          )}
          {tab === "triplets" && (
            <>
              <div className="mb-3 flex gap-2 text-xs"><Badge tone="slate">{p.tests} trincas</Badge><Badge tone={p.significant_bh ? "amber" : "slate"}>{p.significant_bh} significativas (BH)</Badge></div>
              <table className="tnum w-full text-xs"><thead className="text-left text-slate-400"><tr><th className="py-1">Trinca</th><th>Contagem</th><th>Esperado</th><th>z</th><th>p BH</th></tr></thead>
                <tbody>{p.most_extreme.slice(0, 20).map((x: any) => <tr key={x.numbers.join("-")} className="border-t border-white/5"><td className="py-1">{x.numbers.join("–")}</td><td>{x.count}</td><td>{n4(x.expected, 1)}</td><td>{n4(x.z, 2)}</td><td>{pfmt(x.p_bh)}</td></tr>)}</tbody></table>
            </>
          )}
          {tab === "intervals" && (
            <div className="h-64"><ResponsiveContainer><BarChart data={p.labels.map((l: string, i: number) => ({ l, observado: p.observed[i], esperado: Math.round(p.expected[i]) }))}>
              <CartesianGrid stroke="rgba(148,163,184,.1)" /><XAxis dataKey="l" {...axis} /><YAxis {...axis} /><Tooltip {...chartTooltip} /><Bar dataKey="observado" fill="#10b981" /><Bar dataKey="esperado" fill="#64748b" /></BarChart></ResponsiveContainer>
              <p className="text-xs text-slate-400">χ² = {n4(p.chi2, 2)} (gl {p.df}), p = {pfmt(p.p_value)} · intervalo médio {n4(p.mean_gap_observed, 3)} (esperado {n4(p.mean_gap_expected, 3)})</p></div>
          )}
          {tab === "autocorrelation" && Object.entries(p.series).map(([k, s]: [string, any]) => (
            <div key={k} className="mb-4"><p className="text-xs text-slate-300">{k}: Ljung–Box Q = {n4(s.ljung_box_q, 2)}, p = {pfmt(s.p_value)}, p BH = {pfmt(s.p_bh)}</p>
              <div className="h-36"><ResponsiveContainer><BarChart data={s.acf.map((v: number, i: number) => ({ lag: i + 1, r: v }))}><XAxis dataKey="lag" {...axis} /><YAxis {...axis} domain={[-0.1, 0.1]} />
                <ReferenceLine y={s.bound95} stroke="#d4a017" strokeDasharray="3 3" /><ReferenceLine y={-s.bound95} stroke="#d4a017" strokeDasharray="3 3" /><Tooltip {...chartTooltip} /><Bar dataKey="r" fill="#38bdf8" /></BarChart></ResponsiveContainer></div></div>
          ))}
          {tab === "persistence" && (
            <table className="tnum w-full text-xs"><thead className="text-left text-slate-400"><tr><th className="py-1">Dezena</th><th>P(repete)</th><th>P(entra)</th><th>Esperado</th><th>Fisher p</th><th>p BH</th></tr></thead>
              <tbody>{p.numbers.map((x: any) => <tr key={x.number} className="border-t border-white/5"><td className="py-1">{x.number}</td><td>{n4(x.p_stay, 3)}</td><td>{n4(x.p_enter, 3)}</td><td>0,6</td><td>{pfmt(x.fisher_p)}</td><td className={x.significant_bh ? "text-amber-200" : ""}>{pfmt(x.p_bh)}</td></tr>)}</tbody></table>
          )}
          {tab === "windows" && p.windows.map((w: any) => (
            <div key={w.window} className="mb-4"><p className="text-xs text-slate-300">Últimos {w.window} concursos (a partir do {w.first_contest}) · {w.significant_bh} dezenas significativas (BH)</p>
              <div className="h-40"><ResponsiveContainer><BarChart data={w.numbers.map((x: any) => ({ n: x.number, rel: x.relative }))}><XAxis dataKey="n" {...axis} /><YAxis {...axis} domain={[0.3, 0.9]} />
                <ReferenceLine y={0.6} stroke="#d4a017" strokeDasharray="3 3" /><Tooltip {...chartTooltip} /><Bar dataKey="rel" fill="#10b981" /></BarChart></ResponsiveContainer></div></div>
          ))}
          {tab === "change_point" && (
            <div className="text-sm text-slate-300">
              <p>Estatística máxima: <strong className="text-white">{n4(p.statistic, 2)}</strong> · ponto mais provável: concurso {p.best_split_contest ?? "—"} · p (permutação, {p.reps} reps) = <strong className={p.signal ? "text-amber-200" : "text-white"}>{pfmt(p.p_value)}</strong></p>
              {p.null_quantiles && <p className="mt-1 text-xs text-slate-400">Quantis sob o nulo: 50% {n4(p.null_quantiles["0.5"], 1)} · 95% {n4(p.null_quantiles["0.95"], 1)} · 99% {n4(p.null_quantiles["0.99"], 1)}</p>}
              {p.signal && <p className="mt-2 text-xs text-amber-200">Sinal que exige investigação adicional (por exemplo, mudança de procedimento ou de fonte dos dados). Não indica manipulação.</p>}
            </div>
          )}
          <p className="mt-4 text-xs text-slate-500">{p.limitations} {LIMIT_NOTE}</p>
          <SourceLine prov={r.data?.provenance} period={r.data?.period} />
        </Card>
      )}
    </>
  );
}
