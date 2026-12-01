"use client";

import { withBands } from "@/lib/site";
import { useState } from "react";
import { useLab } from "@/components/lab/context";
import { Badge, btn, Card, input, PageTitle, RequireUser } from "@/components/lab/ui";
import { api, fmt } from "@/lib/api";

type Step = { step: string; detail: unknown };
type Res = { classification: string; classification_label: string; reason: string; p_adj: number | null; steps: Step[]; disclaimer: string };

const BASE_FEATURES: Record<string, string> = {
  odd_count: "Quantidade de ímpares", prime_count: "Quantidade de primos", sum: "Soma", max_consecutive: "Maior sequência",
  consecutive_pairs: "Pares consecutivos", range_1: "Faixa 01–05", range_2: "Faixa 06–10", range_3: "Faixa 11–15", range_4: "Faixa 16–20", range_5: "Faixa 21–25",
};
const TONE: Record<string, "emerald" | "amber" | "slate" | "gold"> = { confirmed: "emerald", exploratory: "amber", inconclusive: "slate", no_evidence: "slate" };

export default function Hypotheses() {
  return (
    <>
      <PageTitle title="Laboratório de hipóteses" subtitle="Hipótese → variáveis → amostra → teste → correção → validação temporal → comparação com o acaso → classificação." />
      <RequireUser><Lab /></RequireUser>
    </>
  );
}

function Lab() {
  const { lottery, rules } = useLab();
  const FEATURES = withBands(BASE_FEATURES, rules.universe);
  const [type, setType] = useState("feature_value_rate");
  const [feature, setFeature] = useState("odd_count");
  const [value, setValue] = useState("8");
  const [number, setNumber] = useState("13");
  const [statement, setStatement] = useState("Quero verificar se concursos com 8 ímpares ocorrem com frequência diferente do esperado.");
  const [train, setTrain] = useState("0.7");
  const [family, setFamily] = useState("1");
  const [res, setRes] = useState<Res | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true); setErr(null);
    try {
      setRes(await api<Res>("/hypotheses", { method: "POST", json: {
        lottery, type, statement, train_fraction: Number(train), family_size: Number(family), null_reps: 200,
        ...(type !== "number_frequency" ? { feature } : {}), ...(type === "feature_value_rate" ? { value: Number(value) } : {}),
        ...(type === "number_frequency" ? { number: Number(number) } : {}),
      } }));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[380px_1fr]">
      <Card title="Definir hipótese">
        <div className="space-y-3">
          <label className="block text-xs text-slate-400">Enunciado
            <textarea className={`${input} h-20`} value={statement} onChange={(e) => setStatement(e.target.value)} maxLength={500} />
          </label>
          <label className="block text-xs text-slate-400">Tipo de teste
            <select className={input} value={type} onChange={(e) => setType(e.target.value)}>
              <option value="feature_value_rate">Taxa de um valor de característica</option>
              <option value="feature_distribution">Distribuição de uma característica</option>
              <option value="number_frequency">Frequência de uma dezena</option>
            </select>
          </label>
          {type !== "number_frequency" ? (
            <label className="block text-xs text-slate-400">Característica
              <select className={input} value={feature} onChange={(e) => setFeature(e.target.value)}>{Object.entries(FEATURES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
            </label>
          ) : (
            <label className="block text-xs text-slate-400">Dezena<input className={input} type="number" min={1} max={rules.universe} value={number} onChange={(e) => setNumber(e.target.value)} /></label>
          )}
          {type === "feature_value_rate" && <label className="block text-xs text-slate-400">Valor<input className={input} type="number" value={value} onChange={(e) => setValue(e.target.value)} /></label>}
          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-slate-400">Fração de treino<input className={input} type="number" step="0.05" min={0.3} max={0.9} value={train} onChange={(e) => setTrain(e.target.value)} /></label>
            <label className="text-xs text-slate-400">Hipóteses na família<input className={input} type="number" min={1} value={family} onChange={(e) => setFamily(e.target.value)} /></label>
          </div>
          <p className="text-[11px] text-slate-500">Declare quantas hipóteses você testou nesta investigação. A correção de Bonferroni usa esse número para evitar falsos positivos.</p>
          <button className={`${btn} w-full`} onClick={run} disabled={busy}>{busy ? "Testando (inclui 200 simulações nulas)…" : "Executar teste"}</button>
          {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
        </div>
      </Card>
      <div className="space-y-5">
        {res && (
          <>
            <Card>
              <div className="flex flex-wrap items-center gap-3">
                <Badge tone={TONE[res.classification]}>{res.classification_label.toUpperCase()}</Badge>
                {res.p_adj != null && <span className="tnum text-sm text-slate-400">p ajustado (treino) = {fmt.p(res.p_adj)}</span>}
              </div>
              <p className="mt-3 text-slate-200">{res.reason}</p>
              <p className="mt-3 rounded-lg border border-gold/30 bg-gold/5 p-3 text-sm text-gold-soft">{res.disclaimer}</p>
            </Card>
            <Card title="Protocolo executado">
              <ol className="space-y-3">
                {res.steps.map((s, i) => (
                  <li key={i} className="rounded-xl border border-white/10 bg-navy-950/40 p-3">
                    <p className="text-sm font-semibold text-white"><span className="mr-2 font-mono text-emerald-400">{String(i + 1).padStart(2, "0")}</span>{s.step}</p>
                    <Detail d={s.detail} />
                  </li>
                ))}
              </ol>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}

function Detail({ d }: { d: unknown }) {
  if (d == null) return null;
  if (typeof d !== "object") return <p className="mt-1 text-sm text-slate-300">{String(d)}</p>;
  return (
    <dl className="tnum mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs md:grid-cols-3">
      {Object.entries(d as Record<string, unknown>).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => (
        <div key={k}><dt className="text-slate-500">{k}</dt><dd className="text-slate-200">{typeof v === "number" ? (k.includes("p_") ? fmt.p(v) : fmt.num(v, 4)) : Array.isArray(v) ? v.map((x) => (typeof x === "number" ? fmt.num(x, 4) : String(x))).join(" – ") : String(v)}</dd></div>
      ))}
    </dl>
  );
}
