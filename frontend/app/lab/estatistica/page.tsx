"use client";

import { withBands } from "@/lib/site";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { qs, useApi, useLab } from "@/components/lab/context";
import { axis, Badge, Card, chartTooltip, EnvelopeMeta, ErrorBox, Loading, PageTitle } from "@/components/lab/ui";
import { type Envelope, fmt } from "@/lib/api";

const TABS = [
  ["frequency", "Frequência"], ["gaps", "Intervalos e atrasos"], ["repeats", "Repetição"], ["pairs", "Pares e trincas"],
  ["feature", "Distribuições"], ["uniformity", "Uniformidade"], ["runs", "Aleatoriedade"], ["windows", "Comparativo de períodos"],
  ["stability", "Estabilidade temporal"], ["anomalies", "Anomalias"],
] as const;
type Tab = (typeof TABS)[number][0];

const BASE_FEATURES: Record<string, string> = {
  odd_count: "Ímpares", prime_count: "Primos", sum: "Soma", max_consecutive: "Maior sequência", consecutive_pairs: "Pares consecutivos",
  range_1: "Faixa 01–05", range_2: "Faixa 06–10", range_3: "Faixa 11–15", range_4: "Faixa 16–20", range_5: "Faixa 21–25",
};

export default function Stats() {
  const { lottery, last, rules } = useLab();
  const FEATURES = withBands(BASE_FEATURES, rules.universe);
  const [tab, setTab] = useState<Tab>("frequency");
  const [feature, setFeature] = useState("odd_count");
  const lastQ = tab === "stability" ? null : last;
  const path = tab === "feature" ? `/stats/${lottery}/feature/${feature}${qs({ last })}` : `/stats/${lottery}/${tab}${qs({ last: lastQ })}`;
  const { data, error, loading } = useApi<Envelope<any>>(path); // eslint-disable-line @typescript-eslint/no-explicit-any
  return (
    <>
      <PageTitle title="Indicadores estatísticos" subtitle="Cada análise informa método, fórmula, amostra, período, resultado, limitações e interpretação." />
      <div role="tablist" className="mb-5 flex gap-1 overflow-x-auto rounded-xl bg-navy-950/60 p-1">
        {TABS.map(([id, l]) => (
          <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
            className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm ${tab === id ? "bg-emerald-500 font-semibold text-navy-950" : "text-slate-300 hover:bg-white/5"}`}>{l}</button>
        ))}
      </div>
      {tab === "feature" && (
        <div className="mb-4 flex flex-wrap gap-2">
          {Object.entries(FEATURES).map(([k, l]) => (
            <button key={k} onClick={() => setFeature(k)} className={`rounded-full border px-3 py-1 text-xs ${feature === k ? "border-emerald-500 bg-emerald-500/10 text-emerald-300" : "border-white/10 text-slate-300"}`}>{l}</button>
          ))}
        </div>
      )}
      {tab === "stability" && last && <p className="mb-3 text-xs text-slate-400">A estabilidade temporal usa sempre o histórico completo.</p>}
      {loading && <Loading />}
      {error && <ErrorBox error={error} />}
      {data && !loading && (
        <Card>
          <Result tab={tab} e={data} />
          <EnvelopeMeta e={data} />
        </Card>
      )}
    </>
  );
}

function Sig({ p }: { p: number }) {
  return p < 0.05 ? <Badge tone="amber">p aj. {fmt.p(p)}</Badge> : <span className="text-slate-500">{fmt.p(p)}</span>;
}

/* eslint-disable @typescript-eslint/no-explicit-any */
function Result({ tab, e }: { tab: Tab; e: Envelope<any> }) {
  const r = e.result;
  if (tab === "frequency")
    return (
      <Table head={["Dezena", "Absoluta", "Relativa", "IC 95%", "z", "p ajustado (BH)"]}
        rows={r.numbers.map((x: any) => [fmt.dz(x.number), fmt.int(x.absolute), fmt.num(x.relative, 4), `${fmt.num(x.ci95[0], 3)}–${fmt.num(x.ci95[1], 3)}`, fmt.num(x.z, 2), <Sig key="p" p={x.p_adj_bh} />])} />
    );
  if (tab === "gaps")
    return (
      <>
        <p className="mb-3 text-sm text-slate-400">Intervalo médio esperado: {fmt.num(r.expected_mean_gap, 3)} concursos.</p>
        <Table head={["Dezena", "Intervalo médio", "Maior intervalo", "Atraso atual", "P(atraso ≥ atual)", "p ajustado"]}
          rows={r.numbers.map((x: any) => [fmt.dz(x.number), x.mean_gap ? fmt.num(x.mean_gap, 2) : "—", x.max_gap ?? "—", x.current_delay, fmt.p(x.p_delay), <Sig key="p" p={x.p_delay_adj_bh} />])} />
      </>
    );
  if (tab === "repeats") {
    const total = Object.values(r.observed as Record<string, number>).reduce((a, b) => a + b, 0);
    const data = Object.keys(r.expected_prob).map((k) => ({ k, esperado: r.expected_prob[k], observado: (r.observed[k] || 0) / total }));
    return (
      <>
        <p className="mb-2 text-sm text-slate-400">Média observada {fmt.num(r.mean_observed, 3)} · esperada {r.mean_expected} · p = {fmt.p(r.gof.p_value)}</p>
        <Chart data={data} x="k" bars={[["esperado", "Hipergeométrica", "#c9a227"], ["observado", "Observado", "#10b981"]]} pct />
      </>
    );
  }
  if (tab === "pairs")
    return (
      <div className="grid gap-5 lg:grid-cols-2">
        <div><h3 className="mb-2 text-sm text-slate-300">Pares mais frequentes (esperado {fmt.num(r.top_pairs[0]?.expected ?? 0, 1)})</h3>
          <Table head={["Par", "Ocorrências", "p ajustado"]} rows={r.top_pairs.map((x: any) => [x.pair.map(fmt.dz).join("–"), x.count, <Sig key="p" p={x.p_adj_bh} />])} /></div>
        <div><h3 className="mb-2 text-sm text-slate-300">Trincas mais frequentes (esperado {fmt.num(r.top_trios[0]?.expected ?? 0, 1)})</h3>
          <Table head={["Trinca", "Ocorrências", "p (Bonferroni)"]} rows={r.top_trios.map((x: any) => [x.trio.map(fmt.dz).join("–"), x.count, <Sig key="p" p={x.p_bonferroni} />])} /></div>
      </div>
    );
  if (tab === "feature") {
    const n = Object.values(r.observed as Record<string, number>).reduce((a, b) => a + b, 0);
    const data = Object.keys(r.theoretical).map((k) => ({ k, teorica: r.theoretical[k], observada: (r.observed[k] || 0) / n }));
    return (
      <>
        <p className="mb-2 text-sm text-slate-400">{r.label}: média observada {fmt.num(r.mean_observed, 3)} · teórica {fmt.num(r.mean_theoretical, 3)} · χ² p = {fmt.p(r.gof.p_value)} · w = {r.gof.cohens_w != null ? fmt.num(r.gof.cohens_w, 3) : "—"}</p>
        {r.feature === "sum" ? (
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={data}><CartesianGrid stroke="rgba(148,163,184,.08)" /><XAxis dataKey="k" {...axis} minTickGap={20} /><YAxis {...axis} />
              <Tooltip {...chartTooltip} formatter={(v) => fmt.pct(Number(v), 3)} /><Legend />
              <Line dataKey="teorica" name="Teórica exata" stroke="#c9a227" dot={false} strokeWidth={2} />
              <Line dataKey="observada" name="Observada" stroke="#10b981" dot={false} />
            </LineChart>
          </ResponsiveContainer>
        ) : <Chart data={data} x="k" bars={[["teorica", "Teórica exata", "#c9a227"], ["observada", "Observada", "#10b981"]]} pct />}
      </>
    );
  }
  if (tab === "uniformity" || tab === "stability")
    return (
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {Object.entries(r).filter(([, v]) => typeof v === "number").map(([k, v]) => (
          <div key={k} className="rounded-xl border border-white/10 bg-navy-950/50 p-3"><div className="text-xs text-slate-400">{k}</div><div className="tnum mt-1 font-semibold text-white">{k.includes("p_value") ? fmt.p(v as number) : fmt.num(v as number, 4)}</div></div>
        ))}
      </div>
    );
  if (tab === "runs")
    return <Table head={["Dezena", "Sequências", "Esperado", "z", "p ajustado"]} rows={r.numbers.map((x: any) => [fmt.dz(x.number), x.runs, x.expected_runs ? fmt.num(x.expected_runs, 1) : "—", x.z != null ? fmt.num(x.z, 2) : "—", <Sig key="p" p={x.p_adj_bh} />])} />;
  if (tab === "windows") {
    const w = r.windows as Record<string, { relative: number[] }>;
    const keys = Object.keys(w);
    const data = w.all.relative.map((_, i) => Object.fromEntries([["dz", fmt.dz(i + 1)], ...keys.map((k) => [k, w[k].relative[i]])]));
    const colors: Record<string, string> = { all: "#c9a227", "10": "#64748b", "50": "#38bdf8", "100": "#a78bfa", "500": "#10b981" };
    return (
      <ResponsiveContainer width="100%" height={300}>
        <LineChart data={data}><CartesianGrid stroke="rgba(148,163,184,.08)" /><XAxis dataKey="dz" {...axis} interval={0} /><YAxis {...axis} domain={["auto", "auto"]} />
          <Tooltip {...chartTooltip} formatter={(v) => Number(v).toFixed(3)} /><Legend />
          {keys.map((k) => <Line key={k} dataKey={k} name={k === "all" ? "Histórico" : `Últimos ${k}`} stroke={colors[k] || "#fff"} dot={false} strokeWidth={k === "all" ? 2.5 : 1.5} />)}
        </LineChart>
      </ResponsiveContainer>
    );
  }
  if (tab === "anomalies")
    return r.anomalies.length ? (
      <Table head={["Tipo", "Alvo", "p ajustado"]} rows={r.anomalies.map((a: any) => [a.type, a.number ? fmt.dz(a.number) : a.feature, fmt.p(a.p_adj)])} />
    ) : <p className="text-sm text-emerald-300">Nenhum sinal incomum após correção para múltiplos testes.</p>;
  return null;
}

function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="max-h-[480px] overflow-auto">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-navy-850 text-left text-xs text-slate-400"><tr>{head.map((h) => <th key={h} className="px-2 py-2">{h}</th>)}</tr></thead>
        <tbody className="tnum">{rows.map((r, i) => <tr key={i} className="border-t border-white/5">{r.map((c, j) => <td key={j} className="px-2 py-1.5 text-slate-200">{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Chart({ data, x, bars, pct }: { data: any[]; x: string; bars: [string, string, string][]; pct?: boolean }) {
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data}><CartesianGrid stroke="rgba(148,163,184,.08)" vertical={false} /><XAxis dataKey={x} {...axis} /><YAxis {...axis} />
        <Tooltip {...chartTooltip} formatter={(v) => (pct ? fmt.pct(Number(v)) : String(v))} /><Legend />
        {bars.map(([k, n, c]) => <Bar key={k} dataKey={k} name={n} fill={c} />)}
      </BarChart>
    </ResponsiveContainer>
  );
}
