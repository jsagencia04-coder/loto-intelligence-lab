"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { qs, useApi, useLab } from "@/components/lab/context";
import { brl, dt, StatusBadge } from "@/components/lab/status";
import { Badge, Ball, btn, btnGhost, Card, ErrorBox, input, Loading, NumberGrid, PageTitle, RequireUser } from "@/components/lab/ui";
import { api, fmt } from "@/lib/api";

type Check = {
  contest: number; draw_numbers: number[]; draw_status: string; draw_status_label: string; preliminary: boolean; hits: number;
  matched: number[]; unmatched: number[]; combos_by_tier: Record<string, number>; reason: string; checked_at: string;
  estimate: { kind: string; total: number; complete: boolean; note: string; second_draw?: { numbers: number[]; hits: number; matched: number[] }; lines: { hits: number; combinations: number; unit_value: number | null; origin: string; subtotal: number | null }[] } | null;
};
type Game = {
  id: string; reference_contest: number; numbers: number[]; picked: number; created_at: string; record_type: string; record_type_label: string;
  method: string; strategy_record_id: string | null; algorithm_version: string | null; label: string | null; check_status: string; check: Check | null;
};
type Resp = { items: Game[]; by_contest: { contest: number; records: number; checked: number; best: number | null; distribution: Record<string, number>; preliminary: boolean }[]; next_contest: number };
type Rec = { id: string; version: number; algorithm: string; reference_contest: number; games: number[][]; created_at: string };

function NewGame({ next, onDone }: { next: number; onDone: () => void }) {
  const { lottery, rules } = useLab();
  const [sel, setSel] = useState<number[]>([]);
  const [contest, setContest] = useState("");
  const [type, setType] = useState<"simulacao" | "aposta_informada">("simulacao");
  const [label, setLabel] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const toggle = (n: number) => setSel((s) => (s.includes(n) ? s.filter((x) => x !== n) : s.length < rules.max_pick ? [...s, n].sort((a, b) => a - b) : s));
  const save = async () => {
    setBusy(true); setErr(null);
    try {
      await api("/my-games", { method: "POST", json: { lottery, numbers: sel, record_type: type, reference_contest: contest ? Number(contest) : null, label: label || null, method: "manual" } });
      setSel([]); setLabel(""); onDone();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <Card title="Cadastrar combinação">
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <p className="text-xs text-slate-400">
            {rules.name}: {rules.min_pick === rules.max_pick ? `escolha ${rules.min_pick} dezenas` : `escolha de ${rules.min_pick} a ${rules.max_pick} dezenas`} ({sel.length} marcadas)
          </p>
          <NumberGrid universe={rules.universe} selected={sel} onToggle={toggle} />
          {sel.length > 0 && <button type="button" className="mt-2 text-xs text-slate-400 hover:underline" onClick={() => setSel([])}>Limpar seleção</button>}
        </div>
        <div className="space-y-3">
          <fieldset>
            <legend className="text-xs text-slate-400">Tipo de registro</legend>
            <label className="mt-1 flex items-start gap-2 text-sm text-slate-200"><input type="radio" checked={type === "simulacao"} onChange={() => setType("simulacao")} className="mt-1" />
              <span>Simulação<span className="block text-xs text-slate-500">Combinação para estudo; não representa aposta feita.</span></span></label>
            <label className="mt-2 flex items-start gap-2 text-sm text-slate-200"><input type="radio" checked={type === "aposta_informada"} onChange={() => setType("aposta_informada")} className="mt-1" />
              <span>Aposta informada por mim<span className="block text-xs text-slate-500">Você declara que registrou esta aposta na CAIXA; o sistema apenas confere.</span></span></label>
          </fieldset>
          <label className="block text-xs text-slate-400">Concurso de referência (padrão: próximo, {next})
            <input className={`${input} mt-1`} inputMode="numeric" placeholder={String(next)} value={contest} onChange={(e) => setContest(e.target.value.replace(/\D/g, ""))} />
          </label>
          <label className="block text-xs text-slate-400">Identificação (opcional)
            <input className={`${input} mt-1`} maxLength={120} value={label} onChange={(e) => setLabel(e.target.value)} />
          </label>
          <button className={btn} disabled={busy || sel.length < rules.min_pick} onClick={save}>{busy ? "Salvando…" : "Salvar em Meus jogos"}</button>
          {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
          <p className="text-xs text-slate-500">Depois de salvo, o registro original (dezenas e concurso) não pode ser alterado.</p>
        </div>
      </div>
    </Card>
  );
}

function FromAudit({ onDone }: { onDone: () => void }) {
  const recs = useApi<Rec[]>("/audit/records");
  const [msg, setMsg] = useState<string | null>(null);
  const add = async (id: string) => {
    try {
      const r = await api<{ created: number; skipped_existing: number }>(`/my-games/from-record/${id}`, { method: "POST", json: { record_type: "simulacao" } });
      setMsg(`${r.created} combinação(ões) adicionada(s) como simulação${r.skipped_existing ? `; ${r.skipped_existing} já existiam` : ""}.`);
      onDone();
    } catch (e) { setMsg((e as Error).message); }
  };
  if (!recs.data?.length) return null;
  return (
    <Card title="Combinações geradas e pré-registradas na auditoria">
      <p className="mb-3 text-xs text-slate-400">Adicionar um registro de auditoria a Meus jogos cria simulações vinculadas à estratégia. Gerar uma combinação não significa que ela foi apostada.</p>
      <ul className="space-y-2 text-sm">
        {recs.data.slice(0, 10).map((r) => (
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/5 p-2">
            <span className="text-slate-300">{r.algorithm} v{r.version} · concurso {r.reference_contest} · {r.games.length} jogo(s) · {dt(r.created_at)}</span>
            <button className={btnGhost} onClick={() => add(r.id)}>Adicionar a Meus jogos</button>
          </li>
        ))}
      </ul>
      {msg && <p className="mt-2 text-sm text-emerald-300">{msg}</p>}
    </Card>
  );
}

function GameRow({ g, onDelete }: { g: Game; onDelete: (id: string) => void }) {
  const { rules } = useLab();
  const c = g.check;
  const second = c?.estimate?.second_draw;
  const hit = new Set(c?.matched ?? []);
  const tiers = c ? Object.entries(c.combos_by_tier).filter(([, v]) => v > 0).sort((a, b) => Number(b[0]) - Number(a[0])) : [];
  return (
    <li className="rounded-xl border border-white/10 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={g.record_type === "simulacao" ? "slate" : "gold"}>{g.record_type === "simulacao" ? "SIMULAÇÃO" : "APOSTA INFORMADA"}</Badge>
        {c ? <Badge tone={c.preliminary ? "amber" : "emerald"}>{c.preliminary ? "CONFERÊNCIA PRELIMINAR" : "CONFERIDO"}</Badge> : <Badge tone="slate">AGUARDANDO RESULTADO</Badge>}
        <span className="text-xs text-slate-500">{g.label ? `${g.label} · ` : ""}{g.method}{g.algorithm_version ? ` · ${g.algorithm_version}` : ""} · criado em {dt(g.created_at)} · {g.id.slice(0, 8)}</span>
        {!c && <button className="ml-auto text-xs text-rose-300 hover:underline" onClick={() => onDelete(g.id)}>Excluir</button>}
      </div>
      <div className="mt-3 flex flex-wrap gap-1">{g.numbers.map((n) => <Ball key={n} n={n} small active={!c || hit.has(n)} />)}</div>
      {c && (
        <div className="mt-3 text-sm text-slate-300">
          <p><strong className="text-white">{c.hits} acertos</strong> em {g.picked} dezenas marcadas · resultado <StatusBadge status={c.draw_status} /></p>
          {rules.bet_model === "combinatorial" && g.picked > rules.drawn && tiers.length > 0 && (
            <p className="mt-1 text-xs text-slate-400">Combinações de {rules.drawn} dezenas premiadas por faixa: {tiers.map(([k, v]) => `${k} acertos: ${fmt.int(v)}`).join(" · ")}</p>
          )}
          {second && (
            <p className="mt-1 text-xs text-slate-300">2º sorteio ({second.numbers.map(fmt.dz).join(" ")}): <strong className="text-white">{second.hits} acertos</strong></p>
          )}
          {c.estimate && (
            <div className="mt-2 rounded-lg border border-white/10 bg-navy-950/50 p-2 text-xs">
              <p className="font-semibold text-amber-200">ESTIMATIVA{c.estimate.complete ? "" : " (incompleta)"}: {brl(c.estimate.total)}</p>
              <ul className="mt-1 text-slate-400">{c.estimate.lines.map((l) => <li key={l.hits}>{l.hits} acertos × {l.combinations}: {l.unit_value == null ? "valor indisponível" : brl(l.unit_value)} — {l.origin}</li>)}</ul>
              <p className="mt-1 text-slate-500">{c.estimate.note}</p>
            </div>
          )}
          {c.preliminary && <p className="mt-1 text-xs text-amber-200/80">Resultado de fonte independente (não oficial): confira também o resultado no canal oficial da CAIXA.</p>}
        </div>
      )}
    </li>
  );
}

function MyGames() {
  const { lottery } = useLab();
  const sp = useSearchParams();
  const [contest, setContest] = useState(sp.get("concurso") ?? "");
  const [type, setType] = useState("");
  const r = useApi<Resp>(`/my-games${qs({ lottery, contest, record_type: type })}`);
  const del = async (id: string) => { await api(`/my-games/${id}`, { method: "DELETE" }); r.reload(); };
  return (
    <>
      <PageTitle title="Meus jogos" subtitle="Combinações geradas ou cadastradas, com conferência automática quando o resultado é recebido. Nada aqui é previsão." />
      <div className="space-y-5">
        <NewGame next={r.data?.next_contest ?? 1} onDone={r.reload} />
        <FromAudit onDone={r.reload} />
        <Card title="Registros">
          <div className="mb-4 flex flex-wrap gap-2">
            <input className={`${input} w-40`} placeholder="Concurso" inputMode="numeric" value={contest} onChange={(e) => setContest(e.target.value.replace(/\D/g, ""))} />
            <select className={`${input} w-56`} value={type} onChange={(e) => setType(e.target.value)}>
              <option value="">Todos os tipos</option><option value="simulacao">Simulações</option><option value="aposta_informada">Apostas informadas</option>
            </select>
          </div>
          {r.loading && <Loading label="Carregando…" />}
          {r.error && <ErrorBox error={r.error} />}
          {r.data && r.data.items.length === 0 && <p className="text-sm text-slate-400">Nenhum registro ainda.</p>}
          {r.data && r.data.by_contest.length > 0 && (
            <div className="mb-4 overflow-x-auto">
              <table className="tnum w-full text-sm">
                <thead className="text-left text-xs text-slate-400"><tr><th className="py-1 pr-4">Concurso</th><th className="pr-4">Registros</th><th className="pr-4">Conferidos</th><th className="pr-4">Melhor</th><th>Distribuição de acertos</th></tr></thead>
                <tbody>{r.data.by_contest.map((b) => (
                  <tr key={b.contest} className="border-t border-white/5">
                    <td className="py-1.5 pr-4"><Link className="text-emerald-400 hover:underline" href={`/lab/resultados?concurso=${b.contest}`}>{b.contest}</Link></td>
                    <td className="pr-4">{b.records}</td><td className="pr-4">{b.checked}{b.preliminary ? " (preliminar)" : ""}</td>
                    <td className="pr-4">{b.best ?? "—"}</td>
                    <td className="text-xs text-slate-400">{Object.entries(b.distribution).sort((a, c) => Number(c[0]) - Number(a[0])).map(([k, v]) => `${k}: ${v}`).join(" · ") || "—"}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
          <ul className="space-y-3">{r.data?.items.map((g) => <GameRow key={g.id} g={g} onDelete={del} />)}</ul>
        </Card>
        <p className="text-xs text-slate-500">Valores estimados são ilustrativos e não representam prêmio recebido. Prêmios são conferidos e pagos exclusivamente pela CAIXA.</p>
      </div>
    </>
  );
}

export default function Page() {
  return <RequireUser><Suspense fallback={<Loading label="Carregando…" />}><MyGames /></Suspense></RequireUser>;
}
