"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { Badge, btn, btnGhost, Card, ErrorBox, input, Kpi, Loading, PageTitle, RequireUser } from "@/components/lab/ui";
import { SandboxBadge } from "@/components/landing/Pricing";
import { api } from "@/lib/api";
import { brl, type Catalog, LIMIT_LABELS } from "@/lib/plans";
import { track } from "@/lib/track";

type Inv = { id: number; amount_cents: number; status: string; method: string | null; paid_at: string | null; period_end: string | null; refunded_cents: number; receipt_url: string | null };
type Sub = { id: string; plan: string; plan_name: string; plan_version: number; status: string; interval: string; amount_cents: number; provider: string;
  livemode: boolean; activated_at: string | null; current_period_end: string | null; next_charge_at: string | null; grace_until: string | null;
  cancel_at_period_end: boolean; within_withdrawal: boolean; scheduled_plan: string | null; invoices?: Inv[]; events?: { kind: string; to: string; at: string }[] };
type Me = { entitlements: { plan: string | null; plan_name?: string; status: string | null; features: Record<string, boolean>; limits: Record<string, number>; admin: boolean };
  subscription: Sub | null; history: Sub[]; usage: Record<string, { day: number; month: number }>; environment: Catalog["environment"]; email_verified: boolean };

const STATUS: Record<string, [string, "emerald" | "amber" | "rose" | "slate" | "gold"]> = {
  ACTIVE: ["Ativa", "emerald"], PENDING: ["Aguardando pagamento", "amber"], PAST_DUE: ["Pagamento pendente (em tolerância)", "amber"],
  SUSPENDED: ["Suspensa", "rose"], CANCEL_SCHEDULED: ["Cancelamento agendado", "gold"], CANCELED: ["Cancelada", "slate"], EXPIRED: ["Expirada", "slate"],
};
const INV: Record<string, string> = { paid: "Paga", pending: "Pendente", overdue: "Vencida", refused: "Recusada", refunded: "Reembolsada", partially_refunded: "Reembolso parcial", chargeback: "Contestada" };
const USAGE_LIMIT: Record<string, [string, "day" | "month"]> = { simulations: ["simulations_day", "day"], backtests: ["backtests_day", "day"], reports: ["reports_day", "day"],
  exports: ["exports_day", "day"], hypotheses: ["hypotheses_month", "month"], ai_requests: ["ai_requests_day", "day"] };
const d = (s: string | null) => (s ? new Date(s).toLocaleDateString("pt-BR") : "—");

function Content() {
  const { data, error, loading, reload } = useApi<Me>("/billing/me");
  const { refreshUser } = useLab();
  const [cat, setCat] = useState<Catalog | null>(null);
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  useEffect(() => { api<Catalog>("/billing/plans").then(setCat).catch(() => {}); }, []);
  if (loading && !data) return <Loading label="Carregando assinatura…" />;
  if (error) return <ErrorBox error={error} />;
  if (!data) return null;
  const s = data.subscription;
  const act = async (path: string, json: unknown, okMsg?: string) => {
    setErr(null); setMsg(null);
    try { const r = await api<{ detail?: string }>(path, { method: "POST", json }); setMsg(r.detail || okMsg || "Feito."); reload(); return true; }
    catch (e) { setErr((e as Error).message); return false; }
  };
  return (
    <div className="space-y-6">
      <SandboxBadge env={data.environment} />
      {data.entitlements.admin && <Card><p className="text-sm text-slate-300">Conta de <strong className="text-white">administrador</strong>: acesso integral sem assinatura.</p></Card>}
      {!s && !data.entitlements.admin && (
        <Card>
          <p className="font-semibold text-white">Você ainda não tem uma assinatura ativa.</p>
          <p className="mt-1 text-sm text-slate-400">Consultas públicas continuam disponíveis. Assine para liberar o laboratório completo.</p>
          <Link href="/planos" className={`${btn} mt-4 inline-block`}>Ver planos</Link>
        </Card>
      )}
      {s && (
        <>
          <div className="grid gap-4 md:grid-cols-4">
            <Kpi label="Plano" value={<>{s.plan_name} <span className="text-xs font-normal text-slate-500">v{s.plan_version}</span></>} hint={s.interval === "year" ? "anual" : "mensal"} />
            <Kpi label="Valor" value={brl(s.amount_cents)} hint={`por ${s.interval === "year" ? "ano" : "mês"}${s.livemode ? "" : " · sandbox"}`} />
            <Kpi label={s.cancel_at_period_end ? "Acesso até" : "Próxima cobrança"} value={d(s.cancel_at_period_end ? s.current_period_end : s.next_charge_at)} />
            <div className="card p-4"><div className="text-xs text-slate-400">Status</div><div className="mt-2"><Badge tone={STATUS[s.status]?.[1] || "slate"}>{STATUS[s.status]?.[0] || s.status}</Badge></div>
              {s.grace_until && s.status === "PAST_DUE" && <div className="mt-1 text-xs text-amber-200">tolerância até {d(s.grace_until)}</div>}</div>
          </div>
          {s.scheduled_plan && <Card><p className="text-sm text-slate-300">Troca agendada para o plano <strong className="text-white">{s.scheduled_plan}</strong> a partir de {d(s.current_period_end)}.</p></Card>}
          {s.status === "SUSPENDED" && <Card><p className="text-sm text-rose-200">Assinatura suspensa. Seus dados estão preservados; regularize o pagamento para reativar.</p></Card>}

          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="Gerenciar">
              <div className="space-y-4 text-sm">
                {s.status === "CANCEL_SCHEDULED" ? (
                  <button className={btn} onClick={() => act("/billing/reactivate", {}, "Assinatura reativada.")}>Reativar assinatura</button>
                ) : ["ACTIVE", "PAST_DUE"].includes(s.status) && (
                  <>
                    {cat && (
                      <div>
                        <p className="mb-2 text-slate-400">Alterar plano (vale a partir do próximo ciclo, sem cobrança proporcional):</p>
                        <div className="flex flex-wrap gap-2">
                          {cat.plans.filter((p) => p.code !== s.plan && p.purchasable).map((p) => (
                            <button key={p.code} className={btnGhost} onClick={() => act("/billing/change-plan", { plan: p.code, interval: s.interval }, `Troca para ${p.name} agendada.`)}>
                              {p.name} · {p.prices[s.interval as "month" | "year"] ? brl(p.prices[s.interval as "month" | "year"]!.amount_cents) : ""}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                    {!confirmCancel ? (
                      <button className={`${btnGhost} border-rose-500/40 text-rose-200`} onClick={() => setConfirmCancel(true)}>Cancelar assinatura</button>
                    ) : (
                      <div className="rounded-xl border border-rose-500/30 p-4">
                        <p className="text-slate-200">{s.within_withdrawal ? "Você está no prazo de arrependimento: pode cancelar com reembolso integral (acesso encerra na hora) ou cancelar ao fim do período." : `As cobranças futuras param agora e o acesso continua até ${d(s.current_period_end)}.`}</p>
                        <label className="mt-3 block text-xs text-slate-400">Motivo (opcional)<input className={input} maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
                        <div className="mt-3 flex flex-wrap gap-2">
                          <button className={`${btnGhost} border-rose-500/40 text-rose-200`} onClick={async () => { if (await act("/billing/cancel", { reason })) { setConfirmCancel(false); track("subscription_canceled", { plan: s.plan }); } }}>Confirmar cancelamento</button>
                          {s.within_withdrawal && <button className={`${btnGhost} border-rose-500/40 text-rose-200`} onClick={async () => { if (await act("/billing/cancel", { reason, withdrawal: true })) { setConfirmCancel(false); track("subscription_canceled", { plan: s.plan }); } }}>Arrependimento com reembolso integral</button>}
                          <button className={btnGhost} onClick={() => setConfirmCancel(false)}>Manter assinatura</button>
                        </div>
                      </div>
                    )}
                  </>
                )}
                {msg && <p role="status" className="text-emerald-300">{msg}</p>}
                {err && <p role="alert" className="text-rose-300">{err}</p>}
              </div>
            </Card>
            <Card title="Uso do plano">
              <table className="w-full text-sm">
                <tbody>
                  {Object.entries(USAGE_LIMIT).map(([m, [lk, per]]) => {
                    const lim = data.entitlements.limits[lk];
                    const used = data.usage[m]?.[per] ?? 0;
                    if (lim == null && !used) return null;
                    return (
                      <tr key={m} className="border-t border-white/5">
                        <td className="py-2 text-slate-300">{LIMIT_LABELS[lk] ?? m}</td>
                        <td className="tnum py-2 text-right text-white">{used.toLocaleString("pt-BR")}{lim != null ? ` / ${lim.toLocaleString("pt-BR")}` : ""}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <p className="mt-3 text-xs text-slate-500">Limites diários renovam à meia-noite (UTC); mensais, no dia 1.</p>
            </Card>
          </div>

          <Card title="Faturas">
            {s.invoices?.length ? (
              <div className="overflow-x-auto"><table className="w-full min-w-[520px] text-sm">
                <thead className="text-left text-xs text-slate-500"><tr><th className="py-2">Data</th><th>Valor</th><th>Status</th><th>Período até</th><th>Comprovante</th></tr></thead>
                <tbody>{s.invoices.map((i) => (
                  <tr key={i.id} className="border-t border-white/5">
                    <td className="py-2 text-slate-300">{d(i.paid_at)}</td><td className="tnum text-white">{brl(i.amount_cents)}{i.refunded_cents ? <span className="text-xs text-slate-400"> (−{brl(i.refunded_cents)})</span> : null}</td>
                    <td><Badge tone={i.status === "paid" ? "emerald" : i.status.includes("refund") ? "slate" : "amber"}>{INV[i.status] || i.status}</Badge></td>
                    <td className="text-slate-400">{d(i.period_end)}</td>
                    <td>{i.receipt_url ? <a className="text-emerald-300 underline" href={i.receipt_url} rel="noopener noreferrer" target="_blank">abrir</a> : <span className="text-slate-600">—</span>}</td>
                  </tr>))}</tbody>
              </table></div>
            ) : <p className="text-sm text-slate-400">Nenhuma fatura ainda.</p>}
          </Card>
        </>
      )}
      <Card title="Privacidade e dados (LGPD)">
        <div className="flex flex-wrap gap-2 text-sm">
          <a href="/api/auth/export" download="meus-dados-loto-lab.json" className={btnGhost}>Exportar meus dados (JSON)</a>
          <button className={`${btnGhost} border-rose-500/40 text-rose-200`} onClick={async () => {
            if (!confirm("Excluir sua conta? A assinatura vigente será cancelada sem novas cobranças. Registros com obrigação de guarda (auditoria, faturas) ficam anonimizados.")) return;
            await api("/auth/me", { method: "DELETE" }); await refreshUser(); window.location.href = "/";
          }}>Excluir minha conta</button>
        </div>
      </Card>
    </div>
  );
}

export default function Page() {
  return (
    <>
      <PageTitle title="Minha assinatura" subtitle="Plano, cobranças, uso, faturas e seus dados." />
      <RequireUser><Content /></RequireUser>
    </>
  );
}
