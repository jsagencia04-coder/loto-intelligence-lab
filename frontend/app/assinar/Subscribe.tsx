"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { SandboxBadge } from "@/components/landing/Pricing";
import { Field } from "@/components/PublicShell";
import { api } from "@/lib/api";
import { brl, type Catalog } from "@/lib/plans";
import { getUtm, track } from "@/lib/track";

type Me = { id: number; email: string; name: string; email_verified: boolean; role: string } | null;

export function Subscribe() {
  const q = useSearchParams();
  const router = useRouter();
  const [me, setMe] = useState<Me | undefined>(undefined);
  const [cat, setCat] = useState<Catalog | null>(null);
  const [plan, setPlan] = useState(q.get("plano") || "pro");
  const [interval, setInterval] = useState<"month" | "year">(q.get("periodo") === "year" ? "year" : "month");
  const [form, setForm] = useState({ name: "", email: "", password: "", accept: false, adult: false, marketing: false });
  const [taxId, setTaxId] = useState("");
  const [acceptBuy, setAcceptBuy] = useState(false);
  const [coupon, setCoupon] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [verifyLink, setVerifyLink] = useState<string | null>(null);

  const loadMe = useCallback(() => api<NonNullable<Me>>("/auth/me").then(setMe).catch(() => setMe(null)), []);
  useEffect(() => {
    loadMe();
    api<Catalog>("/billing/plans").then(setCat).catch(() => {});
  }, [loadMe]);

  async function register(e: React.FormEvent) {
    e.preventDefault();
    if (!form.adult) return setErr("A plataforma é exclusiva para maiores de 18 anos.");
    if (!form.accept) return setErr("Aceite os Termos de uso e a Política de privacidade para continuar.");
    setBusy(true); setErr(null);
    track("signup_started", { plan });
    try {
      const r = await api<{ sandbox_verification_link?: string }>("/auth/register", { method: "POST", json: {
        name: form.name, email: form.email, password: form.password, accept_terms: true, marketing_opt_in: form.marketing, utm: getUtm() } });
      track("signup_completed", { plan });
      setVerifyLink(r.sandbox_verification_link ?? null);
      await loadMe();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  async function resend() {
    try {
      const r = await api<{ sandbox_verification_link?: string; verified?: boolean }>("/auth/resend-verification", { method: "POST", json: {} });
      if (r.verified) await loadMe();
      setVerifyLink(r.sandbox_verification_link ?? null);
    } catch (e) { setErr((e as Error).message); }
  }

  async function checkout() {
    if (!acceptBuy) return setErr("Confirme o aceite dos termos da contratação.");
    setBusy(true); setErr(null);
    const p = cat?.plans.find((x) => x.code === plan);
    track("checkout_started", { plan, value: p?.prices[interval] ? p.prices[interval]!.amount_cents / 100 : undefined });
    try {
      const r = await api<{ checkout_url: string }>("/billing/checkout", { method: "POST", json: {
        plan, interval, accept_terms: true, coupon: coupon || undefined, tax_id: taxId || undefined, utm: getUtm() } });
      if (r.checkout_url.startsWith("/")) router.push(r.checkout_url);
      else window.location.href = r.checkout_url;
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  }

  const selected = cat?.plans.find((p) => p.code === plan);
  const price = selected?.prices[interval];
  const step = me === undefined ? 0 : !me ? 1 : !me.email_verified ? 2 : 3;

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_380px]">
      <div>
        <ol className="mb-8 flex flex-wrap gap-2 text-xs font-semibold" aria-label="Etapas">
          {["Conta", "Confirmação do e-mail", "Plano e pagamento"].map((s, i) => (
            <li key={s} className={`rounded-full border px-3 py-1 ${step === i + 1 ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-300" : step > i + 1 ? "border-white/10 text-slate-400" : "border-white/5 text-slate-600"}`}>
              {i + 1}. {s}{step > i + 1 ? " ✓" : ""}
            </li>
          ))}
        </ol>

        {step === 0 && <p className="text-slate-400">Carregando…</p>}

        {step === 1 && (
          <form onSubmit={register} className="card max-w-xl space-y-4 p-6 md:p-8">
            <h1 className="font-display text-3xl font-extrabold text-white">Crie sua conta</h1>
            <p className="text-sm text-slate-400">Já tem conta? <Link href={`/lab/entrar?voltar=${encodeURIComponent(`/assinar?plano=${plan}&periodo=${interval}`)}`} className="text-emerald-300 underline">Entrar</Link></p>
            <Field label="Nome"><input className="input" required maxLength={120} autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label="E-mail"><input className="input" type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
            <Field label="Senha" hint="Mínimo de 10 caracteres."><input className="input" type="password" required minLength={10} autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
            <label className="flex gap-2 text-sm text-slate-300"><input type="checkbox" className="mt-1 accent-emerald-500" checked={form.adult} onChange={(e) => setForm({ ...form, adult: e.target.checked })} />Tenho 18 anos ou mais.</label>
            <label className="flex gap-2 text-sm text-slate-300"><input type="checkbox" className="mt-1 accent-emerald-500" checked={form.accept} onChange={(e) => setForm({ ...form, accept: e.target.checked })} />
              <span>Li e aceito os <Link href="/termos" target="_blank" className="text-emerald-300 underline">Termos de uso</Link> e a <Link href="/privacidade" target="_blank" className="text-emerald-300 underline">Política de privacidade</Link>.</span></label>
            <label className="flex gap-2 text-sm text-slate-400"><input type="checkbox" className="mt-1 accent-emerald-500" checked={form.marketing} onChange={(e) => setForm({ ...form, marketing: e.target.checked })} />Quero receber novidades por e-mail (opcional).</label>
            <button className="btn-primary w-full" disabled={busy}>{busy ? "Criando…" : "Criar conta"}</button>
            {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
          </form>
        )}

        {step === 2 && (
          <div className="card max-w-xl space-y-4 p-6 md:p-8">
            <h1 className="font-display text-3xl font-extrabold text-white">Confirme seu e-mail</h1>
            <p className="text-slate-300">Enviamos um link de confirmação para <strong className="text-white">{me?.email}</strong>. Depois de confirmar, volte a esta página.</p>
            {verifyLink && (
              <div className="sandbox-stripe rounded-xl border border-gold/40 p-4 text-sm">
                <p className="font-bold text-gold-soft">AMBIENTE DE TESTES — envio de e-mail ainda não configurado</p>
                <p className="mt-1 text-slate-200">Use o link abaixo para confirmar (em produção ele chega apenas por e-mail):</p>
                <a href={verifyLink.replace(/^https?:\/\/[^/]+/, "")} className="mt-2 inline-block break-all text-emerald-300 underline">Confirmar meu e-mail</a>
              </div>
            )}
            <div className="flex flex-wrap gap-3">
              <button className="btn-ghost" onClick={loadMe}>Já confirmei</button>
              <button className="btn-ghost" onClick={resend}>Reenviar link</button>
            </div>
            {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
          </div>
        )}

        {step === 3 && cat && (
          <div className="space-y-6">
            <h1 className="font-display text-3xl font-extrabold text-white">Escolha seu plano</h1>
            <div role="radiogroup" aria-label="Plano" className="grid gap-3 md:grid-cols-3">
              {cat.plans.map((p) => (
                <button key={p.code} role="radio" aria-checked={plan === p.code} disabled={!p.purchasable} onClick={() => setPlan(p.code)}
                  className={`card p-5 text-left transition ${plan === p.code ? "ring-2 ring-emerald-500" : "hover:bg-white/[.03]"} disabled:opacity-40`}>
                  <p className="font-display text-lg font-bold text-white">{p.name}{p.highlighted ? <span className="ml-2 text-[10px] font-bold text-gold">MAIS ESCOLHIDO</span> : null}</p>
                  <p className="tnum mt-2 text-2xl font-extrabold text-white">{p.prices[interval] ? brl(p.prices[interval]!.amount_cents) : "—"}<span className="text-sm font-normal text-slate-400">/{interval === "year" ? "ano" : "mês"}</span></p>
                  <p className="mt-1 text-xs text-slate-400">{p.features.length} funcionalidades</p>
                </button>
              ))}
            </div>
            <div role="radiogroup" aria-label="Periodicidade" className="inline-flex rounded-full border border-white/10 bg-ink-800 p-1 text-sm">
              {(["month", "year"] as const).map((v) => (
                <button key={v} role="radio" aria-checked={interval === v} onClick={() => setInterval(v)}
                  className={`rounded-full px-5 py-2 font-semibold ${interval === v ? "bg-emerald-500 text-ink-950" : "text-slate-300"}`}>{v === "month" ? "Mensal" : "Anual"}</button>
              ))}
            </div>
            <div className="card grid max-w-xl gap-4 p-6">
              <Field label="CPF ou CNPJ (opcional no ambiente de testes)" hint="Exigido pelo intermediador de pagamentos para emitir a cobrança. Não é exibido publicamente.">
                <input className="input" inputMode="numeric" maxLength={18} value={taxId} onChange={(e) => setTaxId(e.target.value)} />
              </Field>
              <Field label="Cupom (opcional)"><input className="input uppercase" maxLength={40} value={coupon} onChange={(e) => setCoupon(e.target.value)} /></Field>
              <label className="flex gap-2 text-sm text-slate-300"><input type="checkbox" className="mt-1 accent-emerald-500" checked={acceptBuy} onChange={(e) => setAcceptBuy(e.target.checked)} />
                <span>Concordo com a renovação automática e com as políticas de <Link href="/legal/cancelamento" target="_blank" className="text-emerald-300 underline">cancelamento</Link> e <Link href="/legal/reembolso" target="_blank" className="text-emerald-300 underline">reembolso</Link>, e com os <Link href="/termos" target="_blank" className="text-emerald-300 underline">Termos de uso</Link>.</span></label>
              <button className="btn-primary" disabled={busy || !selected?.purchasable} onClick={checkout}>{busy ? "Abrindo pagamento…" : "Ir para o pagamento"}</button>
              {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
            </div>
          </div>
        )}
      </div>

      <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
        <SandboxBadge env={cat?.environment} />
        <div className="card p-6">
          <p className="text-xs font-bold tracking-[0.2em] text-slate-500">RESUMO</p>
          <p className="mt-2 font-display text-2xl font-bold text-white">{selected?.name ?? "—"}</p>
          <p className="tnum mt-1 text-3xl font-extrabold text-white">{price ? brl(price.amount_cents) : "—"}<span className="text-sm font-normal text-slate-400">/{interval === "year" ? "ano" : "mês"}</span></p>
          {interval === "year" && price?.monthly_equivalent_cents ? <p className="text-xs text-emerald-300">equivale a {brl(price.monthly_equivalent_cents)}/mês</p> : null}
          <ul className="mt-4 space-y-1.5 text-sm text-slate-300">{selected?.features.map((f) => <li key={f.key}>✓ {f.label}</li>)}</ul>
          <ul className="mt-5 space-y-1 border-t border-white/5 pt-4 text-xs text-slate-500">
            <li>Renovação automática até o cancelamento.</li><li>Cancelamento online a qualquer momento.</li><li>7 dias para arrependimento com reembolso integral.</li>
            <li>A plataforma não armazena dados de cartão.</li>
          </ul>
        </div>
      </aside>
    </div>
  );
}
