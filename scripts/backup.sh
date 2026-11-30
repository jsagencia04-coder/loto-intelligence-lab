#!/bin/sh
# Backup diário do PostgreSQL (agende no host: 0 3 * * * /opt/loto/scripts/backup.sh)
set -e
cd "$(dirname "$0")/.."
mkdir -p backups
docker compose exec -T db pg_dump -U loto -Fc loto > "backups/loto-$(date +%Y%m%d-%H%M).dump"
find backups -name 'loto-*.dump' -mtime +14 -delete
