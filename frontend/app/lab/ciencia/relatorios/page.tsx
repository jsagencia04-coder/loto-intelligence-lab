"use client";

import Link from "next/link";
import { useLab } from "@/components/lab/context";
import { SciNav } from "@/components/lab/science";
import { btnGhost, Card, PageTitle } from "@/components/lab/ui";

export default function Reports() {
  const { lottery } = useLab();
  const items = [["randomness", "Monitor de aleatoriedade", "Bateria de testes, frequências com IC, calibração de falsos positivos."],
    ["arena", "Arena científica", "Protocolo walk-forward, modelos, Δ log-loss com IC e correção de Holm."]] as const;
  return (
    <>
      <PageTitle title="Relatórios científicos" subtitle="Relatórios exportáveis em PDF e CSV com objetivo, metodologia, fontes (oficiais, independentes e simulados separados), amostra, resultados, gráficos, IC, limitações, conclusões, versão e data." />
      <SciNav />
      <div className="grid gap-4 md:grid-cols-2">
        {items.map(([k, t, d]) => (
          <Card key={k} title={t}><p className="text-sm text-slate-300">{d}</p>
            <div className="mt-3 flex gap-2"><a className={btnGhost} href={`/api/science/reports/${lottery}/${k}.pdf`}>Baixar PDF</a><a className={btnGhost} href={`/api/science/reports/${lottery}/${k}.csv`}>Baixar CSV</a></div></Card>
        ))}
        <Card title="Relatório de um experimento ou hipótese"><p className="text-sm text-slate-300">Cada experimento do registro tem seu próprio relatório em PDF e CSV.</p>
          <Link className={`${btnGhost} mt-3 inline-block`} href="/lab/ciencia/experimentos">Abrir o registro de experimentos</Link></Card>
      </div>
    </>
  );
}
