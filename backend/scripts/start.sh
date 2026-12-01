#!/bin/sh
set -e
alembic upgrade head
python -m scripts.bootstrap_admin
python -m scripts.seed_commercial
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${WEB_CONCURRENCY:-2}" --proxy-headers --forwarded-allow-ips="*"
