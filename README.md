# LOTO INTELLIGENCE LAB

**Inteligência estatística aplicada às loterias. Menos palpites. Mais método.**

Laboratório para importar resultados oficiais, analisar o histórico, calcular probabilidades exatas, testar hipóteses com validação temporal, simular, fazer backtesting e pré-registrar estratégias de forma auditável. Começa pela Lotofácil; as outras modalidades estão previstas na arquitetura e ficam bloqueadas até que suas regras sejam validadas.

> Princípio: nenhuma coincidência histórica é apresentada como previsão, nenhum ganho é prometido e nenhum dado é inventado.

## Estrutura

```
backend/            FastAPI + SQLAlchemy + Alembic (Python 3.13)
  app/engine/       probabilidade, características, estatística, hipóteses, gerador, Monte Carlo, backtest, auditoria
  app/ingestion/    importador CAIXA + CSV, integridade, rotina de atualização
  app/ai/           camada de IA independente de provedor + LOTO AI ANALYST (tool calling)
  app/lotteries/    regras e tabelas de preço versionadas
  alembic/          migrações (inclui gatilhos de imutabilidade)
  tests/            81 testes (motor + integração com PostgreSQL real), cobertura 90%
  scripts/          start.sh, bootstrap, scheduler, calibrate.py (calibração estatística)
frontend/           Next.js 16 (App Router) + React 19 + TypeScript + Tailwind 4 + Recharts
  app/              landing (/), páginas institucionais, laboratório (/lab/*)
infra/nginx/        proxy reverso com TLS
docs/               arquitetura, metodologia da API, implantação em VPS
docker-compose.yml  db, backend, scheduler, frontend, nginx (perfil production)
```

## Rodar localmente

Requisitos: Python 3.13, Node 22, PostgreSQL 16 (ou Docker).

```bash
# banco
docker compose up -d db            # ou um Postgres local com usuário/banco "loto"

# backend
cd backend
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://loto:SENHA@localhost:5432/loto SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(32))")
export ADMIN_EMAIL=voce@exemplo.com ADMIN_PASSWORD='uma-senha-longa-aqui'
sh scripts/start.sh                # migra, cria admin, sobe em :8000  (docs: /api/docs)

# frontend
cd ../frontend
npm install
npm run dev                        # :3000, /api é encaminhado para :8000
```

Carregar dados oficiais: entre como admin em `/lab/integridade` e use **Sincronizar agora** (API da CAIXA) ou **Importação manual (CSV)**. Sem dados, o dashboard mostra que a base está vazia em vez de números fictícios.

## Testes

```bash
cd backend
createdb loto_test   # banco isolado; os testes recriam o schema
TEST_DATABASE_URL=postgresql+psycopg://loto:SENHA@localhost:5432/loto_test python -m pytest -q
cd ../frontend && npm run typecheck && npm run build
```

Cobertura: probabilidades exatas (frações), custos, cobertura de carteiras, distribuições teóricas, **calibração do qui-quadrado corrigido (≈5% sob H0)**, gerador (filtros, orçamento, CP-SAT), Monte Carlo vs. exato, laboratório de hipóteses (detecta viés real, não confirma ruído), backtest sem vazamento e com **taxa de falso positivo controlada**, importação (falha da fonte, duplicados, conflitos, CSV estrito), auditoria (imutabilidade no banco, detecção de adulteração, segregação por usuário), leads/LGPD, autenticação, exclusão de conta, laço de ferramentas da IA e formato da API Anthropic.

## Variáveis de ambiente

Veja `.env.example`. Segredos (`SECRET_KEY`, `ANTHROPIC_API_KEY`, senhas) ficam apenas no servidor; nenhuma chave vai para o navegador.

## Dependências externas pendentes

| Item | Estado |
|---|---|
| API da CAIXA | Integração implementada e testada com respostas simuladas no formato oficial. A rede de desenvolvimento não alcança o portal; validar em produção na primeira sincronização. |
| Anthropic API | Integração pronta; sem `ANTHROPIC_API_KEY`, o assistente responde 503 (nunca simula respostas). |
| Regras da Lotofácil | Tabela versionada (regular, final zero, Independência 2026) com preço desde 09/07/2025 (concurso 3439) e prêmios fixos. Percentuais de distribuição vêm de fontes secundárias: confirmar no regulamento oficial. |
| Textos legais | Privacidade e termos são modelos técnicos; precisam de razão social, CNPJ, DPO e revisão jurídica. |

Auditoria da Fase 9: [docs/AUDITORIA_FASE9.md](docs/AUDITORIA_FASE9.md) · verificação no servidor: `bash scripts/verify_production.sh`.

Implantação: [docs/DEPLOY_VPS.md](docs/DEPLOY_VPS.md). Arquitetura e decisões: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
