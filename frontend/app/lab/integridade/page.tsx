"use client";

import { useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { Badge, btn, btnGhost, Card, ErrorBox, Kpi, Loading, PageTitle } from "@/components/lab/ui";
import { api, fmt } from "@/lib/api";

type Log = {
  id: number; source: string; provider: string | null; status: string; started_at: string; duration_ms: number | null;
  inserted: number; duplicates: number; conflicts: number; rejected: number; ignored: number; http_status: number | null;
  error_kind: string | null; file_name: string | null; file_sha256: string | null; user_id: number | null; dry_run: boolean;
  errors: string[]; message: string | null;
};
type Provider = {
  name: string; label: string; note?: string; kind: string; official: boolean; enabled: boolean; status: string;
  last_attempt_at?: string | null; last_success_at?: string | null; last_http_status?: number | null; last_error_kind?: string | null;
  last_error?: string | null; suspended_until?: string | null; records_last_run?: number; latest_contest_seen?: number | null;
};
type Integrity = {
  total_draws: number; first_contest: number | null; last_contest: number | null; first_date: string | null; last_date: string | null;
  missing_contests: number[]; missing_count: number; missing_before_first: number | null; invalid_draws: number; pending_conflicts: number;
  divergences: number; latest_contest_known: number | null; pending_contests: number | null;
  by_source: Record<string, number>; providers: Provider[]; import_history: Log[]; last_import: Log | null; status: "ok" | "attention" | "empty";
};

const STATUS_LABEL: Record<string, string> = { success: "SUCESSO", failed: "FALHOU", partial: "PARCIAL", running: "EM ANDAMENTO", skipped: "SUSPENSA", validated: "VALIDADO", invalid: "INVÁLIDO" };
const PROV_STATUS: Record<string, [string, "emerald" | "amber" | "rose" | "slate"]> = {
  ok: ["DISPONÍVEL", "emerald"], blocked: ["BLOQUEADA (403)", "rose"], unavailable: ["INDISPONÍVEL", "rose"], degraded: ["LIMITADA", "amber"],
  suspended: ["SUSPENSA", "amber"], disabled: ["DESABILITADA", "slate"], unknown: ["SEM TENTATIVAS", "slate"],
};
const SOURCE_LABEL: Record<string, string> = { caixa_api: "API CAIXA", caixa_arquivo_oficial: "Arquivo oficial CAIXA", csv_manual: "CSV manual",
  "independente:loteriascaixa-api": "loteriascaixa-api (independente)" };
const dt = (s?: string | null) => (s ? new Date(s).toLocaleString("pt-BR") : "—");

export default function IntegrityPage() {
  const { lottery, user } = useLab();
  const i = useApi<Integrity>(`/integrity/${lottery}`);
  const tone = i.data?.status === "ok" ? "emerald" : i.data?.status === "empty" ? "slate" : "amber";
  const caixa = i.data?.providers.find((p) => p.name === "caixa_api");
  return (
    <>
      <PageTitle title="Integridade da base de dados" subtitle="Fontes, cobertura, lacunas, divergências e histórico de importação. Toda informação mostra sua origem."
        badge={i.data && <Badge tone={tone}>{i.data.status === "ok" ? "ÍNTEGRA" : i.data.status === "empty" ? "VAZIA" : "ATENÇÃO"}</Badge>} />
      {i.loading && <Loading label="Verificando…" />}
      {i.error && <ErrorBox error={i.error} />}
      {i.data && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi label="Último concurso confirmado" value={i.data.last_contest ?? "—"} hint={i.data.last_date ? `sorteado em ${i.data.last_date}` : "nenhum concurso na base"} />
            <Kpi label="Concursos pendentes" value={i.data.pending_contests ?? "—"} hint={i.data.latest_contest_known ? `último conhecido: ${i.data.latest_contest_known}` : "último concurso ainda desconhecido"} />
            <Kpi label="Divergências entre fontes" value={i.data.divergences} hint={`${i.data.pending_conflicts} conflito(s) aguardando revisão`} />
            <Kpi label="Lacunas / inválidos" value={`${fmt.int(i.data.missing_count + (i.data.missing_before_first ?? 0))} / ${i.data.invalid_draws}`} hint={`${fmt.int(i.data.total_draws)} concursos na base`} />
          </div>

          <Card title="Fontes de dados">
            <div className="grid gap-3 lg:grid-cols-3">
              {i.data.providers.map((p) => {
                const [label, t] = PROV_STATUS[p.status] ?? [p.status.toUpperCase(), "slate"];
                return (
                  <div key={p.name} className="rounded-xl border border-white/10 bg-navy-950/40 p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={t}>{label}</Badge>
                      <Badge tone={p.official ? "gold" : "slate"}>{p.official ? "OFICIAL" : "INDEPENDENTE"}</Badge>
                    </div>
                    <p className="mt-2 font-semibold text-white">{p.label}</p>
                    {p.note && <p className="mt-1 text-xs text-slate-400">{p.note}</p>}
                    <dl className="tnum mt-3 space-y-1 text-xs text-slate-300">
                      <div>Última tentativa: {dt(p.last_attempt_at)}</div>
                      <div>Último sucesso: {dt(p.last_success_at)}</div>
                      {p.last_http_status != null && <div>Último HTTP: <strong className="text-white">{p.last_http_status}</strong>{p.last_error_kind ? ` (${p.last_error_kind})` : ""}</div>}
                      {p.suspended_until && <div className="text-amber-200">Tentativas automáticas suspensas até {dt(p.suspended_until)}</div>}
                      {p.last_error && <div className="text-rose-300">{p.last_error}</div>}
                    </dl>
                  </div>
                );
              })}
            </div>
            {caixa?.status === "blocked" && (
              <p className="mt-4 rounded-lg border border-amber-400/30 bg-amber-400/5 p-3 text-sm text-amber-100">
                A API interna da CAIXA recusou o acesso deste servidor. O sistema continua operando com os dados já importados. Para atualizar, use <strong>Importar arquivo oficial</strong> com o arquivo do portal da CAIXA (Lotofácil, &quot;Download de resultados&quot;).
              </p>
            )}
          </Card>

          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Concursos por fonte">
              <ul className="space-y-1 text-sm text-slate-300">
                {Object.entries(i.data.by_source).map(([k, v]) => <li key={k}>{SOURCE_LABEL[k] ?? k}: <strong className="text-white">{fmt.int(v)}</strong></li>)}
                {!Object.keys(i.data.by_source).length && <li className="text-slate-500">Nenhum dado importado.</li>}
              </ul>
              <p className="mt-3 text-xs text-slate-400">Período: {i.data.first_date ?? "—"} a {i.data.last_date ?? "—"}</p>
              {i.data.missing_contests.length > 0 && <p className="mt-2 text-xs text-amber-200">Faltando: {i.data.missing_contests.slice(0, 40).join(", ")}{i.data.missing_contests.length > 40 ? "…" : ""}</p>}
            </Card>
            <Card title="Histórico de importações">
              <ul className="max-h-72 space-y-2 overflow-auto text-xs">
                {i.data.import_history.map((l) => <li key={l.id} className="rounded-lg border border-white/5 p-2"><LogLine l={l} /></li>)}
                {!i.data.import_history.length && <li className="text-slate-500">Nenhuma importação registrada.</li>}
              </ul>
            </Card>
          </div>
          {user?.role === "admin" ? <Admin onDone={i.reload} /> : <p className="text-xs text-slate-500">Testes de conexão, importação e validação do histórico são restritos a administradores.</p>}
        </div>
      )}
    </>
  );
}

function LogLine({ l }: { l: Log }) {
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={l.status === "success" || l.status === "validated" ? "emerald" : l.status === "failed" || l.status === "invalid" ? "rose" : "amber"}>{STATUS_LABEL[l.status] ?? l.status}</Badge>
        <span className="text-slate-300">{SOURCE_LABEL[l.source] ?? l.source}{l.dry_run ? " · validação/teste" : ""}</span>
        <span className="text-slate-500">{dt(l.started_at)}{l.http_status ? ` · HTTP ${l.http_status}` : ""}</span>
      </div>
      <p className="tnum mt-1 text-slate-400">+{l.inserted} novos · {l.duplicates} duplicados · {l.conflicts} conflitos · {l.rejected} rejeitados{l.file_name ? ` · ${l.file_name}` : ""}</p>
      {l.file_sha256 && <p className="break-all font-mono text-[10px] text-slate-500">sha256 {l.file_sha256}</p>}
      {l.message && <p className="mt-1 text-amber-200/90">{l.message}</p>}
    </div>
  );
}

type Preview = {
  import: Log; sha256: string; format: string; rows: number; invalid_rows: number; invalid_samples: string[]; dry_run: boolean;
  previously_imported_import_id: number | null;
  preview: { rows_valid: number; new: number; duplicates: number; conflicts: number; first_contest: number | null; last_contest: number | null; gaps_in_file_count: number; conflict_samples: { contest: number; current: number[]; file: number[] }[] };
};
type Conn = { ok: boolean; http_status?: number; error_kind?: string; message?: string; latest_contest?: number; diagnostics?: Record<string, unknown> };
type History = { valid: boolean; total_draws: number; invalid_draws: number; missing_contests_count: number; dates_out_of_order: number; cross_source_divergences: number; pending_conflicts: number; draws_by_source: Record<string, number>; observations_by_source: Record<string, number>; invalid_samples: string[]; divergence_samples: { contest: number; base_numbers: number[]; observed_by: string; observed_numbers: number[] }[] };

function Admin({ onDone }: { onDone: () => void }) {
  const { lottery } = useLab();
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [conn, setConn] = useState<Conn | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [done, setDone] = useState<Preview | null>(null);
  const [hist, setHist] = useState<History | null>(null);
  const revs = useApi<{ id: number; contest: number; old: number[]; new: number[]; source: string; status: string }[]>(`/ingestion/${lottery}/revisions`);

  const run = async (k: string, f: () => Promise<void>) => { setBusy(k); setErr(null); try { await f(); } catch (e) { setErr((e as Error).message); } finally { setBusy(null); } };
  const testConn = () => run("conn", async () => { setConn(await api<Conn>(`/ingestion/${lottery}/test-connection`, { method: "POST", json: {} })); onDone(); });
  const upload = (dry: boolean) => run(dry ? "validar" : "importar", async () => {
    if (!file) return;
    const fd = new FormData(); fd.append("file", file);
    const r = await api<Preview>(`/ingestion/${lottery}/official-file?dry_run=${dry}`, { method: "POST", body: fd });
    if (dry) { setPreview(r); setDone(null); } else { setDone(r); setPreview(null); onDone(); revs.reload(); }
  });
  const validate = () => run("hist", async () => setHist(await api<History>(`/ingestion/${lottery}/validate-history`)));
  const resolve = async (id: number, action: "apply" | "reject") => { await api(`/ingestion/revisions/${id}/${action}`, { method: "POST", json: {} }); revs.reload(); onDone(); };

  return (
    <Card title="Administração das fontes">
      <div className="grid gap-5 lg:grid-cols-3">
        <div>
          <h3 className="text-sm font-semibold text-white">API interna da CAIXA</h3>
          <p className="mt-1 text-xs text-slate-400">Faz uma única requisição e mostra o diagnóstico (HTTP, tempo, servidor). Não grava resultados.</p>
          <button className={`${btn} mt-3`} onClick={testConn} disabled={!!busy}>{busy === "conn" ? "Testando…" : "TESTAR CONEXÃO"}</button>
          {conn && (
            <div className={`mt-3 rounded-lg border p-3 text-xs ${conn.ok ? "border-emerald-500/30 text-emerald-200" : "border-rose-500/30 text-rose-200"}`}>
              {conn.ok ? <>Conexão OK · último concurso informado: <strong>{conn.latest_contest}</strong></> : <>HTTP {conn.http_status ?? "—"} · {conn.error_kind} · {conn.message}</>}
              {conn.diagnostics && <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap text-[10px] text-slate-400">{JSON.stringify(conn.diagnostics, null, 2)}</pre>}
            </div>
          )}
        </div>
        <div>
          <h3 className="text-sm font-semibold text-white">Arquivo oficial de resultados</h3>
          <p className="mt-1 text-xs text-slate-400">No portal da CAIXA, em Lotofácil, use &quot;Download de resultados&quot; e envie o arquivo .xlsx aqui. Primeiro o sistema valida e mostra o que mudaria; só depois você confirma.</p>
          <input type="file" accept=".xlsx,.csv" aria-label="Arquivo oficial de resultados" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setPreview(null); setDone(null); }}
            className="mt-3 block w-full text-xs text-slate-300 file:mr-2 file:rounded-lg file:border-0 file:bg-white/10 file:px-3 file:py-1.5 file:text-white" />
          <button className={`${btn} mt-3`} onClick={() => upload(true)} disabled={!file || !!busy}>{busy === "validar" ? "Validando…" : "IMPORTAR ARQUIVO OFICIAL"}</button>
          {preview && (
            <div className="mt-3 rounded-lg border border-white/10 p-3 text-xs text-slate-300">
              <p><strong className="text-white">{preview.format.toUpperCase()}</strong> · {fmt.int(preview.rows)} linhas · concursos {preview.preview.first_contest}–{preview.preview.last_contest}</p>
              <p className="tnum mt-1">{fmt.int(preview.preview.new)} novos · {fmt.int(preview.preview.duplicates)} já existentes · {preview.preview.conflicts} divergentes · {preview.invalid_rows} inválidos · {preview.preview.gaps_in_file_count} lacunas no arquivo</p>
              <p className="mt-1 break-all font-mono text-[10px] text-slate-500">sha256 {preview.sha256}</p>
              {preview.previously_imported_import_id && <p className="mt-1 text-amber-200">Este mesmo arquivo já foi importado (registro #{preview.previously_imported_import_id}); reimportar não duplica dados.</p>}
              {preview.invalid_samples.length > 0 && <ul className="mt-2 max-h-24 overflow-auto text-rose-300">{preview.invalid_samples.map((s, k) => <li key={k}>{s}</li>)}</ul>}
              {preview.preview.conflicts > 0 && <p className="mt-2 text-amber-200">Divergências não sobrescrevem a base: serão registradas para revisão.</p>}
              <button className={`${btn} mt-3`} disabled={preview.invalid_rows > 0 || !!busy} onClick={() => upload(false)}>
                {busy === "importar" ? "Importando…" : preview.invalid_rows > 0 ? "Corrija o arquivo para importar" : `Confirmar importação de ${fmt.int(preview.preview.new)} concursos`}
              </button>
            </div>
          )}
          {done && <div className="mt-3 rounded-lg border border-emerald-500/30 p-3 text-xs"><LogLine l={done.import} /></div>}
        </div>
        <div>
          <h3 className="text-sm font-semibold text-white">Validação do histórico</h3>
          <p className="mt-1 text-xs text-slate-400">Revalida todos os concursos gravados (15 dezenas distintas de 1 a 25, concurso único, datas), procura lacunas e compara as fontes. Não altera nada.</p>
          <button className={`${btnGhost} mt-3`} onClick={validate} disabled={!!busy}>{busy === "hist" ? "Validando…" : "VALIDAR HISTÓRICO"}</button>
          {hist && (
            <div className="mt-3 rounded-lg border border-white/10 p-3 text-xs text-slate-300">
              <Badge tone={hist.valid ? "emerald" : "amber"}>{hist.valid ? "HISTÓRICO VÁLIDO" : "REQUER ATENÇÃO"}</Badge>
              <p className="tnum mt-2">{fmt.int(hist.total_draws)} concursos · {hist.invalid_draws} inválidos · {hist.missing_contests_count} lacunas · {hist.dates_out_of_order} datas fora de ordem · {hist.cross_source_divergences} divergências · {hist.pending_conflicts} conflitos pendentes</p>
              <p className="mt-1">Por fonte: {Object.entries(hist.draws_by_source).map(([k, v]) => `${SOURCE_LABEL[k] ?? k} ${fmt.int(v)}`).join(" · ") || "—"}</p>
              {hist.divergence_samples.map((d) => <p key={d.contest} className="mt-1 text-amber-200">#{d.contest}: base {d.base_numbers.join(" ")} × {d.observed_by} {d.observed_numbers.join(" ")}</p>)}
            </div>
          )}
        </div>
      </div>
      {err && <p role="alert" className="mt-4 text-sm text-rose-300">{err}</p>}
      {revs.data && revs.data.filter((r) => r.status === "pending").length > 0 && (
        <div className="mt-6">
          <h3 className="text-sm font-semibold text-white">Conflitos aguardando revisão</h3>
          <ul className="mt-2 space-y-2 text-sm">
            {revs.data.filter((r) => r.status === "pending").map((r) => (
              <li key={r.id} className="rounded-lg border border-amber-400/20 p-3">
                <p>Concurso <strong>{r.contest}</strong> · informado por {SOURCE_LABEL[r.source] ?? r.source}</p>
                <p className="tnum text-xs text-slate-400">Na base: {r.old.join(" ")}</p>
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
