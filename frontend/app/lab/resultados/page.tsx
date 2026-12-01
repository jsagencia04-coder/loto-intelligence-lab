"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { qs, useApi, useLab } from "@/components/lab/context";
import { brDate, brl, dt, STATUS, StatusBadge } from "@/components/lab/status";
import { Badge, Ball, btn, btnGhost, Card, ErrorBox, input, Loading, PageTitle } from "@/components/lab/ui";
import { fmt } from "@/lib/api";

type Prize = { hits: number | null; label?: string; draw?: number; winners: number | null; prize: number | null };
type DrawFull = {
  contest: number; date: string | null; numbers: number[]; draw_order: number[] | null; source: string; source_label: string;
  validation_status: string; validation_label: string; official_source: string | null; official_source_label: string | null;
  official_validated_at: string | null; imported_at: string | null; prizes?: Prize[] | null; prizes_source?: string | null;
  prizes_source_label?: string | null; location?: string | null; last_update?: string | null;
  extra?: { second_draw?: number[]; team?: string; month?: string } | null;
};
type List = { total: number; items: DrawFull[]; by_status: Record<string, { count: number; label: string }> };
const PAGE = 25;

function DrawDetail({ d, title }: { d: DrawFull; title: string }) {
  return (
    <Card title={title} actions={<StatusBadge status={d.validation_status} />}>
      <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
        <p className="tnum text-3xl font-semibold text-white">Concurso {d.contest}</p>
        <p className="text-sm text-slate-300">Sorteio em {brDate(d.date)}{d.location ? ` · ${d.location}` : ""}</p>
      </div>
      <div className="mt-4">
        <p className="text-xs text-slate-400">Dezenas sorteadas (ordem crescente)</p>
        <div className="mt-1 flex flex-wrap gap-1.5">{d.numbers.map((n) => <Ball key={n} n={n} />)}</div>
      </div>
      {d.extra?.second_draw && (
        <div className="mt-3">
          <p className="text-xs text-slate-400">2º sorteio</p>
          <div className="mt-1 flex flex-wrap gap-1.5">{d.extra.second_draw.map((n) => <Ball key={n} n={n} />)}</div>
        </div>
      )}
      {(d.extra?.team || d.extra?.month) && (
        <p className="mt-3 text-sm text-slate-200">{d.extra.team ? `Time do Coração: ${d.extra.team}` : `Mês de Sorte: ${d.extra.month}`}</p>
      )}
      <div className="mt-3">
        <p className="text-xs text-slate-400">Ordem original do sorteio</p>
        {d.draw_order ? <p className="tnum mt-1 text-sm text-slate-200">{d.draw_order.map(fmt.dz).join(" · ")}</p>
          : <p className="mt-1 text-sm text-slate-500">Não informada pela fonte.</p>}
      </div>
      <div className="mt-4 overflow-x-auto">
        <p className="text-xs text-slate-400">Premiação{d.prizes_source_label ? ` (informada por ${d.prizes_source_label})` : ""}</p>
        {d.prizes?.length ? (
          <table className="tnum mt-1 w-full max-w-md text-sm">
            <thead className="text-left text-xs text-slate-500"><tr><th className="py-1">Faixa</th><th>Ganhadores</th><th>Prêmio por ganhador</th></tr></thead>
            <tbody>{d.prizes.map((p, i) => (
              <tr key={i} className="border-t border-white/5"><td className="py-1.5">{p.draw ? `${p.draw}º sorteio · ` : ""}{p.label || `${p.hits} acertos`}</td>
                <td>{p.winners == null ? "—" : fmt.int(p.winners)}</td><td>{brl(p.prize)}</td></tr>
            ))}</tbody>
          </table>
        ) : <p className="mt-1 text-sm text-slate-500">Premiação não disponível para este concurso.</p>}
      </div>
      <dl className="mt-4 grid gap-2 text-xs text-slate-400 sm:grid-cols-2">
        <div>Fonte original: <span className="text-slate-200">{d.source_label}</span></div>
        <div>Validação oficial: <span className="text-slate-200">{d.official_source_label ? `${d.official_source_label} em ${dt(d.official_validated_at)}` : "fonte independente (confira no portal da CAIXA)"}</span></div>
        <div>Gravado em: <span className="text-slate-200">{dt(d.imported_at)}</span></div>
        {d.last_update && <div>Última atualização da base: <span className="text-slate-200">{dt(d.last_update)}</span></div>}
      </dl>
      <p className="mt-3 text-xs text-slate-500">{STATUS[d.validation_status]?.hint}</p>
    </Card>
  );
}

function Results() {
  const { lottery } = useLab();
  const sp = useSearchParams();
  const [contestInput, setContestInput] = useState(sp.get("concurso") ?? "");
  const [selected, setSelected] = useState<number | null>(sp.get("concurso") ? Number(sp.get("concurso")) : null);
  const [f, setF] = useState({ from_contest: "", to_contest: "", from_date: "", to_date: "", status: "" });
  const [applied, setApplied] = useState(f);
  const [page, setPage] = useState(0);
  useEffect(() => setPage(0), [applied]);
  const latest = useApi<DrawFull>(`/results/${lottery}/latest`);
  const one = useApi<DrawFull>(selected ? `/results/${lottery}/${selected}` : null);
  const list = useApi<List>(`/results/${lottery}${qs({ ...applied, limit: PAGE, offset: page * PAGE })}`);
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / PAGE)) : 1;
  const exportUrl = `/api/results/${lottery}/export.csv${qs(applied)}`;
  return (
    <>
      <PageTitle title="Resultados" subtitle="Concursos armazenados, com a fonte de cada um e o status de validação. Dados ausentes não são preenchidos."
        badge={list.data && <Badge>{fmt.int(Object.values(list.data.by_status).reduce((a, b) => a + b.count, 0))} CONCURSOS</Badge>} />
      {latest.loading && <Loading label="Carregando…" />}
      {latest.error && latest.error.status === 404 && <ErrorBox error={{ status: 409, code: "insufficient_data", message: "Nenhum concurso armazenado ainda." }} />}
      {latest.error && latest.error.status !== 404 && <ErrorBox error={latest.error} />}
      {latest.data && (
        <div className="space-y-5">
          <DrawDetail d={latest.data} title="Último concurso" />
          {list.data && (
            <div className="flex flex-wrap gap-2 text-xs">
              {Object.entries(list.data.by_status).map(([k, v]) => <span key={k} className="flex items-center gap-1"><StatusBadge status={k} /> <span className="tnum text-slate-300">{fmt.int(v.count)}</span></span>)}
            </div>
          )}
          <Card title="Buscar concurso">
            <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); setSelected(contestInput ? Number(contestInput) : null); }}>
              <label className="text-xs text-slate-400">Número do concurso
                <input className={`${input} mt-1 w-40`} inputMode="numeric" value={contestInput} onChange={(e) => setContestInput(e.target.value.replace(/\D/g, ""))} />
              </label>
              <button className={btn} disabled={!contestInput}>Buscar</button>
              {selected && <button type="button" className={btnGhost} onClick={() => { setSelected(null); setContestInput(""); }}>Limpar</button>}
            </form>
            {one.loading && <Loading label="Buscando…" />}
            {one.error && <p className="mt-3 text-sm text-amber-200">{one.error.status === 404 ? `O concurso ${selected} não está na base.` : one.error.message}</p>}
            {one.data && <div className="mt-4"><DrawDetail d={one.data} title={`Concurso ${one.data.contest}`} /></div>}
          </Card>
          <Card title="Histórico" actions={<a className={btnGhost} href={exportUrl} download>Exportar CSV</a>}>
            <form className="mb-4 grid gap-2 sm:grid-cols-3 lg:grid-cols-6" onSubmit={(e) => { e.preventDefault(); setApplied(f); }}>
              {([["from_contest", "Do concurso", "text"], ["to_contest", "Até o concurso", "text"], ["from_date", "De (data)", "date"], ["to_date", "Até (data)", "date"]] as const).map(([k, l, t]) => (
                <label key={k} className="text-xs text-slate-400">{l}
                  <input type={t} className={`${input} mt-1`} value={f[k]} onChange={(e) => setF({ ...f, [k]: t === "text" ? e.target.value.replace(/\D/g, "") : e.target.value })} />
                </label>
              ))}
              <label className="text-xs text-slate-400">Status
                <select className={`${input} mt-1`} value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}>
                  <option value="">Todos</option>
                  {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
                </select>
              </label>
              <div className="flex items-end gap-2"><button className={btn}>Filtrar</button>
                <button type="button" className={btnGhost} onClick={() => { const e = { from_contest: "", to_contest: "", from_date: "", to_date: "", status: "" }; setF(e); setApplied(e); }}>Limpar</button></div>
            </form>
            {list.loading && <Loading label="Carregando…" />}
            {list.error && <ErrorBox error={list.error} />}
            {list.data && (
              <>
                <p className="mb-2 text-xs text-slate-400">{fmt.int(list.data.total)} concurso(s) encontrados</p>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs text-slate-400"><tr><th className="py-2 pr-4">Concurso</th><th className="pr-4">Data</th><th className="pr-4">Dezenas</th><th className="pr-4">Status</th><th>Fonte</th></tr></thead>
                    <tbody>
                      {list.data.items.map((d) => (
                        <tr key={d.contest} className="cursor-pointer border-t border-white/5 hover:bg-white/[.02]" onClick={() => { setSelected(d.contest); setContestInput(String(d.contest)); window.scrollTo({ top: 0, behavior: "smooth" }); }}>
                          <td className="tnum py-2.5 pr-4 font-semibold text-white">{d.contest}</td>
                          <td className="tnum pr-4 text-slate-300">{brDate(d.date)}</td>
                          <td className="pr-4"><span className="flex flex-wrap gap-1">{d.numbers.map((n) => <Ball key={n} n={n} small />)}</span></td>
                          <td className="pr-4"><StatusBadge status={d.validation_status} /></td>
                          <td className="text-xs text-slate-400">{d.source_label}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="mt-4 flex items-center justify-between text-sm text-slate-400">
                  <button className={btnGhost} disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Mais recentes</button>
                  <span>Página {page + 1} de {pages}</span>
                  <button className={btnGhost} disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>Mais antigos</button>
                </div>
              </>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

export default function ResultsPage() {
  return <Suspense fallback={<Loading label="Carregando…" />}><Results /></Suspense>;
}
