"use client";

import Link from "next/link";
import type { Envelope } from "@/lib/api";
import { useLab } from "./context";

export const chartTooltip = {
  contentStyle: { background: "#0d1c33", border: "1px solid rgba(148,163,184,.2)", borderRadius: 12, color: "#e6edf7", fontSize: 12 },
};
export const axis = { tick: { fill: "#94a3b8", fontSize: 11 }, stroke: "rgba(148,163,184,.25)" };

export function PageTitle({ title, subtitle, badge }: { title: string; subtitle?: string; badge?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-white md:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-slate-400">{subtitle}</p>}
      </div>
      {badge}
    </div>
  );
}

export function Card({ title, children, className = "", actions }: { title?: string; children: React.ReactNode; className?: string; actions?: React.ReactNode }) {
  return (
    <section className={`card p-5 ${className}`}>
      {(title || actions) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          {title && <h2 className="text-sm font-semibold tracking-wide text-slate-200">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function Kpi({ label, value, hint }: { label: string; value: React.ReactNode; hint?: string }) {
  return (
    <div className="card p-4">
      <div className="text-xs text-slate-400">{label}</div>
      <div className="tnum mt-1 text-xl font-semibold text-white">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function Ball({ n, active = true, small }: { n: number; active?: boolean; small?: boolean }) {
  return (
    <span className={`tnum inline-grid place-items-center rounded-full font-semibold ${small ? "h-7 w-7 text-[11px]" : "h-8 w-8 text-xs"} ${active ? "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30" : "bg-white/5 text-slate-500"}`}>
      {n === 100 ? "00" : String(n).padStart(2, "0")}
    </span>
  );
}

/** Volante de dezenas para qualquer modalidade (1..universe). */
export function NumberGrid({ universe, selected, onToggle, label }: { universe: number; selected: number[]; onToggle: (n: number) => void; label?: string }) {
  const cols = universe > 31 ? "grid-cols-10" : universe === 31 ? "grid-cols-7" : "grid-cols-5";
  const size = universe > 60 ? "h-7 w-7 text-[10px]" : "h-9 w-9 text-xs";
  return (
    <div className={`mt-2 grid w-max ${cols} gap-1.5`} role="group" aria-label={label || "Dezenas"}>
      {Array.from({ length: universe }, (_, i) => i + 1).map((n) => (
        <button key={n} type="button" onClick={() => onToggle(n)} aria-pressed={selected.includes(n)}
          className={`tnum rounded-full font-semibold ${size} ${selected.includes(n) ? "bg-emerald-500 text-navy-950" : "bg-white/5 text-slate-300 hover:bg-white/10"}`}>
          {n === 100 ? "00" : String(n).padStart(2, "0")}
        </button>
      ))}
    </div>
  );
}

export function Loading({ label = "Calculando…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-10 text-sm text-slate-400" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-emerald-500 border-t-transparent" /> {label}
    </div>
  );
}

export function ErrorBox({ error }: { error: { status: number; message: string; code?: string } }) {
  if (error.code === "insufficient_data") return <NoData message={error.message} />;
  if (error.code === "modality_limited")
    return <div role="status" className="rounded-xl border border-sky-400/30 bg-sky-400/10 p-4 text-sm text-sky-100">{error.message}</div>;
  if (error.status === 401) return <NeedLogin />;
  if (error.status === 402) return <NeedPlan message={error.message} />;
  if (error.code === "mfa_setup_required" || error.code === "mfa_required") return <NeedMfa message={error.message} setup={error.code === "mfa_setup_required"} />;
  if (error.code === "usage_limit") return <div role="alert" className="rounded-xl border border-amber-400/30 bg-amber-400/10 p-4 text-sm text-amber-100">{error.message} <Link href="/lab/assinatura" className="underline">Ver uso e planos</Link></div>;
  return <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">{error.message}</div>;
}

export function NoData({ message }: { message?: string }) {
  return (
    <div className="rounded-2xl border border-dashed border-amber-400/30 bg-amber-400/5 p-6">
      <p className="font-semibold text-amber-200">Base de resultados oficiais insuficiente</p>
      <p className="mt-1 text-sm text-slate-300">{message || "Ainda não há concursos oficiais importados."}</p>
      <p className="mt-2 text-sm text-slate-400">
        O laboratório não exibe estatísticas fictícias. A sincronização automática (a cada 30 minutos) preenche a base; um administrador também pode sincronizar manualmente em{" "}
        <Link href="/lab/integridade" className="text-emerald-400 underline">Integridade da base</Link>.
      </p>
    </div>
  );
}

export function NeedPlan({ message }: { message?: string }) {
  return (
    <div className="rounded-2xl border border-gold/30 bg-gold/5 p-6">
      <p className="font-semibold text-gold-soft">Recurso de um plano superior</p>
      <p className="mt-1 text-sm text-slate-300">{message || "Este módulo não está incluído no seu plano atual."}</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <Link href="/planos" className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-bold text-ink-950">Ver planos</Link>
        <Link href="/lab/assinatura" className="rounded-lg border border-white/15 px-4 py-2 text-sm text-slate-200">Minha assinatura</Link>
      </div>
    </div>
  );
}

export function NeedMfa({ message, setup }: { message?: string; setup?: boolean }) {
  return (
    <div className="rounded-2xl border border-sky-400/30 bg-sky-400/5 p-6">
      <p className="font-semibold text-sky-200">Autenticação em dois fatores necessária</p>
      <p className="mt-1 text-sm text-slate-300">{message}</p>
      <Link href={setup ? "/lab/seguranca" : "/lab/entrar"} className="mt-4 inline-block rounded-lg bg-emerald-500 px-4 py-2 text-sm font-bold text-ink-950">{setup ? "Ativar MFA" : "Entrar novamente"}</Link>
    </div>
  );
}

export function NeedLogin() {
  return (
    <div className="rounded-2xl border border-white/10 bg-white/[.02] p-6">
      <p className="font-semibold text-white">Entre para usar este módulo</p>
      <p className="mt-1 text-sm text-slate-400">Laboratório de hipóteses, backtesting, registros de auditoria e o LOTO AI ANALYST exigem uma conta.</p>
      <div className="mt-4 flex flex-wrap gap-2"><Link href="/lab/entrar" className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-bold text-ink-950">Entrar</Link><Link href="/assinar" className="rounded-lg border border-white/15 px-4 py-2 text-sm text-slate-200">Criar conta</Link></div>
    </div>
  );
}

export function RequireUser({ children }: { children: React.ReactNode }) {
  const { user } = useLab();
  if (user === undefined) return <Loading label="Verificando sessão…" />;
  if (!user) return <NeedLogin />;
  return <>{children}</>;
}

export function EnvelopeMeta({ e }: { e: Pick<Envelope<unknown>, "method" | "formula" | "sample" | "period" | "limitations" | "interpretation"> }) {
  const period = e.period?.first_contest ? `Concursos ${e.period.first_contest}–${e.period.last_contest}${e.period.first_date ? ` (${e.period.first_date} a ${e.period.last_date})` : ""}` : "—";
  return (
    <dl className="mt-4 grid gap-3 rounded-xl border border-white/10 bg-navy-950/50 p-4 text-xs md:grid-cols-2">
      <div className="md:col-span-2"><dt className="text-slate-500">Interpretação</dt><dd className="mt-0.5 text-sm text-slate-100">{e.interpretation}</dd></div>
      <div><dt className="text-slate-500">Método</dt><dd className="mt-0.5 text-slate-300">{e.method}</dd></div>
      <div><dt className="text-slate-500">Fórmula</dt><dd className="mt-0.5 font-mono text-emerald-300">{e.formula}</dd></div>
      <div><dt className="text-slate-500">Amostra</dt><dd className="mt-0.5 text-slate-300">{Object.entries(e.sample || {}).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`).join(" · ")}</dd></div>
      <div><dt className="text-slate-500">Período</dt><dd className="mt-0.5 text-slate-300">{period}</dd></div>
      <div className="md:col-span-2"><dt className="text-slate-500">Limitações</dt><dd className="mt-0.5 text-amber-200/90">{e.limitations}</dd></div>
    </dl>
  );
}

export function Badge({ children, tone = "emerald" }: { children: React.ReactNode; tone?: "emerald" | "amber" | "rose" | "slate" | "gold" }) {
  const t = {
    emerald: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
    amber: "border-amber-400/30 bg-amber-400/10 text-amber-200",
    rose: "border-rose-500/30 bg-rose-500/10 text-rose-200",
    slate: "border-white/15 bg-white/5 text-slate-300",
    gold: "border-gold/40 bg-gold/10 text-gold-soft",
  }[tone];
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${t}`}>{children}</span>;
}

export const input = "w-full rounded-lg border border-white/10 bg-navy-950/70 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none";
export const btn = "rounded-lg bg-emerald-500 px-4 py-2 text-sm font-bold text-ink-950 hover:bg-emerald-400 disabled:opacity-50";
export const btnGhost = "rounded-lg border border-white/15 px-4 py-2 text-sm text-slate-200 hover:bg-white/5 disabled:opacity-50";
