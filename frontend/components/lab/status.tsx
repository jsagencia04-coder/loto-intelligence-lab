"use client";

import { Badge } from "./ui";

export const STATUS: Record<string, { label: string; tone: "emerald" | "amber" | "rose" | "slate" | "gold"; hint: string }> = {
  oficial_validado: { label: "OFICIAL VALIDADO", tone: "emerald", hint: "Concurso, data e dezenas conferidos com fonte oficial da CAIXA." },
  independente: { label: "FONTE INDEPENDENTE", tone: "amber", hint: "Obtido de fonte independente (não oficial) que reproduz os resultados divulgados pela CAIXA." },
  aguardando_validacao: { label: "AGUARDANDO VALIDAÇÃO", tone: "slate", hint: "Origem declarada pelo administrador; ainda não conferido com a CAIXA." },
  divergencia: { label: "DIVERGÊNCIA IDENTIFICADA", tone: "rose", hint: "Fontes informaram valores diferentes; o dado atual não foi sobrescrito." },
  rejeitado: { label: "REJEITADO", tone: "rose", hint: "Reprovado na validação." },
};

export function StatusBadge({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status.toUpperCase(), tone: "slate" as const, hint: "" };
  return <span title={s.hint}><Badge tone={s.tone}>{s.label}</Badge></span>;
}

export const dt = (s?: string | null) => (s ? new Date(s).toLocaleString("pt-BR") : "—");
export const brDate = (s?: string | null) => (s ? s.split("-").reverse().join("/") : "—");
export const brl = (v?: number | null) => (v == null ? "—" : v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" }));
