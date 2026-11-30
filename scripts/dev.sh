#!/bin/sh
# Desenvolvimento local: Postgres via Docker, backend e frontend com hot-reload.
set -e
cd "$(dirname "$0")/.."
docker compose up -d db
(cd backend && pip install -r requirements.txt && DATABASE_URL=postgresql+psycopg://loto:${POSTGRES_PASSWORD:-loto}@localhost:5432/loto alembic upgrade head)
(cd backend && DATABASE_URL=postgresql+psycopg://loto:${POSTGRES_PASSWORD:-loto}@localhost:5432/loto uvicorn app.main:app --reload --port 8000) &
(cd frontend && npm install && npm run dev)
