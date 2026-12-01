"use client";

import Link from "next/link";
import { useState } from "react";
import { useLab } from "@/components/lab/context";
import { gamesToText } from "@/components/lab/games";
import { Badge, Ball, btn, btnGhost, Card, input, PageTitle } from "@/components/lab/ui";
import { api, fmt, type Prob } from "@/lib/api";

type Gen = {
  mode: string; seed: number; games: number[][]; filtered_universe: number; filtered_fraction: number; warning: string;
  solver: { engine: string; status: string; objective: string; max_overlap: number; wall_time_s: number } | null;
  diversity: { max_overlap: number | null; mean_overlap: number | null };
  exact: { p_any_prize: Prob; p_at_least: Record<string, Prob>; cost: string; limitations: string } | null;
  exact_unavailable?: string;
};

const MODES = [
  ["random", "Aleatório", "Geração uniforme de combinações válidas."],
  ["configurable", "Configurável", "Você define os filtros; a amostragem é uniforme dentro deles."],
  ["optimized", "Otimizado", "OR-Tools CP-SAT minimiza a sobreposição entre jogos sob os filtros."],
] as const;

type Range = [string, string];

export default function Generator() {
  const { lottery, rules, user } = useLab();
  const half = Math.round(rules.ticket_size / 2);
  const avgSum = Math.round((rules.ticket_size * (rules.universe + 1)) / 2);
  const cost = (n: number) => (rules.price ? Number(rules.price) * n : null);
  const [mode, setMode] = useState<string>("random");
  const [games, setGames] = useState("10");
  const [budget, setBudget] = useState("");
  const [seed, setSeed] = useState("");
  const [odd, setOdd] = useState<Range>(["", ""]);
  const [primes, setPrimes] = useState<Range>(["", ""]);
  const [sum, setSum] = useState<Range>(["", ""]);
  const [maxCons, setMaxCons] = useState("");
  const [include, setInclude] = useState<number[]>([]);
  const [exclude, setExclude] = useState<number[]>([]);
  const [res, setRes] = useState<Gen | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);

  const rng = (r: Range) => (r[0] && r[1] ? [Number(r[0]), Number(r[1])] : null);
  const cycle = (n: number) => {
    if (include.includes(n)) { setInclude(include.filter((x) => x !== n)); setExclude([...exclude, n]); }
    else if (exclude.includes(n)) setExclude(exclude.filter((x) => x !== n));
    else setInclude([...include, n]);
  };

  async function run() {
    setBusy(true); setErr(null); setSaved(null);
    const filters = mode === "random" ? undefined : {
      odd: rng(odd), primes: rng(primes), sum: rng(sum), max_consecutive: maxCons ? Number(maxCons) : null, include, exclude,
    };
    try {
      setRes(await api<Gen>("/generator", { method: "POST", json: {
        lottery, mode, games: Number(games), filters, budget: budget ? Number(budget) : null, seed: seed ? Number(seed) : null, time_limit_s: 10,
      } }));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  async function register(pub: boolean) {
    if (!res) return;
    try {
      const r = await api<{ id: string; hash: string; reference_contest: number }>("/audit/records", { method: "POST", json: {
        lottery, algorithm: `generator:${res.mode}`, parameters: { seed: res.seed, filters: mode === "random" ? null : { odd, primes, sum, maxCons, include, exclude } },
        games: res.games, is_public: pub,
      } });
      setSaved(`Registrado para o concurso ${r.reference_contest}. Hash ${r.hash.slice(0, 16)}…`);
    } catch (e) { setErr((e as Error).message); }
  }

  return (
    <>
      <PageTitle title="Gerador de jogos" subtitle="Filtros mudam quais combinações você escolhe, não a chance de cada uma. A cobertura e as limitações aparecem junto do resultado." />
      <div className="grid gap-5 lg:grid-cols-[380px_1fr]">
        <Card title="Configuração">
          <div className="space-y-4">
            <fieldset className="space-y-2"><legend className="mb-1 text-xs text-slate-400">Modo</legend>
              {MODES.map(([id, l, d]) => (
                <label key={id} className={`block cursor-pointer rounded-xl border p-3 ${mode === id ? "border-emerald-500 bg-emerald-500/5" : "border-white/10"}`}>
                  <input type="radio" name="mode" className="sr-only" checked={mode === id} onChange={() => setMode(id)} />
                  <span className="text-sm font-semibold text-white">{l}</span><span className="block text-xs text-slate-400">{d}</span>
                </label>
              ))}
            </fieldset>
            <div className="grid grid-cols-3 gap-2">
              <label className="text-xs text-slate-400">Jogos<input className={input} type="number" min={1} max={200} value={games} onChange={(e) => setGames(e.target.value)} /></label>
              <label className="text-xs text-slate-400">Orçamento R$<input className={input} inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="opcional" /></label>
              <label className="text-xs text-slate-400">Seed<input className={input} type="number" min={0} value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="auto" /></label>
            </div>
            {mode !== "random" && (
              <>
                {([["Ímpares", odd, setOdd, String(Math.max(0, half - 1)), String(half + 1)], ["Primos", primes, setPrimes, "", ""], ["Soma", sum, setSum, String(Math.round(avgSum * 0.85)), String(Math.round(avgSum * 1.15))]] as const).map(([l, v, set, a, b]) => (
                  <div key={l} className="grid grid-cols-[90px_1fr_1fr] items-center gap-2 text-xs text-slate-400">
                    {l}
                    <input className={input} type="number" aria-label={`${l} mínimo`} placeholder={a ? `mín ${a}` : "mín"} value={v[0]} onChange={(e) => set([e.target.value, v[1]])} />
                    <input className={input} type="number" aria-label={`${l} máximo`} placeholder={b ? `máx ${b}` : "máx"} value={v[1]} onChange={(e) => set([v[0], e.target.value])} />
                  </div>
                ))}
                <label className="grid grid-cols-[90px_1fr] items-center gap-2 text-xs text-slate-400">Sequência máx.<input className={input} type="number" min={1} max={rules.ticket_size} value={maxCons} onChange={(e) => setMaxCons(e.target.value)} placeholder="ex.: 5" /></label>
                <div>
                  <p className="mb-2 text-xs text-slate-400">Toque: 1× fixa (verde) · 2× exclui (vermelho) · 3× limpa</p>
                  <div className={`grid gap-1.5 ${rules.universe > 31 ? "grid-cols-10" : rules.universe === 31 ? "grid-cols-7" : "grid-cols-5"}`}>
                    {Array.from({ length: rules.universe }, (_, i) => i + 1).map((n) => (
                      <button key={n} onClick={() => cycle(n)} className={`tnum rounded-lg ${rules.universe > 31 ? "h-7 text-[11px]" : "h-9 text-sm"} ${include.includes(n) ? "bg-emerald-500 font-semibold text-navy-950" : exclude.includes(n) ? "bg-rose-500/70 text-white line-through" : "border border-white/10 text-slate-300"}`}>
                        {fmt.dz(n)}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}
            <button className={`${btn} w-full`} disabled={busy} onClick={run}>{busy ? (mode === "optimized" ? "Otimizando (até 10 s)…" : "Gerando…") : "Gerar carteira"}</button>
            {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
          </div>
        </Card>
        <div className="space-y-5">
          {!res && <Card><p className="text-sm text-slate-400">Configure e gere uma carteira de {rules.name} ({rules.ticket_size} dezenas por jogo).{rules.enumerable ? ` O resultado inclui o cálculo exato de cobertura sobre todos os ${fmt.int(rules.total_combinations)} resultados possíveis.` : " Para avaliar a carteira, use o simulador Monte Carlo."}</p></Card>}
          {res && (
            <>
              <div role="note" className="rounded-xl border border-amber-400/30 bg-amber-400/5 p-4 text-sm text-amber-100">{res.warning}</div>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Stat l="Jogos" v={String(res.games.length)} />
                <Stat l="Custo" v={res.exact ? fmt.brl(res.exact.cost) : cost(res.games.length) != null ? fmt.brl(cost(res.games.length)!) : "—"} />
                <Stat l="Algum prêmio" v={res.exact ? fmt.oneIn(res.exact.p_any_prize) : "ver simulador"} />
                <Stat l="Maior sobreposição" v={res.diversity.max_overlap != null ? `${res.diversity.max_overlap} dezenas` : "—"} />
              </div>
              {res.solver && <p className="text-xs text-slate-400">{res.solver.engine} · {res.solver.status} · {res.solver.objective} · {fmt.num(res.solver.wall_time_s, 2)} s</p>}
              <Card title={`Jogos gerados · seed ${res.seed}`} actions={<button className={btnGhost} onClick={() => navigator.clipboard.writeText(gamesToText(res.games))}>Copiar</button>}>
                <ol className="space-y-2">{res.games.map((g, i) => (
                  <li key={i} className="flex items-center gap-3"><span className="tnum w-6 text-xs text-slate-500">{i + 1}</span><span className="flex flex-wrap gap-1">{g.map((n) => <Ball key={n} n={n} small />)}</span></li>
                ))}</ol>
              </Card>
              {res.exact ? (
                <Card title="Cobertura exata">
                  <ul className="tnum grid gap-2 text-sm sm:grid-cols-2">
                    {Object.entries(res.exact.p_at_least).map(([k, p]) => <li key={k} className="rounded-lg bg-navy-950/60 p-2">≥ {k} acertos em algum jogo: <strong className="text-white">{fmt.oneIn(p)}</strong></li>)}
                  </ul>
                  <p className="mt-3 text-xs text-slate-400">{res.exact.limitations}</p>
                </Card>
              ) : (
                <Card title="Cobertura">
                  <p className="text-sm text-slate-300">{res.exact_unavailable}</p>
                  <Link href="/lab/simulador" className="mt-2 inline-block text-sm text-emerald-400 underline">Abrir o simulador</Link>
                </Card>
              )}
              <Card title="Pré-registrar na auditoria">
                {user ? (
                  <div className="flex flex-wrap gap-2">
                    <button className={btn} onClick={() => register(true)}>Registrar publicamente</button>
                    <button className={btnGhost} onClick={() => register(false)}>Registrar privado</button>
                  </div>
                ) : <p className="text-sm text-slate-400"><Link href="/lab/entrar" className="text-emerald-400 underline">Entre</Link> para registrar esta carteira antes do sorteio.</p>}
                {saved && <p className="mt-3 text-sm text-emerald-300">{saved}</p>}
                <p className="mt-2 text-xs text-slate-500">O registro recebe hash SHA-256 encadeado e não pode ser alterado depois.</p>
              </Card>
              <Badge tone="slate">Jogos gerados pelo sistema; não são previsões</Badge>
            </>
          )}
        </div>
      </div>
    </>
  );
}

function Stat({ l, v }: { l: string; v: string }) {
  return <div className="card p-3"><div className="text-xs text-slate-400">{l}</div><div className="tnum mt-1 font-semibold text-white">{v}</div></div>;
}
