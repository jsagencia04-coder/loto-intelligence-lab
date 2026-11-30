import type { Metadata } from "next";
import { ProsePage } from "@/components/Prose";

export const metadata: Metadata = { title: "Termos de Uso", alternates: { canonical: "/termos" } };

export default function Page() {
  return (
    <ProsePage title="Termos de Uso" intro="Modelo técnico. Deve ser revisado por assessoria jurídica antes da publicação.">
      <h2>1. Natureza do serviço</h2>
      <p>O LOTO INTELLIGENCE LAB é uma ferramenta educacional e analítica de estatística e probabilidade. Não é casa de apostas, não comercializa bilhetes e não tem vínculo com a CAIXA Econômica Federal.</p>
      <h2>2. Ausência de garantia de resultados</h2>
      <p>Loterias são jogos de azar. Nenhuma análise, simulação, filtro, otimização ou resposta de inteligência artificial prevê resultados ou aumenta a probabilidade individual de uma aposta. O usuário é o único responsável por suas decisões de aposta.</p>
      <h2>3. Idade</h2>
      <p>O uso é restrito a maiores de 18 anos.</p>
      <h2>4. Dados oficiais</h2>
      <p>Os resultados são importados de fontes oficiais, mas podem conter atrasos ou divergências temporárias. Confira sempre o resultado no canal oficial antes de qualquer conferência de bilhete.</p>
      <h2>5. Uso aceitável</h2>
      <p>É proibido tentar burlar limites de uso, acessar dados de outros usuários ou interferir na integridade dos registros de auditoria.</p>
      <h2>6. Registros de auditoria</h2>
      <p>Estratégias registradas são imutáveis e, quando marcadas como públicas, podem ser exibidas na auditoria pública sem identificação pessoal.</p>
    </ProsePage>
  );
}
