import type { Metadata } from "next";
import { ProsePage } from "@/components/Prose";

export const metadata: Metadata = { title: "Política de Privacidade", alternates: { canonical: "/privacidade" } };

const CONTROLLER = process.env.NEXT_PUBLIC_LEGAL_NAME || "[RAZÃO SOCIAL E CNPJ DO CONTROLADOR — PREENCHER ANTES DA PUBLICAÇÃO]";
const DPO = process.env.NEXT_PUBLIC_DPO_EMAIL || "[E-MAIL DO ENCARREGADO — PREENCHER]";

export default function Page() {
  return (
    <ProsePage title="Política de Privacidade" intro="Versão 2026-11-v1. Este texto é um modelo técnico e deve ser revisado por assessoria jurídica antes da publicação.">
      <h2>Controlador</h2>
      <p>{CONTROLLER}. Encarregado de dados (DPO): {DPO}.</p>
      <h2>Dados coletados</h2>
      <ul>
        <li><strong>Formulário de interesse:</strong> nome, e-mail, modalidade de interesse, data e versão do consentimento, e um identificador irreversível (hash) do IP para prevenção de abuso.</li>
        <li><strong>Conta no laboratório:</strong> e-mail, nome opcional e senha armazenada com bcrypt. Registros de estratégias que você criar.</li>
        <li><strong>Métricas de uso:</strong> somente com consentimento, eventos anônimos de experimentos de página (sem identificação pessoal).</li>
      </ul>
      <h2>Finalidades e bases legais (LGPD, art. 7º)</h2>
      <ul>
        <li>Envio de novidades sobre a plataforma: consentimento (art. 7º, I).</li>
        <li>Operação da conta e do laboratório: execução de contrato (art. 7º, V).</li>
        <li>Segurança e prevenção a fraudes: legítimo interesse (art. 7º, IX).</li>
      </ul>
      <h2>Cookies</h2>
      <p>Usamos um cookie essencial de sessão (httpOnly) para quem acessa o laboratório. Métricas só são carregadas após aceite explícito no aviso de privacidade.</p>
      <h2>Seus direitos</h2>
      <p>Você pode solicitar confirmação, acesso, correção, portabilidade, revogação do consentimento e exclusão. Contas podem ser excluídas pelo próprio usuário no laboratório. Para contatos do formulário, escreva para {DPO}.</p>
      <h2>Registros de auditoria</h2>
      <p>Estratégias registradas são imutáveis para garantir a integridade da auditoria. Ao excluir sua conta, seus dados pessoais são removidos e os registros permanecem vinculados apenas a um identificador numérico anônimo.</p>
      <h2>Retenção e segurança</h2>
      <p>Dados são mantidos enquanto houver finalidade ou até a revogação. Aplicamos criptografia em trânsito (HTTPS), controle de acesso, limitação de requisições e backups.</p>
      <h2>Idade mínima</h2>
      <p>A plataforma é destinada exclusivamente a maiores de 18 anos.</p>
    </ProsePage>
  );
}
