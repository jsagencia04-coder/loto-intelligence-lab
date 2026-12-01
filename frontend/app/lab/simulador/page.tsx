"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useLab } from "@/components/lab/context";
import { parseGames } from "@/components/lab/games";
import { axis, Badge, btn, Card, chartTooltip, input, PageTitle } from "@/components/lab/ui";
import { api, fmt, type Prob } from "@/lib/api";

type Sim = {
  simulations: number; seed: number; tickets: number; cost_per_draw: string;
  best_hits_histogram: Record<string, number>; tier_frequency: Record<string, number>;
  p_any_prize: { estimate: number; ci95: [number, number] };
  prizes_per_draw: { mean: number; sd: number; p95: number; max: number };
  exact_reference?: { p_any_prize: Prob; expected_prizes_per_tier: Record<string, number> };
  random_portfolios?: { count: number; p_any_prize_mean: number; p_any_prize_min: number; p_any_prize_max: number; method: string };
  strategy?: { mode: string; games: number[][] };
  note: string;
};

export default function Simulator() {
  const { lottery, rules } = useLab();
  const [source, setSource] = useState<"strategy" | "games">("strategy");
  const [strategy, setStrategy] = useState("random");
  const [nGames, setNGames] = useState("10");
  const [budget, setBudget] = useState("");
  const [text, setText] = useState("");
  const [sims, setSims] = useState("100000");
  const [seed, setSeed] = useState("1");
  const [res, setRes] = useState<Sim | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    setErr(null);
    const body: Record<string, unknown> = { lottery, simulations: Number(sims), seed: Number(seed) || 0 };
    if (source === "games") {
      const { games, errors } = parseGames(text, rules.ticket_size, rules.universe, rules.zero_as);
      if (errors.length || !games.length) return setErr(errors.join("; ") || "Informe ao menos um jogo.");
      body.games = games;
    } else {
      body.strategy = strategy; body.n_games = Number(nGames); if (budget) body.budget = Number(budget);
    }
    setBusy(true);
    try { setRes(await api<Sim>("/simulator", { method: "POST", json: body })); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  const hist = res ? Object.entries(res.best_hits_histogram).map(([k, v]) => ({ k, p: v / res.simulations })) : [];
  return (
    <>
      <PageTitle title="Simulador Monte Carlo" subtitle="Ferramenta complementar ao cálculo exato. Todos os resultados desta página são simulados." badge={<Badge tone="amber">RESULTADOS SIMULADOS</Badge>} />
      <div className="grid gap-5 lg:grid-cols-[360px_1fr]">
        <Card title="Parâmetros">
          <div className="space-y-3">
            <div className="flex gap-1 rounded-lg bg-navy-950/60 p-1 text-sm">
              {(["strategy", "games"] as const).map((s) => <button key={s} onClick={() => setSource(s)} className={`flex-1 rounded-md py-1.5 ${source === s ? "bg-emerald-500 font-semibold text-navy-950" : "text-slate-300"}`}>{s === "strategy" ? "Estratégia" : "Meus jogos"}</button>)}
            </div>
            {source === "strategy" ? (
              <>
                <label className="block text-xs text-slate-400">Estratégia
                  <select className={input} value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                    <option value="random">Aleatória</option><option value="optimized">Otimizada (diversidade)</option>
                  </select>
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <label className="text-xs text-slate-400">Jogos<input className={input} type="number" min={1} max={200} value={nGames} onChange={(e) => setNGames(e.target.value)} /></label>
                  <label className="text-xs text-slate-400">Orçamento R$<input className={input} value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="opcional" /></label>
                </div>
              </>
            ) : (
              <textarea className={`${input} h-32 font-mono`} placeholder={`Um jogo por linha (${rules.ticket_size} dezenas)`} value={text} onChange={(e) => setText(e.target.value)} aria-label="Jogos" />
            )}
            <div className="grid grid-cols-2 gap-2">
              <label className="text-xs text-slate-400">Simulações
                <select className={input} value={sims} onChange={(e) => setSims(e.target.value)}>{[1000, 10000, 100000, 500000, 1000000].map((v) => <option key={v} value={v}>{fmt.int(v)}</option>)}</select>
              </label>
              <label className="text-xs text-slate-400">Seed<input className={input} type="number" min={0} value={seed} onChange={(e) => setSeed(e.target.value)} /></label>
            </div>
            <button className={`${btn} w-full`} onClick={run} disabled={busy}>{busy ? "Simulando…" : "Executar simulação"}</button>
            {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
          </div>
        </Card>
        <div className="space-y-5">
          {res && (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <div className="card p-3"><div className="text-xs text-slate-400">P(algum prêmio), simulado</div><div className="tnum mt-1 font-semibold text-white">{fmt.pct(res.p_any_prize.estimate, 3)}</div><div className="tnum text-[11px] text-slate-500">IC95 {fmt.pct(res.p_any_prize.ci95[0], 3)}–{fmt.pct(res.p_any_prize.ci95[1], 3)}</div></div>
                <div className="card p-3"><div className="text-xs text-slate-400">P(algum prêmio), exata</div><div className="tnum mt-1 font-semibold text-gold-soft">{res.exact_reference ? fmt.pct(res.exact_reference.p_any_prize.value, 3) : "—"}</div></div>
                <div className="card p-3"><div className="text-xs text-slate-400">Prêmios por sorteio</div><div className="tnum mt-1 font-semibold text-white">{fmt.num(res.prizes_per_draw.mean, 3)} ± {fmt.num(res.prizes_per_draw.sd, 3)}</div></div>
                <div className="card p-3"><div className="text-xs text-slate-400">Custo por concurso</div><div className="tnum mt-1 font-semibold text-white">{fmt.brl(res.cost_per_draw)}</div></div>
              </div>
              <Card title={`Distribuição do melhor acerto da carteira · ${fmt.int(res.simulations)} sorteios simulados`}>
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={hist}><CartesianGrid stroke="rgba(148,163,184,.08)" vertical={false} /><XAxis dataKey="k" {...axis} /><YAxis {...axis} />
                    <Tooltip {...chartTooltip} formatter={(v) => fmt.pct(Number(v), 3)} /><Bar dataKey="p" name="Frequência" fill="#10b981" radius={[4, 4, 0, 0]} /></BarChart>
                </ResponsiveContainer>
              </Card>
              {res.random_portfolios && (
                <Card title="Comparação com estratégia aleatória (mesmo número de jogos)">
                  <p className="text-sm text-slate-300">P(algum prêmio) exata de {res.random_portfolios.count} carteiras aleatórias: média {fmt.pct(res.random_portfolios.p_any_prize_mean, 3)} (mín {fmt.pct(res.random_portfolios.p_any_prize_min, 3)}, máx {fmt.pct(res.random_portfolios.p_any_prize_max, 3)}).</p>
                  <p className="mt-2 text-xs text-slate-400">{res.random_portfolios.method} O número esperado de prêmios por faixa é idêntico para qualquer carteira do mesmo tamanho; muda apenas como eles se distribuem.</p>
                </Card>
              )}
              <p className="text-xs text-slate-500">{res.note} Seed {res.seed}.</p>
            </>
          )}
        </div>
      </div>
    </>
  );
}
