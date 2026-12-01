"""Inicialização: sincroniza a tabela de regras e cria o administrador inicial (ADMIN_EMAIL/ADMIN_PASSWORD)."""
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import User
from app.security import hash_password

from app.lotteries.sync import sync_rules

s = get_settings()
with SessionLocal() as db:
    print("Regras:", sync_rules(db))
if s.admin_email and s.admin_password:
    if len(s.admin_password) < 12:
        raise SystemExit("ADMIN_PASSWORD deve ter ao menos 12 caracteres")
    with SessionLocal() as db:
        if not db.scalar(select(User).where(User.email == s.admin_email.lower())):
            db.add(User(email=s.admin_email.lower(), password_hash=hash_password(s.admin_password), role="admin"))
            db.commit()
            print("Administrador criado:", s.admin_email)
