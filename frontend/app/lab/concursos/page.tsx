"use client";

import { useState } from "react";
import { qs, useApi, useLab } from "@/components/lab/context";
import { Badge, Ball, btnGhost, Card, ErrorBox, Loading, PageTitle } from "@/components/lab/ui";
import { fmt } from "@/lib/api";

type Resp = { total: number; items: { contest: number; date: string | null; numbers: number[]; source: string; imported_at: string }[] };
const PAGE = 25;

export default function Draws() {
  const { lottery } = useLab();
  const [page, setPage] = useState(0);
  const { data, error, loading } = useApi<Resp>(`/draws/${lottery}${qs({ limit: PAGE, offset: page * PAGE })}`);
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE)) : 1;
  return (
    <>
      <PageTitle title="Últimos concursos" subtitle="Resultados oficiais, com fonte e horário de importação." badge={data && <Badge>{fmt.int(data.total)} CONCURSOS</Badge>} />
      {loading && <Loading label="Carregando…" />}
      {error && <ErrorBox error={error} />}
      {data && data.total === 0 && <ErrorBox error={{ status: 409, code: "insufficient_data", message: "Nenhum concurso importado." }} />}
      {data && data.total > 0 && (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-slate-400">
                <tr><th className="py-2 pr-4">Concurso</th><th className="pr-4">Data</th><th className="pr-4">Dezenas</th><th className="pr-4">Fonte</th><th>Importado em</th></tr>
              </thead>
              <tbody>
                {data.items.map((d) => (
                  <tr key={d.contest} className="border-t border-white/5">
                    <td className="tnum py-2.5 pr-4 font-semibold text-white">{d.contest}</td>
                    <td className="tnum pr-4 text-slate-300">{d.date ?? "—"}</td>
                    <td className="pr-4"><span className="flex flex-wrap gap-1">{d.numbers.map((n) => <Ball key={n} n={n} small />)}</span></td>
                    <td className="pr-4"><Badge tone={d.source === "csv_manual" ? "slate" : "emerald"}>{({ caixa_api: "API CAIXA", caixa_arquivo_oficial: "ARQUIVO OFICIAL CAIXA", csv_manual: "CSV MANUAL" } as Record<string, string>)[d.source] ?? d.source}</Badge></td>
                    <td className="tnum text-xs text-slate-400">{new Date(d.imported_at).toLocaleString("pt-BR")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-4 flex items-center justify-between text-sm text-slate-400">
            <button className={btnGhost} disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Mais recentes</button>
            <span>Página {page + 1} de {pages}</span>
            <button className={btnGhost} disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>Mais antigos</button>
          </div>
        </Card>
      )}
    </>
  );
}
