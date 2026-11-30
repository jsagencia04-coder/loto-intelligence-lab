from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.limiter import limiter
from app.models import StrategyRecord, User
from app.schemas import LoginIn, RegisterIn
from app.security import COOKIE, create_token, current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
S = get_settings()


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(COOKIE, token, httponly=True, secure=S.cookie_secure, samesite="strict",
                    max_age=S.access_token_minutes * 60, path="/")


def _user(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role}


@router.post("/register", status_code=201)
@limiter.limit(S.rate_limit_auth)
def register(request: Request, body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "E-mail já cadastrado")
    u = User(email=email, name=body.name, password_hash=hash_password(body.password), role="user")
    db.add(u)
    db.commit()
    _set_cookie(response, create_token(u))
    return _user(u)


@router.post("/login")
@limiter.limit(S.rate_limit_auth)
def login(request: Request, body: LoginIn, response: Response, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.lower()))
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Credenciais inválidas")
    _set_cookie(response, create_token(u))
    return _user(u)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _user(user)


@router.delete("/me")
def delete_me(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Exclusão de dados pessoais (LGPD). Registros de auditoria são preservados
    de forma anonimizada: o vínculo com o titular é mantido apenas pelo ID numérico,
    e a conta (e-mail, nome, senha) é removida."""
    has_records = db.scalar(select(StrategyRecord.seq).where(StrategyRecord.owner_id == user.id).limit(1))
    if has_records:
        user.email = f"deleted-{user.id}@anon.invalid"
        user.name = ""
        user.password_hash = "!"
        user.role = "deleted"
    else:
        db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"deleted": True, "anonymized_audit_records": bool(has_records)}
