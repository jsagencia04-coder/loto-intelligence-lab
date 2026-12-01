"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Badge } from "./ui";

export const SCI_NAV = [
  ["/lab/ciencia", "Visão geral"], ["/lab/ciencia/dna", "DNA estatístico"], ["/lab/ciencia/padroes", "Inteligência de padrões"],
  ["/lab/ciencia/hipoteses", "Laboratório de hipóteses"], ["/lab/ciencia/arena", "Arena científica"],
  ["/lab/ciencia/aleatoriedade", "Monitor de aleatoriedade"], ["/lab/ciencia/evidencia", "Índice de evidência"],
  ["/lab/ciencia/experimentos", "Experimentos"], ["/lab/ciencia/relatorios", "Relatórios"], ["/lab/ciencia/metodologia", "Metodologia"],
] as const;

export function SciNav() {
  const path = usePathname();
  return (
    <nav aria-label="Science Lab" className="mb-6 flex gap-1 overflow-x-auto rounded-xl bg-navy-950/60 p-1">
      {SCI_NAV.map(([href, label]) => {
        const active = href === "/lab/ciencia" ? path === href : path.startsWith(href);
        return <Link key={href} href={href} aria-current={active ? "page" : undefined}
          className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm ${active ? "bg-emerald-500 font-semibold text-navy-950" : "text-slate-300 hover:bg-white/5"}`}>{label}</Link>;
      })}
    </nav>
  );
}

export type Prov = { by_status?: Record<string, number>; quality?: number; note?: string; simulated?: boolean } | null | undefined;
export type Period = { first_contest?: number; last_contest?: number; first_date?: string | null; last_date?: string | null; draws?: number } | null | undefined;

export function SourceLine({ prov, period, extra }: { prov: Prov; period?: Period; extra?: string }) {
  return (
    <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
      <strong className="text-slate-400">Fonte:</strong> {prov?.simulated ? "dados SIMULADOS (sintéticos uniformes)" : prov?.note || "—"}
      {period?.first_contest ? <> · <strong className="text-slate-400">Amostra:</strong> concursos {period.first_contest}–{period.last_contest} ({period.draws ?? "—"} concursos)</> : null}
      {extra ? <> · {extra}</> : null}
    </p>
  );
}

export const CLASS_TONE: Record<string, "emerald" | "amber" | "rose" | "slate" | "gold"> = {
  replicada: "emerald", exploratoria: "amber", inconclusiva: "slate", insuficiente: "slate", contraditoria: "rose",
};
export const CLASS_LABEL: Record<string, string> = {
  replicada: "EVIDÊNCIA REPLICADA", exploratoria: "EVIDÊNCIA EXPLORATÓRIA", inconclusiva: "EVIDÊNCIA INCONCLUSIVA",
  insuficiente: "EVIDÊNCIA INSUFICIENTE", contraditoria: "EVIDÊNCIA CONTRADITÓRIA",
};
export const OUTCOME_LABEL: Record<string, string> = {
  rejeita_h0: "H₀ rejeitada", nao_rejeita_h0: "H₀ não rejeitada", inconclusivo: "inconclusivo", informativo: "informativo",
};

export function EvidenceBadge({ c, score }: { c: string; score?: number }) {
  return <span title="Índice de evidência: mede a qualidade da evidência, não a chance de ganhar"><Badge tone={CLASS_TONE[c] ?? "slate"}>{CLASS_LABEL[c] ?? c}{score != null ? ` · ${score}/100` : ""}</Badge></span>;
}

export function Pending({ status }: { status?: string }) {
  return (
    <div className="rounded-2xl border border-dashed border-white/15 p-6 text-sm text-slate-300">
      {status === "pendente" ? "Esta análise ainda não foi calculada pelo worker científico. Ela é executada automaticamente após novos concursos." : "Carregando…"}
    </div>
  );
}

export function Stale({ c }: { c?: { status?: string; computed_at?: string } }) {
  if (!c?.status) return null;
  return <p className="text-[11px] text-slate-500">Calculado pelo worker científico em {c.computed_at ? new Date(c.computed_at).toLocaleString("pt-BR") : "—"}
    {c.status === "desatualizado" ? " · há dados novos; atualização em fila" : ""}</p>;
}

export const n4 = (x?: number | null, d = 4) => (x == null || Number.isNaN(x) ? "—" : x.toLocaleString("pt-BR", { maximumFractionDigits: d }));
export const pfmt = (p?: number | null) => (p == null ? "—" : p < 0.0001 ? "< 0,0001" : p.toLocaleString("pt-BR", { maximumFractionDigits: 4 }));

export function Heatmap({ z, labels, title, caption }: { z: number[][]; labels?: string[]; title: string; caption?: string }) {
  const n = z.length;
  const lab = labels ?? Array.from({ length: n }, (_, i) => String(i + 1).padStart(2, "0"));
  const color = (v: number) => {
    const a = Math.min(1, Math.abs(v) / 3);
    return v >= 0 ? `rgba(16,185,129,${0.08 + a * 0.85})` : `rgba(244,63,94,${0.08 + a * 0.85})`;
  };
  return (
    <figure>
      <figcaption className="mb-2 text-xs text-slate-400">{title}</figcaption>
      <div className="overflow-x-auto">
        <table className="tnum border-separate border-spacing-[2px] text-[9px]" aria-label={title}>
          <thead><tr><th />{lab.map((l) => <th key={l} className="w-5 font-normal text-slate-500">{l}</th>)}</tr></thead>
          <tbody>{z.map((row, i) => (
            <tr key={i}><th className="pr-1 text-right font-normal text-slate-500">{lab[i]}</th>
              {row.map((v, j) => <td key={j} title={`${lab[i]} × ${lab[j]}: z = ${v.toFixed(2)}`} className="h-5 w-5 rounded-[3px]" style={{ background: i === j ? "transparent" : color(v) }} />)}
            </tr>))}</tbody>
        </table>
      </div>
      <p className="mt-2 flex items-center gap-3 text-[10px] text-slate-500">
        <span className="inline-flex items-center gap-1"><span className="h-2 w-4 rounded" style={{ background: color(-3) }} /> abaixo do esperado</span>
        <span className="inline-flex items-center gap-1"><span className="h-2 w-4 rounded" style={{ background: color(3) }} /> acima do esperado</span>
        <span>intensidade = |z| (até 3)</span>{caption ? <span>· {caption}</span> : null}
      </p>
    </figure>
  );
}

export const LIMIT_NOTE = "Associação histórica não implica capacidade de previsão. Nenhum resultado aqui altera a probabilidade de qualquer concurso futuro.";
