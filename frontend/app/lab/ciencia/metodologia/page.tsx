"use client";

import { useApi } from "@/components/lab/context";
import { SciNav } from "@/components/lab/science";
import { Card, Loading, PageTitle } from "@/components/lab/ui";

type M = { algorithm_version: string; null_model: string; formulas: Record<string, string>; principles: string[];
  templates: Record<string, { label: string; h0: string }>; dna_features: Record<string, string> };

export default function Methodology() {
  const m = useApi<M>("/science/methodology");
  return (
    <>
      <PageTitle title="Metodologia" subtitle="Modelo nulo, fórmulas, princípios e modelos de hipótese usados pelo LOTO SCIENCE ENGINE." />
      <SciNav />
      {!m.data ? <Loading /> : (
        <div className="space-y-5">
          <Card title="Modelo nulo"><p className="text-sm text-slate-200">{m.data.null_model}</p><p className="mt-2 text-xs text-slate-500">Versão do algoritmo: {m.data.algorithm_version}</p></Card>
          <Card title="Princípios"><ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">{m.data.principles.map((p) => <li key={p}>{p}</li>)}</ul></Card>
          <Card title="Fórmulas"><dl className="grid gap-2 md:grid-cols-2">{Object.entries(m.data.formulas).map(([k, v]) => <div key={k} className="rounded-lg border border-white/5 p-2"><dt className="text-xs text-slate-400">{k}</dt><dd className="font-mono text-xs text-emerald-300">{v}</dd></div>)}</dl></Card>
          <Card title="Modelos de hipótese testáveis"><ul className="space-y-2 text-sm">{Object.entries(m.data.templates).map(([k, t]) => <li key={k}><strong className="text-white">{t.label}</strong><span className="block text-xs text-slate-400">H₀: {t.h0}</span></li>)}</ul></Card>
          <Card title="Características do DNA estatístico"><ul className="grid gap-1 text-xs text-slate-300 md:grid-cols-3">{Object.entries(m.data.dna_features).map(([k, v]) => <li key={k}><span className="font-mono text-slate-500">{k}</span> — {v}</li>)}</ul></Card>
        </div>
      )}
    </>
  );
}
