# Auditoria — Fase 12 · Commercial Edition 1.0

**Versão implantada:** `28062a3` em 01/12/2026, 17:11 (BRT) · VPS 216.22.17.86:8480 · versão anterior `0ee085e`.
**Modo:** pagamentos em **SANDBOX** (nenhuma cobrança real); Asaas pré-pronto e desativado.

## Resultado da implantação
| Verificação | Resultado |
|---|---|
| Backup antes da troca | `backups/loto-pre-fase12-20261201-171115.dump` (1,3 MB); a restauração de teste devolveu 3.842 concursos, igual à produção |
| Pontos de rollback | código `/opt/loto-codigo-0ee085e.tgz`, imagens `loto-rollback-{backend,frontend,scheduler,science}`, `.env` anterior |
| Migração | `0006 (head)`; downgrade → upgrade testado localmente |
| Catálogo | 3 planos: R$ 29,90 / 59,90 / 99,90 por mês (R$ 299 / 599 / 999 por ano) |
| Dados preservados | 3.842 concursos, 3 usuários e 1 registro de auditoria, iguais antes e depois; a cadeia de auditoria é válida |
| Páginas | 17 rotas com HTTP 200, entre elas `/`, `/planos`, `/assinar`, os documentos legais, `/lab/assinatura`, `/lab/seguranca` e `/lab/admin` |
| Paywall | simulador sem login → 401; último resultado continua público |
| Agendador | a rodada de sincronização está ok; o science worker está ativo |
| Memória | backend 296 MB, science 109 MB, frontend 68 MB |

## Testes
- **Backend:** 180/180 (`pytest`), 21 deles da Fase 12 (`tests/test_zcommercial.py`). `alembic check` está limpo.
- **E2E Playwright (sandbox, base real):** 9/9 etapas. Ver `frontend/e2e/commercial_flow.py`. O roteiro cobre:
  - landing com 3D e métricas reais;
  - planos;
  - cadastro com verificação de e-mail;
  - paywall 402;
  - checkout e pagamento aprovado com liberação do acesso; a Arena continua bloqueada no Pro;
  - Minha assinatura: cancelar e depois reativar;
  - mobile em 390 px sem rolagem horizontal;
  - admin: MFA obrigatório, configuração do TOTP, as 7 abas e novo login com código;
  - ausência de erros de JavaScript.
- Os resultados são publicados em `backend/app/ci_report.json` e aparecem na landing (seção 02).

## Entregas
- **Marca e Design System 1.0:**
  - paleta e fontes Manrope, Inter e JetBrains Mono, auto-hospedadas;
  - todo o laboratório herdou a nova paleta.
- **Landing 01–13:**
  - constelação 3D com R3F, carregamento tardio, fallback SVG e respeito a reduced-motion;
  - métricas ao vivo e 4 telas reais;
  - sem depoimentos.
- **Planos e preços** versionados, com:
  - alternância mensal/anual e comparativo completo;
  - funcionalidades indisponíveis bloqueando a venda do plano que as inclui.
- **Autenticação:**
  - aceite versionado dos termos no cadastro e captura de UTM;
  - verificação de e-mail e recuperação de senha;
  - bloqueio por força bruta e histórico de acessos;
  - MFA TOTP, obrigatório para administradores.
- **Assinaturas:**
  - máquina de estados completa;
  - webhooks idempotentes e tolerantes a ordem;
  - tolerância de 5 dias, suspensão sem perda de dados, cancelamento com acesso até o fim do período;
  - arrependimento de 7 dias com reembolso, reativação, troca de plano no próximo ciclo, chargeback.
- **Controle no backend:**
  - funcionalidades por plano (402) e limites por período (429);
  - IA com limite diário e mensal, teto de custo, orçamento global e concorrência.
- **Área do assinante:** Minha assinatura, Segurança e LGPD (exportação e exclusão).
- **Superadmin:** Dashboard (produção × sandbox), Clientes, Planos, Financeiro, Marketing, Infraestrutura e Configurações (prontidão, empresa, documentos legais, auditoria).
- **Marketing:**
  - GA4 e Meta Pixel só com consentimento;
  - funil de 10 eventos, UTMs, cupons, A/B preparado;
  - SEO: sitemap, robots, JSON-LD.
- **E-mails transacionais:** 11 modelos com fila e deduplicação; o envio começa quando houver SMTP.
- **Documentos:** 5 rascunhos jurídicos versionados, com dados da empresa "a configurar" (nada inventado).

## Limitações e pendências (não declaradas como concluídas)
1. **Cobrança real desativada** e assim permanece até haver HTTPS, Asaas homologado, revisão jurídica e autorização comercial (`BILLING_LIVE_APPROVED=false`).
2. **O adaptador Asaas não foi testado contra a API real.** Os endpoints foram mapeados a partir da documentação pública e precisam de homologação em sandbox Asaas.
3. **Sem domínio e sem HTTPS:** os links de e-mail usam `http://216.22.17.86:8480`; os cookies ainda não são `Secure`.
4. **Sem SMTP:** os e-mails ficam na fila; no sandbox, os links de verificação e de redefinição aparecem na tela, identificados como teste.
5. **Admin existente sem MFA:** no primeiro acesso a `/lab/admin` será pedida a configuração em `/lab/seguranca`.
6. **Recursos que agora exigem plano:**
   - Com `ENTITLEMENTS_ENFORCED=true`, estatísticas detalhadas, simulador, gerador, Science Lab etc. exigem plano.
   - Continuam públicos: último resultado, visão geral, probabilidade de aposta, metodologia, transparência e a demonstração.
7. **Itens que seguem das fases anteriores:**
   - custos de IA aparecem como zero até a definição de `AI_PRICE_*` e da `ANTHROPIC_API_KEY`;
   - licença da fonte independente;
   - troca da senha root;
   - observação da captura do concurso 3843, agendada para hoje às 22h15.
