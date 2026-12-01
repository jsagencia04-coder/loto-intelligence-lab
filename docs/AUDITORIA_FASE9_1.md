# Fase 9.1: Integração CAIXA (HTTP 403), relatório técnico

Data: 01/12/2026 · Versão implantada: `d252afc` · Ambiente: VPS 216.22.17.86, porta 8480

## 1. Situação final

| Item | Status |
|---|---|
| Integração automática com a API interna da CAIXA | **REPROVADO: continua bloqueada (HTTP 403).** Não foi declarada corrigida. |
| Sistema operando sem depender da API (arquivo oficial) | APROVADO: implementado, testado e implantado |
| Classificação de erros, suspensão após 403, sem tentativas em excesso | APROVADO |
| Proveniência, divergências sem sobrescrita, idempotência | APROVADO |
| Painel de integridade (TESTAR CONEXÃO, IMPORTAR ARQUIVO OFICIAL, VALIDAR HISTÓRICO) | APROVADO: em produção (`/lab/integridade` retorna 200) |
| Backup antes da migração | APROVADO: `backups/loto-pre-fase91-20261201-102954.dump`, legível com `pg_restore -l` (10 tabelas) |
| Base histórica carregada em produção | **PENDENTE: 0 concursos.** É preciso importar o arquivo oficial (seção 5). |

## 2. Causa do 403 (comprovada, não presumida)

- A resposta vem do WAF/CDN da CAIXA: cabeçalho `server: azion webserver`, título `Azion - Default error page`.
- A recusa chega em cerca de 20 a 340 ms, antes de qualquer processamento da aplicação.
- O bloqueio é igual a partir do sistema operacional da VPS e de dentro do contêiner, inclusive para a página pública do portal, não só para a API.
- O mesmo endereço responde 200 no navegador do usuário (outra rede).
- Conclusão: bloqueio por origem (IP 216.22.17.86 ou a faixa do provedor) na borda da CAIXA. Não é causado por User-Agent, DNS, TLS nem pelo código.
- Teste pós-implantação: `servicebus3.caixa.gov.br/portaldeloterias/api/lotofacil` → 403 `forbidden`, `azion webserver`, 338 ms, em 2026-12-01T13:32:58Z.
- Não foram usados contornos: sem proxy, sem rotação de IP, sem falsificação de identidade.

## 3. Correções implementadas

- **Provedores**:
  - `CaixaInternalApiProvider`: API interna, sem garantia de disponibilidade.
  - `CaixaOfficialFileProvider`: XLSX/CSV do "Download de resultados", com SHA-256 e pré-validação.
  - `ExternalProvider`: desabilitado por padrão; quando ativo, só registra observações e nunca substitui dados oficiais.
- **Política de erros**:
  - 403: suspende tentativas automáticas por 6 h (`CAIXA_403_COOLDOWN_HOURS`).
  - 429: respeita `Retry-After`, com teto de 300 s.
  - 5xx e timeout: backoff exponencial limitado a 3 tentativas.
  - DNS e TLS: diagnóstico próprio.
  - Resposta 200 com HTML ou com a modalidade errada é tratada como erro.
  - Uma falha nunca é registrada como sincronização.
- **Logs**: cada tentativa registra provedor, HTTP, tipo de erro, duração, arquivo e sha256, usuário, dry-run e diagnóstico sanitizado (sem cookies nem tokens).
- **Proveniência**: `draw_observations` guarda o que cada fonte informou por concurso. Divergências viram revisões pendentes e nunca sobrescrevem a base.
- **Importação do arquivo oficial**:
  - Primeiro faz a validação (dry-run).
  - A gravação é recusada se houver qualquer linha inválida.
  - Reimportar o mesmo arquivo não duplica dados.
- **Configuração**: a base da API foi atualizada para `servicebus3` (usada hoje pelo portal).
- **Migração 0003**: só adiciona colunas e tabelas, com valores padrão; testada com upgrade → downgrade → upgrade em uma base com dados.

## 4. Testes e preservação

- 114 testes passando, todos sem acesso à internet: 200, 403, 429, 5xx, timeout, DNS, TLS, HTML inválido, modalidade errada, suspensão e retomada, XLSX/CSV válidos e inválidos, idempotência, divergência e fonte externa.
- Algoritmos estatísticos, backtest, gerador, auditoria e regras versionadas não foram alterados.
- Build do frontend validado antes da publicação. `pip-audit` sem vulnerabilidades.
- Pós-implantação:
  - health `ok`;
  - cadeia de auditoria válida;
  - migração `0003 (head)`;
  - usuários e logs preservados (2 usuários e 4 logs antes e depois).

## 5. Pendências

1. **Importar o histórico oficial (ação do administrador):**
   - No portal da CAIXA, abrir Lotofácil → "Download de resultados" e baixar o .xlsx.
   - No sistema, abrir Integridade → IMPORTAR ARQUIVO OFICIAL, conferir a prévia e confirmar.
2. **Restabelecer a API automática:** depende da CAIXA. Caminhos legítimos:
   - pedir a liberação do IP 216.22.17.86 pelos canais da CAIXA; ou
   - hospedar o coletor em uma rede que a CAIXA não bloqueie.
3. Pendências anteriores:
   - trocar a senha root (ela foi exposta em chat);
   - configurar `ANTHROPIC_API_KEY`;
   - configurar domínio e HTTPS pelo proxy do painel;
   - preencher os dados jurídicos (razão social, CNPJ, DPO).
