"use client";

import QRCode from "qrcode";
import Link from "next/link";
import { useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { btn, btnGhost, Card, input, PageTitle, RequireUser } from "@/components/lab/ui";
import { api } from "@/lib/api";

const KIND: Record<string, string> = { login: "Login", login_failed: "Senha incorreta", login_blocked: "Login bloqueado (excesso de tentativas)", signup: "Cadastro",
  mfa_enabled: "MFA ativado", mfa_disabled: "MFA desativado", mfa_failed: "Código MFA incorreto", password_reset: "Senha redefinida", password_reset_requested: "Recuperação de senha solicitada" };

function Content() {
  const { user, refreshUser } = useLab();
  const hist = useApi<{ kind: string; at: string; user_agent: string }[]>("/auth/history");
  const [setup, setSetup] = useState<{ secret: string; otpauth_uri: string; qr: string } | null>(null);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function start() {
    setErr(null);
    try {
      const r = await api<{ secret: string; otpauth_uri: string }>("/auth/mfa/setup", { method: "POST", json: {} });
      setSetup({ ...r, qr: await QRCode.toDataURL(r.otpauth_uri, { margin: 1, width: 220 }) });
    } catch (e) { setErr((e as Error).message); }
  }
  async function enable() {
    setErr(null);
    try { await api("/auth/mfa/enable", { method: "POST", json: { code } }); setSetup(null); setCode(""); setMsg("MFA ativado. Nos próximos logins o código será solicitado."); await refreshUser(); hist.reload(); }
    catch (e) { setErr((e as Error).message); }
  }
  async function disable() {
    setErr(null);
    try { await api("/auth/mfa/disable", { method: "POST", json: { code } }); setCode(""); setMsg("MFA desativado."); await refreshUser(); hist.reload(); }
    catch (e) { setErr((e as Error).message); }
  }
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title="Autenticação em dois fatores (TOTP)">
        {user?.mfa_enabled ? (
          <div className="space-y-3 text-sm">
            <p className="text-emerald-300">✓ MFA ativo nesta conta.</p>
            {user.role !== "admin" && (<>
              <label className="block text-xs text-slate-400">Código atual para desativar<input className={input} inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} /></label>
              <button className={btnGhost} onClick={disable}>Desativar MFA</button></>)}
            {user.role === "admin" && <p className="text-xs text-slate-500">Obrigatório para administradores.</p>}
          </div>
        ) : !setup ? (
          <div className="space-y-3 text-sm">
            <p className="text-slate-300">Proteja sua conta com um código de 6 dígitos gerado por um aplicativo autenticador (Google Authenticator, Microsoft Authenticator, 1Password, Authy…).</p>
            {user?.role === "admin" && <p className="text-amber-200">Administradores precisam do MFA para acessar a administração.</p>}
            <button className={btn} onClick={start}>Configurar MFA</button>
          </div>
        ) : (
          <div className="space-y-3 text-sm">
            <p className="text-slate-300">1. Escaneie o QR Code no aplicativo autenticador (ou digite a chave manualmente).</p>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={setup.qr} alt="QR Code para configurar o autenticador" width={220} height={220} className="rounded-lg bg-white p-2" />
            <p className="break-all font-mono text-xs text-slate-400">Chave: {setup.secret}</p>
            <label className="block text-xs text-slate-400">2. Digite o código exibido<input className={`${input} tnum tracking-[0.4em]`} inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} /></label>
            <button className={btn} onClick={enable} disabled={code.length !== 6}>Ativar</button>
          </div>
        )}
        {msg && <p role="status" className="mt-3 text-sm text-emerald-300">{msg}</p>}
        {err && <p role="alert" className="mt-3 text-sm text-rose-300">{err}</p>}
      </Card>
      <Card title="Senha e e-mail">
        <div className="space-y-2 text-sm text-slate-300">
          <p>E-mail: <strong className="text-white">{user?.email}</strong> {user?.email_verified ? <span className="text-emerald-300">· confirmado</span> : <span className="text-amber-200">· não confirmado (<Link href="/assinar" className="underline">confirmar</Link>)</span>}</p>
          <p>Para trocar a senha, use a recuperação: enviaremos um link para o seu e-mail.</p>
          <Link href="/recuperar-senha" className={`${btnGhost} inline-block`}>Trocar senha</Link>
        </div>
      </Card>
      <Card title="Histórico de acessos" className="lg:col-span-2">
        {hist.data?.length ? (
          <ul className="divide-y divide-white/5 text-sm">
            {hist.data.map((h, i) => (
              <li key={i} className="flex flex-wrap justify-between gap-2 py-2">
                <span className={h.kind.includes("failed") || h.kind.includes("blocked") ? "text-amber-200" : "text-slate-200"}>{KIND[h.kind] || h.kind}</span>
                <span className="text-xs text-slate-500">{new Date(h.at).toLocaleString("pt-BR")} · {h.user_agent?.slice(0, 60) || "—"}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-slate-400">Sem registros.</p>}
        <p className="mt-3 text-xs text-slate-500">IPs são armazenados apenas como hash. Se não reconhecer um acesso, troque a senha e ative o MFA.</p>
      </Card>
    </div>
  );
}

export default function Page() {
  return (
    <>
      <PageTitle title="Segurança" subtitle="MFA, senha e histórico de acessos." />
      <RequireUser><Content /></RequireUser>
    </>
  );
}
