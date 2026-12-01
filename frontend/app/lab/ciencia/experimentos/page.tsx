"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { qs, useApi, useLab } from "@/components/lab/context";
import { EvidenceBadge, OUTCOME_LABEL, SciNav, SourceLine } from "@/components/lab/science";
import { Badge, btnGhost, Card, ErrorBox, input, Loading, PageTitle } from "@/components/lab/ui";

type Row = { id: string; seq: number; kind: string; title: string; stage: string; outcome: string; evidence_class: string; evidence_score: number; created_at: string; algorithm_version: string; seed: number | null; period: Record<string, unknown>; hash: string };
type Full = Row & { hypothesis: string; null_hypothesis: string; method: string; params: Record<string, unknown>; result: Record<string, unknown>; ci: unknown; effect_size: unknown; correction: unknown;
  limitations: string; evidence_breakdown: { score: number; components: Record<string, number>; weights: Record<string, number> }; sample: { n?: number; provenance?: never }; data_version: string; prev_hash: string; result_hash: string };

function Detail({ id, onClose }: { id: string; onClose: () => void }) {
  const e = useApi<Full>(`/science/experiments/${id}`);
  if (!e.data) return e.loading ? <Loading /> : e.error ? <ErrorBox error={e.error} /> : null;
  const x = e.data;
  const sec = (t: string, v: unknown) => (v == null ? null : <div><dt className="text-xs text-slate-500">{t}</dt><dd className="mt-0.5 whitespace-pre-wrap break-words text-xs text-slate-200">{typeof v === "string" ? v : JSON.stringify(v, null, 1)}</dd></div>);
  return (
    <Card title={x.title} actions={<button className={btnGhost} onClick={onClose}>Fechar</button>}>
      <div className="mb-3 flex flex-wrap gap-2"><EvidenceBadge c={x.evidence_class} score={x.evidence_score} /><Badge tone="slate">{OUTCOME_LABEL[x.outcome]}</Badge><Badge tone="slate">{x.stage}</Badge>
        <a className={`${btnGhost} px-3 py-1 text-xs`} href={`/api/science/reports/experiment/${x.id}.pdf`}>PDF</a><a className={`${btnGhost} px-3 py-1 text-xs`} href={`/api/science/reports/experiment/${x.id}.csv`}>CSV</a></div>
      <dl className="grid gap-3 md:grid-cols-2">
        {sec("Identificador", x.id)}{sec("Hipótese", x.hypothesis)}{sec("Hipótese nula", x.null_hypothesis)}{sec("Método", x.method)}
        {sec("Amostra", x.sample?.n)}{sec("Período", x.period)}{sec("Parâmetros", x.params)}{sec("Seed", x.seed)}{sec("Versão do algoritmo", x.algorithm_version)}
        {sec("Intervalo de confiança", x.ci)}{sec("Tamanho de efeito", x.effect_size)}{sec("Correção para múltiplos testes", x.correction)}
        {sec("Componentes do índice de evidência", x.evidence_breakdown?.components)}{sec("Limitações", x.limitations)}
        {sec("Resultado", x.result)}{sec("Integridade", { hash: x.hash, anterior: x.prev_hash, resultado: x.result_hash, versao_dos_dados: x.data_version })}
      </dl>
      <SourceLine prov={x.sample?.provenance} />
    </Card>
  );
}

function Experiments() {
  const { lottery } = useLab();
  const sp = useSearchParams();
  const [sel, setSel] = useState<string | null>(sp.get("id"));
  const [f, setF] = useState({ kind: "", evidence_class: "", stage: "", outcome: "", q: "" });
  const [page, setPage] = useState(0);
  const r = useApi<{ total: number; items: Row[] }>(`/science/experiments/list${qs({ lottery, ...f, limit: 30, offset: page * 30 })}`);
  const v = useApi<{ count: number; valid: boolean }>("/science/experiments/verify");
  const sel_ = (k: keyof typeof f, opts: [string, string][]) => (
    <select className={`${input} w-auto`} value={f[k]} onChange={(e) => { setF({ ...f, [k]: e.target.value }); setPage(0); }}>{opts.map(([a, b]) => <option key={a} value={a}>{b}</option>)}</select>);
  return (
    <div className="space-y-5">
      {sel && <Detail id={sel} onClose={() => setSel(null)} />}
      <Card title="Registro de experimentos" actions={v.data && <Badge tone={v.data.valid ? "emerald" : "rose"}>CADEIA {v.data.valid ? "ÍNTEGRA" : "VIOLADA"} · {v.data.count}</Badge>}>
        <div className="mb-3 flex flex-wrap gap-2">
          {sel_("kind", [["", "Todos os tipos"], ["hypothesis", "Hipóteses"], ["pattern", "Padrões"], ["randomness", "Aleatoriedade"], ["arena", "Arena"], ["calibration", "Calibração"]])}
          {sel_("evidence_class", [["", "Todas as classificações"], ["replicada", "Replicada"], ["exploratoria", "Exploratória"], ["inconclusiva", "Inconclusiva"], ["insuficiente", "Insuficiente"], ["contraditoria", "Contraditória"]])}
          {sel_("stage", [["", "Todas as etapas"], ["exploratoria", "Exploratória"], ["descoberta", "Descoberta"], ["confirmacao", "Confirmação"], ["monitoramento", "Monitoramento"], ["arena", "Arena"]])}
          {sel_("outcome", [["", "Todos os resultados"], ["rejeita_h0", "H₀ rejeitada"], ["nao_rejeita_h0", "H₀ não rejeitada"], ["inconclusivo", "Inconclusivo"], ["informativo", "Informativo"]])}
          <input className={`${input} w-48`} placeholder="Buscar no título" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
        </div>
        {r.loading && <Loading />}
        {r.data && (
          <>
            <p className="mb-2 text-xs text-slate-400">{r.data.total} experimentos — incluindo negativos e inconclusivos (nada é omitido por ter dado resultado ruim).</p>
            <ul className="divide-y divide-white/5">{r.data.items.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center gap-2 py-2 text-sm"><span className="tnum w-10 text-xs text-slate-500">#{e.seq}</span><button className="text-left text-slate-200 hover:text-emerald-300" onClick={() => setSel(e.id)}>{e.title}</button>
                <span className="ml-auto flex items-center gap-2"><span className="text-xs text-slate-500">{OUTCOME_LABEL[e.outcome]}</span><EvidenceBadge c={e.evidence_class} score={e.evidence_score} /></span></li>))}</ul>
            <div className="mt-3 flex justify-between"><button className={btnGhost} disabled={!page} onClick={() => setPage(page - 1)}>Anteriores</button><button className={btnGhost} disabled={(page + 1) * 30 >= r.data.total} onClick={() => setPage(page + 1)}>Próximos</button></div>
          </>
        )}
      </Card>
    </div>
  );
}

export default function Page() {
  return (
    <>
      <PageTitle title="Experimentos" subtitle="Todo experimento tem identificador, hipótese, H₀, método, amostra, período, parâmetros, seed, versão, resultado, IC, efeito, correção, limitações e classificação — em cadeia SHA-256 imutável." />
      <SciNav />
      <Suspense fallback={<Loading />}><Experiments /></Suspense>
    </>
  );
}
