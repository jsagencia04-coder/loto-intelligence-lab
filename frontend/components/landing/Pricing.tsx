"use client";

import Link from "next/link";
import { Fragment, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { brl, type Catalog, LIMIT_LABELS } from "@/lib/plans";
import { track } from "@/lib/track";

export function SandboxBadge({ env }: { env?: Catalog["environment"] }) {
  if (!env || env.live) return null;
  return (
    <div className="sandbox-stripe rounded-xl border border-gold/40 px-4 py-2 text-center text-xs font-bold tracking-wide text-gold-soft" role="note">
      {env.label}
    </div>
  );
}

export function Pricing({ compact = false }: { compact?: boolean }) {
  const [cat, setCat] = useState<Catalog | null>(null);
  const [err, setErr] = useState(false);
  const [yearly, setYearly] = useState(false);
  useEffect(() => {
    api<Catalog>("/billing/plans").then(setCat).catch(() => setErr(true));
    track("pricing_viewed");
  }, []);
  if (err) return <p className="mt-8 text-slate-400">Não foi possível carregar os planos agora. Tente novamente em instantes.</p>;
  if (!cat) return <div className="mt-10 grid gap-5 lg:grid-cols-3">{[0, 1, 2].map((i) => <div key={i} className="card h-[520px] animate-pulse" />)}</div>;
  const interval = yearly ? "year" : "month";
  return (
    <div className="mt-10">
      <div className="flex flex-col items-center gap-4">
        <SandboxBadge env={cat.environment} />
        <div role="radiogroup" aria-label="Periodicidade" className="inline-flex rounded-full border border-white/10 bg-ink-800 p-1 text-sm">
          {[["Mensal", false], ["Anual", true]].map(([l, v]) => (
            <button key={String(l)} role="radio" aria-checked={yearly === v} onClick={() => setYearly(v as boolean)}
              className={`rounded-full px-5 py-2 font-semibold transition ${yearly === v ? "bg-emerald-500 text-ink-950" : "text-slate-300 hover:text-white"}`}>
              {l as string}{v ? <span className="ml-2 text-[11px] font-bold opacity-80">≈ 2 meses grátis</span> : null}
            </button>
          ))}
        </div>
      </div>
      <div className="mt-8 grid gap-5 lg:grid-cols-3">
        {cat.plans.map((p) => {
          const price = p.prices[interval];
          const monthly = p.prices.month?.amount_cents ?? 0;
          const saving = p.prices.year ? monthly * 12 - p.prices.year.amount_cents : 0;
          return (
            <article key={p.code} className={`card relative flex flex-col p-7 ${p.highlighted ? "ring-premium lg:-translate-y-3" : ""}`}>
              {p.highlighted && <span className="absolute -top-3 left-7 rounded-full bg-gold px-3 py-1 text-[11px] font-bold tracking-wider text-ink-950">MAIS ESCOLHIDO</span>}
              <h3 className="font-display text-xl font-bold text-white">{p.name}</h3>
              <p className="mt-1 min-h-10 text-sm text-slate-400">{p.tagline}</p>
              <div className="mt-6">
                {price ? (
                  <>
                    <span className="tnum font-display text-4xl font-extrabold text-white">{brl(price.amount_cents)}</span>
                    <span className="ml-1 text-sm text-slate-400">/{yearly ? "ano" : "mês"}</span>
                    {yearly && price.monthly_equivalent_cents ? (
                      <p className="mt-1 text-xs text-emerald-300">equivale a {brl(price.monthly_equivalent_cents)}/mês · economia de {brl(saving)} por ano</p>
                    ) : <p className="mt-1 text-xs text-slate-500">cobrança mensal recorrente</p>}
                  </>
                ) : <span className="text-slate-400">Indisponível</span>}
              </div>
              <Link href={`/assinar?plano=${p.code}&periodo=${interval}`} onClick={() => track("plan_selected", { plan: p.code, value: price ? price.amount_cents / 100 : undefined })}
                aria-disabled={!p.purchasable}
                className={`mt-6 ${p.highlighted ? "btn-primary" : "btn-ghost"} ${p.purchasable ? "" : "pointer-events-none opacity-50"}`}>
                {p.purchasable ? `Assinar ${p.name}` : "Em breve"}
              </Link>
              <ul className="mt-7 space-y-2.5 text-sm">
                {p.features.map((f) => (
                  <li key={f.key} className="flex gap-2.5 text-slate-200">
                    <span className="mt-0.5 text-emerald-400" aria-hidden="true">✓</span>{f.label}
                  </li>
                ))}
              </ul>
              {!compact && Object.keys(p.limits).length > 0 && (
                <dl className="mt-6 space-y-1 border-t border-white/5 pt-4 text-xs text-slate-400">
                  {Object.entries(p.limits).map(([k, v]) => (
                    <div key={k} className="flex justify-between gap-3"><dt>{LIMIT_LABELS[k] ?? k}</dt><dd className="tnum text-slate-300">{v.toLocaleString("pt-BR")}</dd></div>
                  ))}
                </dl>
              )}
            </article>
          );
        })}
      </div>
      <ul className="mx-auto mt-8 grid max-w-4xl gap-2 text-center text-xs text-slate-400 md:grid-cols-2">
        {Object.values(cat.terms).map((t) => <li key={t}>{t}</li>)}
      </ul>
      {!compact && <Comparison cat={cat} />}
    </div>
  );
}

export function Comparison({ cat }: { cat: Catalog }) {
  const has = (code: string, key: string) => cat.plans.find((p) => p.code === code)?.features.some((f) => f.key === key);
  const modules = Array.from(new Set(cat.features.map((f) => f.module)));
  return (
    <div className="mt-16 overflow-x-auto rounded-2xl border border-white/10">
      <table className="w-full min-w-[640px] text-sm">
        <caption className="sr-only">Comparação de funcionalidades por plano</caption>
        <thead className="bg-ink-800 text-left">
          <tr>
            <th scope="col" className="p-4 font-semibold text-white">Funcionalidade</th>
            {cat.plans.map((p) => <th key={p.code} scope="col" className="p-4 text-center font-semibold text-white">{p.name}</th>)}
          </tr>
        </thead>
        <tbody>
          {modules.map((m) => (
            <Fragment key={m}>
              <tr className="bg-white/[.02]"><th colSpan={cat.plans.length + 1} scope="colgroup" className="px-4 py-2 text-left text-[11px] font-bold tracking-[0.2em] text-emerald-400">{m}</th></tr>
              {cat.features.filter((f) => f.module === m).map((f) => (
                <tr key={f.key} className="border-t border-white/5">
                  <th scope="row" className="p-4 text-left font-normal text-slate-200">
                    {f.label}<span className="block text-xs text-slate-500">{f.description}</span>
                  </th>
                  {cat.plans.map((p) => (
                    <td key={p.code} className="p-4 text-center">
                      {has(p.code, f.key) ? <span className="text-emerald-400" aria-label="incluído">✓</span> : <span className="text-slate-600" aria-label="não incluído">—</span>}
                    </td>
                  ))}
                </tr>
              ))}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
