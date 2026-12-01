# Checklist de lançamento comercial

## Pronto (Fase 12)
- [x] Landing 01–13 com 3D, métricas reais e telas reais
- [x] Planos Essential / Pro / Elite AI, mensal e anual, versionados
- [x] Cadastro com aceite de termos, verificação de e-mail, recuperação de senha
- [x] Proteção contra força bruta, histórico de acessos, MFA (obrigatório para admin)
- [x] Paywall e limites no backend; tratamento 402/429 na interface
- [x] Checkout e ciclo de vida completos em **sandbox**; webhooks idempotentes e tolerantes a ordem
- [x] Minha assinatura: cancelar, arrepender, reativar, trocar de plano, faturas, uso
- [x] LGPD: exportação, exclusão, consentimento antes de GA4/Meta, aceite versionado
- [x] Central superadmin (dashboard, clientes, planos, financeiro, marketing, infra, configurações)
- [x] Controle de custo de IA (limites por plano, teto mensal, orçamento global, concorrência)
- [x] 180 testes de backend + E2E Playwright do fluxo comercial (9/9)

## Bloqueios externos (responsável: proprietário)
- [ ] Registrar o domínio e apontar o DNS para a VPS
- [ ] HTTPS (Let's Encrypt) → `PUBLIC_BASE_URL=https://…`, `COOKIE_SECURE=true`, `NEXT_PUBLIC_SITE_URL`
- [ ] Conta Asaas: homologação em sandbox → aprovação → chave de produção (no servidor)
- [ ] SMTP transacional (ex.: provedor com SPF/DKIM do domínio)
- [ ] Dados da empresa (razão social, CNPJ, endereço, DPO) em Configurações
- [ ] Revisão jurídica dos 5 documentos e publicação como "aprovado"
- [ ] Confirmar a licença/termos de uso da fonte independente de resultados
- [ ] Trocar a senha root da VPS (foi exposta) e revisar o acesso SSH
- [ ] `ANTHROPIC_API_KEY` e preços por token (`AI_PRICE_*`) para medir custo de IA
- [ ] IDs do GA4 e do Meta Pixel (opcional)

## Virada para produção (nesta ordem)
1. HTTPS ativo e testado → 2. Asaas homologado → 3. documentos aprovados → 4. SMTP → 5. `BILLING_LIVE_APPROVED=true` → 6. compra real de valor baixo pelo proprietário e reembolso → 7. abertura.
