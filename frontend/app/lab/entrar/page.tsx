"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useLab } from "@/components/lab/context";
import { btn, btnGhost, Card, input, PageTitle } from "@/components/lab/ui";
import { api } from "@/lib/api";

export default function Login() {
  const { user, refreshUser } = useLab();
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [adult, setAdult] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (mode === "register" && !adult) return setErr("Confirme que você tem 18 anos ou mais.");
    setBusy(true); setErr(null);
    try {
      await api(`/auth/${mode}`, { method: "POST", json: { email, password } });
      await refreshUser();
      router.push("/lab");
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  async function deleteAccount() {
    if (!confirm("Excluir sua conta e seus dados pessoais? Registros de auditoria permanecem anonimizados.")) return;
    await api("/auth/me", { method: "DELETE" });
    await refreshUser();
  }

  if (user) {
    return (
      <>
        <PageTitle title="Sua conta" />
        <Card>
          <p className="text-sm text-slate-300">Conectado como <strong className="text-white">{user.email}</strong>.</p>
          <button className={`${btnGhost} mt-4 border-rose-500/40 text-rose-200`} onClick={deleteAccount}>Excluir conta e dados pessoais (LGPD)</button>
        </Card>
      </>
    );
  }

  return (
    <>
      <PageTitle title={mode === "login" ? "Entrar" : "Criar conta"} subtitle="Conta necessária para hipóteses, backtesting, registros de auditoria e o LOTO AI ANALYST." />
      <Card className="max-w-md">
        <form onSubmit={submit} className="space-y-3">
          <label className="block text-xs text-slate-400">E-mail<input className={input} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label className="block text-xs text-slate-400">Senha {mode === "register" && "(mínimo 10 caracteres)"}<input className={input} type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "register" ? 10 : undefined} required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          {mode === "register" && (
            <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} className="accent-emerald-500" /> Tenho 18 anos ou mais e aceito os termos de uso.</label>
          )}
          <button className={`${btn} w-full`} disabled={busy}>{busy ? "Aguarde…" : mode === "login" ? "Entrar" : "Criar conta"}</button>
          {err && <p role="alert" className="text-sm text-rose-300">{err}</p>}
        </form>
        <button className="mt-4 text-sm text-emerald-400 underline" onClick={() => { setMode(mode === "login" ? "register" : "login"); setErr(null); }}>
          {mode === "login" ? "Não tem conta? Criar agora" : "Já tem conta? Entrar"}
        </button>
      </Card>
    </>
  );
}
