#!/bin/sh
# Laço simples de agendamento (sem cron no contêiner). Horários em America/Sao_Paulo.
export TZ=America/Sao_Paulo
while true; do
  H=$(date +%H)
  if [ "$H" -ge 20 ] || [ "$H" = "09" ]; then
    python -m app.ingestion.service --lottery lotofacil --max-fetch 100 || echo '{"level":"ERROR","msg":"sync failed"}'
  fi
  sleep 1800
done
