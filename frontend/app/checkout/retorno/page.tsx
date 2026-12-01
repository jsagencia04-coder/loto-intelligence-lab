"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { PublicShell } from "@/components/PublicShell";
import { api } from "@/lib/api";
import { track } from "@/lib/track";

type St = { session: { status: string }; subscription: { status: string; plan_name: string; plan: string; amount_cents: number }; access_granted: boolean; note: string };

function Ret() {
  const sid = useSearchParams().get("sessao") || "";
  const [st, setSt] = useState<St | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const tracked = useRef(false);
  useEffect(() => {
    let n = 0;
    let t: ReturnType<typeof setTimeout>;
    const poll = () => api<St>(`/billing/checkout/${sid}`).then((s) => {
      setSt(s);
      if (s.access_granted && !tracked.current) { tracked.current = true; track("subscription_activated", { plan: s.subscription.plan, value: s.subscription.amount_cents / 100 }); }
      if (!s.access_granted && n++ < 40) t = setTimeout(poll, 3000);
    }).catch((e) => setErr(e.message));
    poll();
    return () => clearTimeout(t);
  }, [sid]);
  return (
    <div className="card p-8 text-center">
      {err && <p className="text-rose-300">{err}</p>}
      {!st && !err && <p className="text-slate-300">Verificando o pagamento…</p>}
      {st?.access_granted && (<><h1 className="font-display text-3xl font-extrabold text-white">Assinatura ativa ✓</h1>
        <p className="mt-3 text-slate-300">Plano {st.subscription.plan_name} liberado. Bom trabalho no laboratório.</p>
        <div className="mt-6 flex flex-wrap justify-center gap-3"><Link href="/lab" className="btn-primary">Abrir o laboratório</Link><Link href="/lab/assinatura" className="btn-ghost">Minha assinatura</Link></div></>)}
      {st && !st.access_granted && (<><h1 className="font-display text-2xl font-bold text-white">Aguardando confirmação do pagamento</h1>
        <p className="mt-3 text-slate-300">{st.note}</p>
        <p className="mt-2 text-sm text-slate-400">Status atual: {st.subscription.status === "PENDING" ? "pendente" : st.subscription.status}. Pagamentos por Pix costumam confirmar em segundos; boleto pode levar até 3 dias úteis.</p>
        <div className="mt-6 flex flex-wrap justify-center gap-3"><Link href="/assinar" className="btn-ghost">Tentar outra forma</Link><Link href="/lab/assinatura" className="btn-ghost">Minha assinatura</Link></div></>)}
    </div>
  );
}

export default function Page() {
  return <PublicShell narrow><Suspense><Ret /></Suspense></PublicShell>;
}
