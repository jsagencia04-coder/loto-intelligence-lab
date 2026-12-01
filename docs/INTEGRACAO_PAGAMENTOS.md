# Integração de pagamentos — Commercial Edition 1.0

## Estado atual
- **Provedor ativo: `sandbox`** (AMBIENTE DE TESTES). Nenhuma cobrança real, nenhum dado de cartão solicitado.
- **Asaas: adaptador pré-pronto** (`backend/app/billing/providers.py::AsaasProvider`), **não ativado** e **não validado contra a conta real** — conferir cada endpoint com a documentação oficial (docs.asaas.com) no momento da ativação.
- A interface exibe a faixa "AMBIENTE DE TESTES (SANDBOX) — NENHUMA COBRANÇA REAL" enquanto `billing_environment().live` for falso.

## Arquitetura
```
Checkout (/api/billing/checkout) ──► PaymentProvider.create_subscription ──► URL do checkout hospedado
                                                                          (sandbox: /checkout/sandbox/{sessão})
Provedor ──webhook assinado──► /api/billing/webhook/{asaas|sandbox} ──► process_webhook ──► handle_event
```
- A **URL de retorno nunca libera acesso**. Só um evento validado do provedor muda a assinatura para ACTIVE.
- Webhooks: autenticação (HMAC no sandbox; header `asaas-access-token` no Asaas), **idempotência** (`payment_events` único por provedor + id do evento), **tolerância a ordem** (evento mais antigo que o último aplicado à fatura não regride o estado), saneamento do payload (campos de cartão removidos antes de gravar), trava `pg_advisory_xact_lock`.
- A plataforma **nunca recebe nem armazena dados de cartão**.

## Máquina de estados
`PENDING → ACTIVE → PAST_DUE → SUSPENDED`; `ACTIVE → CANCEL_SCHEDULED → CANCELED`; `PENDING → EXPIRED`.
| Evento | Efeito |
|---|---|
| PAYMENT_CONFIRMED | ativa / renova; fatura paga; período estendido; troca de plano agendada é aplicada |
| PAYMENT_OVERDUE / REFUSED | assinante pago → PAST_DUE com tolerância de `GRACE_DAYS` (padrão 5); acesso mantido |
| fim da tolerância (rotina) | SUSPENDED — dados preservados |
| PAYMENT_REFUNDED | fatura reembolsada; reembolso integral cancela a assinatura |
| PAYMENT_CHARGEBACK | SUSPENDED + registro de auditoria |
| SUBSCRIPTION_CANCELED | CANCEL_SCHEDULED (acesso até o fim do período) |

Rotina a cada ~5 min no worker do agendador: tolerâncias, fim de período, checkouts expirados (48 h), envio de e-mails.

## Ações do assinante
Cancelar (cobranças futuras interrompidas no provedor na hora; acesso até o fim do período), arrependimento em até `WITHDRAWAL_DAYS` (7) com reembolso integral, reativar antes do fim do período, trocar de plano (vale no próximo ciclo, sem pró-rata; mudança de periodicidade exige nova contratação).

## Mapeamento Asaas (a confirmar na ativação)
| Operação | Endpoint usado |
|---|---|
| cliente | `POST /v3/customers` (exige `cpfCnpj`) |
| assinatura | `POST /v3/subscriptions` (`billingType=UNDEFINED`, `cycle=MONTHLY/YEARLY`) |
| link de pagamento | `GET /v3/subscriptions/{id}/payments` → `invoiceUrl` |
| cancelar | `DELETE /v3/subscriptions/{id}` |
| alterar valor | `PUT /v3/subscriptions/{id}` (`value`, `updatePendingPayments=false`) |
| reembolso | `POST /v3/payments/{id}/refund` |
| eventos | PAYMENT_CONFIRMED/RECEIVED, OVERDUE, REFUNDED, PARTIALLY_REFUNDED, CREDIT_CARD_CAPTURE_REFUSED, REPROVED_BY_RISK_ANALYSIS, CHARGEBACK_REQUESTED, SUBSCRIPTION_DELETED/INACTIVATED |

## Ativação (somente após HTTPS, aprovação do intermediador, revisão jurídica e autorização comercial)
1. Criar conta Asaas; gerar chave de **sandbox** primeiro.
2. No **servidor** (nunca por chat), editar `/opt/loto/.env`: `PAYMENT_PROVIDER=asaas`, `ASAAS_ENVIRONMENT=sandbox`, `ASAAS_API_KEY=...`, `ASAAS_WEBHOOK_TOKEN=...`, `PUBLIC_BASE_URL=https://seu-dominio`.
3. No painel Asaas, cadastrar o webhook `https://seu-dominio/api/billing/webhook/asaas` com o mesmo token.
4. Executar o roteiro de homologação: assinatura mensal e anual, Pix, boleto, cartão aprovado/recusado, vencimento, reembolso, cancelamento, webhook duplicado.
5. Para produção: chave de produção, `ASAAS_ENVIRONMENT=production` e, por último, `BILLING_LIVE_APPROVED=true`.

## Testes
`backend/tests/test_zcommercial.py` (21 testes): assinatura e idempotência de webhook, fora de ordem, recusa, tolerância/suspensão/recuperação, cancelamento/reativação, arrependimento com reembolso, chargeback, troca de plano, versionamento de preço, isolamento entre usuários, LGPD, limites.
