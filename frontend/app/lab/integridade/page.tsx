"use client";

import { useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { Badge, btn, btnGhost, Card, ErrorBox, Kpi, Loading, PageTitle } from "@/components/lab/ui";
import { api, fmt } from "@/lib/api";

type Log = { id: number; source: string; status: string; started_at: string; inserted: number; duplicates: number; conflicts: number; rejected: number; errors: string[]; message: string | null };
type Integrity = {
  total_draws: number; first_contest: number | null; last_contest: number | null; first_date: string | null; last_date: string | null;
  missing_contests: number[]; missing_count: number; missing_before_first: number | null; invalid_draws: number; pending_conflicts: number;
  by_source: Record<string, number>; last_import: Log | null; last_successful_import: Log | null; status: "ok" | "attention" | "empty";
};

export default function IntegrityPage() {
  const { lottery, user } = useLab();
  const i = useApi<Integrity>(`/integrity/${lottery}`);
  const tone = i.data?.status === "ok" ? "emerald" : i.data?.status === "empty" ? "slate" : "amber";
  return (
    <>
      <PageTitle title="Integridade da base de dados" subtitle="Cobertura, lacunas, validação e histórico de importação dos resultados oficiais." badge={i.data && <Badge tone={tone}>{i.data.status === "ok" ? "ÍNTEGRA" : i.data.status === "empty" ? "VAZIA" : "ATENÇÃO"}</Badge>} />
      {i.loading && <Loading label="Verificando…" />}
      {i.error && <ErrorBox error={i.error} />}
      {i.data && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi label="Concursos" value={fmt.int(i.data.total_draws)} hint={i.data.first_contest ? `${i.data.first_contest}–${i.data.last_contest}` : "—"} />
            <Kpi label="Lacunas" value={fmt.int(i.data.missing_count + (i.data.missing_before_first ?? 0))} hint={i.data.missing_before_first ? `${i.data.missing_before_first} antes do primeiro` : "na sequência"} />
            <Kpi label="Concursos inválidos" value={i.data.invalid_draws} />
            <Kpi label="Conflitos pendentes" value={i.data.pending_conflicts} hint="divergência entre fontes" />
          </div>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Fontes">
              <ul className="space-y-1 text-sm text-slate-300">
                {Object.entries(i.data.by_source).map(([k, v]) => <li key={k}>{k === "caixa_api" ? "API oficial CAIXA" : "Importação manual CSV"}: <strong className="text-white">{fmt.int(v)}</strong></li>)}
                {!Object.keys(i.data.by_source).length && <li className="text-slate-500">Nenhum dado importado.</li>}
              </ul>
              <p className="mt-3 text-xs text-slate-400">Período: {i.data.first_date ?? "—"} a {i.data.last_date ?? "—"}</p>
              {i.data.missing_contests.length > 0 && <p className="mt-2 text-xs text-amber-200">Faltando: {i.data.missing_contests.slice(0, 40).join(", ")}{i.data.missing_contests.length > 40 ? "…" : ""}</p>}
            </Card>
            <Card title="Última importação">
              {i.data.last_import ? <LogView l={i.data.last_import} /> : <p className="text-sm text-slate-400">Nenhuma importação registrada.</p>}
            </Card>
          </div>
          {user?.role === "admin" ? <Admin onDone={i.reload} /> : <p className="text-xs text-slate-500">Importação e resolução de conflitos são restritas a administradores.</p>}
        </div>
      )}
    </>
  );
}

function LogView({ l }: { l: Log }) {
  return (
    <div className="text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={l.status === "success" ? "emerald" : l.status === "failed" ? "rose" : "amber"}>{({ success: "SUCESSO", failed: "FALHOU", partial: "PARCIAL", running: "EM ANDAMENTO" } as Record<string, string>)[l.status] ?? l.status}</Badge>
        <span className="text-slate-400">{l.source === "caixa_api" ? "CAIXA" : "CSV"} · {new Date(l.started_at).toLocaleString("pt-BR")}</span>
      </div>
      <p className="tnum mt-2 text-slate-300">+{l.inserted} novos · {l.duplicates} duplicados · {l.conflicts} conflitos · {l.rejected} rejeitados</p>
      {l.message && <p className="mt-1 text-amber-200">{l.message}</p>}
      {l.errors.length > 0 && <ul className="mt-2 max-h-32 overflow-auto text-xs text-rose-300">{l.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>}
    </div>
  );
}

function Admin({ onDone }: { onDone: () => void }) {
  const { lottery } = useLab();
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<Log | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [strict, setStrict] = useState(true);
  const revs = useApi<{ id: number; contest: number; old: number[]; new: number[]; source: string; status: string }[]>(`/ingestion/${lottery}/revisions`);

  async function sync() {
    setBusy("sync"); setErr(null);
    try { setMsg((await api<{ import: Log }>(`/ingestion/${lottery}/sync?max_fetch=200`, { method: "POST", json: {} })).import); onDone(); revs.reload(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }
  async function upload() {
    if (!file) return;
    setBusy("csv"); setErr(null);
    const fd = new FormData(); fd.append("file", file);
    try { setMsg((await api<{ import: Log }>(`/ingestion/${lottery}/csv?strict=${strict}`, { method: "POST", body: fd })).import); onDone(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }
  async function resolve(id: number, action: "apply" | "reject") {
    await api(`/ingestion/revisions/${id}/${action}`, { method: "POST", json: {} }); revs.reload(); onDone();
  }

  return (
    <Card title="Administração da base">
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <h3 className="text-sm font-semibold text-white">Sincronizar com a CAIXA</h3>
          <p className="mt-1 text-xs text-slate-400">Busca o último concurso e até 200 concursos ausentes por execução. Falhas são registradas e não geram dados.</p>
          <button className={`${btn} mt-3`} onClick={sync} disabled={!!busy}>{busy === "sync" ? "Sincronizando…" : "Sincronizar agora"}</button>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-white">Importação manual (CSV)</h3>
          <p className="mt-1 text-xs text-slate-400">Cabeçalho <code className="font-mono">concurso;data;dezenas</code> ou <code className="font-mono">concurso,data,bola1..bola15</code>. Datas dd/mm/aaaa.</p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-xs text-slate-300 file:mr-2 file:rounded-lg file:border-0 file:bg-white/10 file:px-3 file:py-1.5 file:text-white" />
            <label className="flex items-center gap-1 text-xs text-slate-400"><input type="checkbox" checked={strict} onChange={(e) => setStrict(e.target.checked)} className="accent-emerald-500" /> Modo estrito</label>
            <button className={btnGhost} onClick={upload} disabled={!file || !!busy}>{busy === "csv" ? "Importando…" : "Importar"}</button>
          </div>
        </div>
      </div>
      {err && <p role="alert" className="mt-4 text-sm text-rose-300">{err}</p>}
      {msg && <div className="mt-4 rounded-xl border border-white/10 p-3"><LogView l={msg} /></div>}
      {revs.data && revs.data.filter((r) => r.status === "pending").length > 0 && (
        <div className="mt-6">
          <h3 className="text-sm font-semibold text-white">Conflitos pendentes</h3>
          <ul className="mt-2 space-y-2 text-sm">
            {revs.data.filter((r) => r.status === "pending").map((r) => (
              <li key={r.id} className="rounded-lg border border-amber-400/20 p-3">
                <p>Concurso <strong>{r.contest}</strong> ({r.source})</p>
                <p className="tnum text-xs text-slate-400">Atual: {r.old.join(" ")}</p>
                <p className="tnum text-xs text-amber-200">Recebido: {r.new.join(" ")}</p>
                <div className="mt-2 flex gap-2"><button className={btnGhost} onClick={() => resolve(r.id, "apply")}>Aplicar</button><button className={btnGhost} onClick={() => resolve(r.id, "reject")}>Rejeitar</button></div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
