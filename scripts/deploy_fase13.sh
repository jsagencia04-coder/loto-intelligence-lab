#!/usr/bin/env bash
# Implantação da Fase 13 (multimodalidades + sincronização a cada 30 min) na VPS.
#
# Uso, como root na VPS:
#   export GH_TOKEN=seu_token_github            # leitura do repositório privado
#   curl -fsSL -H "Authorization: token $GH_TOKEN" \
#     https://raw.githubusercontent.com/jsagencia04-coder/loto-intelligence-lab/fase13-multimodalidades/scripts/deploy_fase13.sh \
#     -o /root/deploy_fase13.sh && bash /root/deploy_fase13.sh
#
# Alternativa sem token: SOURCE_TARBALL=/caminho/codigo.tar.gz bash deploy_fase13.sh
#
# Passos: backup do banco (com teste de restauração) -> pontos de retorno (código, imagens, Alembic)
# -> código novo (preserva .env, backups e certificados) -> build -> migração 0007 -> verificação
# -> carga histórica das novas modalidades. Qualquer falha crítica dispara o rollback automático.
set -Eeuo pipefail

APP_DIR=${APP_DIR:-/opt/loto}
REPO=${REPO:-jsagencia04-coder/loto-intelligence-lab}
REF=${REF:-fase13-multimodalidades}
BK_DIR=${BK_DIR:-/opt/loto-backups}
TS=$(date +%Y%m%d-%H%M%S)
LOG=/root/deploy-fase13-$TS.log
exec > >(tee -a "$LOG") 2>&1

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31mERRO: %s\033[0m\n' "$*"; exit 1; }

cd "$APP_DIR" || die "pasta $APP_DIR não encontrada"
[ -f .env ] || die ".env não encontrado em $APP_DIR"
DC="docker compose --profile production"
PORT=$(grep -E '^NGINX_BIND=' .env | cut -d= -f2 | awk -F: '{print $NF}')
BASE="http://127.0.0.1:${PORT:-80}"
PREV_REV=$($DC exec -T backend alembic current 2>/dev/null | grep -oE '^[0-9]{4}' | head -1 || true)
PREV_REV=${PREV_REV:-0006}
CODE_TGZ=/opt/loto-codigo-pre-fase13-$TS.tgz
ROLLBACK_READY=0

rollback() {
  [ "$ROLLBACK_READY" = 1 ] || { echo "Falha antes dos pontos de retorno; nada foi alterado."; return; }
  say "ROLLBACK automático para a revisão $PREV_REV"
  $DC exec -T backend alembic downgrade "$PREV_REV" || true
  tar xzf "$CODE_TGZ" -C "$APP_DIR"
  for s in backend scheduler science frontend; do docker tag "loto-rollback-$s" "loto-$s" 2>/dev/null || true; done
  $DC up -d --no-build backend scheduler science frontend || $DC up -d
  $DC restart nginx || true
  echo "Rollback concluído. Backup do banco: $BK_DIR/loto-pre-fase13-$TS.dump. Log: $LOG"
}
trap 'rc=$?; [ $rc -ne 0 ] && { echo "Falha (código $rc) na linha $LINENO"; rollback; }; exit $rc' EXIT

say "1/7 Backup do banco e teste de restauração"
mkdir -p "$BK_DIR"
$DC exec -T db pg_dump -U loto -d loto -Fc > "$BK_DIR/loto-pre-fase13-$TS.dump"
[ -s "$BK_DIR/loto-pre-fase13-$TS.dump" ] || die "backup vazio"
$DC exec -T db psql -U loto -d postgres -qc "DROP DATABASE IF EXISTS loto_restore_test" >/dev/null
$DC exec -T db psql -U loto -d postgres -qc "CREATE DATABASE loto_restore_test" >/dev/null
$DC exec -T db pg_restore -U loto -d loto_restore_test --no-owner < "$BK_DIR/loto-pre-fase13-$TS.dump" >/dev/null 2>&1 || true
N_PROD=$($DC exec -T db psql -U loto -d loto -tAc "select count(*) from draws")
N_TEST=$($DC exec -T db psql -U loto -d loto_restore_test -tAc "select count(*) from draws")
N_LF=$($DC exec -T db psql -U loto -d loto -tAc "select count(*) from draws where lottery='lotofacil'")
$DC exec -T db psql -U loto -d postgres -qc "DROP DATABASE loto_restore_test" >/dev/null
echo "Concursos na produção: $N_PROD · no backup restaurado: $N_TEST"
[ "$N_PROD" = "$N_TEST" ] || die "restauração de teste não conferiu"

say "2/7 Pontos de retorno (código, imagens, Alembic $PREV_REV)"
tar czf "$CODE_TGZ" --exclude=./backups --exclude=./evidence --exclude=./infra/certbot -C "$APP_DIR" .
for s in backend scheduler science frontend; do docker tag "loto-$s" "loto-rollback-$s" 2>/dev/null || true; done
ROLLBACK_READY=1

say "3/7 Código novo ($REPO@$REF)"
TMP=$(mktemp -d)
if [ -n "${SOURCE_TARBALL:-}" ]; then
  cp "$SOURCE_TARBALL" "$TMP/src.tgz"
else
  [ -n "${GH_TOKEN:-}" ] || die "defina GH_TOKEN (token do GitHub com leitura do repositório) ou SOURCE_TARBALL"
  curl -fsSL -H "Authorization: token $GH_TOKEN" -o "$TMP/src.tgz" "https://api.github.com/repos/$REPO/tarball/$REF"
fi
mkdir "$TMP/src" && tar xzf "$TMP/src.tgz" -C "$TMP/src" --strip-components=1
[ -f "$TMP/src/backend/alembic/versions/0007_multimodalidades.py" ] || die "pacote não contém a Fase 13"
# preserva .env, backups, evidências e certificados; remove apenas arquivos de código antigos
rsync -a --delete --exclude=.env --exclude=backups/ --exclude=evidence/ --exclude=infra/certbot/ --exclude=.git/ \
  "$TMP/src/" "$APP_DIR/" 2>/dev/null || { cp -a "$TMP/src/." "$APP_DIR/"; }
rm -rf "$TMP"
# a sincronização cobre todas as modalidades (variável antiga, se existir, deixa de ser usada)
grep -q '^WORKER_LOTTERIES=' .env || echo 'WORKER_LOTTERIES=all' >> .env

say "4/7 Build das imagens"
$DC build backend frontend scheduler science

say "5/7 Subida (migração 0007 no backend) e espera de healthy"
$DC up -d backend
for i in $(seq 1 60); do
  [ "$($DC ps --format '{{.Health}}' backend)" = healthy ] && break; sleep 5
done
[ "$($DC ps --format '{{.Health}}' backend)" = healthy ] || die "backend não ficou healthy"
$DC exec -T backend alembic current | grep -q '0007' || die "migração 0007 não aplicada"
$DC up -d scheduler science frontend
for i in $(seq 1 60); do
  [ "$($DC ps --format '{{.Health}}' frontend)" = healthy ] && break; sleep 5
done
$DC restart nginx

say "6/7 Verificações"
ok=0
for i in $(seq 1 36); do  # o nginx acabou de reiniciar: espera até 3 min
  if curl -fsS "$BASE/api/health" >/dev/null 2>&1 && [ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/")" = 200 ]; then ok=1; break; fi
  sleep 5
done
[ "$ok" = 1 ] || die "/api/health falhou"
echo "health: $(curl -fsS "$BASE/api/health")"
NL=$(curl -fsS "$BASE/api/lotteries" | python3 -c 'import sys,json; print(sum(1 for x in json.load(sys.stdin) if x["validated"]))')
[ "$NL" -ge 7 ] || die "esperadas 7 modalidades, API informa $NL"
N_AFTER=$($DC exec -T db psql -U loto -d loto -tAc "select count(*) from draws where lottery='lotofacil'")
[ "$N_AFTER" -ge "$N_LF" ] || die "concursos da Lotofácil diminuíram ($N_LF -> $N_AFTER)"
for p in / /planos /lab /lab/resultados /lab/estatistica /metodologia; do
  code=$(curl -s -o /dev/null -w '%{http_code}' "$BASE$p"); echo "$p -> $code"; [ "$code" = 200 ] || die "página $p respondeu $code"
done
trap - EXIT   # a partir daqui o código novo está aprovado; falhas da carga histórica não revertem

say "7/7 Carga histórica das novas modalidades (feita pelo agendador; acompanhando até 15 min)"
for i in $(seq 1 45); do
  OUT=$($DC exec -T db psql -U loto -d loto -tAc \
    "select lottery||'='||count(*)||' (último '||max(contest)||')' from draws group by lottery order by lottery" | tr '\n' ' ')
  echo "$(date +%H:%M:%S) $OUT"
  n=$($DC exec -T db psql -U loto -d loto -tAc "select count(distinct lottery) from draws")
  [ "$n" -ge 7 ] && break
  sleep 20
done
$DC logs --tail 40 scheduler | tail -20
echo
echo "Implantação concluída. Log: $LOG · Backup: $BK_DIR/loto-pre-fase13-$TS.dump · Código anterior: $CODE_TGZ"
echo "Rollback manual: cd $APP_DIR && $DC exec backend alembic downgrade $PREV_REV && tar xzf $CODE_TGZ -C $APP_DIR && \\"
echo "  for s in backend scheduler science frontend; do docker tag loto-rollback-\$s loto-\$s; done && $DC up -d && $DC restart nginx"
