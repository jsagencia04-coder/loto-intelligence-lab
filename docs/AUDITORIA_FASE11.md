# Fase 11: LOTO SCIENCE ENGINE (relatório)

Data: 01/12/2026. Commits: `d81e58e` (backend), `3577eee` (frontend), `0ee085e` (correção do nginx, versão implantada). Versão anterior em produção: `58b7a75`. Ambiente: VPS 216.22.17.86, porta 8480.

Legenda: **APROVADO** (verificado com evidência), **PENDENTE** (depende de ação ou evento futuro), **NÃO VERIFICADO** (sem evidência suficiente), **REPROVADO**.

## 1. Correções operacionais

| Item | Status | Evidência |
|---|---|---|
| Agenda conforme o calendário CAIXA de 19/07/2026 | APROVADO | De segunda a sexta, consultas a cada 10 min das 20h às 23h59 (sorteio às 21h). Aos domingos, a cada 10 min das 10h às 14h (sorteio às 11h). Aos sábados, consulta de hora em hora. Exceções configuráveis. Coberto por testes. A confirmação do calendário veio da imprensa (Correio 24 Horas, UAI, O Povo, Money Times); a página oficial da CAIXA não pôde ser aberta nesta sessão. |
| Licença da fonte independente | NÃO VERIFICADO | O README de guto-alves/loterias-api exibe selo MIT e descreve a API como gratuita, no Heroku, mantida por doações. O texto do LICENSE não foi lido. Mesmo que seja MIT, a licença cobre o código, não o serviço hospedado nem os dados, que vêm da CAIXA, e o fornecedor não publica termos de uso comercial. Para uso comercial: validar com o arquivo oficial da CAIXA ou hospedar o coletor por conta própria, e fazer revisão jurídica. |
| Captura incremental do próximo concurso | **PENDENTE (não observada)** | O concurso 3843 ainda não havia sido sorteado durante a implantação; o último na base é o 3842. Não é declarada concluída. |
| Backup verificável | APROVADO | Arquivo `loto-pre-fase11-20261201-160015.dump` (624 KB), restaurado numa base temporária: 3.842 concursos, igual à produção. |
| Permissões dos backups | APROVADO | Pasta `backups` 700 e dumps 600 (antes: 755/644). O backup diário já existia em `/etc/cron.d/loto`. |
| SSH | **PENDENTE (decisão do proprietário)** | `PermitRootLogin yes` e `PasswordAuthentication yes`. O servidor é compartilhado com outros sistemas, então nada foi alterado sem autorização. A senha root foi exposta no chat e precisa ser trocada. |
| HTTPS e domínio | **PENDENTE (bloqueio externo)** | Não há domínio. O sistema segue em HTTP pela porta 8480. |
| PostgreSQL e backend | APROVADO | Escutam apenas em 127.0.0.1 (5432 e 8000). |

## 2 a 8. Motores científicos

Todos comparam contra o modelo nulo exato: 15 de 25 dezenas sem reposição, concursos independentes, P(dezena) = 0,6, P(par) = 0,35, P(trinca) ≈ 0,1978.

| Motor | Status | Implementação |
|---|---|---|
| Registro de experimentos | APROVADO | Cada experimento tem identificador, hipótese, H₀, método, amostra, período, parâmetros, seed, versão do algoritmo, resultado, IC, tamanho de efeito, correção, limitações e classificação. Cadeia SHA-256 append-only, protegida no ORM e por gatilho no banco. Em produção: 19 experimentos, cadeia válida. |
| STATISTICAL DNA | APROVADO | 26 características (soma, média, mediana, variância, desvio, pares/ímpares, primos, múltiplos, sequências, amplitude, faixas, linhas e colunas, distâncias, entropias, repetições, frequência anterior sem vazamento). Percentis contra as distribuições exatas. Comparação de concursos e de períodos, com BH e sem características redundantes. |
| PATTERN INTELLIGENCE | APROVADO | Coocorrência 25×25 (nulo uniforme e nulo ajustado pelas marginais), trincas (2.300), intervalos (Geométrica 0,6), autocorrelação e Ljung–Box, persistência (Fisher), janelas, mudança de distribuição por permutação. Os padrões sem significância também são mostrados. |
| HYPOTHESIS ENGINE | APROVADO | 7 modelos testáveis. Hipóteses exploratórias e pré-registradas, com descoberta e confirmação em janelas disjuntas e posteriores, e confirmação prospectiva. A especificação fica congelada (hash e gatilho). Correção na família do autor (Bonferroni e BH). Comparação com dados sintéticos. Execução idempotente, e os resultados negativos são registrados. |
| SCIENTIFIC ARENA | APROVADO | Modelos: uniforme, teórico, frequência, janela, Markov e regressão logística (justificada por uma hipótese explícita). Validação walk-forward, escolha de hiperparâmetros só na validação, teste independente, controle de vazamento (há teste), Holm e bootstrap em blocos. |
| EVIDENCE SCORE | APROVADO | 9 critérios com pesos públicos somando 100 e 5 classes com regras ordenadas. Mede qualidade da evidência, não chance de ganhar. |
| RANDOMNESS MONITOR | APROVADO | 9 testes, 200 simulações de referência, calibração de falsos positivos por teste e da bateria, janelas móveis. Anomalias aparecem como sinal para investigação, nunca como fraude. |

### Resultados com os dados reais

São 3.842 concursos, todos de **fonte independente**, ainda não validados pela CAIXA.

- **Uniformidade:** χ² corrigido de 56,2 com 24 graus de liberdade, p = 0,0002 e p ajustado (BH) de 0,002. Na primeira metade do histórico p = 0,30; na segunda, p = 0,002. É um **sinal que exige investigação adicional**; não indica fraude e não é previsão. As dezenas mais frequentes são 20, 25, 10, 11 e 13 (frequências entre 0,573 e 0,623).
- **Pares:** 7 de 300 são significativos contra o nulo uniforme, mas **0** depois de ajustar pelas marginais. Os "pares fortes" são reflexo da frequência das dezenas, não associação entre elas.
- **Mudança de distribuição:** p ≈ 0,02 a 0,06, conforme o número de permutações. Exploratório.
- **Persistência e autocorrelação:** nenhum sinal depois da correção.
- **Hipótese de exemplo (múltiplos de 5):** descoberta nos concursos 1 a 1921 não significativa (p = 0,24); confirmação nos 1922 a 3842 com p < 0,001. Classificação: **inconclusiva**, e não replicada, porque a descoberta não sustentou a hipótese.
- **Arena:** no teste independente (concursos 3134 a 3842, 709 concursos), **nenhum modelo superou o uniforme** depois da correção de Holm. Isso vale para frequência, janela, Markov e regressão logística. Verificação de sanidade: o modelo teórico é idêntico ao uniforme.

## 9 a 12. Integrações

| Item | Status |
|---|---|
| LOTO AI ANALYST | APROVADO. 9 ferramentas novas (DNA, comparação de concursos e de períodos, experimentos, detalhe, critérios, monitor, arena, relatório). Elas expõem só experimentos públicos e há teste executando cada uma. Sem chave de API, o assistente continua indisponível. |
| Science Lab | APROVADO. 10 áreas, com mapa de calor 25×25, gráficos com fonte, amostra e limitações, e filtros por período, tipo, classificação, etapa e resultado. Validado visualmente em desktop (1440 px) e mobile (390 px) sobre a cópia real, sem erros de JavaScript. |
| Worker científico | APROVADO. Contêiner separado (`science`) limitado a 1 CPU e 2 GB, com nice 10 e RLIMIT_AS de 1.536 MB (há teste). Fila no PostgreSQL com SKIP LOCKED, prioridade, deduplicação, checkpoints, retomada (há teste), cache por versão dos dados e histórico de processamento. O pipeline enfileira a atualização após cada concurso novo. |
| Relatórios | APROVADO. PDF (reportlab, com gráfico) e CSV, com objetivo, metodologia, fontes separadas (oficial, independente ou simulada), amostra, resultados, IC, limitações, conclusões, versão e data. |
| Landing "CONHEÇA O LOTO SCIENCE ENGINE" | **PENDENTE.** Fica para a reconstrução da landing na Fase 12, com capturas reais. |

## Desempenho e recursos (produção)

| Tarefa | Duração | CPU | Pico de memória |
|---|---|---|---|
| dna_period | 0,26 s | < 1 s | 151 MB |
| patterns | 1,7 s | 2 s | 154 MB |
| randomness (200 simulações) | 25,0 s | 25 s | 154 MB |
| arena (6 modelos, walk-forward) | 31,7 s | 31 s | 185 MB |
| calibration (7 modelos × 1.000) | 17,5 s | 17 s | 185 MB |

Em repouso o worker científico usa 112 MB. A API faz cálculos leves sob demanda (DNA, padrões filtrados), com no máximo 2 simultâneos (excedentes recebem 429) e limite de taxa. As distribuições teóricas são pré-calculadas na imagem, então a primeira chamada não paga os 2,8 s de enumeração.

## Testes

- **159 aprovados, 0 reprovados:** os 136 anteriores e 23 novos. Os novos cobrem DNA, coocorrência, distribuições teóricas, independência, correções múltiplas, Evidence Score, calibração, vazamento temporal, reprodutibilidade, worker, controle de recursos, relatórios e isolamento de usuários.
- Um teste antigo foi ampliado para exercitar as 9 ferramentas novas da IA.
- TypeScript e build sem erros. `pip-audit` sem vulnerabilidades (reportlab 5.0.1 adicionado).

### Calibração estatística (critérios definidos antes da execução)

- **Protocolo v1** (200 repetições, IC 95% sem ajuste): **REPROVADO** em `number_frequency` (9,0%, IC de 5,8% a 13,8%).
  - Investigação: a taxa exata teórica do teste binomial é 4,89%. Uma replicação independente com 3.000 repetições em três dezenas deu 5,1%, 5,0% e 5,2%.
  - Conclusão: a reprovação veio da variação amostral e da multiplicidade de 7 modelos.
  - O registro v1 continua no histórico imutável.
- **Protocolo v2** (definido antes de rodar: 1.000 repetições, IC de Wilson com Bonferroni para 7 modelos): **APROVADO**. Taxas entre 4,3% e 6,6%; exatas de 4,89% e 4,67%.

## Migração, backup e implantação

- **Migração 0005:** só tabelas novas (`science_hypotheses`, `science_experiments`, `science_tasks`, `science_cache`), gatilhos de imutabilidade e índice parcial de deduplicação. Ciclo upgrade → downgrade → upgrade testado na cópia real.
- **Dados preservados:** 3.842 concursos, 3 usuários e 1 registro de auditoria, com cadeia válida.
- **Incidentes na implantação, ambos sem perda de dados:**
  1. O rollback automático disparou por um falso alarme: a página inicial foi testada antes do frontend subir.
  2. Um 502 real: o nginx resolvia os serviços só ao iniciar, e o contêiner novo pegou o IP antigo do frontend. Corrigido com o resolvedor DNS do Docker (`resolver 127.0.0.11`) e reinício do nginx.

  Nos dois casos o rollback restaurou a versão anterior com health ok. A terceira tentativa parou antes de trocar os contêineres por erro no pré-teste do nginx. A quarta foi concluída: todas as páginas 200, migração 0005 e worker processando.
- **Ressalva:** o pré-teste do nginx lê `NGINX_CONF` relativo e pode ter validado um arquivo vazio. A validação efetiva foram as páginas reais respondendo 200. Será corrigido.

## Pendências

1. Observar a captura real do concurso 3843 (hoje, depois das 21h).
2. Importar o arquivo oficial da CAIXA para validar os 3.842 concursos. Hoje todos os resultados científicos usam fonte independente.
3. Licença e termos comerciais da fonte independente: NÃO VERIFICADO; requer revisão jurídica.
4. SSH, troca da senha root, domínio e HTTPS, e dados jurídicos.
5. Seção do Science Engine na landing (vai para a Fase 12).
