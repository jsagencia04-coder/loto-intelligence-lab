import type { Metadata } from "next";
import { Pricing } from "@/components/landing/Pricing";
import { PublicShell } from "@/components/PublicShell";

export const metadata: Metadata = {
  title: "Planos e preços",
  description: "Essential, Pro e Elite AI: planos mensais e anuais do LOTO INTELLIGENCE LAB, com cancelamento online.",
  alternates: { canonical: "/planos" },
};

export default function Page() {
  return (
    <PublicShell>
      <p className="text-xs font-bold tracking-[0.25em] text-emerald-400">PLANOS</p>
      <h1 className="mt-3 max-w-3xl font-display text-4xl font-extrabold text-white md:text-5xl">Escolha o nível de profundidade.</h1>
      <p className="mt-4 max-w-2xl text-lg text-slate-300">Mesma base oficial e mesmo rigor em todos os planos. Cancele online quando quiser; o acesso segue até o fim do período pago.</p>
      <Pricing />
    </PublicShell>
  );
}
