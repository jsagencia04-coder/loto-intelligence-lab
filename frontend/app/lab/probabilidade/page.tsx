"use client";

import { useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { parseGames } from "@/components/lab/games";
import { btn, Card, ErrorBox, input, Loading, PageTitle } from "@/components/lab/ui";
import { api, fmt, type Prob } from "@/lib/api";

type Fixed = { available: boolean; rule_version?: string; expected_fixed_prizes?: number; fixed_return_ratio?: number; note?: string; reason?: string };
type Bet = { picked: number; formula?: string; simple_combinations: number; cost: string; fixed_prizes: Fixed; tiers: { hits: number; label: string; probability: Prob }[]; jackpot: Prob; any_prize: Prob };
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
                <thead className="text-left text-xs text-slate-400"><tr><th className="py-2 pr-3">Dezenas</th><th className="pr-3">Combinações</th><th className="pr-3">Custo</th>{t.data.bets[0].tiers.map((x) => <th key={x.hits} className="pr-3">{x.hits} acertos</th>)}<th className="pr-3">Qualquer prêmio</th><th>Retorno fixo esperado*</th></tr></thead>
                <tbody className="tnum">
                  {t.data.bets.map((r) => (
                    <tr key={r.picked} className="border-t border-white/5">
                      <td className="py-2 pr-3 font-semibold text-white">{r.picked}</td>
                      <td className="pr-3">{fmt.int(r.simple_combinations)}</td>
                      <td className="pr-3">{fmt.brl(r.cost)}</td>
                      {r.tiers.map((x) => <td key={x.hits} className="pr-3 text-slate-300">{fmt.oneIn(x.probability)}</td>)}
                      <td className="pr-3 text-emerald-300">{fmt.oneIn(r.any_prize)}</td>
                      <td className="text-gold-soft">{r.fixed_prizes.available ? `${fmt.brl(r.fixed_prizes.expected_fixed_prizes!)} (${fmt.pct(r.fixed_prizes.fixed_return_ratio!, 1)})` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 font-mono text-xs text-emerald-300">{t.data.bets[0].formula}</p>
            <p className="mt-1 text-xs text-slate-400">* Valor esperado exato considerando apenas os prêmios fixos da regra vigente. {t.data.bets[0].fixed_prizes.note || t.data.bets[0].fixed_prizes.reason || ""}</p>
            <p className="mt-2 text-xs text-slate-400">
              Tabela de preços <strong className="text-slate-200">{t.data.price_table.version}</strong> · {fmt.brl(t.data.price_table.price_per_combination)} por combinação · vigência desde {t.data.price_table.valid_from} · verificada em {t.data.price_table.verified_on}. Fonte: {t.data.price_table.source} {t.data.price_table.notes}
            </p>
          </Card>
          <RulesTable />
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Orçamento × cobertura combinatória">
              <label className="text-xs text-slate-400">Orçamento (R$)
                <input className={`${input} mt-1`} inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value.replace(",", "."))} />
              </label>
              {b.error && <div className="mt-3"><ErrorBox error={b.error} /></div>}
              {b.data && (
                <>
                  <table className="mt-4 w-full text-sm">
                    <thead className="text-left text-xs text-slate-400"><tr><th className="py-2">Formato</th><th>Apostas</th><th>Custo</th><th>Combinações</th><th>Teto p/ prêmio máximo</th></tr></thead>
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
  const { lottery, rules } = useLab();
  const [text, setText] = useState("");
  const [res, setRes] = useState<Portfolio | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function run() {
    const { games, errors } = parseGames(text, rules.ticket_size, rules.universe, rules.zero_as);
    if (errors.length || !games.length) return setErr(errors.join("; ") || "Informe ao menos um jogo.");
    setErr(null); setBusy(true);
    try { setRes(await api<Portfolio>("/probability/portfolio", { method: "POST", json: { lottery, games } })); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); }
  }
  if (!rules.enumerable)
    return (
      <Card title="Probabilidade de uma carteira">
        <p className="text-sm text-slate-300">
          Na {rules.name} existem {fmt.int(rules.total_combinations)} resultados possíveis; enumerar todos não é viável. Avalie a carteira pelo simulador Monte Carlo, que estima as chances com intervalo de confiança.
        </p>
        <a href="/lab/simulador" className="mt-3 inline-block text-sm text-emerald-400 underline">Abrir o simulador</a>
      </Card>
    );
  return (
    <Card title="Probabilidade exata de uma carteira">
      <textarea className={`${input} h-28 font-mono`} placeholder={`Um jogo por linha, ${rules.ticket_size} dezenas:\n${Array.from({ length: rules.ticket_size }, (_, i) => fmt.dz(i + 1)).join(" ")}`} value={text} onChange={(e) => setText(e.target.value)} aria-label="Jogos da carteira" />
      <button className={`${btn} mt-3`} onClick={run} disabled={busy}>{busy ? `Enumerando ${fmt.int(rules.total_combinations)} resultados…` : "Calcular"}</button>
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

type RV = { version: string; contest_type_label: string; valid_from: string; valid_to: string | null; from_contest: number | null; to_contest: number | null;
  price_per_combination: string; fixed_prizes: Record<string, string>; distribution: Record<string, string>; rollover: string; source: string;
  consulted_on: string; confidence: string; notes: string; stored_in_db: boolean };

function RulesTable() {
  const { lottery } = useLab();
  const r = useApi<{ versions: RV[]; non_retroactive: string }>(`/rules/${lottery}`);
  if (!r.data) return null;
  return (
    <Card title="Tabela versionada de regras">
      <div className="space-y-3">
        {r.data.versions.map((v) => (
          <details key={v.version} className="rounded-xl border border-white/10 bg-navy-950/40 p-3">
            <summary className="flex cursor-pointer flex-wrap items-center gap-x-4 gap-y-1 text-sm">
              <strong className="text-white">{v.contest_type_label}</strong>
              <span className="text-slate-400">{v.valid_from} → {v.valid_to ?? "vigente"} · concursos {v.from_contest ?? "?"}–{v.to_contest ?? "…"}</span>
              <span className="tnum text-slate-300">{fmt.brl(v.price_per_combination)}{Object.entries(v.fixed_prizes).map(([k, x]) => ` · ${k}: ${fmt.brl(x)}`).join("")}</span>
            </summary>
            <dl className="mt-3 grid gap-2 text-xs md:grid-cols-2">
              <div><dt className="text-slate-500">Distribuição (faixas variáveis)</dt><dd className="text-slate-300">{Object.entries(v.distribution).map(([k, d]) => `${k}: ${d}`).join(" · ")}</dd></div>
              <div><dt className="text-slate-500">Acúmulo</dt><dd className="text-slate-300">{v.rollover}</dd></div>
              <div className="md:col-span-2"><dt className="text-slate-500">Fonte · consultada em {v.consulted_on} · {v.confidence.replaceAll("_", " ")}</dt><dd className="text-slate-300">{v.source}</dd></div>
              {v.notes && <div className="md:col-span-2 text-amber-200/90">{v.notes}</div>}
              <div className="font-mono text-slate-500">{v.version} {v.stored_in_db ? "· gravada no banco" : "· não sincronizada"}</div>
            </dl>
          </details>
        ))}
      </div>
      <p className="mt-3 text-xs text-slate-400">{r.data.non_retroactive}</p>
    </Card>
  );
}
