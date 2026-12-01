"use client";

import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi, useLab } from "@/components/lab/context";
import { n4, Pending, pfmt, SciNav, SourceLine, Stale } from "@/components/lab/science";
import { axis, Badge, Card, chartTooltip, ErrorBox, Loading, PageTitle } from "@/components/lab/ui";

type M = { model: string; label: string; hypothesis: string; chosen_params: Record<string, unknown>; verdict: string;
  validation: { logloss: number; delta_vs_uniform: number }; test: { logloss: number; brier: number; delta_vs_uniform: number; delta_ci95: [number, number]; mean_hits_top15: number; p_value_better: number | null; p_holm: number | null };
  overfitting?: { train_logloss_last: number; test_logloss: number; gap: number } };
type A = { protocol: { validation_contests: [number, number]; test_contests: [number, number]; validation_draws: number; test_draws: number; seed: number; permutation_reps: number; leakage_control: string; correction: string };
  models: M[]; cumulative_delta_curve_step10: Record<string, number[]>; sanity_check: { teorico_equals_uniforme: boolean } | null; conclusion: string; disclaimer: string; provenance: never };

export default function Arena() {
  const { lottery } = useLab();
  const r = useApi<{ status: string; computed_at?: string; payload: A | null }>(`/science/${lottery}/arena`);
  const a = r.data?.payload;
  const curve = a ? a.cumulative_delta_curve_step10.uniforme.map((_, i) => ({ i: i * 10, ...Object.fromEntries(Object.entries(a.cumulative_delta_curve_step10).filter(([k]) => k !== "uniforme").map(([k, v]) => [k, v[i]])) })) : [];
  const colors = ["#38bdf8", "#10b981", "#a78bfa", "#f59e0b", "#f43f5e"];
  return (
    <>
      <PageTitle title="Arena científica" subtitle="Ambiente de simulação e pesquisa: modelos comparados ao uniforme fora da amostra. Nenhum resultado aqui é recomendação de aposta." />
      <SciNav />
      {r.loading && <Loading />}
      {r.error && <ErrorBox error={r.error} />}
      {r.data && !a && <Pending status={r.data.status} />}
      {a && (
        <div className="space-y-5">
          <Card title="Conclusão">
            <p className="text-sm text-white">{a.conclusion}</p>
            <p className="mt-2 text-xs text-slate-400">Validação (escolha de hiperparâmetros): concursos {a.protocol.validation_contests.join("–")} ({a.protocol.validation_draws}) · Teste independente: {a.protocol.test_contests.join("–")} ({a.protocol.test_draws}) · {a.protocol.leakage_control} · {a.protocol.correction} · {a.protocol.permutation_reps} permutações, seed {a.protocol.seed}</p>
            {a.sanity_check && <p className="mt-1 text-xs text-slate-500">Verificação de sanidade: modelo teórico idêntico ao uniforme — {a.sanity_check.teorico_equals_uniforme ? "OK" : "FALHOU"}</p>}
            <Stale c={r.data ?? undefined} />
          </Card>
          <Card title="Resultados no conjunto de teste">
            <div className="overflow-x-auto"><table className="tnum w-full text-xs">
              <thead className="text-left text-slate-400"><tr><th className="py-1 pr-3">Modelo</th><th className="pr-3">Parâmetros escolhidos</th><th className="pr-3">Δ log-loss vs. uniforme (IC 95%)</th><th className="pr-3">Acertos top-15 (esperado 9)</th><th className="pr-3">p (melhor)</th><th className="pr-3">p Holm</th><th>Veredito</th></tr></thead>
              <tbody>{a.models.map((m) => (
                <tr key={m.model} className="border-t border-white/5 align-top"><td className="py-1.5 pr-3 text-slate-200">{m.label}<p className="text-[10px] text-slate-500">{m.hypothesis}</p></td>
                  <td className="pr-3">{JSON.stringify(m.chosen_params)}</td><td className="pr-3">{n4(m.test.delta_vs_uniform, 6)} ({n4(m.test.delta_ci95[0], 6)} a {n4(m.test.delta_ci95[1], 6)})</td>
                  <td className="pr-3">{n4(m.test.mean_hits_top15, 3)}</td><td className="pr-3">{pfmt(m.test.p_value_better)}</td><td className="pr-3">{pfmt(m.test.p_holm)}</td>
                  <td><Badge tone={m.verdict.startsWith("sinal") ? "amber" : "slate"}>{m.verdict}</Badge>
                    {m.overfitting && <p className="mt-1 text-[10px] text-slate-500">log-loss treino {n4(m.overfitting.train_logloss_last, 4)} × teste {n4(m.overfitting.test_logloss, 4)}</p>}</td></tr>))}</tbody>
            </table></div>
          </Card>
          <Card title="Δ log-loss acumulado em relação ao uniforme (abaixo de zero = melhor que o uniforme)">
            <div className="h-72"><ResponsiveContainer><LineChart data={curve}><CartesianGrid stroke="rgba(148,163,184,.1)" /><XAxis dataKey="i" {...axis} /><YAxis {...axis} /><Tooltip {...chartTooltip} /><Legend />
              <ReferenceLine y={0} stroke="#d4a017" />{Object.keys(a.cumulative_delta_curve_step10).filter((k) => k !== "uniforme").map((k, i) => <Line key={k} dataKey={k} dot={false} stroke={colors[i % colors.length]} />)}</LineChart></ResponsiveContainer></div>
          </Card>
          <Card title="Acertos médios das 15 dezenas mais prováveis (teste)">
            <div className="h-56"><ResponsiveContainer><BarChart data={a.models.map((m) => ({ m: m.model, acertos: m.test.mean_hits_top15 }))}><XAxis dataKey="m" {...axis} /><YAxis {...axis} domain={[8.5, 9.5]} />
              <ReferenceLine y={9} stroke="#d4a017" strokeDasharray="3 3" /><Tooltip {...chartTooltip} /><Bar dataKey="acertos" fill="#10b981" /></BarChart></ResponsiveContainer></div>
          </Card>
          <SourceLine prov={a.provenance} extra={a.disclaimer} />
        </div>
      )}
    </>
  );
}
