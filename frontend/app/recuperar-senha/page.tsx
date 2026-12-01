"use client";

import { useState } from "react";
import { Field, PublicShell } from "@/components/PublicShell";
import { api } from "@/lib/api";

export default function Page() {
  const [email, setEmail] = useState("");
  const [done, setDone] = useState<{ message: string; sandbox_reset_link?: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    try { setDone(await api("/auth/forgot-password", { method: "POST", json: { email } })); } catch (e) { setErr((e as Error).message); }
  }
  return (
    <PublicShell narrow>
      <form onSubmit={submit} className="card space-y-4 p-8">
        <h1 className="font-display text-3xl font-extrabold text-white">Recuperar senha</h1>
        {!done ? (
          <>
            <p className="text-sm text-slate-400">Informe o e-mail da conta. Se ele estiver cadastrado, enviaremos um link válido por 1 hora.</p>
            <Field label="E-mail"><input className="input" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <button className="btn-primary w-full">Enviar link</button>
          </>
        ) : (
          <>
            <p className="text-slate-300">{done.message}</p>
            {done.sandbox_reset_link && (
              <div className="sandbox-stripe rounded-xl border border-gold/40 p-4 text-sm">
                <p className="font-bold text-gold-soft">AMBIENTE DE TESTES — envio de e-mail ainda não configurado</p>
                <a href={done.sandbox_reset_link.replace(/^https?:\/\/[^/]+/, "")} className="mt-2 inline-block text-emerald-300 underline">Redefinir minha senha</a>
              </div>
            )}
          </>
        )}
        {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
      </form>
    </PublicShell>
  );
}
