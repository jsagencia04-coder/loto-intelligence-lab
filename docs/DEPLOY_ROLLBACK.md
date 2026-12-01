# Deploy e rollback — Fase 12

Script no PC: `D:\IA LOTERIAS\loto-deploy\9-fase12.bat` (envia o pacote e executa o roteiro remoto).

## Ordem
1. Backup do banco (`pg_dump -Fc`) + **teste de restauração** em banco descartável (contagem de concursos conferida).
2. Pontos de retorno: tarball do código anterior, tags `loto-rollback-*` das imagens atuais, revisão Alembic atual.
3. Extração do novo código; ajuste idempotente do `.env` (só acrescenta chaves ausentes: `ENTITLEMENTS_ENFORCED=true`, `ADMIN_MFA_REQUIRED=true`, `PAYMENT_PROVIDER=sandbox`, `BILLING_LIVE_APPROVED=false`, `PUBLIC_BASE_URL`, `SANDBOX_WEBHOOK_SECRET` aleatório).
4. Build; subida de backend (aplica a migração `0006_commercial_edition` e semeia catálogo + rascunhos legais), scheduler, science e frontend; espera de *healthy*; reinício do nginx.
5. Verificações: `/api/health`, `/api/billing/plans` (3 planos), `/api/public/metrics`, páginas `/`, `/planos`, `/assinar`, `/termos`, `/lab`, `/lab/admin`.

## Rollback automático (qualquer falha crítica)
`alembic downgrade 0005` → restaura o código anterior → retaga as imagens `loto-rollback-*` → `docker compose up -d` → reinicia o nginx. O backup do passo 1 permanece em `/opt/loto-backups/`.

## Rollback manual
```bash
cd /opt/loto && docker compose exec backend alembic downgrade 0005
tar xzf /opt/loto-codigo-<REV>.tgz -C /opt/loto
for s in backend scheduler science frontend; do docker tag loto-rollback-$s loto-$s; done
docker compose up -d && docker compose restart nginx
```
Restauração do banco, se necessário: `pg_restore --clean -d loto /opt/loto-backups/<arquivo>.dump`.
