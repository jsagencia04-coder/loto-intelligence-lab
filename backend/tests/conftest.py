"""Configuração dos testes de integração (PostgreSQL real em banco isolado).

Os sorteios usados nos testes são gerados aleatoriamente (fixtures) e nunca
são gravados no banco de produção.
"""
import os

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://loto:loto@localhost:5432/loto_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["RATE_LIMIT_AUTH"] = "10000/minute"
os.environ["RATE_LIMIT_LEADS"] = "10000/minute"
os.environ["RATE_LIMIT_DEFAULT"] = "10000/minute"
os.environ["RATE_LIMIT_AI"] = "10000/minute"
os.environ["RATE_LIMIT_CHECKOUT"] = "10000/minute"
os.environ["RATE_LIMIT_EMAIL"] = "10000/minute"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef-xyz"
os.environ.pop("ANTHROPIC_API_KEY", None)
# Testes nunca acessam a internet: um endereço inválido faz qualquer chamada acidental falhar na hora.
os.environ["CAIXA_API_BASE"] = "https://caixa.test.invalid/portaldeloterias/api"
os.environ["CAIXA_FETCH_DELAY_S"] = "0"
os.environ["INDEPENDENT_API_BASE"] = "https://independente.test.invalid/api"
os.environ["INDEPENDENT_FETCH_DELAY_S"] = "0"
os.environ["ADMIN_MFA_REQUIRED"] = "false"
os.environ["ENTITLEMENTS_ENFORCED"] = "false"
os.environ["SMTP_HOST"] = ""
os.environ["PAYMENT_PROVIDER"] = "sandbox"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402


@pytest.fixture(scope="session")
def migrated():
    eng = create_engine(os.environ["DATABASE_URL"])
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    eng.dispose()
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.upgrade(cfg, "head")
    return True


@pytest.fixture(scope="session")
def client(migrated):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def db(migrated):
    from app.db import SessionLocal

    s = SessionLocal()
    yield s
    s.close()
