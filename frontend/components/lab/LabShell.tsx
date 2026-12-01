"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { api } from "@/lib/api";
import { LOTTERIES } from "@/lib/site";
import { Bell } from "./Bell";
import { LabProvider, useLab } from "./context";

const NAV: { href: string; label: string; icon: string; admin?: boolean; user?: boolean }[] = [
  { href: "/lab", label: "Visão geral", icon: "M3 12l9-8 9 8M5 10v10h14V10" },
  { href: "/lab/resultados", label: "Resultados", icon: "M4 6h16M4 12h16M4 18h10" },
  { href: "/lab/meus-jogos", label: "Meus jogos", icon: "M9 11l3 3 8-8M20 12v7a1 1 0 01-1 1H5a1 1 0 01-1-1V5a1 1 0 011-1h11" },
  { href: "/lab/estatistica", label: "Indicadores estatísticos", icon: "M4 20V10M10 20V4M16 20v-7M22 20H2" },
  { href: "/lab/probabilidade", label: "Análise combinatória", icon: "M5 5h14v14H5zM9 9h6v6H9z" },
  { href: "/lab/gerador", label: "Gerador de jogos", icon: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z" },
  { href: "/lab/simulador", label: "Simulador", icon: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l3 3" },
  { href: "/lab/ciencia", label: "Science Lab", icon: "M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3M8 15h8" },
  { href: "/lab/hipoteses", label: "Laboratório de hipóteses", icon: "M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3" },
  { href: "/lab/backtesting", label: "Backtesting", icon: "M3 17l6-6 4 4 8-8M15 7h6v6" },
  { href: "/lab/auditoria", label: "Auditoria", icon: "M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6z" },
  { href: "/lab/analista", label: "LOTO AI ANALYST", icon: "M12 2a7 7 0 017 7c0 3-2 5-3 6v3H8v-3C7 14 5 12 5 9a7 7 0 017-7z" },
  { href: "/lab/integridade", label: "Integridade da base", icon: "M4 7c0-2 4-3 8-3s8 1 8 3-4 3-8 3-8-1-8-3zM4 7v10c0 2 4 3 8 3s8-1 8-3V7" },
  { href: "/lab/assinatura", label: "Minha assinatura", icon: "M3 7h18v10H3zM3 11h18M7 15h3", user: true },
  { href: "/lab/seguranca", label: "Segurança", icon: "M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6zM9 12l2 2 4-4", user: true },
  { href: "/lab/operacoes", label: "Central operacional", icon: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12h2M3 12h2M12 3v2M12 19v2", admin: true },
  { href: "/lab/admin", label: "Administração", icon: "M4 21V10M10 21V3M16 21v-6M22 21H2", admin: true },
];

const PERIODS: { v: number | null; l: string }[] = [
  { v: 10, l: "Últimos 10" },
  { v: 50, l: "Últimos 50" },
  { v: 100, l: "Últimos 100" },
  { v: 500, l: "Últimos 500" },
  { v: null, l: "Histórico completo" },
];

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const path = usePathname();
  const { user } = useLab();
  return (
    <nav aria-label="Laboratório" className="space-y-1">
      {NAV.filter((n) => (!n.admin || user?.role === "admin") && (!n.user || !!user)).map((n) => {
        const active = n.href === "/lab" ? path === "/lab" : path.startsWith(n.href);
        return (
          <Link key={n.href} href={n.href} onClick={onNavigate} aria-current={active ? "page" : undefined}
            className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${active ? "bg-emerald-500/10 text-emerald-300" : "text-slate-300 hover:bg-white/5 hover:text-white"}`}>
            <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d={n.icon} /></svg>
            {n.label}
          </Link>
        );
      })}
    </nav>
  );
}

function TopBar({ onMenu }: { onMenu: () => void }) {
  const { lottery, setLottery, last, setLast, user, refreshUser } = useLab();
  const router = useRouter();
  return (
    <div className="sticky top-0 z-30 flex flex-wrap items-center gap-3 border-b border-white/5 bg-ink-950/85 px-4 py-3 backdrop-blur md:px-6">
      <button onClick={onMenu} className="rounded-lg p-2 text-slate-300 lg:hidden" aria-label="Abrir navegação">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
      </button>
      <label className="flex items-center gap-2 text-xs text-slate-400">
        Modalidade
        <select value={lottery} onChange={(e) => setLottery(e.target.value)} className="rounded-lg border border-white/10 bg-navy-950 px-2 py-1.5 text-sm text-white">
          {LOTTERIES.map((l) => <option key={l.slug} value={l.slug} disabled={!l.available}>{l.name}{l.available ? "" : " — aguardando validação"}</option>)}
        </select>
      </label>
      <label className="flex items-center gap-2 text-xs text-slate-400">
        Período
        <select value={last ?? ""} onChange={(e) => setLast(e.target.value ? Number(e.target.value) : null)} className="rounded-lg border border-white/10 bg-navy-950 px-2 py-1.5 text-sm text-white">
          {PERIODS.map((p) => <option key={p.l} value={p.v ?? ""}>{p.l}</option>)}
        </select>
      </label>
      <div className="ml-auto flex items-center gap-2 text-sm">
        {user ? (
          <>
            <Bell />
            <Link href="/lab/assinatura" className="hidden text-slate-400 hover:text-white sm:inline">{user.email}{user.role === "admin" ? " · admin" : ""}</Link>
            <button className="rounded-lg border border-white/10 px-3 py-1.5 text-slate-300 hover:bg-white/5"
              onClick={async () => { await api("/auth/logout", { method: "POST", json: {} }); await refreshUser(); router.refresh(); }}>
              Sair
            </button>
          </>
        ) : user === null ? (
          <>
            <Link href="/lab/entrar" className="rounded-lg px-3 py-1.5 text-slate-200 hover:text-white">Entrar</Link>
            <Link href="/planos" className="rounded-lg bg-emerald-500 px-3 py-1.5 font-bold text-ink-950">Ver planos</Link>
          </>
        ) : null}
      </div>
    </div>
  );
}

export function LabShell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <LabProvider>
      <div className="flex min-h-screen">
        <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-white/5 bg-ink-900/70 p-4 lg:flex">
          <Link href="/" className="mb-6 px-2"><Logo /></Link>
          <Sidebar />
          <p className="mt-auto px-2 text-[11px] leading-relaxed text-slate-500">Sorteios são aleatórios. Nenhuma análise garante resultados. +18</p>
        </aside>
        {open && (
          <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Navegação">
            <button className="absolute inset-0 bg-black/60" aria-label="Fechar navegação" onClick={() => setOpen(false)} />
            <div className="absolute inset-y-0 left-0 w-72 overflow-y-auto bg-navy-900 p-4">
              <Link href="/" className="mb-6 block px-2"><Logo /></Link>
              <Sidebar onNavigate={() => setOpen(false)} />
            </div>
          </div>
        )}
        <div className="min-w-0 flex-1">
          <TopBar onMenu={() => setOpen(true)} />
          <main id="conteudo" className="mx-auto max-w-7xl p-4 md:p-6">{children}</main>
        </div>
      </div>
    </LabProvider>
  );
}
