"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ErrorBar, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi, useLab } from "@/components/lab/context";
import { n4, Pending, pfmt, SciNav, SourceLine, Stale } from "@/components/lab/science";
import { axis, Badge, Card, chartTooltip, ErrorBox, Loading, PageTitle } from "@/components/lab/ui";

type Test = { test: string; label: string; statistic: number | null; p_value: number | null; p_empirical: number | null; p_bh: number; false_positive_rate: number | null;
  fpr_ci95: [number | null, number | null]; calibrated: boolean; conservative?: boolean; signal: boolean; status: string };
type Rnd = { draws: number; reps: number; seed: number; tests: Test[]; signals: string[]; battery_false_positive_rate: number; correction: string; interpretation: string;
  frequency: { number: number; relative: number; ci95: [number, number]; expected: number }[]; combinatorial: Record<string, { label: string; observed: Record<string, number>; expected: Record<string, number> }>;
  rolling_uniformity_w300: { until_contest: number; chi2_approx: number }[]; provenance: never; period: never };

export default function Randomness() {
  const { lottery } = useLab();
  const r = useApi<{ status: string; computed_at?: string; payload: Rnd | null }>(`/science/${lottery}/randomness`);
  const [feat, setFeat] = useState("odd_count");
  const p = r.data?.payload;
  const comb = p?.combinatorial[feat];
  return (
    <>
      <PageTitle title="Monitor de aleatoriedade" subtitle="Bateria de testes contra o modelo nulo, com simulações de referência e calibração de falsos positivos. Anomalias são sinais para investigação, nunca prova de fraude." />
      <SciNav />
      {r.loading && <Loading />}
      {r.error && <ErrorBox error={r.error} />}
      {r.data && !p && <Pending status={r.data.status} />}
      {p && (
        <div className="space-y-5">
          <Card title="Bateria de testes">
            <p className="mb-3 text-xs text-slate-400">{p.reps} simulações de referência (seed {p.seed}) · {p.correction} · taxa de falsos positivos da bateria inteira em dados uniformes: <strong className="text-white">{(p.battery_false_positive_rate * 100).toFixed(1)}%</strong></p>
            <div className="overflow-x-auto"><table className="tnum w-full text-xs">
              <thead className="text-left text-slate-400"><tr><th className="py-1 pr-3">Teste</th><th className="pr-3">p</th><th className="pr-3">p empírico</th><th className="pr-3">p BH</th><th className="pr-3">Falsos positivos (sintético)</th><th>Situação</th></tr></thead>
              <tbody>{p.tests.map((t) => (
                <tr key={t.test} className="border-t border-white/5"><td className="py-1.5 pr-3 text-slate-200">{t.label}</td><td className="pr-3">{pfmt(t.p_value)}</td><td className="pr-3">{pfmt(t.p_empirical)}</td><td className="pr-3">{pfmt(t.p_bh)}</td>
                  <td className="pr-3">{t.false_positive_rate == null ? "—" : `${(t.false_positive_rate * 100).toFixed(1)}%${t.conservative ? " (conservador)" : ""}`}</td>
                  <td><Badge tone={t.signal ? "amber" : "emerald"}>{t.status.toUpperCase()}</Badge></td></tr>))}</tbody>
            </table></div>
            <p className="mt-3 text-xs text-amber-100/90">{p.interpretation}</p>
            <Stale c={r.data ?? undefined} />
          </Card>
          <Card title="Frequência relativa por dezena com IC 95% (esperado 0,6)">
            <div className="h-64"><ResponsiveContainer><BarChart data={p.frequency.map((f) => ({ n: f.number, rel: f.relative, err: [f.relative - f.ci95[0], f.ci95[1] - f.relative] }))}>
              <CartesianGrid stroke="rgba(148,163,184,.1)" /><XAxis dataKey="n" {...axis} /><YAxis {...axis} domain={[0.54, 0.66]} /><Tooltip {...chartTooltip} />
              <ReferenceLine y={0.6} stroke="#d4a017" strokeDasharray="3 3" /><Bar dataKey="rel" fill="#10b981"><ErrorBar dataKey="err" stroke="#94a3b8" width={3} /></Bar></BarChart></ResponsiveContainer></div>
          </Card>
          <Card title="Distribuições combinatórias: observado × esperado">
            <div className="mb-2 flex gap-2">{Object.entries(p.combinatorial).map(([k, v]) => <button key={k} onClick={() => setFeat(k)} className={`rounded-full border px-3 py-1 text-xs ${feat === k ? "border-emerald-500 text-emerald-300" : "border-white/10 text-slate-300"}`}>{v.label}</button>)}</div>
            {comb && <div className="h-60"><ResponsiveContainer><BarChart data={Object.keys(comb.expected).map((k) => ({ v: k, observado: comb.observed[k] ?? 0, esperado: Math.round(comb.expected[k] * 10) / 10 }))}>
              <CartesianGrid stroke="rgba(148,163,184,.1)" /><XAxis dataKey="v" {...axis} /><YAxis {...axis} /><Tooltip {...chartTooltip} /><Legend /><Bar dataKey="observado" fill="#10b981" /><Bar dataKey="esperado" fill="#64748b" /></BarChart></ResponsiveContainer></div>}
          </Card>
          <Card title="Monitoramento de mudanças: uniformidade em janelas móveis de 300 concursos">
            <div className="h-56"><ResponsiveContainer><LineChart data={p.rolling_uniformity_w300}><CartesianGrid stroke="rgba(148,163,184,.1)" /><XAxis dataKey="until_contest" {...axis} /><YAxis {...axis} /><Tooltip {...chartTooltip} />
              <ReferenceLine y={36.4} stroke="#d4a017" strokeDasharray="3 3" label={{ value: "χ² crítico (24 gl, 5%)", fill: "#d4a017", fontSize: 10 }} /><Line dataKey="chi2_approx" dot={false} stroke="#38bdf8" /></LineChart></ResponsiveContainer></div>
            <p className="text-xs text-slate-500">Com dezenas de janelas avaliadas, ultrapassagens ocasionais da linha crítica são esperadas por acaso. Estatística aproximada ({n4(24, 0)} gl).</p>
          </Card>
          <SourceLine prov={p.provenance} period={p.period} />
        </div>
      )}
    </>
  );
}
