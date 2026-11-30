import type { Metadata } from "next";
import Link from "next/link";
import { ProsePage } from "@/components/Prose";

export const metadata: Metadata = { title: "Transparência", alternates: { canonical: "/transparencia" } };

export default function Page() {
  return (
    <ProsePage title="Transparência" intro="A tecnologia não elimina o acaso. Ela ajuda você a compreendê-lo.">
      <p>Os sorteios são eventos aleatórios. Nenhum algoritmo pode garantir resultados futuros. Nosso compromisso é oferecer análises matemáticas transparentes, ferramentas de experimentação e informações verificáveis.</p>
      <h2>O que prometemos</h2>
      <ul>
        <li>Todo número exibido no laboratório vem de dados oficiais ou de cálculo matemático documentado.</li>
        <li>Conteúdo simulado ou de exemplo é sempre identificado.</li>
        <li>Estratégias registradas não podem ser alteradas depois do sorteio.</li>
        <li>Preços e regras ficam em tabelas versionadas, com fonte e data de verificação.</li>
      </ul>
      <h2>O que não fazemos</h2>
      <ul>
        <li>Não prevemos resultados nem indicamos "dezenas que vão sair".</li>
        <li>Não publicamos depoimentos, números de usuários ou taxas de acerto fictícias.</li>
        <li>Não vendemos apostas e não temos vínculo com a CAIXA.</li>
      </ul>
      <h2>Verifique você mesmo</h2>
      <p>A <Link href="/lab/auditoria" className="text-emerald-400 underline">auditoria pública</Link> mostra a cadeia de registros e sua verificação. A <Link href="/metodologia" className="text-emerald-400 underline">metodologia</Link> documenta cada fórmula e teste.</p>
    </ProsePage>
  );
}
