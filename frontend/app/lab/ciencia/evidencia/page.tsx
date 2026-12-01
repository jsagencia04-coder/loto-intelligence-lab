"use client";

import { useApi } from "@/components/lab/context";
import { EvidenceBadge, SciNav } from "@/components/lab/science";
import { Card, Loading, PageTitle } from "@/components/lab/ui";

type C = { criteria: { key: string; weight: number; label: string; rule: string }[]; classes: Record<string, string>; class_rules: [string, string][]; disclaimer: string; version: string };

export default function Evidence() {
  const c = useApi<C>("/science/evidence/criteria");
  return (
    <>
      <PageTitle title="Índice de evidência" subtitle="EVIDENCE SCORE: um índice transparente da QUALIDADE da evidência científica, de 0 a 100. Não é chance de ganhar nem percentual de sucesso futuro." />
      <SciNav />
      {!c.data ? <Loading /> : (
        <div className="space-y-5">
          <p className="rounded-xl border border-amber-400/30 bg-amber-400/5 p-4 text-sm text-amber-100">{c.data.disclaimer}</p>
          <Card title={`Critérios e pesos públicos (${c.data.version})`}>
            <table className="w-full text-sm"><thead className="text-left text-xs text-slate-400"><tr><th className="py-1 pr-3">Critério</th><th className="pr-3">Peso</th><th>Como é calculado</th></tr></thead>
              <tbody>{c.data.criteria.map((x) => <tr key={x.key} className="border-t border-white/5 align-top"><td className="py-2 pr-3 text-white">{x.label}</td><td className="tnum pr-3 text-emerald-300">{x.weight}</td><td className="text-xs text-slate-300">{x.rule}</td></tr>)}</tbody></table>
            <p className="mt-2 text-xs text-slate-500">Soma dos pesos: 100. Pontuação = Σ peso × componente (0 a 1).</p>
          </Card>
          <Card title="Classificações (aplicadas em ordem)">
            <ul className="space-y-2 text-sm">{c.data.class_rules.map(([k, rule]) => <li key={k} className="flex flex-wrap items-start gap-2"><EvidenceBadge c={k} /><span className="text-slate-300">{rule}</span></li>)}</ul>
          </Card>
        </div>
      )}
    </>
  );
}
