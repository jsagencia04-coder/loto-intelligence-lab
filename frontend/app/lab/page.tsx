"use client";

import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { qs, useApi, useLab } from "@/components/lab/context";
import { axis, Badge, Ball, Card, chartTooltip, EnvelopeMeta, ErrorBox, Kpi, Loading, PageTitle } from "@/components/lab/ui";
import { type Envelope, fmt } from "@/lib/api";

type FreqRow = { number: number; absolute: number; relative: number; expected_relative: number; ci95: [number, number]; p_adj_bh: number; significant_after_correction: boolean };
type Overview = {
  official_data?: boolean; data_status?: Record<string, { count: number; label: string }>;
  draws: number;
  period: Envelope<unknown>["period"];
  frequency: Envelope<{ numbers: FreqRow[]; significant_count: number }>;
  uniformity: Envelope<{ statistic: number; df: number; p_value: number }>;
  repeats: Envelope<{ mean_observed: number; mean_expected: number; gof: { p_value: number | null } }>;
  odd_count: Envelope<{ observed: Record<string, number>; theoretical: Record<string, number>; gof: { p_value: number | null } }>;
  sum: Envelope<{ mean_observed: number; mean_theoretical: number }>;
  latest: { contest: number; date: string | null; numbers: number[] }[];
};

export default function Overview() {
  const { lottery, last } = useLab();
  const { data, error, loading } = useApi<Overview>(`/stats/${lottery}/overview${qs({ last })}`);
  return (
    <>
      <PageTitle title="Visão geral" subtitle="Indicadores calculados pelo backend a partir dos resultados armazenados, com a classificação da fonte de cada concurso."
        badge={data && <Badge tone={data.official_data ? "emerald" : "amber"}>{data.official_data ? "DADOS OFICIAIS VALIDADOS" : "INCLUI FONTE INDEPENDENTE"} · {fmt.int(data.draws)} CONCURSOS</Badge>} />
      {loading && <Loading />}
      {error && <ErrorBox error={error} />}
      {data && <Body d={data} />}
    </>
  );
}

function Body({ d }: { d: Overview }) {
  const freq = d.frequency.result.numbers.map((r) => ({ dz: fmt.dz(r.number), f: r.relative, sig: r.significant_after_correction }));
  const n = d.draws;
  const odd = Object.keys(d.odd_count.result.theoretical).map((k) => ({
    k, teorica: d.odd_count.result.theoretical[k], observada: (d.odd_count.result.observed[k] || 0) / n,
  }));
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi label="Concursos analisados" value={fmt.int(n)} hint={`${d.period.first_contest}–${d.period.last_contest}`} />
        <Kpi label="Uniformidade (p)" value={fmt.p(d.uniformity.result.p_value)} hint="χ² corrigido, gl = 24" />
        <Kpi label="Repetição média vs. anterior" value={fmt.num(d.repeats.result.mean_observed, 2)} hint={`esperado ${d.repeats.result.mean_expected}`} />
        <Kpi label="Soma média" value={fmt.num(d.sum.result.mean_observed, 1)} hint={`teórica ${fmt.num(d.sum.result.mean_theoretical, 1)}`} />
      </div>
      <Card title="Frequência relativa por dezena">
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={freq}>
            <CartesianGrid stroke="rgba(148,163,184,.08)" vertical={false} />
            <XAxis dataKey="dz" {...axis} interval={0} />
            <YAxis {...axis} domain={["auto", "auto"]} />
            <Tooltip {...chartTooltip} formatter={(v) => Number(v).toFixed(4)} />
            <ReferenceLine y={0.6} stroke="#c9a227" strokeDasharray="4 4" label={{ value: "esperado 0,60", fill: "#c9a227", fontSize: 11, position: "right" }} />
            <Bar dataKey="f" name="Frequência" fill="#10b981" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
        <EnvelopeMeta e={d.frequency} />
      </Card>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Últimos concursos">
          <ul className="space-y-3">
            {d.latest.map((c) => (
              <li key={c.contest} className="flex flex-wrap items-center gap-3">
                <span className="tnum w-24 text-sm text-slate-400">#{c.contest}<br /><span className="text-xs">{c.date}</span></span>
                <span className="flex flex-wrap gap-1">{c.numbers.map((x) => <Ball key={x} n={x} small />)}</span>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Pares e ímpares: observado vs. teoria exata">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={odd}>
              <CartesianGrid stroke="rgba(148,163,184,.08)" vertical={false} />
              <XAxis dataKey="k" {...axis} label={{ value: "ímpares no sorteio", fill: "#64748b", fontSize: 11, position: "insideBottom", offset: -2 }} />
              <YAxis {...axis} />
              <Tooltip {...chartTooltip} formatter={(v) => fmt.pct(Number(v))} />
              <Legend />
              <Bar dataKey="teorica" name="Teórica" fill="#c9a227" />
              <Bar dataKey="observada" name="Observada" fill="#10b981" />
            </BarChart>
          </ResponsiveContainer>
          <p className="mt-2 text-xs text-slate-400">{d.odd_count.interpretation}</p>
        </Card>
      </div>
      <Card title="Uniformidade global">
        <EnvelopeMeta e={d.uniformity} />
      </Card>
    </div>
  );
}
