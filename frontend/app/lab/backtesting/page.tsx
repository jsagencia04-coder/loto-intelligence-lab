"use client";

import { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useLab } from "@/components/lab/context";
import { axis, Badge, btn, Card, chartTooltip, input, PageTitle, RequireUser } from "@/components/lab/ui";
import { api, fmt } from "@/lib/api";

type BT = {
  strategy_label: string; parameters_hash: string; cost_total: string;
  financial: { cost_brl: number; fixed_prizes_brl: number; contests_without_documented_rule: number; note: string };
  test_period: { first_contest: number; last_contest: number; steps: number };
  metrics: {
    strategy: { mean_prizes_per_contest: number; mean_best_hits: number; tier_counts: Record<string, number> };
    baseline_random: { mean_prizes_per_contest: number; mean_best_hits: number; tier_counts_expected: Record<string, number>; replicates_per_step: number };
    difference_mean: number; difference_ci95: [number, number] | null;
  };
  test: { name: string; p_value: number | null; p_adj_bonferroni?: number; family_size?: number; note?: string };
  per_step: { contest: number; prizes: number; baseline_mean_prizes: number }[];
  interpretation: string; limitations: string;
};

export default function Backtesting() {
  return (
    <>
      <PageTitle title="Backtesting e validação histórica" subtitle="Walk-forward: a cada concurso, a estratégia vê apenas o passado e é comparada com carteiras aleatórias de mesmo custo." />
      <RequireUser><Run /></RequireUser>
    </>
  );
}

function Run() {
  const { lottery } = useLab();
  const [strategy, setStrategy] = useState("hot");
  const [games, setGames] = useState("10");
  const [train, setTrain] = useState("500");
  const [win, setWin] = useState("50");
  const [steps, setSteps] = useState("300");
  const [seed, setSeed] = useState("0");
  const [family, setFamily] = useState("1");
  const [res, setRes] = useState<BT | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function go() {
    setBusy(true); setErr(null);
    try {
      setRes(await api<BT>("/backtest", { method: "POST", json: {
        lottery, strategy, games: Number(games), train_size: Number(train), max_steps: Number(steps), seed: Number(seed), baseline_reps: 20, family_size: Number(family) || 1,
        params: strategy === "hot" || strategy === "cold" ? { window: Number(win), pool_size: 18 } : {},
      } }));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  let acc = 0, accB = 0;
  const series = res?.per_step.map((s) => { acc += s.prizes; accB += s.baseline_mean_prizes; return { c: s.contest, estrategia: acc, aleatoria: accB }; }) ?? [];

  return (
    <div className="grid gap-5 lg:grid-cols-[340px_1fr]">
      <Card title="Estratégia">
        <div className="space-y-3">
          <label className="block text-xs text-slate-400">Estratégia
            <select className={input} value={strategy} onChange={(e) => setStrategy(e.target.value)}>
              <option value="hot">Dezenas mais frequentes (janela)</option><option value="cold">Dezenas menos frequentes (janela)</option><option value="random">Aleatória (controle)</option>
            </select>
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-slate-400">Jogos por concurso<input className={input} type="number" min={1} max={100} value={games} onChange={(e) => setGames(e.target.value)} /></label>
            <label className="text-xs text-slate-400">Treino inicial<input className={input} type="number" min={1} value={train} onChange={(e) => setTrain(e.target.value)} /></label>
            {(strategy === "hot" || strategy === "cold") && <label className="text-xs text-slate-400">Janela<input className={input} type="number" min={5} value={win} onChange={(e) => setWin(e.target.value)} /></label>}
            <label className="text-xs text-slate-400">Concursos de teste<input className={input} type="number" min={1} max={2000} value={steps} onChange={(e) => setSteps(e.target.value)} /></label>
            <label className="text-xs text-slate-400">Seed<input className={input} type="number" min={0} value={seed} onChange={(e) => setSeed(e.target.value)} /></label>
            <label className="text-xs text-slate-400">Estratégias comparadas<input className={input} type="number" min={1} value={family} onChange={(e) => setFamily(e.target.value)} /></label>
          </div>
          <p className="text-[11px] text-slate-500">Se você testar várias estratégias, informe quantas: o valor-p é corrigido (Bonferroni).</p>
          <button className={`${btn} w-full`} onClick={go} disabled={busy}>{busy ? "Executando walk-forward…" : "Executar backtest"}</button>
          {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
        </div>
      </Card>
      <div className="space-y-5">
        {res && (
          <>
            <Card>
              <div className="flex flex-wrap items-center gap-3">
                <Badge tone={res.test.p_value != null && res.test.p_value < 0.05 ? "amber" : "slate"}>{res.test.name}: p = {fmt.p(res.test.p_value)}</Badge>
                <span className="text-xs text-slate-400">Concursos {res.test_period.first_contest}–{res.test_period.last_contest} · {res.test_period.steps} passos{res.test.family_size && res.test.family_size > 1 ? ` · p ajustado (${res.test.family_size} estratégias) = ${fmt.p(res.test.p_adj_bonferroni)}` : ""}</span>
              </div>
              <p className="mt-3 text-slate-200">{res.interpretation}</p>
            </Card>
            <div className="grid gap-3 md:grid-cols-3">
              <div className="card p-4"><div className="text-xs text-slate-400">Prêmios/concurso: estratégia</div><div className="tnum mt-1 text-xl font-semibold text-white">{fmt.num(res.metrics.strategy.mean_prizes_per_contest, 3)}</div></div>
              <div className="card p-4"><div className="text-xs text-slate-400">Prêmios/concurso: aleatória</div><div className="tnum mt-1 text-xl font-semibold text-gold-soft">{fmt.num(res.metrics.baseline_random.mean_prizes_per_contest, 3)}</div></div>
              <div className="card p-4"><div className="text-xs text-slate-400">Diferença vs. esperado exato (IC 95%)</div><div className="tnum mt-1 text-xl font-semibold text-white">{fmt.num(res.metrics.difference_mean, 3)}</div>{res.metrics.difference_ci95 && <div className="tnum text-xs text-slate-500">{fmt.num(res.metrics.difference_ci95[0], 3)} a {fmt.num(res.metrics.difference_ci95[1], 3)}</div>}</div>
            </div>
            <Card title="Resultado financeiro (regras vigentes em cada concurso)">
              <div className="tnum grid gap-3 text-sm sm:grid-cols-3">
                <div>Custo: <strong className="text-white">{fmt.brl(res.financial.cost_brl)}</strong></div>
                <div>Prêmios fixos recebidos: <strong className="text-white">{fmt.brl(res.financial.fixed_prizes_brl)}</strong></div>
                <div>Concursos sem regra documentada: <strong className="text-white">{res.financial.contests_without_documented_rule}</strong></div>
              </div>
              <p className="mt-2 text-xs text-slate-400">{res.financial.note}</p>
            </Card>
            <Card title="Prêmios acumulados (≥ 11 acertos)">
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={series}><CartesianGrid stroke="rgba(148,163,184,.08)" /><XAxis dataKey="c" {...axis} minTickGap={40} /><YAxis {...axis} />
                  <Tooltip {...chartTooltip} /><Legend />
                  <Line dataKey="estrategia" name={res.strategy_label} stroke="#10b981" dot={false} strokeWidth={2} />
                  <Line dataKey="aleatoria" name="Aleatória (média)" stroke="#c9a227" dot={false} strokeDasharray="5 4" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Acertos por faixa">
              <table className="tnum w-full text-sm">
                <thead className="text-left text-xs text-slate-400"><tr><th className="py-2">Faixa</th><th>Estratégia</th><th>Aleatória (esperado)</th></tr></thead>
                <tbody>{Object.keys(res.metrics.strategy.tier_counts).map((k) => (
                  <tr key={k} className="border-t border-white/5"><td className="py-1.5">{k} acertos</td><td>{res.metrics.strategy.tier_counts[k]}</td><td>{fmt.num(res.metrics.baseline_random.tier_counts_expected[k], 2)}</td></tr>
                ))}</tbody>
              </table>
              <p className="mt-3 text-xs text-slate-400">{res.limitations} Parâmetros registrados · hash {res.parameters_hash.slice(0, 16)}…</p>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}
