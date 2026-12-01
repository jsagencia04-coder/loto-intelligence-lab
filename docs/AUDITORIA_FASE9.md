# Relatório Técnico — Fase 9: Auditoria Final e Validação de Produção

**Projeto:** LOTO INTELLIGENCE LAB · **Data:** 01/12/2026 · **Base auditada:** commit `b26e29c` (Fase 8) + correções desta fase
**Ambiente da auditoria:** contêiner de desenvolvimento Linux (Python 3.13, Node 22, PostgreSQL 16 local, 2 CPUs). **Sem acesso** ao servidor de produção, à API da CAIXA, ao Docker Hub ou a credenciais da Anthropic.

Legenda: **APROVADO** (verificado com evidência) · **REPROVADO** (verificado e falhou) · **PENDENTE** (depende de ação externa já identificada) · **NÃO VERIFICADO** (não foi possível executar neste ambiente; nada foi simulado).

---

## Resumo executivo

| Critério de liberação | Status |
|---|---|
| Testes automatizados (81), TypeScript, build de produção | **APROVADO** |
| Tabela oficial de regras da Lotofácil cadastrada e versionada | **APROVADO** (fontes secundárias; confirmação no portal: PENDENTE) |
| Calibração estatística ≥ 10.000 experimentos | **APROVADO** |
| Segurança e privacidade (testes locais) | **APROVADO**, com pendências jurídicas |
| Sincronização real com a CAIXA | **NÃO VERIFICADO** |
| Docker build/up no servidor | **NÃO VERIFICADO** |
| Integração real com a Anthropic | **NÃO VERIFICADO** |
| HTTPS / TLS em produção | **NÃO VERIFICADO** |

**Recomendação:** **NÃO LIBERAR para produção ainda.** O código está apto, mas três critérios exigidos pelo roteiro (CAIXA real, Docker real, HTTPS) só podem ser comprovados no servidor. A liberação depende da execução de `scripts/verify_production.sh` no servidor e da revisão das evidências geradas. **Nenhuma tag de versão foi criada**, conforme a regra "criar tag somente após aprovação de todos os critérios".

---

## 1. Testes aprovados

| Verificação | Resultado | Status |
|---|---|---|
| `pytest` (motor + integração com PostgreSQL real) | 81 aprovados, 0 falhas, 0 avisos | APROVADO |
| Cobertura de código do backend (`pytest-cov`) | 90% (2.235 instruções; motor estatístico 93–98%) | APROVADO |
| `tsc --noEmit` | sem erros | APROVADO |
| `next build` (produção) | 23 rotas geradas | APROVADO |
| `alembic upgrade head` + `alembic check` | migrações 0001–0002 aplicadas; modelos e migrações sem divergência | APROVADO |
| `pip-audit` (dependências Python de produção) | nenhuma vulnerabilidade conhecida (após correção, ver §5) | APROVADO |
| `npm audit --omit=dev` | 0 vulnerabilidades | APROVADO |
| Varredura de segredos no histórico Git | nenhum segredo; apenas placeholders de exemplo | APROVADO |
| Inicialização pelo script do contêiner (`scripts/start.sh`) fora do Docker | migração, sincronização das regras (3 versões), criação do admin e servidor no ar | APROVADO |

Testes novos nesta fase (21): não retroatividade das regras, tipos de concurso (regular / final zero / Independência 3780), tabela de preços 15–20 dezenas, valor esperado exato dos prêmios fixos, custo e prêmios do backtest por regra vigente em cada concurso, correção de Bonferroni no backtest, tabela de regras gravada e imutável no banco, invalidação de cache após correção de concurso, documentação da API oculta em produção, recusa de `SECRET_KEY` curta em produção, mapeamento de erros da Anthropic (401, 429, 529, 500) sem vazar detalhes internos, contabilização de consumo de tokens, execução das 12 ferramentas do LOTO AI ANALYST contra o banco.

## 2. Testes reprovados

Nenhum teste reprovado na versão final. Durante a auditoria, a revisão encontrou falhas que **teriam** reprovado em produção; todas foram corrigidas (ver §4 e §5).

## 3. Integrações efetivamente verificadas

| Integração | O que foi verificado | Status |
|---|---|---|
| PostgreSQL 16 | Conexão, migrações, gatilhos de imutabilidade, backup e restauração reais | APROVADO (local) |
| Backup / recuperação | `pg_dump -Fc` → `pg_restore` em banco novo: 800 concursos, cadeia de auditoria válida com o mesmo hash (`452e71cd…`), gatilhos restaurados | APROVADO (local) |
| Parser da API da CAIXA | Testado com respostas no formato oficial (MockTransport) | APROVADO |
| API real da CAIXA | `servicebus2.caixa.gov.br` e `caixa.gov.br` recusaram conexão a partir deste ambiente | NÃO VERIFICADO |
| Docker | `docker compose config` válido (perfil production). `docker build` bloqueado: o Docker Hub é inacessível daqui (`registry-1.docker.io: Forbidden`) | NÃO VERIFICADO |
| Anthropic API | Formato da requisição e da resposta (tool use) testado com transporte simulado; sem chave real | NÃO VERIFICADO |
| Navegador (Chrome headless) | Landing, demonstração, formulário, dashboard, gerador, backtest, hipóteses, auditoria, tabela de regras | APROVADO (local) |

## 4. Problemas encontrados

| # | Problema | Severidade | Origem |
|---|---|---|---|
| P1 | `frontend/public/` vazia e não rastreada pelo Git → `COPY public` do Dockerfile falharia no build | Alta | revisão de código |
| P2 | `python-jose` 3.5.0 (PYSEC-2026-4298) e sua dependência `ecdsa` 0.19.2 (PYSEC-2026-1325, ×2) com vulnerabilidades conhecidas e sem versão corrigida | Alta | `pip-audit` |
| P3 | Vigência da tabela de preço registrada como 01/07/2025; o correto é 09/07/2025 (concurso 3439) | Média | conferência de fontes |
| P4 | Prêmios fixos 11–13 não cadastrados; não havia distinção entre concurso regular, final zero e Independência | Média | roteiro da Fase 9 |
| P5 | Cache das análises não era invalidado quando um administrador aplicava a correção de um concurso → estatísticas desatualizadas | Média | revisão de código |
| P6 | Backtest sem correção para comparação de várias estratégias (FWER medido: 18% com 4 estratégias) | Média | calibração |
| P7 | `docker-compose`: agendador e frontend podiam iniciar antes do backend estar saudável (migrações) | Baixa | revisão |
| P8 | Documentação interativa da API exposta em produção | Baixa | revisão |
| P9 | `SECRET_KEY` curta aceita em produção (PyJWT recomenda ≥ 32 bytes para HS256) | Baixa | teste de segurança |
| P10 | Erros da Anthropic repassavam o corpo da resposta ao usuário; consumo de tokens não registrado | Baixa | revisão |
| P11 | `pytest` incluído nas dependências de produção | Baixa | revisão |
| P12 | Ferramentas da IA com 57% de cobertura de testes | Baixa | cobertura |

## 5. Correções executadas

Todas com justificativa técnica; nenhuma funcionalidade aprovada foi removida ou alterada fora desse escopo.

| # | Correção |
|---|---|
| P1 | `frontend/public/.gitkeep` adicionado |
| P2 | `python-jose` substituída por `PyJWT` 2.15 (HS256, exige `exp` e `sub`); `pip-audit` limpo |
| P3–P4 | Tabela versionada de regras (ver §2 do roteiro, abaixo). Valores em R$ só para concursos dentro da vigência documentada |
| P5 | A chave do cache inclui o número de correções aplicadas; teste dedicado |
| P6 | Parâmetro `family_size` (Bonferroni) no backtest, na API e na interface; FWER corrigido medido em 4,95% |
| P7 | `depends_on: condition: service_healthy` + health check do backend e do frontend no compose |
| P8 | `/api/docs` desativado com `ENV=production`, a menos que `ENABLE_API_DOCS=true` |
| P9 | Produção recusa `SECRET_KEY` com menos de 32 caracteres |
| P10 | Mensagens de erro do provedor mapeadas (401, 403, 429, 529) sem repassar o corpo da resposta; `usage` (tokens de entrada e saída, requisições) na resposta e em log estruturado |
| P11 | `requirements-dev.txt` separado (pytest, pytest-cov, pip-audit) |
| P12 | Teste que executa as 12 ferramentas contra o banco: `analyst.py` passou de 57% para 90% de cobertura |

### Tabela versionada de regras da Lotofácil

Fonte canônica: `backend/app/lotteries/registry.py` (versionada no Git). Na inicialização é replicada na tabela `rule_versions` do banco, protegida por gatilho contra UPDATE e DELETE. Se uma versão já gravada tiver conteúdo diferente, a inicialização é recusada (`RuleVersionConflict`). Consulta: `GET /api/rules/lotofacil` e a página Análise combinatória.

| Versão | Tipo | Vigência | Concursos | Aposta | 11 / 12 / 13 acertos | 14 e 15 acertos |
|---|---|---|---|---|---|---|
| `lotofacil-regular-2025-07-09` | Regular | 09/07/2025 → vigente | 3439 → | R$ 3,50 | R$ 7,00 / 14,00 / 35,00 | 62% → 15 · 13% → 14 · 10% acum. final zero · 15% acum. Independência |
| `lotofacil-final-zero-2025-07-09` | Final zero | 09/07/2025 → vigente | 3439 → | R$ 3,50 | R$ 7,00 / 14,00 / 35,00 | 72% → 15 · 13% → 14 · 15% acum. Independência |
| `lotofacil-independencia-2026` | Independência 2026 | 19/07/2026 → 15/09/2026 | 3780 | R$ 3,50 | R$ 3,50 / 7,00 / 17,50 | 87% → 15 · 13% → 14 · não acumula |

Preços de 16 a 20 dezenas = C(n,15) × R$ 3,50: R$ 56,00 · 476,00 · 2.856,00 · 13.566,00 · 54.264,00 (testados).

**Não retroatividade:** os concursos anteriores ao 3439 (preço anterior R$ 3,00, prêmios fixos R$ 6/12/30) **não** recebem valores em R$, porque essa tabela não foi documentada; o backtest informa quantos concursos ficaram sem regra. A Independência de 2025 não está cadastrada (número do concurso e regras não validados).

**Fontes** (consultadas em 01/12/2026; o portal da CAIXA estava inacessível deste ambiente):
- Reajuste de 09/07/2025, concurso 3439: Agência Brasil, BNLData, O Imparcial, Sigma (jul/2025).
- Prêmios fixos R$ 7/14/35: rateios divulgados dos concursos 3511, 3561, 3713, 3800 e 3811.
- Independência 2026: comunicado da CAIXA de 18/07/2026 reproduzido pela BNLData (87%/13%, R$ 17,50/7,00/3,50); rateio do concurso 3780 confirma os valores fixos.
- Percentuais 62/13/10/15 e 72/13/15: fontes secundárias (Wikipedia, imprensa). **Confirmar no regulamento oficial.**

## 6. Evidências de sincronização com a CAIXA

**NÃO VERIFICADO.** A partir deste ambiente, toda conexão com `servicebus2.caixa.gov.br` e `caixa.gov.br` foi recusada. Evidência registrada pelo próprio sistema (ImportLog, 30/11/2026): `status=failed`, `"Fonte oficial indisponível: ProxyError: 403 Forbidden"`, 0 concursos inseridos, mensagem orientando a importação manual por CSV. Isso confirma o comportamento exigido: a falha é registrada, nada é inventado e nada é substituído.

Comportamentos já comprovados por testes automatizados: duplicidade ignorada, divergência gravada como revisão pendente sem sobrescrever o dado, validação de 15 dezenas distintas entre 1 e 25, data não futura, CSV estrito, lacunas no painel de integridade.

**Para concluir:** executar `bash scripts/verify_production.sh` no servidor. O script registra a resposta HTTP bruta da CAIXA (status, content-type, campos e chaves), sincroniza em lotes de até 200 concursos, reexecuta para provar a idempotência, lista os conflitos e grava a integridade final em `evidence/producao-<data>/`.

## 7. Evidências de Docker

| Etapa | Resultado | Status |
|---|---|---|
| `docker compose config` (perfil production) | válido | APROVADO |
| `docker compose build` | bloqueado: imagens base (`python:3.13-slim`, `node:22-alpine`) indisponíveis — Docker Hub inacessível | NÃO VERIFICADO |
| `up -d`, containers, health checks, logs, PostgreSQL, migrações, API, frontend | dependem do build | NÃO VERIFICADO |
| Equivalente fora do Docker | `scripts/start.sh` executado no ambiente local: migração, regras, admin, uvicorn | APROVADO (parcial) |

Conforme o roteiro ("não declarar o Docker validado sem executar o build real"), o Docker **não** está validado. O `verify_production.sh` executa e registra todas essas etapas no servidor.

## 8. Segurança

| Item | Evidência | Status |
|---|---|---|
| Senhas | bcrypt, 12 rounds | APROVADO |
| Sessão | Cookie `HttpOnly; Secure; SameSite=strict; Max-Age=43200` (observado em servidor em modo produção) | APROVADO |
| JWT | Assinatura errada → 401; `alg: none` → 401; expirado → 401 | APROVADO |
| Controle de acesso | Rotas de admin → 403 para usuário comum; registro privado de outro usuário → 404 | APROVADO |
| Isolamento de usuários | Testes de segregação de registros de auditoria | APROVADO |
| Injeção de SQL | 4 tentativas em parâmetros de rota e de consulta → 422/404; tabela intacta (800 linhas) | APROVADO |
| Rate limiting | Login com limite 3/min: `401 401 401 429 429`; leads com 2/min: `201 201 429` | APROVADO |
| Cabeçalhos | `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `X-Request-ID` | APROVADO |
| Segredos | Nenhum no Git; `.env` ignorado; chave da IA só no servidor; `SECRET_KEY` curta recusada em produção | APROVADO |
| Imutabilidade | Gatilhos em `strategy_records`, `strategy_outcomes` e `rule_versions`; adulteração detectada por `verify_chain` | APROVADO |
| Backup e recuperação | Restauração real com verificação da cadeia | APROVADO (local); script de servidor NÃO VERIFICADO |
| HTTPS / HSTS / TLS | Configuração Nginx revisada; certificado e redirecionamento só existem no servidor | NÃO VERIFICADO |
| Rate limit com vários workers | Contadores em memória são por worker (2 workers → limite efetivo até 2×); o `limit_req` do Nginx atua como teto global | PENDENTE (aceito; Redis recomendado ao escalar) |
| Revogação de sessão | Logout remove o cookie; o JWT segue válido até expirar (12 h) | PENDENTE (aceito; lista de revogação recomendada) |
| Enumeração de e-mail | O cadastro responde 409 para e-mail existente | PENDENTE (baixo risco) |

### LGPD e campos jurídicos pendentes (não preenchidos: nenhuma informação empresarial foi inventada)

- `NEXT_PUBLIC_LEGAL_NAME`: razão social e CNPJ do controlador.
- `NEXT_PUBLIC_DPO_EMAIL`: e-mail do encarregado de dados.
- `NEXT_PUBLIC_CONTACT_EMAIL`: contato público.
- Revisão jurídica da Política de Privacidade e dos Termos de Uso (hoje são modelos técnicos).
- Canal de exclusão para contatos do formulário: hoje é feito pelo administrador mediante solicitação ao DPO; definir o procedimento e o prazo de resposta.
- Prazo de retenção dos contatos do formulário.

## 9. Validação estatística adicional

Arquivo de evidência: `docs/evidence/calibracao-fase9.json` · script reproduzível: `backend/scripts/calibrate.py`.
Cada experimento usa um histórico simulado **novo e independente** (300 sorteios uniformes, treino de 100, teste walk-forward de 200 concursos, 10 jogos, 1.000 históricos nulos por teste).

| Verificação | Experimentos | Taxa de falso positivo (α = 5%) | IC 95% exato | Status |
|---|---|---|---|---|
| Backtest — dezenas quentes | **10.000** | 4,79% | 4,38% – 5,23% | APROVADO |
| Backtest — dezenas frias | 2.000 | 5,00% | 4,09% – 6,05% | APROVADO |
| Backtest — aleatória (controle) | 2.000 | 5,15% | 4,22% – 6,21% | APROVADO |
| Backtest — filtros (rodada inicial) | 2.000 | 6,00% | 5,00% – 7,13% | ver linha abaixo |
| Backtest — filtros (ampliada, seeds novas) | **10.000** | 4,22% | 3,83% – 4,63% | APROVADO (levemente conservador) |
| Uniformidade (qui-quadrado corrigido) | **10.000** | 5,17% | 4,74% – 5,62% | APROVADO |
| Família de 4 estratégias, sem correção | 2.000 | FWER 18,05% | 16,4% – 19,8% | (demonstra a necessidade) |
| Família de 4 estratégias, Bonferroni | 2.000 | FWER 4,95% | 4,04% – 5,99% | APROVADO |
| Laboratório de hipóteses sob H0 | 2.000 | "confirmado": 0,10% (teto teórico ≈ α²/2 = 0,125%) · "exploratório": 4,15% | — | APROVADO |
| Reprodutibilidade | 3 execuções, mesma seed | hashes idênticos (`f8ee336e…`) | — | APROVADO |
| Vazamento temporal | 200 passos | a estratégia recebeu exatamente t concursos no passo t | — | APROVADO |

Observações:
- A rodada inicial da estratégia com filtros (6,0% em 2.000) ficou com o nominal no limite do intervalo. A ampliação para 10.000 com seeds independentes mostrou 4,22%; somando as duas rodadas, 4,5%. Conclusão: foi flutuação amostral, e o teste controla o erro tipo I, de forma levemente conservadora.
- O teste de Kolmogorov–Smirnov da uniformidade dos valores-p da estratégia quente deu p = 0,04. Isso é esperado, porque os valores-p são discretos (contagens de prêmios com empates e granularidade 1/1.001). Os quantis empíricos (q1% = 0,009, q5% = 0,052, q50% = 0,505) estão alinhados com a uniforme nos níveis usados em decisões.
- Histórico do problema (já registrado em `docs/ARCHITECTURE.md`): Wilcoxon gerava falsos positivos; o teste t ficava em ≈ 10%; o teste de aleatorização condicional adotado está calibrado.

## 10. Inteligência artificial

| Item | Status |
|---|---|
| Chave de API | NÃO VERIFICADO (ausente; o assistente responde 503 `ai_unavailable` com o motivo, por design) |
| Comunicação e formato | APROVADO (simulado no transporte HTTP; não é chamada real) |
| Erros (401, 403, 429, 529, 5xx) | APROVADO (mensagens mapeadas, sem vazamento) |
| Limites de uso | APROVADO: `RATE_LIMIT_AI=20/hour` por IP e no máximo 6 rodadas de ferramentas por pergunta |
| Consumo | APROVADO: `usage` por resposta e em log estruturado (`ai chat`) |
| Segurança | APROVADO: chave só no servidor; ferramentas somente de leitura ou cálculo |
| Respostas fundamentadas em dados reais | NÃO VERIFICADO com modelo real; as 12 ferramentas foram executadas contra o banco e o campo `grounded` é testado |

## 11. Pendências externas (bloqueiam a liberação)

1. **No servidor:** `bash scripts/verify_production.sh`. Ele gera `evidence/producao-<data>/` com Docker (config, build, up, health, logs), PostgreSQL, migrações, tabela de regras, API e frontend via HTTPS, redirecionamento HTTP→HTTPS, certificado, resposta bruta da CAIXA, sincronização completa, teste de duplicidade, conflitos, integridade, auditoria e backup.
2. **CAIXA:** revisar a evidência da primeira sincronização (último concurso, quantidade de concursos, lacunas = 0, conflitos = 0).
3. **Anthropic:** definir `ANTHROPIC_API_KEY`, fazer uma pergunta de teste e conferir `grounded=true` e `usage` nos logs.
4. **Regras:** confirmar no regulamento oficial os percentuais de distribuição; se divergirem, criar uma **nova** versão (as existentes são imutáveis).
5. **Jurídico:** campos e revisão da §8.
6. **Tag:** criar `v1.0.0` somente depois que os itens 1 a 5 forem aprovados.

## 12. Recomendação de liberação para produção

**NÃO LIBERAR AINDA.** Todos os critérios verificáveis neste ambiente foram aprovados com evidência. Os critérios restantes (Docker, CAIXA real, HTTPS e IA real) são **NÃO VERIFICADO**, não REPROVADO: não foi possível executá-los aqui, e o roteiro proíbe declarar conclusão sem evidência. Com o `verify_production.sh` aprovado no servidor e as pendências 2 a 5 resolvidas, o sistema estará apto para liberação e para a criação da tag `v1.0.0`.
