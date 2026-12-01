"use client";

import Image from "next/image";
import { useState } from "react";

// Capturas REAIS da plataforma (geradas por automação sobre a base histórica importada). Ver docs/LANDING_PAGE.md.
export const SCREENS = [
  { src: "/screens/visao-geral.webp", title: "Visão geral", text: "Último resultado, cobertura da base, indicadores e atalhos para cada módulo." },
  { src: "/screens/science-lab.webp", title: "Science Lab", text: "Monitor de aleatoriedade, DNA estatístico e índice de evidência com correção para múltiplos testes." },
  { src: "/screens/resultados.webp", title: "Resultados", text: "Histórico completo com fonte, horário de importação, rateio e exportação CSV." },
  { src: "/screens/simulador.webp", title: "Simulador Monte Carlo", text: "Milhares de sorteios simulados com intervalos de confiança e o valor exato ao lado." },
];

export function Screens() {
  const [i, setI] = useState(0);
  const s = SCREENS[i];
  return (
    <div className="mt-10 grid gap-6 lg:grid-cols-[280px_1fr]">
      <div role="tablist" aria-label="Telas da plataforma" className="flex gap-2 overflow-x-auto lg:flex-col">
        {SCREENS.map((x, k) => (
          <button key={x.src} role="tab" aria-selected={k === i} onClick={() => setI(k)}
            className={`min-w-56 rounded-xl border p-4 text-left transition lg:min-w-0 ${k === i ? "border-emerald-500/50 bg-emerald-500/5" : "border-white/10 hover:bg-white/[.03]"}`}>
            <p className="font-semibold text-white">{x.title}</p>
            <p className="mt-1 text-xs text-slate-400">{x.text}</p>
          </button>
        ))}
      </div>
      <figure className="card overflow-hidden p-2">
        <div className="relative aspect-[16/10] w-full overflow-hidden rounded-xl bg-ink-950">
          <Image key={s.src} src={s.src} alt={`Captura de tela real: ${s.title}`} fill sizes="(min-width:1024px) 900px, 100vw" className="object-cover object-top" />
        </div>
        <figcaption className="px-2 py-3 text-xs text-slate-500">Captura real da plataforma com a base histórica importada. Os dados mudam a cada concurso.</figcaption>
      </figure>
    </div>
  );
}
