# Manual administrativo — Superadmin

Acesso: `/lab/admin` (somente administradores **com MFA ativo e sessão aberta com o código**). Primeiro acesso: `/lab/seguranca` → Configurar MFA → escanear o QR Code → informar o código.

## Abas
| Aba | O que faz |
|---|---|
| Dashboard | MRR, ARR, assinantes ativos, novos/cancelamentos (30 d), churn, inadimplência, ticket médio, conversão do checkout, receita, reembolsos, custo de IA — **separados entre produção e sandbox** |
| Clientes | busca, detalhes (assinaturas, faturas, uso, origem UTM, auditoria) e, no sandbox, simulação de eventos (renovação, vencimento, chargeback) |
| Planos | publicar **nova versão** de preço/limites/funcionalidades (assinantes atuais mantêm a versão contratada); marcar funcionalidades como indisponíveis (bloqueia a venda do plano que as inclui) |
| Financeiro | faturas, reembolsos (total ou parcial), webhooks recebidos e seu processamento, rotina manual de vencimentos |
| Marketing | funil (somente visitantes com consentimento), campanhas UTM, testes A/B, cupons |
| Infraestrutura | atalhos para a Central operacional, integridade e Science Lab; custos de IA por plano; fila de e-mails |
| Configurações | checklist de prontidão (HTTPS, gateway, SMTP, empresa, IA), dados da empresa, documentos legais versionados, log de auditoria |

## Documentos legais
Os textos iniciais são **rascunhos**. Ao publicar como "Aprovado juridicamente", informe quem aprovou; cada publicação cria versão nova com hash, e os aceites ficam vinculados à versão aceita.

## Dados da empresa
Razão social, CNPJ, endereço, e-mails e encarregado (DPO) **nunca são inventados**: enquanto vazios, documentos e rodapé mostram "a configurar".

## Regras operacionais
- Não ativar `BILLING_LIVE_APPROVED` antes de HTTPS, homologação do Asaas, revisão jurídica e decisão comercial formal.
- Credenciais só no `.env` do servidor.
- Reajuste de preço: publicar nova versão e comunicar assinantes antes da renovação (modelo de e-mail `contract_change`).
