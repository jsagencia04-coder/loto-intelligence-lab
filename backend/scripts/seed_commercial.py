"""Garante catálogo de planos/funcionalidades e rascunhos dos documentos legais (idempotente)."""
from app.billing import service as billing
from app.db import SessionLocal
from app.legal import docs as legal

if __name__ == "__main__":
    with SessionLocal() as db:
        print("catalog", billing.seed_catalog(db))
        print("legal", legal.seed(db))
