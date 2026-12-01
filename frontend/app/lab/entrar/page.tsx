"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useLab } from "@/components/lab/context";
import { btn, Card, input, PageTitle } from "@/components/lab/ui";
import { api } from "@/lib/api";

function Login() {
  const { user, refreshUser } = useLab();
  const router = useRouter();
  const back = useSearchParams().get("voltar");
  const next = back && back.startsWith("/") && !back.startsWith("//") ? back : "/lab";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needMfa, setNeedMfa] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null);
    try {
      const r = await api<{ mfa_required?: boolean }>("/auth/login", { method: "POST", json: { email, password, mfa_code: needMfa ? code : undefined } });
      if (r.mfa_required) { setNeedMfa(true); return; }
      await refreshUser();
      router.push(next);
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  if (user) {
    return (
      <>
        <PageTitle title="Você já está conectado" />
        <Card className="max-w-md">
          <p className="text-sm text-slate-300">Conectado como <strong className="text-white">{user.email}</strong>.</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link href={next} className={btn}>Continuar</Link>
            <Link href="/lab/assinatura" className="rounded-lg border border-white/15 px-4 py-2 text-sm text-slate-200">Minha assinatura</Link>
          </div>
        </Card>
      </>
    );
  }

  return (
    <>
      <PageTitle title="Entrar" subtitle="Acesse o laboratório, seus jogos, hipóteses e sua assinatura." />
      <Card className="max-w-md">
        <form onSubmit={submit} className="space-y-3">
          {!needMfa ? (
            <>
              <label className="block text-xs text-slate-400">E-mail<input className={input} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
              <label className="block text-xs text-slate-400">Senha<input className={input} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            </>
          ) : (
            <label className="block text-xs text-slate-400">Código do aplicativo autenticador (6 dígitos)
              <input className={`${input} tnum tracking-[0.4em]`} inputMode="numeric" autoComplete="one-time-code" maxLength={6} required autoFocus value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            </label>
          )}
          <button className={`${btn} w-full`} disabled={busy}>{busy ? "Aguarde…" : needMfa ? "Confirmar código" : "Entrar"}</button>
          {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
        </form>
        <div className="mt-4 flex flex-wrap justify-between gap-2 text-sm">
          <Link href="/recuperar-senha" className="text-slate-400 hover:text-white">Esqueci minha senha</Link>
          <Link href="/assinar" className="text-emerald-400 underline">Criar conta</Link>
        </div>
      </Card>
    </>
  );
}

export default function Page() {
  return <Suspense><Login /></Suspense>;
}
