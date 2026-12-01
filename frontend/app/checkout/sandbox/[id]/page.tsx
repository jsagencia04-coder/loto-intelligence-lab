"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { PublicShell } from "@/components/PublicShell";
import { api } from "@/lib/api";
import { brl } from "@/lib/plans";

type St = { session: { id: string; status: string; expires_at: string }; subscription: { plan_name: string; amount_cents: number; interval: string; status: string }; access_granted: boolean };

/** Checkout hospedado do AMBIENTE DE TESTES — simula a página do intermediador. Nenhum dado de cartão é pedido. */
export default function Page() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [st, setSt] = useState<St | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<St>(`/billing/checkout/${id}`).then(setSt).catch((e) => setErr(e.message));
  }, [id]);
  async function pay(outcome: "approved" | "refused") {
    setBusy(true);
    try {
      await api(`/billing/sandbox/${id}/pay`, { method: "POST", json: { outcome } });
      router.push(`/checkout/retorno?sessao=${id}`);
    } catch (e) { setErr((e as Error).message); setBusy(false); }
  }
  return (
    <PublicShell narrow>
      <div className="sandbox-stripe mb-4 rounded-xl border border-gold/50 p-3 text-center text-xs font-bold tracking-wide text-gold-soft">
        AMBIENTE DE TESTES (SANDBOX) — NENHUMA COBRANÇA REAL · NENHUM DADO DE CARTÃO É SOLICITADO
      </div>
      <div className="card p-8">
        <p className="text-xs font-bold tracking-[0.2em] text-slate-500">PAGAMENTO SIMULADO</p>
        {err && <p role="alert" className="mt-4 text-rose-300">{err} <Link href="/lab/entrar" className="underline">Entrar</Link></p>}
        {st && (
          <>
            <h1 className="mt-2 font-display text-3xl font-extrabold text-white">{st.subscription.plan_name}</h1>
            <p className="tnum mt-2 text-2xl font-bold text-white">{brl(st.subscription.amount_cents)}<span className="text-sm font-normal text-slate-400">/{st.subscription.interval === "year" ? "ano" : "mês"}</span></p>
            {st.session.status !== "open" ? (
              <p className="mt-6 text-slate-300">Esta sessão está encerrada ({st.session.status}). <Link href="/lab/assinatura" className="text-emerald-300 underline">Minha assinatura</Link></p>
            ) : (
              <>
                <p className="mt-6 text-sm text-slate-300">Em produção, esta etapa acontece na página segura do intermediador (Pix, boleto ou cartão). Aqui você decide o resultado para testar o fluxo — o acesso só é liberado após a confirmação, exatamente como no ambiente real.</p>
                <div className="mt-6 grid gap-3 sm:grid-cols-2">
                  <button className="btn-primary" disabled={busy} onClick={() => pay("approved")}>Simular pagamento aprovado</button>
                  <button className="btn-ghost border-rose-500/40 text-rose-200" disabled={busy} onClick={() => pay("refused")}>Simular pagamento recusado</button>
                </div>
                <p className="mt-4 text-xs text-slate-500">Sessão expira em {new Date(st.session.expires_at).toLocaleString("pt-BR")}.</p>
              </>
            )}
          </>
        )}
      </div>
    </PublicShell>
  );
}
