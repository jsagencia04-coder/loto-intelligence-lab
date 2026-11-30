"use client";

import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { comb, hypergeom, mulberry32, oddDistribution, PRICE, sampleDraw } from "@/lib/math";

const TABS = [
  { id: "freq", label: "Frequência" },
  { id: "dist", label: "Distribuição" },
  { id: "periods", label: "Períodos" },
  { id: "sim", label: "Simulação" },
  { id: "prob", label: "Probabilidades" },
] as const;

const tooltip = { contentStyle: { background: "#0d1c33", border: "1px solid rgba(148,163,184,.2)", borderRadius: 12, color: "#e6edf7" } };

function useExampleDraws(seed: number, n = 400) {
  return useMemo(() => {
    const r = mulberry32(seed);
    return Array.from({ length: n }, () => sampleDraw(r));
  }, [seed, n]);
}

export function Demo() {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("freq");
  const [seed, setSeed] = useState(2026);
  const draws = useExampleDraws(seed);

  return (
    <div className="card p-4 md:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <span className="inline-flex items-center gap-2 rounded-full border border-amber-400/40 bg-amber-400/10 px-3 py-1 text-xs font-semibold tracking-wide text-amber-300">
          DADOS SIMULADOS PARA DEMONSTRAÇÃO — NÃO SÃO RESULTADOS OFICIAIS
        </span>
        <button onClick={() => setSeed((s) => s + 1)} className="rounded-lg border border-white/15 px-3 py-1.5 text-xs text-slate-300 hover:bg-white/5">
          Gerar outro exemplo
        </button>
      </div>
      <div role="tablist" aria-label="Demonstrações" className="mb-5 flex gap-1 overflow-x-auto rounded-xl bg-navy-950/60 p-1">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
            className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm transition ${tab === t.id ? "bg-emerald-500 font-semibold text-navy-950" : "text-slate-300 hover:bg-white/5"}`}>
            {t.label}
          </button>
        ))}
      </div>
      <div className="min-h-[340px]" role="tabpanel">
        {tab === "freq" && <Frequency draws={draws} />}
        {tab === "dist" && <Distribution draws={draws} />}
        {tab === "periods" && <Periods draws={draws} />}
        {tab === "sim" && <Simulation />}
        {tab === "prob" && <Probabilities />}
      </div>
    </div>
  );
}

function Frequency({ draws }: { draws: number[][] }) {
  const data = useMemo(() => {
    const c = Array(26).fill(0);
    draws.forEach((d) => d.forEach((x) => c[x]++));
    return c.slice(1).map((v, i) => ({ dz: String(i + 1).padStart(2, "0"), freq: v / draws.length }));
  }, [draws]);
  return (
    <>
      <p className="mb-3 text-sm text-slate-400">Frequência relativa de cada dezena em {draws.length} sorteios uniformes simulados. A linha esperada é 15/25 = 0,60. Mesmo sem nenhum viés, algumas dezenas sempre parecem "quentes" ou "frias".</p>
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={data}>
          <CartesianGrid stroke="rgba(148,163,184,.1)" vertical={false} />
          <XAxis dataKey="dz" tick={{ fill: "#94a3b8", fontSize: 11 }} interval={0} />
          <YAxis domain={[0.5, 0.7]} tick={{ fill: "#94a3b8", fontSize: 11 }} />
          <Tooltip {...tooltip} formatter={(v) => Number(v).toFixed(3)} />
          <Bar dataKey="freq" name="Frequência" fill="#10b981" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

function Distribution({ draws }: { draws: number[][] }) {
  const data = useMemo(() => {
    const obs: Record<number, number> = {};
    draws.forEach((d) => {
      const k = d.filter((x) => x % 2).length;
      obs[k] = (obs[k] || 0) + 1;
    });
    return oddDistribution().map(({ k, p }) => ({ k: `${k} ímpares`, teorica: p, observada: (obs[k] || 0) / draws.length }));
  }, [draws]);
  return (
    <>
      <p className="mb-3 text-sm text-slate-400">Quantidade de dezenas ímpares por sorteio: frequência observada no exemplo vs. distribuição teórica exata (hipergeométrica: 13 ímpares e 12 pares).</p>
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={data}>
          <CartesianGrid stroke="rgba(148,163,184,.1)" vertical={false} />
          <XAxis dataKey="k" tick={{ fill: "#94a3b8", fontSize: 11 }} />
          <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
          <Tooltip {...tooltip} formatter={(v) => `${(Number(v) * 100).toFixed(2)}%`} />
          <Legend />
          <Bar dataKey="teorica" name="Teórica exata" fill="#c9a227" radius={[4, 4, 0, 0]} />
          <Bar dataKey="observada" name="Observada (exemplo)" fill="#10b981" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

function Periods({ draws }: { draws: number[][] }) {
  const data = useMemo(() => {
    const f = (ds: number[][]) => {
      const c = Array(26).fill(0);
      ds.forEach((d) => d.forEach((x) => c[x]++));
      return c.slice(1).map((v) => v / ds.length);
    };
    const all = f(draws), last = f(draws.slice(-50));
    return all.map((v, i) => ({ dz: String(i + 1).padStart(2, "0"), historico: v, ultimos50: last[i] }));
  }, [draws]);
  return (
    <>
      <p className="mb-3 text-sm text-slate-400">Últimos 50 sorteios vs. todo o exemplo. Em janelas curtas, o desvio-padrão esperado por dezena é ≈ 0,069. Oscilações desse tamanho são acaso, não tendência.</p>
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={data}>
          <CartesianGrid stroke="rgba(148,163,184,.1)" vertical={false} />
          <XAxis dataKey="dz" tick={{ fill: "#94a3b8", fontSize: 11 }} interval={0} />
          <YAxis domain={[0.3, 0.9]} tick={{ fill: "#94a3b8", fontSize: 11 }} />
          <Tooltip {...tooltip} formatter={(v) => Number(v).toFixed(3)} />
          <Legend />
          <Bar dataKey="historico" name="Exemplo completo" fill="#c9a227" />
          <Bar dataKey="ultimos50" name="Últimos 50" fill="#10b981" />
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

function Simulation() {
  const [picked, setPicked] = useState<number[]>([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]);
  const [runs, setRuns] = useState(20000);
  const [res, setRes] = useState<{ k: string; simulada: number; exata: number }[] | null>(null);
  const toggle = (n: number) =>
    setPicked((p) => (p.includes(n) ? p.filter((x) => x !== n) : p.length < 15 ? [...p, n].sort((a, b) => a - b) : p));
  const run = () => {
    const r = mulberry32(Date.now() & 0xffff);
    const s = new Set(picked);
    const h = Array(16).fill(0);
    for (let i = 0; i < runs; i++) h[sampleDraw(r).filter((x) => s.has(x)).length]++;
    setRes([9, 10, 11, 12, 13, 14, 15].map((k) => ({ k: `${k}`, simulada: h[k] / runs, exata: hypergeom(k, 15).value })));
  };
  return (
    <div className="grid gap-5 md:grid-cols-[220px_1fr]">
      <div>
        <p className="mb-2 text-sm text-slate-400">Escolha 15 dezenas ({picked.length}/15)</p>
        <div className="grid grid-cols-5 gap-1.5">
          {Array.from({ length: 25 }, (_, i) => i + 1).map((n) => (
            <button key={n} onClick={() => toggle(n)} aria-pressed={picked.includes(n)}
              className={`tnum h-9 rounded-lg text-sm ${picked.includes(n) ? "bg-emerald-500 font-semibold text-navy-950" : "border border-white/10 text-slate-300 hover:bg-white/5"}`}>
              {String(n).padStart(2, "0")}
            </button>
          ))}
        </div>
        <label className="mt-3 block text-xs text-slate-400">
          Sorteios simulados
          <select value={runs} onChange={(e) => setRuns(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-white/10 bg-navy-950 px-2 py-1.5 text-sm">
            {[5000, 20000, 100000].map((v) => <option key={v} value={v}>{v.toLocaleString("pt-BR")}</option>)}
          </select>
        </label>
        <button disabled={picked.length !== 15} onClick={run} className="mt-3 w-full rounded-lg bg-emerald-500 py-2 text-sm font-semibold text-navy-950 disabled:opacity-40">
          Simular
        </button>
      </div>
      <div>
        <p className="mb-3 text-sm text-slate-400">Distribuição de acertos: Monte Carlo (simulado) vs. probabilidade exata. Qualquer conjunto de 15 dezenas produz a mesma distribuição. Experimente.</p>
        {res ? (
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={res}>
              <CartesianGrid stroke="rgba(148,163,184,.1)" vertical={false} />
              <XAxis dataKey="k" tick={{ fill: "#94a3b8", fontSize: 11 }} label={{ value: "acertos", fill: "#64748b", fontSize: 11, position: "insideBottom", offset: -2 }} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
              <Tooltip {...tooltip} formatter={(v) => `${(Number(v) * 100).toFixed(3)}%`} />
              <Legend />
              <Bar dataKey="exata" name="Exata" fill="#c9a227" />
              <Bar dataKey="simulada" name="Simulada" fill="#10b981" />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="grid h-[260px] place-items-center rounded-xl border border-dashed border-white/10 text-sm text-slate-500">Clique em Simular</div>
        )}
      </div>
    </div>
  );
}

function Probabilities() {
  const [n, setN] = useState(15);
  const combos = comb(n, 15);
  const rows = [15, 14, 13, 12, 11].map((k) => {
    // Se x das n dezenas marcadas forem sorteadas, existe combinação com exatamente k acertos
    // sse k <= x <= n − 15 + k  (C(x,k)·C(n−x,15−k) > 0).
    let p = 0;
    for (let x = k; x <= Math.min(15, n - 15 + k); x++) p += hypergeom(x, n).value;
    return { k, p };
  });
  return (
    <div>
      <label className="mb-4 flex items-center gap-3 text-sm text-slate-300">
        Dezenas marcadas
        <input type="range" min={15} max={20} value={n} onChange={(e) => setN(Number(e.target.value))} className="accent-emerald-500" aria-valuetext={`${n} dezenas`} />
        <span className="tnum font-semibold text-white">{n}</span>
      </label>
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat label="Combinações de 15" value={Number(combos).toLocaleString("pt-BR")} />
        <Stat label="Custo (R$ 3,50 cada)" value={(Number(combos) * PRICE).toLocaleString("pt-BR", { style: "currency", currency: "BRL" })} />
        <Stat label="Universo" value="3.268.760" />
      </div>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-slate-400"><th className="py-2">Faixa</th><th>Probabilidade</th><th>1 em</th></tr></thead>
        <tbody className="tnum">
          {rows.map(({ k, p }) => (
            <tr key={k} className="border-t border-white/5">
              <td className="py-2">{k} acertos</td>
              <td>{(p * 100).toLocaleString("pt-BR", { maximumSignificantDigits: 4 })}%</td>
              <td>{(1 / p).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-xs text-slate-500">Cálculo exato pela distribuição hipergeométrica. Para o prêmio máximo, o custo por combinação é o mesmo em qualquer formato de aposta.</p>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-white/10 bg-navy-950/50 p-3">
      <div className="text-xs text-slate-400">{label}</div>
      <div className="tnum mt-1 text-lg font-semibold text-white">{value}</div>
    </div>
  );
}
