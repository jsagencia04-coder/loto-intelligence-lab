"use client";

import Link from "next/link";
import { useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { Badge, btn, btnGhost, Card, ErrorBox, input, Kpi, Loading, PageTitle, RequireUser } from "@/components/lab/ui";
import { api } from "@/lib/api";
import { brl } from "@/lib/plans";

const TABS = ["Dashboard", "Clientes", "Planos", "Financeiro", "Marketing", "Infraestrutura", "Configurações"] as const;
type Tab = (typeof TABS)[number];
type Metrics = { mode: string; mrr_cents: number; arr_cents: number; active_subscribers: number; new_subscribers_30d: number; cancellations_30d: number;
  past_due: number; suspended: number; arpu_cents: number | null; churn_30d: number | null; checkout_sessions_30d: number; checkout_conversion_30d: number | null;
  revenue_30d_cents: number; refunds_30d_cents: number; ai_cost_month_usd: number; by_plan: Record<string, { subscribers: number; mrr_cents: number }> };
const pct = (v: number | null) => (v == null ? "—" : `${(v * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`);
const dt = (s: string | null | undefined) => (s ? new Date(s).toLocaleString("pt-BR") : "—");

function MetricsBlock({ m, title }: { m: Metrics; title: string }) {
  return (
    <Card title={title}>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="MRR" value={brl(m.mrr_cents)} /><Kpi label="ARR" value={brl(m.arr_cents)} />
        <Kpi label="Assinantes ativos" value={m.active_subscribers} /><Kpi label="Ticket médio" value={m.arpu_cents != null ? brl(m.arpu_cents) : "—"} />
        <Kpi label="Novos (30d)" value={m.new_subscribers_30d} /><Kpi label="Cancelamentos (30d)" value={m.cancellations_30d} hint={`churn ${pct(m.churn_30d)}`} />
        <Kpi label="Inadimplentes / suspensos" value={`${m.past_due} / ${m.suspended}`} /><Kpi label="Conversão do checkout (30d)" value={pct(m.checkout_conversion_30d)} hint={`${m.checkout_sessions_30d} sessões`} />
        <Kpi label="Receita (30d)" value={brl(m.revenue_30d_cents)} /><Kpi label="Reembolsos (30d)" value={brl(m.refunds_30d_cents)} />
        <Kpi label="Custo de IA (mês)" value={`US$ ${m.ai_cost_month_usd.toLocaleString("pt-BR")}`} />
      </div>
      {Object.keys(m.by_plan).length > 0 && (
        <table className="mt-4 w-full text-sm"><tbody>{Object.entries(m.by_plan).map(([p, v]) => (
          <tr key={p} className="border-t border-white/5"><td className="py-2 text-slate-300">{p}</td><td className="text-right text-white">{v.subscribers} assinantes</td><td className="tnum text-right text-white">{brl(v.mrr_cents)}/mês</td></tr>))}</tbody></table>
      )}
    </Card>
  );
}

function Dashboard() {
  const { data, error } = useApi<{ production: Metrics; sandbox: Metrics; environment: { label: string; live: boolean }; users: number; leads: number }>("/admin/dashboard");
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-3"><Kpi label="Ambiente" value={data.environment.live ? "Produção" : "Sandbox"} hint={data.environment.label} /><Kpi label="Usuários" value={data.users} /><Kpi label="Leads" value={data.leads} /></div>
      <MetricsBlock m={data.production} title="Produção (receita real)" />
      <MetricsBlock m={data.sandbox} title="Sandbox (testes — sem dinheiro)" />
    </div>
  );
}

type Cust = { id: number; email: string; name: string; role: string; created_at: string; email_verified: boolean; mfa: boolean; plan: string | null; status: string | null; ai_cost_month_usd: number };
function Customers() {
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [sel, setSel] = useState<number | null>(null);
  const list = useApi<{ total: number; items: Cust[] }>(`/admin/customers${term ? `?q=${encodeURIComponent(term)}` : ""}`);
  const one = useApi<{ user: Cust & { signup_utm: Record<string, string> | null }; subscriptions: { id: string; plan_name: string; status: string; amount_cents: number; interval: string; livemode: boolean; invoices: { id: number; amount_cents: number; status: string }[] }[]; usage: { metric: string; period: string; value: number }[]; audit: { action: string; at: string }[] }>(sel ? `/admin/customers/${sel}` : null);
  const sim = async (sid: string, kind: string) => { await api(`/admin/sandbox/subscriptions/${sid}/event`, { method: "POST", json: { kind } }); one.reload(); list.reload(); };
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1fr]">
      <Card title={`Clientes (${list.data?.total ?? "…"})`}>
        <form onSubmit={(e) => { e.preventDefault(); setTerm(q); }} className="mb-3 flex gap-2"><input className={input} placeholder="Buscar por e-mail ou nome" value={q} onChange={(e) => setQ(e.target.value)} /><button className={btnGhost}>Buscar</button></form>
        {list.error && <ErrorBox error={list.error} />}
        <ul className="divide-y divide-white/5 text-sm">{list.data?.items.map((c) => (
          <li key={c.id}><button onClick={() => setSel(c.id)} className={`flex w-full flex-wrap justify-between gap-2 py-2 text-left hover:bg-white/[.02] ${sel === c.id ? "text-emerald-300" : "text-slate-200"}`}>
            <span>{c.email}{c.role === "admin" ? " · admin" : ""}</span><span className="text-xs text-slate-400">{c.plan || "sem plano"} {c.status ? `· ${c.status}` : ""}</span></button></li>))}</ul>
      </Card>
      <Card title="Detalhes">
        {!sel ? <p className="text-sm text-slate-400">Selecione um cliente.</p> : !one.data ? <Loading /> : (
          <div className="space-y-4 text-sm">
            <p className="text-white">{one.data.user.name || "—"} · {one.data.user.email}</p>
            <p className="text-xs text-slate-400">Cadastro {dt(one.data.user.created_at)} · e-mail {one.data.user.email_verified ? "confirmado" : "não confirmado"} · MFA {one.data.user.mfa ? "sim" : "não"} · origem {one.data.user.signup_utm ? Object.values(one.data.user.signup_utm).join(" / ") : "—"}</p>
            {one.data.subscriptions.map((s) => (
              <div key={s.id} className="rounded-xl border border-white/10 p-3">
                <p className="text-slate-200">{s.plan_name} · {brl(s.amount_cents)}/{s.interval === "year" ? "ano" : "mês"} <Badge tone={s.status === "ACTIVE" ? "emerald" : "slate"}>{s.status}</Badge> {!s.livemode && <Badge tone="gold">sandbox</Badge>}</p>
                <p className="mt-1 text-xs text-slate-500">{s.invoices.length} faturas</p>
                {!s.livemode && <div className="mt-2 flex flex-wrap gap-1">{["PAYMENT_CONFIRMED", "PAYMENT_OVERDUE", "PAYMENT_CHARGEBACK"].map((k) => <button key={k} className="rounded border border-white/10 px-2 py-1 text-[11px] text-slate-300 hover:bg-white/5" onClick={() => sim(s.id, k)}>simular {k.replace("PAYMENT_", "").toLowerCase()}</button>)}</div>}
              </div>
            ))}
            <div><p className="mb-1 text-xs text-slate-500">Uso recente</p><p className="text-xs text-slate-300">{one.data.usage.slice(0, 12).map((u) => `${u.metric} ${u.period}: ${u.value}`).join(" · ") || "—"}</p></div>
            <div><p className="mb-1 text-xs text-slate-500">Auditoria</p><ul className="text-xs text-slate-400">{one.data.audit.slice(0, 10).map((a, i) => <li key={i}>{dt(a.at)} — {a.action}</li>)}</ul></div>
          </div>
        )}
      </Card>
    </div>
  );
}

type APlan = { code: string; name: string; tagline: string; highlighted: boolean; active: boolean; prices: { month: { amount_cents: number } | null; year: { amount_cents: number } | null };
  features: { key: string }[]; limits: Record<string, number>; versions: { version: number; status: string; subscribers: number; created_at: string; notes: string | null }[] };
function Plans() {
  const { data, error, reload } = useApi<{ plans: APlan[]; features: { key: string; label: string; module: string; available: boolean }[] }>("/admin/plans");
  const [edit, setEdit] = useState<{ code: string; name: string; tagline: string; month: string; year: string; features: string[]; limits: string; highlighted: boolean; notes: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  async function save() {
    if (!edit) return;
    setMsg(null);
    try {
      await api("/admin/plans", { method: "POST", json: { code: edit.code, name: edit.name, tagline: edit.tagline, month_cents: Math.round(Number(edit.month.replace(",", ".")) * 100),
        year_cents: Math.round(Number(edit.year.replace(",", ".")) * 100), features: edit.features, limits: JSON.parse(edit.limits || "{}"), highlighted: edit.highlighted, notes: edit.notes } });
      setMsg("Nova versão publicada. Assinantes atuais mantêm a versão contratada."); setEdit(null); reload();
    } catch (e) { setMsg((e as Error).message); }
  }
  return (
    <div className="space-y-6">
      <div className="grid gap-4 lg:grid-cols-3">
        {data.plans.map((p) => (
          <Card key={p.code} title={`${p.name} (${p.code})`} actions={<button className="text-xs text-emerald-300 underline" onClick={() => setEdit({ code: p.code, name: p.name, tagline: p.tagline, month: String((p.prices.month?.amount_cents ?? 0) / 100), year: String((p.prices.year?.amount_cents ?? 0) / 100), features: p.features.map((f) => f.key), limits: JSON.stringify(p.limits), highlighted: p.highlighted, notes: "" })}>editar</button>}>
            <p className="tnum text-white">{p.prices.month ? brl(p.prices.month.amount_cents) : "—"}/mês · {p.prices.year ? brl(p.prices.year.amount_cents) : "—"}/ano</p>
            <p className="mt-1 text-xs text-slate-400">{p.features.length} funcionalidades {p.highlighted && "· destaque"}</p>
            <ul className="mt-3 space-y-1 text-xs text-slate-400">{p.versions.map((v) => <li key={v.version}>v{v.version} · {v.status} · {v.subscribers} assinantes · {dt(v.created_at)}</li>)}</ul>
          </Card>
        ))}
      </div>
      {edit && (
        <Card title={`Publicar nova versão — ${edit.code}`}>
          <div className="grid gap-3 md:grid-cols-2">
            <label className="text-xs text-slate-400">Nome<input className={input} value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></label>
            <label className="text-xs text-slate-400">Subtítulo<input className={input} value={edit.tagline} onChange={(e) => setEdit({ ...edit, tagline: e.target.value })} /></label>
            <label className="text-xs text-slate-400">Preço mensal (R$)<input className={input} value={edit.month} onChange={(e) => setEdit({ ...edit, month: e.target.value })} /></label>
            <label className="text-xs text-slate-400">Preço anual (R$)<input className={input} value={edit.year} onChange={(e) => setEdit({ ...edit, year: e.target.value })} /></label>
            <label className="text-xs text-slate-400 md:col-span-2">Limites (JSON)<input className={`${input} font-mono`} value={edit.limits} onChange={(e) => setEdit({ ...edit, limits: e.target.value })} /></label>
            <label className="text-xs text-slate-400 md:col-span-2">Notas da versão<input className={input} value={edit.notes} onChange={(e) => setEdit({ ...edit, notes: e.target.value })} /></label>
          </div>
          <fieldset className="mt-4"><legend className="mb-2 text-xs text-slate-400">Funcionalidades</legend>
            <div className="grid gap-1 sm:grid-cols-2 lg:grid-cols-3">{data.features.map((f) => (
              <label key={f.key} className="flex gap-2 text-sm text-slate-300"><input type="checkbox" className="accent-emerald-500" checked={edit.features.includes(f.key)} onChange={(e) => setEdit({ ...edit, features: e.target.checked ? [...edit.features, f.key] : edit.features.filter((k) => k !== f.key) })} />{f.label}{!f.available && <span className="text-amber-300"> (indisponível)</span>}</label>))}</div>
          </fieldset>
          <label className="mt-3 flex gap-2 text-sm text-slate-300"><input type="checkbox" className="accent-emerald-500" checked={edit.highlighted} onChange={(e) => setEdit({ ...edit, highlighted: e.target.checked })} />Destacar como mais escolhido</label>
          <div className="mt-4 flex gap-2"><button className={btn} onClick={save}>Publicar versão</button><button className={btnGhost} onClick={() => setEdit(null)}>Cancelar</button></div>
        </Card>
      )}
      {msg && <p className="text-sm text-emerald-300">{msg}</p>}
      <Card title="Disponibilidade das funcionalidades">
        <p className="mb-3 text-xs text-slate-400">Planos com funcionalidade indisponível não podem ser contratados.</p>
        <div className="grid gap-1 sm:grid-cols-2 lg:grid-cols-3">{data.features.map((f) => (
          <label key={f.key} className="flex gap-2 text-sm text-slate-300"><input type="checkbox" className="accent-emerald-500" checked={f.available} onChange={async (e) => { await api(`/admin/features/${f.key}`, { method: "POST", json: { available: e.target.checked } }); reload(); }} />{f.label} <span className="text-xs text-slate-500">{f.module}</span></label>))}</div>
      </Card>
    </div>
  );
}

function Finance() {
  const { data, error, reload } = useApi<{ invoices: { id: number; subscription_id: string; amount_cents: number; status: string; paid_at: string | null; refunded_cents: number; livemode: boolean }[];
    webhooks: { id: number; provider: string; event_id: string; kind: string; status: string; detail: string | null; received_at: string }[]; refunds: { id: number; invoice_id: number; amount_cents: number; status: string; reason: string; at: string }[] }>("/admin/finance");
  const [msg, setMsg] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const refund = async (id: number, max: number) => {
    const v = prompt(`Valor do reembolso em R$ (máx. ${(max / 100).toFixed(2)})`, (max / 100).toFixed(2));
    if (!v) return;
    const reason = prompt("Motivo") || "";
    try { await api(`/admin/invoices/${id}/refund`, { method: "POST", json: { amount_cents: Math.round(Number(v.replace(",", ".")) * 100), reason } }); setMsg("Reembolso solicitado."); reload(); }
    catch (e) { setMsg((e as Error).message); }
  };
  return (
    <div className="space-y-6">
      <div className="flex gap-2"><button className={btnGhost} onClick={async () => { const r = await api("/admin/reconcile", { method: "POST", json: {} }); setMsg(`Rotina executada: ${JSON.stringify(r)}`); reload(); }}>Executar rotina de vencimentos</button></div>
      {msg && <p className="text-sm text-emerald-300">{msg}</p>}
      <Card title="Faturas">
        <div className="overflow-x-auto"><table className="w-full min-w-[640px] text-sm"><thead className="text-left text-xs text-slate-500"><tr><th className="py-2">#</th><th>Valor</th><th>Status</th><th>Pago em</th><th>Ambiente</th><th /></tr></thead>
          <tbody>{data.invoices.map((i) => (
            <tr key={i.id} className="border-t border-white/5"><td className="py-2 text-slate-400">{i.id}</td><td className="tnum text-white">{brl(i.amount_cents)}{i.refunded_cents ? ` (−${brl(i.refunded_cents)})` : ""}</td>
              <td><Badge tone={i.status === "paid" ? "emerald" : i.status === "chargeback" ? "rose" : "slate"}>{i.status}</Badge></td><td className="text-slate-400">{dt(i.paid_at)}</td><td>{i.livemode ? "produção" : "sandbox"}</td>
              <td>{["paid", "partially_refunded"].includes(i.status) && <button className="text-xs text-emerald-300 underline" onClick={() => refund(i.id, i.amount_cents - i.refunded_cents)}>reembolsar</button>}</td></tr>))}</tbody></table></div>
      </Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Webhooks recebidos"><ul className="space-y-1 text-xs">{data.webhooks.map((w) => <li key={w.id} className="text-slate-300">{dt(w.received_at)} · {w.provider} · {w.kind} · <span className={w.status === "processed" ? "text-emerald-300" : "text-amber-200"}>{w.status}</span>{w.detail ? ` — ${w.detail}` : ""}</li>)}</ul></Card>
        <Card title="Reembolsos"><ul className="space-y-1 text-xs">{data.refunds.map((r) => <li key={r.id} className="text-slate-300">{dt(r.at)} · fatura {r.invoice_id} · {brl(r.amount_cents)} · {r.status} — {r.reason}</li>)}</ul></Card>
      </div>
    </div>
  );
}

function Marketing() {
  const { data, error, reload } = useApi<{ funnel: Record<string, number>; utm: { source: string; medium: string; campaign: string; events: number }[]; ab_tests: { experiment: string; variant: string; event: string; count: number }[];
    coupons: { code: string; percent_off: number; redeemed: number; max: number | null; active: boolean; campaign: string | null }[]; checkout: { started: number; completed: number }; leads: number; note: string }>("/admin/marketing");
  const [c, setC] = useState({ code: "", percent_off: "10", campaign: "" });
  const [msg, setMsg] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const order = ["landing_view", "pricing_viewed", "plan_selected", "signup_started", "signup_completed", "checkout_started", "subscription_activated", "subscription_canceled"];
  return (
    <div className="space-y-6">
      <p className="text-xs text-slate-500">{data.note}</p>
      <Card title="Funil (30 dias)"><div className="grid gap-3 sm:grid-cols-4">{order.map((k) => <Kpi key={k} label={k} value={data.funnel[k] ?? 0} />)}</div>
        <p className="mt-3 text-xs text-slate-400">Checkout: {data.checkout.started} iniciados · {data.checkout.completed} concluídos · {data.leads} leads</p></Card>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Campanhas (UTM)"><ul className="space-y-1 text-sm">{data.utm.length ? data.utm.map((u, i) => <li key={i} className="text-slate-300">{u.source} / {u.medium || "—"} / {u.campaign || "—"}: {u.events}</li>) : <li className="text-slate-500">Sem eventos com UTM.</li>}</ul></Card>
        <Card title="Testes A/B"><ul className="space-y-1 text-sm">{data.ab_tests.length ? data.ab_tests.map((a, i) => <li key={i} className="text-slate-300">{a.experiment} {a.variant} · {a.event}: {a.count}</li>) : <li className="text-slate-500">Sem dados (A/B desativado por padrão).</li>}</ul></Card>
      </div>
      <Card title="Cupons">
        <ul className="mb-4 space-y-1 text-sm">{data.coupons.map((x) => <li key={x.code} className="text-slate-300">{x.code} · {x.percent_off}% · {x.redeemed}{x.max ? `/${x.max}` : ""} usos · {x.active ? "ativo" : "inativo"} {x.campaign ? `· ${x.campaign}` : ""}</li>)}</ul>
        <div className="grid gap-2 sm:grid-cols-4">
          <input className={input} placeholder="CÓDIGO" value={c.code} onChange={(e) => setC({ ...c, code: e.target.value.toUpperCase() })} />
          <input className={input} placeholder="% desconto" value={c.percent_off} onChange={(e) => setC({ ...c, percent_off: e.target.value })} />
          <input className={input} placeholder="campanha" value={c.campaign} onChange={(e) => setC({ ...c, campaign: e.target.value })} />
          <button className={btn} onClick={async () => { try { await api("/admin/coupons", { method: "POST", json: { code: c.code, percent_off: Number(c.percent_off), campaign: c.campaign || null } }); setMsg("Cupom salvo."); reload(); } catch (e) { setMsg((e as Error).message); } }}>Salvar cupom</button>
        </div>
        {msg && <p className="mt-2 text-sm text-emerald-300">{msg}</p>}
      </Card>
    </div>
  );
}

function Infra() {
  const { data, error } = useApi<{ month: string; by_plan: Record<string, { users: number; requests: number; tokens: number; cost_usd: number }>; pricing_configured: boolean; daily_budget_usd: number | null; note: string }>("/admin/ai-costs");
  const emails = useApi<{ smtp_configured: boolean; items: { id: number; to: string; template: string; status: string; created_at: string }[] }>("/admin/emails");
  return (
    <div className="space-y-6">
      <Card title="Operação"><div className="flex flex-wrap gap-2"><Link href="/lab/operacoes" className={btnGhost}>Central operacional (sincronização)</Link><Link href="/lab/integridade" className={btnGhost}>Integridade da base</Link><Link href="/lab/ciencia" className={btnGhost}>Science Lab</Link></div></Card>
      <Card title="Custos de IA">
        {error ? <ErrorBox error={error} /> : !data ? <Loading /> : (
          <>
            {!data.pricing_configured && <p className="mb-2 text-sm text-amber-200">Preços por token não configurados (AI_PRICE_INPUT_USD_PER_MTOK / AI_PRICE_OUTPUT_USD_PER_MTOK): custos aparecem como zero.</p>}
            <p className="text-xs text-slate-400">Mês {data.month} · orçamento diário global: {data.daily_budget_usd != null ? `US$ ${data.daily_budget_usd}` : "não definido"}</p>
            <ul className="mt-2 text-sm">{Object.entries(data.by_plan).map(([p, v]) => <li key={p} className="text-slate-300">{p}: {v.users} usuários · {v.requests} perguntas · {v.tokens.toLocaleString("pt-BR")} tokens · US$ {v.cost_usd.toFixed(4)}</li>)}</ul>
          </>
        )}
      </Card>
      <Card title="Fila de e-mails">
        {emails.data && <p className="mb-2 text-sm text-slate-400">SMTP {emails.data.smtp_configured ? "configurado" : "NÃO configurado — mensagens ficam na fila"}</p>}
        <ul className="space-y-1 text-xs">{emails.data?.items.map((m) => <li key={m.id} className="text-slate-300">{dt(m.created_at)} · {m.template} → {m.to} · {m.status}</li>)}</ul>
      </Card>
    </div>
  );
}

type Settings = { company: Record<string, string>; environment: { label: string }; email: { smtp_configured: boolean; from: string }; domain: { public_base_url: string; https: boolean; cookie_secure: boolean };
  ai: { configured: boolean }; gateway: { provider: string; asaas_key: boolean; asaas_webhook_token: boolean; asaas_environment: string; live_approved: boolean } };
const COMPANY: [string, string][] = [["legal_name", "Razão social"], ["trade_name", "Nome fantasia"], ["cnpj", "CNPJ"], ["address", "Endereço"], ["contact_email", "E-mail de contato"],
  ["support_email", "E-mail de suporte"], ["dpo_name", "Encarregado (DPO)"], ["dpo_email", "E-mail do DPO"], ["phone", "Telefone"]];
function SettingsTab() {
  const { data, error, reload } = useApi<Settings>("/admin/settings");
  const audit = useApi<{ id: number; action: string; target_type: string | null; target_id: string | null; at: string }[]>("/admin/audit");
  const [co, setCo] = useState<Record<string, string> | null>(null);
  const [doc, setDoc] = useState<{ slug: string; title: string; body_md: string; status: string; approved_by: string } | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const c = co ?? data.company;
  const check = (ok: boolean, label: string, hint?: string) => <li className="flex gap-2"><span className={ok ? "text-emerald-400" : "text-amber-300"}>{ok ? "✓" : "!"}</span><span className="text-slate-300">{label}{hint && <span className="block text-xs text-slate-500">{hint}</span>}</span></li>;
  return (
    <div className="space-y-6">
      <Card title="Prontidão para lançamento comercial">
        <ul className="grid gap-2 text-sm md:grid-cols-2">
          {check(data.domain.https, "Domínio com HTTPS", data.domain.public_base_url)}
          {check(data.domain.cookie_secure, "Cookies seguros (COOKIE_SECURE=true)")}
          {check(data.gateway.asaas_key && data.gateway.asaas_webhook_token, "Credenciais do intermediador (Asaas) no .env", `provedor atual: ${data.gateway.provider}`)}
          {check(data.gateway.live_approved, "Cobrança real autorizada (BILLING_LIVE_APPROVED)", data.environment.label)}
          {check(data.email.smtp_configured, "SMTP configurado", data.email.from)}
          {check(!!(data.company.legal_name && data.company.cnpj), "Dados da empresa preenchidos")}
          {check(data.ai.configured, "Chave da IA configurada")}
        </ul>
        <p className="mt-3 text-xs text-slate-500">Segredos nunca são exibidos aqui — apenas se estão presentes. Eles ficam somente no .env do servidor.</p>
      </Card>
      <Card title="Dados da empresa (usados nos documentos e no rodapé)">
        <div className="grid gap-3 md:grid-cols-2">{COMPANY.map(([k, l]) => <label key={k} className="text-xs text-slate-400">{l}<input className={input} value={c[k] || ""} onChange={(e) => setCo({ ...c, [k]: e.target.value })} /></label>)}</div>
        <button className={`${btn} mt-4`} onClick={async () => { await api("/admin/settings/company", { method: "POST", json: c }); setMsg("Dados salvos."); setCo(null); reload(); }}>Salvar</button>
      </Card>
      <Card title="Documentos legais (versionados)">
        <div className="flex flex-wrap gap-2">{["termos", "privacidade", "cancelamento", "reembolso", "cookies"].map((s) => (
          <button key={s} className={btnGhost} onClick={async () => { const d = await api<{ title: string; body_md: string; status: string }>(`/legal/${s}`); setDoc({ slug: s, title: d.title, body_md: d.body_md, status: d.status, approved_by: "" }); }}>{s}</button>))}</div>
        {doc && (
          <div className="mt-4 space-y-3">
            <p className="text-xs text-slate-400">Editando <strong>{doc.slug}</strong>. Publicar cria uma nova versão; aceites anteriores permanecem vinculados à versão aceita. O texto carregado já tem os dados da empresa aplicados.</p>
            <input className={input} value={doc.title} onChange={(e) => setDoc({ ...doc, title: e.target.value })} />
            <textarea className={`${input} h-72 font-mono text-xs`} value={doc.body_md} onChange={(e) => setDoc({ ...doc, body_md: e.target.value })} />
            <div className="grid gap-2 md:grid-cols-2">
              <select className={input} value={doc.status} onChange={(e) => setDoc({ ...doc, status: e.target.value })}><option value="rascunho">Rascunho</option><option value="aprovado">Aprovado juridicamente</option></select>
              <input className={input} placeholder="Aprovado por (nome / OAB)" value={doc.approved_by} onChange={(e) => setDoc({ ...doc, approved_by: e.target.value })} />
            </div>
            <button className={btn} onClick={async () => { try { await api(`/admin/legal/${doc.slug}`, { method: "POST", json: { title: doc.title, body_md: doc.body_md, status: doc.status, approved_by: doc.approved_by || null } }); setMsg("Nova versão publicada."); setDoc(null); } catch (e) { setMsg((e as Error).message); } }}>Publicar nova versão</button>
          </div>
        )}
      </Card>
      {msg && <p className="text-sm text-emerald-300">{msg}</p>}
      <Card title="Log de auditoria administrativa"><ul className="space-y-1 text-xs">{audit.data?.map((a) => <li key={a.id} className="text-slate-300">{dt(a.at)} · {a.action} {a.target_type ? `· ${a.target_type}:${a.target_id}` : ""}</li>)}</ul></Card>
    </div>
  );
}

function Admin() {
  const { user } = useLab();
  const [tab, setTab] = useState<Tab>("Dashboard");
  if (user && user.role !== "admin") return <ErrorBox error={{ status: 403, message: "Acesso restrito a administradores." }} />;
  return (
    <>
      <div role="tablist" aria-label="Administração" className="mb-6 flex gap-1 overflow-x-auto rounded-xl bg-ink-900 p-1">
        {TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={`whitespace-nowrap rounded-lg px-4 py-2 text-sm ${tab === t ? "bg-emerald-500/15 text-emerald-300" : "text-slate-300 hover:text-white"}`}>{t}</button>)}
      </div>
      {tab === "Dashboard" && <Dashboard />}{tab === "Clientes" && <Customers />}{tab === "Planos" && <Plans />}{tab === "Financeiro" && <Finance />}
      {tab === "Marketing" && <Marketing />}{tab === "Infraestrutura" && <Infra />}{tab === "Configurações" && <SettingsTab />}
    </>
  );
}

export default function Page() {
  return (
    <>
      <PageTitle title="Administração" subtitle="Central comercial: receita, clientes, planos, finanças, marketing e configurações." />
      <RequireUser><Admin /></RequireUser>
    </>
  );
}
