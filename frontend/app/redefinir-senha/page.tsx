"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { Field, PublicShell } from "@/components/PublicShell";
import { api } from "@/lib/api";

function Reset() {
  const token = useSearchParams().get("token") || "";
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [ok, setOk] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (pw !== pw2) return setErr("As senhas não conferem.");
    setErr(null);
    try { await api("/auth/reset-password", { method: "POST", json: { token, password: pw } }); setOk(true); } catch (e) { setErr((e as Error).message); }
  }
  if (ok) return <div className="card p-8"><h1 className="font-display text-3xl font-extrabold text-white">Senha alterada ✓</h1><Link href="/lab/entrar" className="btn-primary mt-6">Entrar</Link></div>;
  return (
    <form onSubmit={submit} className="card space-y-4 p-8">
      <h1 className="font-display text-3xl font-extrabold text-white">Nova senha</h1>
      <Field label="Nova senha" hint="Mínimo de 10 caracteres."><input className="input" type="password" required minLength={10} autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
      <Field label="Repita a nova senha"><input className="input" type="password" required minLength={10} autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} /></Field>
      <button className="btn-primary w-full">Salvar nova senha</button>
      {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
    </form>
  );
}

export default function Page() {
  return <PublicShell narrow><Suspense><Reset /></Suspense></PublicShell>;
}
