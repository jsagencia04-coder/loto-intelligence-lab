"use client";

import { useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { parseGames } from "@/components/lab/games";
import { btn, Card, ErrorBox, input, Loading, PageTitle } from "@/components/lab/ui";
import { api, fmt, type Prob } from "@/lib/api";

type Bet = { picked: number; simple_combinations: number; cost: string; tiers: { hits: number; label: string; probability: Prob }[]; jackpot: Prob; any_prize: Prob };
type Table = { total_combinations: number; price_table: { version: string; price_per_combination: string; valid_from: string; source: string; verified_on: string; notes: string }; bets: Bet[] };
type Budget = { budget: string; max_simple_bets: number; options: { picked: number; bets: number; cost: string; simple_combinations: number; jackpot_upper_bound: Prob }[]; note: string };
type Portfolio = { distinct_tickets: number; duplicates_removed: number; p_at_least: Record<string, Prob>; p_any_prize: Prob; expected_prizes_per_tier: Record<string, number>; jackpot_coverage: Prob; cost: string; method: string; limitations: string };

export default function Probability() {
  const { lottery } = useLab();
  const t = useApi<Table>(`/probability/${lottery}/table`);
  const [budget, setBudget] = useState("100");
  const b = useApi<Budget>(budget && Number(budget) > 0 ? `/probability/${lottery}/budget?value=${encodeURIComponent(budget)}` : null);
  return (
    <>
      <PageTitle title="Análise combinatória" subtitle="Probabilidades exatas pela distribuição hipergeométrica: valores calculados, não estimados." />
      {t.loading && <Loading />}
      {t.error && <ErrorBox error={t.error} />}
      {t.data && (
        <div className="space-y-5">
          <Card title={`Apostas de ${t.data.bets[0].picked} a ${t.data.bets.at(-1)!.picked} dezenas · universo ${fmt.int(t.data.total_combinations)}`}>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-slate-400"><tr><th className="py-2 pr-3">Dezenas</th><th className="pr-3">Combinações</th><th className="pr-3">Custo</th>{t.data.bets[0].tiers.map((x) => <th key={x.hits} className="pr-3">{x.hits} acertos</th>)}<th>Qualquer prêmio</th></tr></thead>
                <tbody className="tnum">
                  {t.data.bets.map((r) => (
                    <tr key={r.picked} className="border-t border-white/5">
                      <td className="py-2 pr-3 font-semibold text-white">{r.picked}</td>
                      <td className="pr-3">{fmt.int(r.simple_combinations)}</td>
                      <td className="pr-3">{fmt.brl(r.cost)}</td>
                      {r.tiers.map((x) => <td key={x.hits} className="pr-3 text-slate-300">{fmt.oneIn(x.probability)}</td>)}
                      <td className="text-emerald-300">{fmt.oneIn(r.any_prize)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 font-mono text-xs text-emerald-300">P(X=k) = C(15,k)·C(10,n−k) / C(25,n)</p>
            <p className="mt-2 text-xs text-slate-400">
              Tabela de preços <strong className="text-slate-200">{t.data.price_table.version}</strong> · {fmt.brl(t.data.price_table.price_per_combination)} por combinação · vigência desde {t.data.price_table.valid_from} · verificada em {t.data.price_table.verified_on}. Fonte: {t.data.price_table.source} {t.data.price_table.notes}
            </p>
          </Card>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Orçamento × cobertura combinatória">
              <label className="text-xs text-slate-400">Orçamento (R$)
                <input className={`${input} mt-1`} inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value.replace(",", "."))} />
              </label>
              {b.error && <div className="mt-3"><ErrorBox error={b.error} /></div>}
              {b.data && (
                <>
                  <table className="mt-4 w-full text-sm">
                    <thead className="text-left text-xs text-slate-400"><tr><th className="py-2">Formato</th><th>Apostas</th><th>Custo</th><th>Combinações</th><th>Teto p/ 15</th></tr></thead>
                    <tbody className="tnum">{b.data.options.map((o) => (
                      <tr key={o.picked} className="border-t border-white/5"><td className="py-1.5">{o.picked} dezenas</td><td>{o.bets}</td><td>{fmt.brl(o.cost)}</td><td>{fmt.int(o.simple_combinations)}</td><td>{fmt.oneIn(o.jackpot_upper_bound)}</td></tr>
                    ))}</tbody>
                  </table>
                  <p className="mt-3 text-xs text-slate-400">{b.data.note}</p>
                </>
              )}
            </Card>
            <PortfolioCheck />
          </div>
        </div>
      )}
    </>
  );
}

function PortfolioCheck() {
  const { lottery } = useLab();
  const [text, setText] = useState("");
  const [res, setRes] = useState<Portfolio | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run() {
    const { games, errors } = parseGames(text);
    if (errors.length || !games.length) return setErr(errors.join("; ") || "Informe ao menos um jogo.");
    setErr(null); setBusy(true);
    try { setRes(await api<Portfolio>("/probability/portfolio", { method: "POST", json: { lottery, games } })); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  return (
    <Card title="Probabilidade exata de uma carteira">
      <textarea className={`${input} h-28 font-mono`} placeholder={"Um jogo por linha, 15 dezenas:\n01 02 03 04 05 06 07 08 09 10 11 12 13 14 15"} value={text} onChange={(e) => setText(e.target.value)} aria-label="Jogos da carteira" />
      <button className={`${btn} mt-3`} onClick={run} disabled={busy}>{busy ? "Enumerando 3.268.760 resultados…" : "Calcular"}</button>
      {err && <p role="alert" className="mt-3 text-sm text-rose-300">{err}</p>}
      {res && (
        <div className="mt-4 space-y-2 text-sm">
          <p className="text-slate-300">{res.distinct_tickets} jogos distintos{res.duplicates_removed ? ` (${res.duplicates_removed} duplicados removidos)` : ""} · custo {fmt.brl(res.cost)}</p>
          <ul className="tnum grid grid-cols-2 gap-2">
            {Object.entries(res.p_at_least).map(([k, p]) => <li key={k} className="rounded-lg bg-navy-950/60 p-2">≥ {k} acertos em algum jogo: <strong className="text-white">{fmt.oneIn(p)}</strong></li>)}
          </ul>
          <p className="text-xs text-slate-400">{res.method} {res.limitations}</p>
        </div>
      )}
    </Card>
  );
}
