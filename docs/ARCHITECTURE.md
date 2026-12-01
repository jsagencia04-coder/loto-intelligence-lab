# Arquitetura — LOTO INTELLIGENCE LAB

## Visão geral

```
Navegador ──HTTPS──► Nginx ─┬─ /api/* ──► FastAPI (uvicorn) ──► PostgreSQL 16
                            └─ /*     ──► Next.js (standalone)
Scheduler (mesma imagem do backend) ──► CAIXA API ──► PostgreSQL
FastAPI ──► Provedor de IA (Anthropic) — somente servidor
```

Mesma origem para frontend e API: o cookie de sessão é `httpOnly` + `SameSite=Strict` e nenhuma chave chega ao navegador.

## Princípios de projeto

1. **Exato antes de estimado.** Probabilidades usam aritmética racional. O universo da Lotofácil (C(25,15) = 3.268.760) é pré-computado como bitmasks `uint32` (~13 MB), o que permite calcular de forma exata as distribuições teóricas de qualquer característica e as probabilidades de carteiras inteiras (popcount vetorizado em NumPy). Monte Carlo é complementar e sempre mostrado ao lado do exato.
2. **Inferência honesta.** Toda análise devolve o envelope `{method, formula, sample, period, result, limitations, interpretation}`. Testes múltiplos são corrigidos (BH/Bonferroni). Onde a distribuição nula analítica não é confiável, o valor-p é calibrado por simulação.
3. **Nunca inventar.** Base vazia → HTTP 409 `insufficient_data`; fonte fora do ar → `ImportLog` com falha; IA sem chave → 503. Dados de demonstração existem apenas na landing, rotulados.
4. **Imutabilidade verificável.** Registros de estratégia e resultados em cadeias SHA-256 separadas; gatilhos PostgreSQL bloqueiam UPDATE/DELETE/TRUNCATE; `verify_chain` aponta o primeiro registro adulterado.
5. **Modalidades por registro.** `LotteryRules` concentra universo, dezenas sorteadas, faixas e tabelas de preço versionadas. Modalidades sem validação documental lançam `LotteryNotValidated` (HTTP 409).

## Módulos do backend

| Módulo | Responsabilidade |
|---|---|
| `lotteries/registry.py` | Regras, faixas, tabelas de preço versionadas (fonte, vigência, data de verificação) |
| `engine/probability.py` | Hipergeométrica, apostas múltiplas, carteiras exatas, orçamento × cobertura |
| `engine/features.py` | Características (ímpares, primos, soma, sequências, faixas) e distribuições teóricas exatas |
| `engine/stats.py` | Frequências, intervalos, repetição, pares/trincas, uniformidade corrigida, runs test, estabilidade, janelas, anomalias |
| `engine/hypothesis.py` | Protocolo de 10 etapas com treino/teste temporal, correção, modelos nulos e classificação |
| `engine/generator.py` | Modos aleatório, configurável (amostragem uniforme no subconjunto filtrado) e otimizado (OR-Tools CP-SAT) |
| `engine/montecarlo.py` | Simulação com IC de Wilson e comparação com carteiras aleatórias |
| `engine/backtest.py` | Walk-forward sem vazamento, seed determinística, baseline aleatório e teste de aleatorização condicional |
| `engine/audit.py` | Registro encadeado, avaliação posterior, verificação |
| `ingestion/service.py` | Cliente CAIXA, CSV, validação, duplicados, conflitos (`draw_revisions`), integridade, CLI de atualização |
| `ai/provider.py` | Interface `AIProvider` com formato de mensagens neutro; `AnthropicProvider` |
| `ai/analyst.py` | 12 ferramentas que chamam o motor; laço de tool use; resposta JSON com rastreio das ferramentas |

## Decisões estatísticas documentadas

- **Qui-quadrado de uniformidade.** As 25 indicadoras de um sorteio somam 15, logo são negativamente correlacionadas. Sob H0, `Σ(O−E)²/E ~ c·χ²(24)` com `c = (1−p)N/(N−1) = 0,4167`. Sem a correção, o teste quase nunca rejeitaria (seria conservador por um fator de 2,4). Calibração verificada em teste automatizado.
- **Backtesting.** O teste de Wilcoxon (mediana) e depois o teste t (média) foram descartados: com carteiras de dezenas muito correlacionadas, os prêmios por concurso têm caudas pesadas, e a taxa de falso positivo medida ficou acima do nominal (Wilcoxon produziu p = 0,002 em dados uniformes; t ≈ 10%). O teste adotado mantém as carteiras realmente geradas e reamostra milhares de históricos uniformes, com taxa medida de 6,5% em 200 execuções (nominal 5%, erro-padrão ≈ 1,5 ponto).
- **Hipóteses.** Classificação "confirmada" exige significância no treino (corrigida pelo tamanho da família declarado) e reprodução na amostra posterior, na mesma direção.

## Regras versionadas (Fase 9)

`app/lotteries/registry.py` define `RuleVersion` (modalidade, tipo de concurso, vigência por data e por número de concurso, preço, prêmios fixos, distribuição, acúmulo, fonte, data de consulta e grau de confiança). O código versionado no Git é a fonte canônica. Na inicialização, a tabela é espelhada em `rule_versions`, que é imutável por gatilho; uma versão já gravada com conteúdo diferente impede a inicialização. `rule_for(contest|date)` nunca aplica uma regra fora da vigência: concursos sem regra documentada não recebem valores em R$.

## Segurança

bcrypt (12 rounds), JWT HS256 (PyJWT; `SECRET_KEY` ≥ 32 caracteres em produção) em cookie httpOnly, rate limit por IP real (slowapi + `limit_req` no Nginx), validação Pydantic com `extra=forbid`, SQL apenas via ORM/parametrizado, cabeçalhos de segurança, CSRF mitigado (SameSite=Strict + exigência de JSON/multipart), segregação de registros por dono, honeypot no formulário, IP armazenado apenas como hash com sal, exclusão de conta com anonimização dos registros de auditoria, logs JSON estruturados com request-id, `SECRET_KEY` padrão recusada em produção.

## Expansão para outras modalidades

1. Validar regras e preços em fonte oficial e registrar `LotteryRules(validated=True)` com `PriceTable`.
2. Universos com até 32 dezenas usam a enumeração por bitmask; acima disso (Lotomania, 100 dezenas) trocar para `uint128`/conjuntos e cálculos analíticos onde a enumeração for inviável (C(60,6) = 50 milhões para a Mega-Sena ainda é viável em bitmask de 64 bits).
3. Super Sete (colunas) e Timemania/Dia de Sorte (time/mês) precisam de modelos de sorteio próprios.
