"use client";

import { useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { Badge, Ball, btnGhost, Card, ErrorBox, Loading, PageTitle } from "@/components/lab/ui";

type Rec = {
  id: string; version: number; created_at: string; lottery: string; algorithm: string; parameters: Record<string, unknown>;
  games: number[][]; reference_contest: number; hash: string; prev_hash: string; is_public: boolean; owner: string;
  outcome: null | { contest: number; draw_numbers: number[]; hits: number[]; summary: { best: number; tiers: Record<string, number> }; hash: string };
};
type Verify = { valid: boolean; records: { count: number; valid: boolean; first_invalid: string | null; head: string }; outcomes: { count: number; valid: boolean; head: string } };

export default function Audit() {
  const { user } = useLab();
  const [tab, setTab] = useState<"public" | "mine">("public");
  const v = useApi<Verify>("/audit/verify");
  const list = useApi<Rec[]>(tab === "public" ? "/audit/public" : user ? "/audit/records" : null);
  return (
    <>
      <PageTitle title="Auditoria de estratégias" subtitle="Registros pré-sorteio imutáveis, encadeados por SHA-256. O resultado posterior é gravado automaticamente quando o concurso de referência é importado." />
      <Card title="Verificação da cadeia" className="mb-5" actions={<button className={btnGhost} onClick={v.reload}>Verificar novamente</button>}>
        {v.loading && <Loading label="Recalculando hashes…" />}
        {v.error && <ErrorBox error={v.error} />}
        {v.data && (
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <Badge tone={v.data.valid ? "emerald" : "rose"}>{v.data.valid ? "CADEIA ÍNTEGRA" : "INCONSISTÊNCIA DETECTADA"}</Badge>
            <span className="text-slate-300">{v.data.records.count} registros · {v.data.outcomes.count} resultados</span>
            <span className="break-all font-mono text-xs text-slate-500">head {v.data.records.head.slice(0, 24)}…</span>
            {v.data.records.first_invalid && <span className="text-rose-300">Primeiro registro inválido: {v.data.records.first_invalid}</span>}
          </div>
        )}
      </Card>
      <div className="mb-4 flex gap-1 rounded-xl bg-navy-950/60 p-1 text-sm sm:w-fit">
        <button onClick={() => setTab("public")} className={`rounded-lg px-4 py-2 ${tab === "public" ? "bg-emerald-500 font-semibold text-navy-950" : "text-slate-300"}`}>Painel público</button>
        <button onClick={() => setTab("mine")} className={`rounded-lg px-4 py-2 ${tab === "mine" ? "bg-emerald-500 font-semibold text-navy-950" : "text-slate-300"}`}>Meus registros</button>
      </div>
      {tab === "mine" && !user && <ErrorBox error={{ status: 401, message: "" }} />}
      {list.loading && <Loading label="Carregando registros…" />}
      {list.error && <ErrorBox error={list.error} />}
      {list.data && list.data.length === 0 && <Card><p className="text-sm text-slate-400">Nenhum registro {tab === "public" ? "público" : "seu"} ainda. Gere uma carteira no Gerador e registre-a antes do sorteio.</p></Card>}
      <div className="space-y-3">
        {list.data?.map((r) => <RecordCard key={r.id} r={r} />)}
      </div>
    </>
  );
}

function RecordCard({ r }: { r: Rec }) {
  const [open, setOpen] = useState(false);
  const drawn = new Set(r.outcome?.draw_numbers ?? []);
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3">
        <Badge tone="gold">CONCURSO {r.reference_contest}</Badge>
        <span className="text-sm text-white">{r.algorithm}</span>
        <span className="text-xs text-slate-400">v{r.version} · {new Date(r.created_at).toLocaleString("pt-BR")} · {r.owner} · {r.games.length} jogos</span>
        {r.outcome ? <Badge tone="emerald">Melhor acerto: {r.outcome.summary.best}</Badge> : <Badge tone="slate">Aguardando sorteio</Badge>}
        <button className="ml-auto text-xs text-emerald-400 underline" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Ocultar" : "Detalhes"}</button>
      </div>
      <p className="mt-2 break-all font-mono text-[11px] text-slate-500">sha256 {r.hash}</p>
      {open && (
        <div className="mt-4 space-y-3">
          <p className="break-all font-mono text-[11px] text-slate-500">prev {r.prev_hash}</p>
          {r.outcome && (
            <div className="text-xs text-slate-300">Faixas: {Object.entries(r.outcome.summary.tiers).filter(([, v]) => v).map(([k, v]) => `${v}× ${k}`).join(", ") || "nenhuma premiação"}</div>
          )}
          <ol className="space-y-1.5">
            {r.games.map((g, i) => (
              <li key={i} className="flex items-center gap-2">
                <span className="tnum w-6 text-xs text-slate-500">{i + 1}</span>
                <span className="flex flex-wrap gap-1">{g.map((n) => <Ball key={n} n={n} small active={!r.outcome || drawn.has(n)} />)}</span>
                {r.outcome && <span className="tnum text-xs text-slate-400">{r.outcome.hits[i]} acertos</span>}
              </li>
            ))}
          </ol>
          <pre className="overflow-x-auto rounded-lg bg-navy-950/70 p-3 text-[11px] text-slate-400">{JSON.stringify(r.parameters, null, 2)}</pre>
        </div>
      )}
    </Card>
  );
}
