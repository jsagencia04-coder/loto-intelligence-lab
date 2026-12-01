"use client";

import Link from "next/link";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { useVariant } from "@/lib/experiments";

const NAV = [
  { href: "/#plataforma", label: "Plataforma" },
  { href: "/#science", label: "Science Lab" },
  { href: "/#demonstracao", label: "Demonstração" },
  { href: "/planos", label: "Planos" },
  { href: "/#faq", label: "Perguntas" },
];

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-40 border-b border-white/5 bg-ink-950/75 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 md:px-6">
        <Link href="/" aria-label="LOTO INTELLIGENCE LAB — início"><Logo /></Link>
        <nav aria-label="Principal" className="hidden items-center gap-7 text-sm text-slate-300 lg:flex">
          {NAV.map((n) => <a key={n.href} href={n.href} className="hover:text-white">{n.label}</a>)}
        </nav>
        <div className="flex items-center gap-2">
          <Link href="/lab/entrar" className="hidden rounded-lg px-3 py-2 text-sm font-medium text-slate-200 hover:text-white sm:inline-block">Entrar</Link>
          <Link href="/assinar" className="hidden rounded-lg bg-emerald-500 px-4 py-2 text-sm font-bold text-ink-950 hover:bg-emerald-400 sm:inline-block">
            Começar
          </Link>
          <button className="rounded-lg p-2 text-slate-300 lg:hidden" aria-expanded={open} aria-controls="menu-mobile" aria-label="Abrir menu" onClick={() => setOpen(!open)}>
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2"><path d={open ? "M6 6l12 12M18 6L6 18" : "M4 7h16M4 12h16M4 17h16"} /></svg>
          </button>
        </div>
      </div>
      {open && (
        <nav id="menu-mobile" aria-label="Menu móvel" className="border-t border-white/5 bg-navy-900 px-4 py-3 lg:hidden">
          {[...NAV, { href: "/lab/entrar", label: "Entrar" }, { href: "/assinar", label: "Criar conta" }].map((n) => (
            <a key={n.href} href={n.href} onClick={() => setOpen(false)} className="block rounded-lg px-2 py-3 text-slate-200 hover:bg-white/5">{n.label}</a>
          ))}
        </nav>
      )}
    </header>
  );
}

export function HeroCopy() {
  const title = useVariant("hero_title");
  const cta = useVariant("hero_cta");
  return (
    <>
      <h1 className="fade-up mt-6 font-display text-4xl font-extrabold leading-[1.05] text-white md:text-6xl">
        <span className="text-gradient">{title.text}</span>
      </h1>
      <p className="fade-up mt-6 max-w-xl text-lg text-slate-300 [animation-delay:120ms]">
        Dados oficiais, probabilidades exatas, simulação, backtesting e um laboratório científico que testa hipóteses contra o acaso — e mostra quando não há evidência.
      </p>
      <div className="fade-up mt-8 flex flex-col gap-3 sm:flex-row [animation-delay:200ms]">
        <Link href="/planos" className="btn-primary whitespace-nowrap">{cta.text}</Link>
        <a href="#demonstracao" className="btn-ghost whitespace-nowrap">Ver demonstração</a>
      </div>
    </>
  );
}

export function StickyCTA() {
  return (
    <div className="fixed inset-x-0 bottom-0 z-40 border-t border-white/10 bg-ink-950/95 p-3 backdrop-blur md:hidden">
      <a href="/planos" className="block rounded-xl bg-emerald-500 py-3 text-center text-sm font-bold tracking-wide text-ink-950">
        VER PLANOS
      </a>
    </div>
  );
}
