# Fase 10: Automação operacional, sincronização e conferência (relatório)

Data: 01/12/2026 · Versão implantada: `58b7a75` · Ambiente: VPS 216.22.17.86, porta 8480

Legenda: **APROVADO** (verificado com evidência), **PENDENTE** (depende de ação ou evento futuro), **NÃO VERIFICADO** (sem evidência suficiente).

## 1. Fonte independente: loteriascaixa-api

Testes reais feitos da VPS (host) e de dentro do contêiner `backend` em 01/12/2026 às 17:00 UTC.

| Verificação | Resultado | Status |
|---|---|---|
| Disponibilidade HTTP | 200 em `/latest`, `/1`, `/3841` e `/3842` e no histórico completo; host e contêiner | APROVADO |
| Certificado TLS | `CN=*.herokuapp.com`, emissor Amazon RSA 2048 M01, válido até 11/05/2027, verificação OK | APROVADO |
| Tempo de resposta | 46 a 73 ms no host; 65 a 167 ms no contêiner; histórico completo (5,2 MB) em 73 ms | APROVADO |
| Estrutura JSON | `concurso`, `data`, `dezenas`, `dezenasOrdemSorteio`, `premiacoes[]` (faixa, ganhadores, valor), `local` e outros | APROVADO |
| Limites de requisição | Nenhum cabeçalho de limite; 10 requisições seguidas retornaram 200. O fornecedor não documenta limites. | NÃO VERIFICADO (sem limite documentado) |
| Licença e condições | O README mostra selo MIT e diz que a API é gratuita e mantida por doações. O texto da licença não foi lido e não há garantia de funcionamento. | NÃO VERIFICADO |
| Histórico completo | Uma única chamada devolveu 3.842 concursos (1 a 3842), todos distintos e sem lacunas | APROVADO |
| Atualização | Último concurso 3842 (30/11/2026), o mesmo do arquivo oficial da CAIXA visto em 01/12/2026 | APROVADO |
| Consistência das dezenas | 0 concursos com dezenas inválidas; validação individual sem rejeições | APROVADO |
| Ordem original do sorteio | Presente em todos os 3.842 concursos e conferida contra as dezenas | APROVADO |
| Datas | Presentes, convertidas e validadas | APROVADO |
| Premiações e ganhadores | Presentes em todos os concursos (faixas 11 a 15) | APROVADO |
| Comparação integral com a CAIXA | Depende da importação do arquivo oficial | **PENDENTE** |

A disponibilidade pública não garante funcionamento permanente. O projeto informa que coleta os dados do portal da CAIXA. Por isso a fonte não conta como confirmação independente da CAIXA, e uma segunda API com a mesma origem também não contaria (há teste que garante isso).

## 2. Importação inicial completa (em produção)

| Item | Valor |
|---|---|
| Quantidade esperada (último concurso da fonte) | 3.842 |
| Quantidade importada | 3.842 (job #1, modo histórico completo, lotes de 500 com checkpoint) |
| Concursos ausentes | 0 |
| Conflitos | 0 |
| Rejeições | 0 |
| Declaração do sistema | "Histórico completo de 1 a 3842, sem lacunas." |

Status: **APROVADO** quanto à completude em relação à fonte. Os dados continuam classificados como FONTE INDEPENDENTE e ainda não foram validados oficialmente.

O que foi implementado:
- lotes com checkpoint gravado na mesma transação do lote;
- retomada após interrupção ou reinicialização;
- uma consulta de histórico completo, com fallback sequencial (uma consulta por vez, com pausa) se o histórico completo estiver indisponível;
- validação individual de cada concurso;
- relatório de lacunas e rejeições;
- importação idempotente;
- barra de progresso na Central operacional.

## 3. Classificação das fontes

Estados: OFICIAL VALIDADO, FONTE INDEPENDENTE, AGUARDANDO VALIDAÇÃO, DIVERGÊNCIA IDENTIFICADA e REJEITADO. Itens rejeitados não entram na base e ficam no relatório do job. **APROVADO.**

Na importação do arquivo oficial:
- o sistema compara concurso, data e dezenas;
- quando disponíveis, compara também a ordem do sorteio e as premiações e registra as diferenças;
- concursos iguais passam a OFICIAL VALIDADO, mas a `source` original continua `independente:loteriascaixa-api`;
- concursos diferentes viram DIVERGÊNCIA, sem sobrescrever o dado atual.

Em produção hoje: 3.842 concursos FONTE INDEPENDENTE e 0 OFICIAL VALIDADO.

## 4. Agendador

Worker próprio (`app/ops/worker.py`), independente do frontend e do navegador, no fuso America/Sao_Paulo.

| Item | Status |
|---|---|
| Sincronização na inicialização | APROVADO (rodadas "inicialização" com status ok em produção) |
| Bloqueio de execuções concorrentes | APROVADO (bloqueio consultivo no PostgreSQL; teste) |
| Retry, backoff, Retry-After e timeout | APROVADO (testes) |
| Circuit breaker | APROVADO: abre após 5 falhas seguidas e fica aberto 30 min (teste) |
| Recuperação após reinicialização | APROVADO (teste; jobs interrompidos são retomados) |
| Logs estruturados e monitoramento da última execução | APROVADO (JSON; estado em `system_state`) |
| Horários configuráveis (especiais, feriados) | APROVADO (editáveis na Central operacional) |
| Primeira captura automática de um concurso novo em produção | **PENDENTE**: o concurso 3843 deve ser sorteado em 01/12/2026 à noite; o worker consulta a cada 10 min a partir das 20h |

**Desvio da especificação:** a janela de 10 minutos das 20h às 23h59 inclui o **sábado**, porque a Lotofácil é sorteada de segunda a sábado. A especificação pedia de segunda a sexta. A agenda pode ser alterada no painel.

## 5 a 8. Resultados, Meus Jogos, conferência e notificações

| Módulo | Status |
|---|---|
| RESULTADOS | APROVADO. Mostra o último concurso, data, dezenas, ordem do sorteio, premiação e ganhadores, fonte, status e horário da última atualização. Tem histórico paginado, filtros por concurso, período e status, busca por número e exportação CSV. Dados ausentes aparecem como "não disponível". |
| MEUS JOGOS | APROVADO. Cada registro tem ID, dono, concurso, dezenas (15 a 20), data de criação, método, estratégia vinculada, versão e tipo (simulação ou aposta informada). O registro original é imutável (ORM e gatilho no banco) e não pode ser excluído depois do sorteio. |
| Conferência automática | APROVADO (testes). Calcula acertos, dezenas coincidentes e não coincidentes, melhor resultado e distribuição. Para mais de 15 dezenas, mostra as combinações premiadas por faixa pela fórmula existente. É preliminar quando a fonte é independente. Há reprocessamento auditável (a conferência anterior fica marcada como substituída) e não há duplicidade. As estimativas são marcadas como ESTIMATIVA e nunca aparecem como prêmio recebido. |
| Notificações | APROVADO. Sino com contador, histórico, marcar como lida e marcar todas, link, preferências e 6 categorias. Deduplicação no banco. A origem independente é informada. Os textos não incentivam apostas (há teste). Uma carga histórica gera um único aviso de "histórico atualizado", e não milhares de avisos. |
| Fluxo com usuários reais em produção | **NÃO VERIFICADO**: não há registros em Meus Jogos ainda (0). |

## 9. Atualização do laboratório

- O cache de estatísticas é invalidado quando muda o último concurso ou a quantidade de concursos.
- O LOTO AI ANALYST consulta a base ao vivo e passou a informar o status de validação.
- Estratégias pré-registradas são avaliadas sem alteração: o único registro de auditoria de produção recebeu seu resultado e a cadeia de auditoria continua válida.
- A separação entre treino, teste e validação não foi alterada.
- A Visão geral deixou de rotular a base como "dados oficiais" quando há fontes não oficiais.

Status: **APROVADO.**

## 10. Central operacional (admin)

Mostra:
- estado das fontes;
- último concurso disponível e último oficial validado;
- total de concursos, faltantes e divergências;
- última e próxima sincronização;
- tempos de resposta e último erro;
- histórico de execuções e de jobs;
- status do worker (heartbeat), do PostgreSQL, do frontend e da IA.

Ações: sincronizar agora, testar conexão (independente e CAIXA), importar histórico, importar arquivo oficial, validar integridade, reprocessar conferências, pausar e retomar, e editar a agenda. Todas exigem administrador (há teste).

Status do Docker: o backend não recebe o socket do Docker, por segurança. O estado dos serviços é inferido pelas verificações acima.

Status: **APROVADO**, com essa ressalva.

## 11. Segurança e integridade

- Backup antes de cada migração: `loto-pre-fase10-20261201-142019.dump` (antes da migração 0004), legível com `pg_restore -l`.
- Transações por lote, restrições de unicidade e bloqueio de tarefas simultâneas.
- Isolamento por usuário (testes: outro usuário recebe 404).
- Proteção contra sobrescrita e validação de arquivos.
- Nenhum token ou chave exposto.
- Fixtures de teste só em modalidades isoladas, nunca na base de produção.
- `pip-audit` sem vulnerabilidades.

Status: **APROVADO.**

Dados preservados na produção: usuários, registro de auditoria, logs de importação e cadeia de auditoria válida.

## 12. Testes

- Total: 136 testes passando, sem acesso à internet: os 114 anteriores e 22 novos da Fase 10.
- A especificação citava "60 testes existentes", mas a base já tinha 114, e todos foram preservados.
- Um teste antigo afirmava que uma base com 320 concursos de CSV manual era "dados oficiais". A afirmação foi corrigida para a classificação real.
- O texto da especificação chegou cortado no item 12, então a lista completa de testes pedida não foi recebida.

## Pendências

1. **Validação oficial:** importar o arquivo oficial da CAIXA (Integridade → IMPORTAR ARQUIVO OFICIAL). Ele valida os 3.842 concursos e mostra as divergências, se houver.
2. **Primeira captura automática real** (concurso 3843): confirmar na Central operacional ou em Resultados depois do sorteio de hoje.
3. **API oficial da CAIXA:** continua bloqueada (HTTP 403 pela Azion) e está suspensa automaticamente.
4. Itens anteriores:
   - trocar a senha root;
   - configurar `ANTHROPIC_API_KEY`;
   - configurar domínio e HTTPS;
   - preencher os dados jurídicos.
