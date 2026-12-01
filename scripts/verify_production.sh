#!/usr/bin/env bash
# Verificação de produção — Fase 9 (seções 3, 4 e 6 do roteiro de auditoria).
# Execute NO SERVIDOR, na raiz do projeto, com o .env preenchido:
#   bash scripts/verify_production.sh
# Gera evidence/producao-AAAAMMDD-HHMM/ com a saída real de cada etapa e um resumo.
# Nada é simulado: cada etapa registra exatamente o que o comando retornou.
set -u
cd "$(dirname "$0")/.."
OUT="evidence/producao-$(date +%Y%m%d-%H%M)"
mkdir -p "$OUT"
SUMMARY="$OUT/RESUMO.md"
: > "$SUMMARY"
# shellcheck disable=SC1091
set -a; [ -f .env ] && . ./.env; set +a
DOMAIN="${DOMAIN:-localhost}"
SCHEME=https; [ "${NGINX_CONF:-}" = "nginx.http.conf" ] && SCHEME=http
BASE="${PUBLIC_BASE_URL:-${SCHEME}://${DOMAIN}}"
ADMIN_EMAIL="${ADMIN_EMAIL:-}"; ADMIN_PASSWORD="${ADMIN_PASSWORD:-}"

step() { # step "nome" comando...
  local name="$1"; shift
  local f="$OUT/$(echo "$name" | tr ' /' '__').log"
  echo "== $name"; echo "\$ $*" > "$f"
  if "$@" >> "$f" 2>&1; then echo "- [x] $name — OK ($f)" >> "$SUMMARY"; echo "   OK"
  else echo "- [ ] $name — FALHOU (código $?) ($f)" >> "$SUMMARY"; echo "   FALHOU (ver $f)"; fi
}

echo "# Evidências de produção — $(date -Is) — host $(hostname)" >> "$SUMMARY"
echo "Commit: $(git rev-parse HEAD 2>/dev/null || cat .release 2>/dev/null)" >> "$SUMMARY"
echo "URL verificada: $BASE" >> "$SUMMARY"

# ---- 4. Docker ----
step "docker compose config" docker compose --profile production config -q
step "docker compose build"  docker compose --profile production build
step "docker compose up"     docker compose --profile production up -d
echo "Aguardando health checks (até 3 min)..."
for _ in $(seq 1 36); do
  unhealthy=$(docker compose --profile production ps --format '{{.Service}} {{.Health}}' | grep -Evc ' healthy$|^scheduler |^db healthy|^nginx ' || true)
  [ "$unhealthy" = "0" ] && break; sleep 5
done
step "containers e health" docker compose --profile production ps
step "logs backend" docker compose logs --tail 200 backend
step "conexao postgresql" docker compose exec -T db psql -U loto -d loto -c "select version();"
step "migracoes aplicadas" docker compose exec -T backend alembic current
step "tabela de regras" docker compose exec -T db psql -U loto -d loto -c "select version, contest_type, valid_from, from_contest, price_per_combination, fixed_prizes from rule_versions order by id;"
step "API health (HTTPS)" curl -fsS "$BASE/api/health"
step "frontend (HTTPS)" sh -c "curl -fsS -o /dev/null -w '%{http_code} %{ssl_verify_result}\n' '$BASE/'"
[ "$SCHEME" = https ] && step "redirecionamento HTTP->HTTPS" sh -c "curl -sS -o /dev/null -w '%{http_code} %{redirect_url}\n' 'http://$DOMAIN/' | grep -E '^301 https://'"
[ "$SCHEME" = https ] && step "certificado TLS" sh -c "echo | openssl s_client -servername '$DOMAIN' -connect '$DOMAIN:443' 2>/dev/null | openssl x509 -noout -subject -issuer -dates"

# ---- 3. Sincronização real com a CAIXA ----
if [ -n "$ADMIN_EMAIL" ] && [ -n "$ADMIN_PASSWORD" ]; then
  JAR="$OUT/.cookies"
  step "login admin" sh -c "curl -fsS -c '$JAR' -H 'content-type: application/json' -d '{\"email\":\"$ADMIN_EMAIL\",\"password\":\"$ADMIN_PASSWORD\"}' '$BASE/api/auth/login' >/dev/null"
  step "resposta bruta CAIXA (último concurso)" docker compose exec -T backend python -c "
import json, httpx
from app.config import get_settings
r = httpx.get(get_settings().caixa_api_base + '/lotofacil', timeout=30, headers={'Accept':'application/json'})
print('HTTP', r.status_code, r.headers.get('content-type'))
d = r.json(); print(json.dumps({k: d.get(k) for k in ('numero','dataApuracao','listaDezenas','dezenasSorteadasOrdemSorteio','tipoJogo','indicadorConcursoEspecial')}, ensure_ascii=False))
print('chaves:', sorted(d.keys()))"
  for i in 1 2 3 4 5 6 7 8 9 10; do   # até 10 x 200 concursos por execução
    step "sincronizacao CAIXA lote $i" sh -c "curl -fsS -b '$JAR' -X POST -H 'content-type: application/json' -d '{}' '$BASE/api/ingestion/lotofacil/sync?max_fetch=200' | tee '$OUT/sync_$i.json'"
    grep -q '"status":"failed"' "$OUT/sync_$i.json" 2>/dev/null && break
    grep -q 'pendentes' "$OUT/sync_$i.json" 2>/dev/null || break
  done
  step "integridade apos sincronizacao" sh -c "curl -fsS '$BASE/api/integrity/lotofacil' | tee '$OUT/integridade.json'"
  step "reexecucao (duplicidade)" sh -c "curl -fsS -b '$JAR' -X POST -H 'content-type: application/json' -d '{}' '$BASE/api/ingestion/lotofacil/sync?max_fetch=1' | tee '$OUT/sync_dup.json' | grep -q '\"inserted\":0'"
  step "conflitos pendentes" sh -c "curl -fsS -b '$JAR' '$BASE/api/ingestion/lotofacil/revisions'"
  step "ultimos concursos" sh -c "curl -fsS '$BASE/api/draws/lotofacil?limit=5'"
  step "auditoria verificavel" sh -c "curl -fsS '$BASE/api/audit/verify' | grep -q '\"valid\":true'"
  rm -f "$JAR"
else
  echo "- [ ] Sincronização CAIXA — NÃO EXECUTADA (ADMIN_EMAIL/ADMIN_PASSWORD ausentes no .env)" >> "$SUMMARY"
fi

# ---- 6. Anthropic ----
if [ -n "${ANTHROPIC_API_KEY:-}" ]; then
  step "chave Anthropic nao exposta no frontend" sh -c "! docker compose exec -T frontend sh -c 'grep -rl \"sk-ant-\" /app 2>/dev/null' | grep -q ."
  echo "Teste do assistente: entre em $BASE/lab/analista e pergunte 'Analise os últimos 100 concursos'." >> "$SUMMARY"
  echo "Confirme na resposta: selos de ferramentas (ƒ statistical_analysis), grounded=true e campo usage nos logs:" >> "$SUMMARY"
  echo '  docker compose logs backend | grep "ai chat"' >> "$SUMMARY"
else
  echo "- [ ] Anthropic — NÃO VERIFICADA (ANTHROPIC_API_KEY ausente; assistente responde 503 por design)" >> "$SUMMARY"
fi

# ---- Backup ----
step "backup pg_dump" bash scripts/backup.sh
LAST_DUMP=$(ls -t backups/*.dump 2>/dev/null | head -1)
step "backup legivel (pg_restore -l)" sh -c "docker compose exec -T db pg_restore -l < '$LAST_DUMP' | grep -c 'TABLE DATA'"

echo; cat "$SUMMARY"
echo; echo "Evidências em $OUT — anexe esta pasta ao relatório da Fase 9."
