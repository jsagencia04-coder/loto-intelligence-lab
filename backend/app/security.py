"""Autenticação: senhas com bcrypt, sessão por JWT em cookie httpOnly.

Proteção CSRF: cookie SameSite=Strict + toda rota que altera estado exige
corpo JSON ou multipart enviado pelo próprio frontend (mesma origem via Nginx).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request, status
import jwt
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User

COOKIE = "lil_session"
ALG = "HS256"


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def create_token(user: User, mfa: bool = False) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.access_token_minutes)
    return jwt.encode({"sub": str(user.id), "role": user.role, "exp": exp, "mfa": bool(mfa)}, s.secret_key, algorithm=ALG)


def _claims(request: Request) -> dict:
    token = request.cookies.get(COOKIE)
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:]
    if not token:
        return {}
    try:
        return jwt.decode(token, get_settings().secret_key, algorithms=[ALG], options={"require": ["exp", "sub"]})
    except PyJWTError:
        return {}


def ip_hash(request: Request) -> str:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
    return hashlib.sha256((get_settings().secret_key + ip).encode()).hexdigest()


def _user_from_request(request: Request, db: Session) -> User | None:
    token = request.cookies.get(COOKIE)
    auth = request.headers.get("authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:]
    if not token:
        return None
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=[ALG], options={"require": ["exp", "sub"]})
    except PyJWTError:
        return None
    u = db.get(User, int(data["sub"]))
    return u if u and u.role != "deleted" else None


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    return _user_from_request(request, db)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    u = _user_from_request(request, db)
    if not u:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Autenticação necessária")
    return u


def require_admin(request: Request, user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Acesso restrito a administradores")
    if get_settings().admin_mfa_required:
        if not user.mfa_enabled:
            raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "mfa_setup_required",
                                                           "message": "Ative a autenticação em dois fatores (MFA) em Segurança para usar a administração."})
        if not _claims(request).get("mfa"):
            raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": "mfa_required", "message": "Entre novamente informando o código MFA."})
    return user
