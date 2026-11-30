"use client";

import Link from "next/link";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { useVariant } from "@/lib/experiments";

const NAV = [
  { href: "/#solucao", label: "Solução" },
  { href: "/#como-funciona", label: "Como funciona" },
  { href: "/#demonstracao", label: "Demonstração" },
  { href: "/#transparencia", label: "Transparência" },
  { href: "/#faq", label: "Perguntas" },
];

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-40 border-b border-white/5 bg-navy-900/80 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 md:px-6">
        <Link href="/" aria-label="LOTO INTELLIGENCE LAB — início"><Logo /></Link>
        <nav aria-label="Principal" className="hidden items-center gap-7 text-sm text-slate-300 lg:flex">
          {NAV.map((n) => <a key={n.href} href={n.href} className="hover:text-white">{n.label}</a>)}
        </nav>
        <div className="flex items-center gap-2">
          <Link href="/lab" className="hidden rounded-lg border border-emerald-500/40 px-4 py-2 text-sm font-medium text-emerald-300 hover:bg-emerald-500/10 sm:inline-block">
            Laboratório
          </Link>
          <button className="rounded-lg p-2 text-slate-300 lg:hidden" aria-expanded={open} aria-controls="menu-mobile" aria-label="Abrir menu" onClick={() => setOpen(!open)}>
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2"><path d={open ? "M6 6l12 12M18 6L6 18" : "M4 7h16M4 12h16M4 17h16"} /></svg>
          </button>
        </div>
      </div>
      {open && (
        <nav id="menu-mobile" aria-label="Menu móvel" className="border-t border-white/5 bg-navy-900 px-4 py-3 lg:hidden">
          {[...NAV, { href: "/lab", label: "Laboratório" }].map((n) => (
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
      <h1 className="fade-up mt-6 text-4xl font-semibold leading-[1.08] tracking-tight text-white md:text-6xl">{title.text}</h1>
      <p className="fade-up mt-6 max-w-xl text-lg text-slate-300 [animation-delay:120ms]">
        Explore dados históricos, teste hipóteses, entenda probabilidades e construa combinações com o apoio da ciência de dados e da inteligência artificial.
      </p>
      <div className="fade-up mt-8 flex flex-col gap-3 sm:flex-row [animation-delay:200ms]">
        <Link href="/lab" className="whitespace-nowrap rounded-xl bg-emerald-500 px-6 py-3.5 text-center font-semibold tracking-wide text-navy-950 shadow-[0_0_40px_-10px_rgba(16,185,129,.7)] hover:bg-emerald-400">
          {cta.text}
        </Link>
        <Link href="/metodologia" className="whitespace-nowrap rounded-xl border border-white/15 px-6 py-3.5 text-center font-semibold tracking-wide text-white hover:bg-white/5">
          CONHECER NOSSA METODOLOGIA
        </Link>
      </div>
    </>
  );
}

export function StickyCTA() {
  return (
    <div className="fixed inset-x-0 bottom-0 z-40 border-t border-white/10 bg-navy-900/95 p-3 backdrop-blur md:hidden">
      <a href="#cadastro" className="block rounded-xl bg-emerald-500 py-3 text-center text-sm font-semibold tracking-wide text-navy-950">
        QUERO CONHECER O LAB
      </a>
    </div>
  );
}
