"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { dt, StatusBadge } from "@/components/lab/status";
import { Badge, btn, btnGhost, Card, ErrorBox, input, Kpi, Loading, PageTitle, RequireUser } from "@/components/lab/ui";
import { api, fmt } from "@/lib/api";

type Provider = { name: string; label: string; note?: string; official: boolean; status: string; last_attempt_at?: string | null; last_success_at?: string | null;
  last_http_status?: number | null; last_error_kind?: string | null; last_error?: string | null; suspended_until?: string | null; latest_contest_seen?: number | null;
  consecutive_failures?: number; circuit_open?: boolean; data_origin?: string | null };
type Job = { id: number; status: string; mode: string | null; expected_total: number | null; processed: number; progress: number | null; inserted: number;
  duplicates: number; conflicts: number; rejected: number; checkpoint_contest: number; error: string | null; started_at: string | null; finished_at: string | null;
  report: { statement: string; missing_count: number; missing: number[]; expected: number; stored_total: number } | null };
type Run = { trigger: string; started_at: string; duration_ms: number; status: string; message?: string | null; new_contests?: number[]; last_contest?: number | null; missing_count?: number };
type Status = {
  providers: Provider[]; latest_available_contest: number | null; last_official_contest: number | null; total_draws: number; last_contest: number | null;
  missing_count: number; pending_contests: number | null; divergences: number; pending_conflicts: number; by_status: Record<string, number>;
  worker: { heartbeat_at: string | null; heartbeat_age_s: number | null; alive: boolean; next_run_at: string | null; interval_reason: string | null; paused: boolean; last_run: Run | null };
  runs: Run[]; last_error: { provider: string; at: string; kind: string; http_status: number | null; message: string | null } | null;
  response_times: { provider: string; at: string; duration_ms: number | null; elapsed_ms: number | null }[]; jobs: Job[];
  services: Record<string, { ok?: boolean | null; note?: string; version?: string; size?: string; http_status?: number; error?: string }>;
  ai: { provider: string; configured: boolean; model: string | null }; schedule: unknown; counts: { user_games: number; game_checks: number };
};
const PROV: Record<string, [string, "emerald" | "amber" | "rose" | "slate"]> = {
  ok: ["DISPONÍVEL", "emerald"], blocked: ["BLOQUEADA", "rose"], unavailable: ["INDISPONÍVEL", "rose"], degraded: ["LIMITADA", "amber"],
  suspended: ["SUSPENSA", "amber"], disabled: ["DESABILITADA", "slate"], unknown: ["SEM TENTATIVAS", "slate"],
};
const ok = (v?: boolean | null) => <Badge tone={v ? "emerald" : v === false ? "rose" : "slate"}>{v ? "OK" : v === false ? "FALHA" : "N/D"}</Badge>;

function Ops() {
  const { lottery, user } = useLab();
  const s = useApi<Status>(`/ops/${lottery}/status`);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "err"; text: string; detail?: unknown } | null>(null);
  const [sched, setSched] = useState("");
  const running = s.data?.jobs.find((j) => j.status === "running");
  useEffect(() => { if (s.data && !sched) setSched(JSON.stringify(s.data.schedule, null, 2)); }, [s.data, sched]);
  useEffect(() => { if (!running) return; const t = setInterval(s.reload, 3000); return () => clearInterval(t); }, [running, s]);
  if (user && user.role !== "admin") return <ErrorBox error={{ status: 403, message: "Acesso restrito a administradores." }} />;
  const act = (k: string, f: () => Promise<unknown>, ok: (r: never) => string) => async () => {
    setBusy(k); setMsg(null);
    try { const r = await f(); setMsg({ tone: "ok", text: ok(r as never), detail: r }); s.reload(); } catch (e) { setMsg({ tone: "err", text: (e as Error).message }); } finally { setBusy(null); }
  };
  const post = (p: string, json: unknown = {}) => api(p, { method: "POST", json });
  const d = s.data;
  return (
    <>
      <PageTitle title="Central operacional" subtitle="Fontes, worker de sincronização, serviços e ações administrativas." />
      {s.loading && !d && <Loading label="Carregando…" />}
      {s.error && <ErrorBox error={s.error} />}
      {d && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi label="Último concurso disponível na fonte" value={d.latest_available_contest ?? "—"} />
            <Kpi label="Último concurso oficial validado" value={d.last_official_contest ?? "—"} hint="conferido com a CAIXA" />
            <Kpi label="Concursos armazenados" value={fmt.int(d.total_draws)} hint={d.last_contest ? `até o ${d.last_contest}` : undefined} />
            <Kpi label="Faltantes / divergências" value={`${d.missing_count} / ${d.divergences}`} hint={`${d.pending_conflicts} conflito(s) pendente(s)`} />
          </div>
          <div className="flex flex-wrap gap-2 text-xs">{Object.entries(d.by_status).map(([k, v]) => <span key={k} className="flex items-center gap-1"><StatusBadge status={k} /> <span className="tnum text-slate-300">{fmt.int(v)}</span></span>)}</div>

          <Card title="Ações">
            <div className="flex flex-wrap gap-2">
              <button className={btn} disabled={!!busy} onClick={act("sync", () => post(`/ops/${lottery}/sync-now`), (r: Run & { total?: number }) => `Sincronização: ${r.status}. ${r.new_contests?.length ? `Novos: ${r.new_contests.join(", ")}` : "Nenhum concurso novo."}`)}>{busy === "sync" ? "Sincronizando…" : "SINCRONIZAR AGORA"}</button>
              <button className={btnGhost} disabled={!!busy} onClick={act("ti", () => post(`/ops/${lottery}/test-connection`, { provider: "independente" }), (r: { ok: boolean; latest_contest?: number; http_status?: number; message?: string }) => r.ok ? `Fonte independente OK: último concurso ${r.latest_contest}.` : `Fonte independente: HTTP ${r.http_status ?? "—"} ${r.message ?? ""}`)}>TESTAR CONEXÃO (independente)</button>
              <button className={btnGhost} disabled={!!busy} onClick={act("tc", () => post(`/ops/${lottery}/test-connection`, { provider: "caixa" }), (r: { ok: boolean; http_status?: number; message?: string }) => r.ok ? "API CAIXA respondeu." : `API CAIXA: HTTP ${r.http_status ?? "—"} ${r.message ?? ""}`)}>TESTAR CONEXÃO (CAIXA)</button>
              <button className={btnGhost} disabled={!!busy || !!running} onClick={act("hist", () => post(`/ops/${lottery}/import-history`), () => "Importação histórica iniciada (ou retomada do checkpoint).")}>IMPORTAR HISTÓRICO</button>
              <Link className={btnGhost} href="/lab/integridade">IMPORTAR ARQUIVO OFICIAL</Link>
              <button className={btnGhost} disabled={!!busy} onClick={act("val", () => api(`/ingestion/${lottery}/validate-history`), (r: { valid: boolean; total_draws: number; missing_contests_count: number; invalid_draws: number }) => `${r.valid ? "Histórico íntegro" : "Requer atenção"}: ${fmt.int(r.total_draws)} concursos, ${r.missing_contests_count} lacunas, ${r.invalid_draws} inválidos.`)}>VALIDAR INTEGRIDADE</button>
              <button className={btnGhost} disabled={!!busy} onClick={act("rep", () => post(`/ops/${lottery}/reprocess-checks`), (r: { contests: number; checks_created: number }) => `${r.contests} concurso(s) revistos; ${r.checks_created} nova(s) conferência(s).`)}>REPROCESSAR CONFERÊNCIAS</button>
              {d.worker.paused
                ? <button className={btnGhost} disabled={!!busy} onClick={act("res", () => post("/ops/sync/resume"), () => "Sincronização automática retomada.")}>RETOMAR SINCRONIZAÇÃO</button>
                : <button className={btnGhost} disabled={!!busy} onClick={act("pau", () => post("/ops/sync/pause"), () => "Sincronização automática pausada.")}>PAUSAR SINCRONIZAÇÃO</button>}
            </div>
            {msg && <p role="status" className={`mt-3 text-sm ${msg.tone === "ok" ? "text-emerald-300" : "text-rose-300"}`}>{msg.text}</p>}
            {running && (
              <div className="mt-4">
                <p className="text-xs text-slate-400">Importação histórica #{running.id} ({running.mode ?? "…"}): {fmt.int(running.processed)} de {running.expected_total ? fmt.int(running.expected_total) : "…"} · checkpoint {running.checkpoint_contest}</p>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-white/10" role="progressbar" aria-valuenow={Math.round((running.progress ?? 0) * 100)} aria-valuemin={0} aria-valuemax={100}>
                  <div className="h-full bg-emerald-500 transition-all" style={{ width: `${Math.round((running.progress ?? 0) * 100)}%` }} />
                </div>
              </div>
            )}
          </Card>

          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Worker de sincronização">
              <dl className="space-y-1 text-sm text-slate-300">
                <div className="flex items-center gap-2">Estado: {d.worker.paused ? <Badge tone="amber">PAUSADO</Badge> : d.worker.alive ? <Badge>ATIVO</Badge> : <Badge tone="rose">SEM SINAL</Badge>}</div>
                <div>Último sinal: {dt(d.worker.heartbeat_at)}{d.worker.heartbeat_age_s != null ? ` (${Math.round(d.worker.heartbeat_age_s)} s)` : ""}</div>
                <div>Próxima sincronização prevista: {dt(d.worker.next_run_at)}{d.worker.interval_reason ? ` · ${d.worker.interval_reason}` : ""}</div>
                <div>Última execução: {d.worker.last_run ? `${dt(d.worker.last_run.started_at)} · ${d.worker.last_run.status} · ${fmt.int(d.worker.last_run.duration_ms)} ms` : "—"}</div>
                <div>Último erro: {d.last_error ? `${dt(d.last_error.at)} · ${d.last_error.provider} · ${d.last_error.kind}${d.last_error.http_status ? ` (HTTP ${d.last_error.http_status})` : ""}` : "—"}</div>
              </dl>
            </Card>
            <Card title="Serviços">
              <ul className="space-y-1.5 text-sm text-slate-300">
                <li className="flex items-center justify-between">API (backend) {ok(d.services.backend?.ok)}</li>
                <li className="flex items-center justify-between">PostgreSQL {d.services.postgres?.version ? `${d.services.postgres.version} · ${d.services.postgres.size}` : ""} {ok(d.services.postgres?.ok)}</li>
                <li className="flex items-center justify-between">Worker {ok(d.services.worker?.ok)}</li>
                <li className="flex items-center justify-between">Frontend {ok(d.services.frontend?.ok)}</li>
                <li className="flex items-center justify-between">Provedor de IA ({d.ai.provider}) <Badge tone={d.ai.configured ? "emerald" : "amber"}>{d.ai.configured ? "CONFIGURADO" : "SEM CHAVE"}</Badge></li>
              </ul>
              <p className="mt-2 text-xs text-slate-500">{d.services.docker?.note}</p>
            </Card>
          </div>

          <Card title="Fontes de dados">
            <div className="grid gap-3 lg:grid-cols-3">
              {d.providers.map((p) => {
                const [label, t] = PROV[p.status] ?? [p.status.toUpperCase(), "slate" as const];
                return (
                  <div key={p.name} className="rounded-xl border border-white/10 p-3 text-xs text-slate-300">
                    <div className="flex flex-wrap gap-2"><Badge tone={t}>{label}</Badge><Badge tone={p.official ? "gold" : "slate"}>{p.official ? "OFICIAL" : "INDEPENDENTE"}</Badge>{p.circuit_open && <Badge tone="amber">CIRCUITO ABERTO</Badge>}</div>
                    <p className="mt-2 text-sm font-semibold text-white">{p.label}</p>
                    {p.note && <p className="mt-1 text-slate-500">{p.note}</p>}
                    <p className="mt-2">Último sucesso: {dt(p.last_success_at)} · último concurso visto: {p.latest_contest_seen ?? "—"}</p>
                    {p.last_http_status != null && <p>Último HTTP: {p.last_http_status}{p.last_error_kind ? ` (${p.last_error_kind})` : ""} · falhas seguidas: {p.consecutive_failures ?? 0}</p>}
                    {p.suspended_until && <p className="text-amber-200">Suspensa até {dt(p.suspended_until)}</p>}
                    {p.last_error && <p className="text-rose-300">{p.last_error}</p>}
                  </div>
                );
              })}
            </div>
            {d.response_times.length > 0 && <p className="mt-3 text-xs text-slate-400">Tempos recentes: {d.response_times.slice(0, 6).map((r) => `${r.provider.replace("independente:", "")} ${r.duration_ms ?? "—"} ms`).join(" · ")}</p>}
          </Card>

          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Histórico de execuções">
              <ul className="max-h-80 space-y-1 overflow-auto text-xs text-slate-300">
                {d.runs.map((r, i) => <li key={i} className="border-b border-white/5 py-1">{dt(r.started_at)} · {r.trigger} · <strong className={r.status === "ok" ? "text-emerald-300" : "text-amber-200"}>{r.status}</strong> · {fmt.int(r.duration_ms)} ms{r.new_contests?.length ? ` · novos: ${r.new_contests.join(", ")}` : ""}{r.message ? ` · ${r.message}` : ""}</li>)}
                {!d.runs.length && <li className="text-slate-500">Nenhuma execução registrada.</li>}
              </ul>
            </Card>
            <Card title="Importações históricas">
              <ul className="space-y-2 text-xs text-slate-300">
                {d.jobs.map((j) => (
                  <li key={j.id} className="rounded-lg border border-white/5 p-2">
                    <p>#{j.id} · <strong>{j.status}</strong> · {j.mode ?? "—"} · {dt(j.started_at)}</p>
                    <p className="tnum">+{fmt.int(j.inserted)} novos · {fmt.int(j.duplicates)} duplicados · {j.conflicts} conflitos · {j.rejected} rejeitados · checkpoint {j.checkpoint_contest}</p>
                    {j.report && <p className={j.report.missing_count ? "text-amber-200" : "text-emerald-300"}>{j.report.statement}{j.report.missing_count ? ` Ausentes: ${j.report.missing.slice(0, 30).join(", ")}` : ""}</p>}
                    {j.error && <p className="text-rose-300">{j.error}</p>}
                  </li>
                ))}
                {!d.jobs.length && <li className="text-slate-500">Nenhuma importação histórica.</li>}
              </ul>
            </Card>
          </div>

          <Card title="Agenda de sincronização (America/Sao_Paulo)">
            <p className="mb-2 text-xs text-slate-400">Dias: 0 = segunda … 6 = domingo. Use &quot;special&quot; para feriados, concursos especiais ou mudanças de calendário (data AAAA-MM-DD). Intervalo mínimo de 5 minutos.</p>
            <textarea className={`${input} h-64 font-mono text-xs`} value={sched} onChange={(e) => setSched(e.target.value)} aria-label="Agenda em JSON" />
            <div className="mt-2 flex gap-2">
              <button className={btn} disabled={!!busy} onClick={act("sch", async () => { let v; try { v = JSON.parse(sched); } catch { throw new Error("JSON inválido"); } return post("/ops/schedule", v); }, () => "Agenda salva.")}>Salvar agenda</button>
              <button className={btnGhost} disabled={!!busy} onClick={act("schr", async () => { const r = await post("/ops/schedule/reset"); setSched(JSON.stringify(r, null, 2)); return r; }, () => "Agenda padrão restaurada.")}>Restaurar padrão</button>
            </div>
          </Card>
          <p className="text-xs text-slate-500">Registros em Meus jogos: {fmt.int(d.counts.user_games)} · conferências gravadas: {fmt.int(d.counts.game_checks)}</p>
        </div>
      )}
    </>
  );
}

export default function Page() {
  return <RequireUser><Ops /></RequireUser>;
}
