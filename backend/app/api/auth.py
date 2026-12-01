"""Autenticação: cadastro com aceite de termos, verificação de e-mail, login com proteção contra força bruta,
MFA (TOTP) obrigatório para administradores, recuperação de senha, histórico de acessos e direitos LGPD."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import totp
from app.comms import email as mail
from app.config import get_settings
from app.db import get_db
from app.legal import docs as legal
from app.limiter import limiter
from app.models import (AuthEvent, EmailToken, Invoice, LegalAcceptance, MarketingEvent, Notification, ScienceHypothesis,
                        StrategyRecord, Subscription, User, UserGame)
from app.schemas import LoginIn, RegisterIn
from app.security import COOKIE, create_token, current_user, hash_password, ip_hash, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
S = get_settings()
REQUIRED_DOCS = ("termos", "privacidade")


def now():
    return datetime.now(timezone.utc)


def _aware(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(COOKIE, token, httponly=True, secure=S.cookie_secure, samesite="strict",
                    max_age=S.access_token_minutes * 60, path="/")


def _user(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role,
            "email_verified": bool(u.email_verified_at), "mfa_enabled": bool(u.mfa_enabled), "marketing_opt_in": bool(u.marketing_opt_in)}


def _ehash(email: str) -> str:
    return hashlib.sha256(("email|" + S.secret_key + email.lower()).encode()).hexdigest()


def _event(db, request: Request, kind: str, user: User | None = None, email: str | None = None):
    db.add(AuthEvent(user_id=user.id if user else None, email_hash=_ehash(email) if email else None, kind=kind,
                     ip_hash=ip_hash(request), user_agent=(request.headers.get("user-agent") or "")[:200]))


def _token(db, user: User, purpose: str, hours: float) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=hashlib.sha256(raw.encode()).hexdigest(),
                      expires_at=now() + timedelta(hours=hours)))
    return raw


def _consume(db, raw: str, purpose: str) -> EmailToken:
    t = db.scalar(select(EmailToken).where(EmailToken.token_hash == hashlib.sha256((raw or "").encode()).hexdigest(),
                                           EmailToken.purpose == purpose))
    if not t or t.used_at or _aware(t.expires_at) < now():
        raise HTTPException(400, "Link inválido ou expirado")
    t.used_at = now()
    return t


def _sandbox_reveal() -> bool:
    """Sem SMTP no ambiente de testes, o link é exibido na tela (identificado como tal) para permitir o fluxo."""
    return not mail.smtp_configured() and get_settings().payment_provider == "sandbox" and not get_settings().billing_live_approved


def _send_verification(db, u: User) -> str:
    raw = _token(db, u, "verify", 48)
    link = f"{S.public_base_url.rstrip('/')}/verificar-email?token={raw}"
    mail.queue(db, "verify_email", u.email, u.id, name=u.name, link=link)
    return link


class RegisterFullIn(RegisterIn):
    accept_terms: bool = False
    marketing_opt_in: bool = False
    utm: dict | None = None


@router.post("/register", status_code=201)
@limiter.limit(S.rate_limit_auth)
def register(request: Request, body: RegisterFullIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "E-mail já cadastrado")
    docs = [legal.latest(db, s) for s in REQUIRED_DOCS]
    if any(docs) and not body.accept_terms:
        raise HTTPException(422, "É necessário aceitar os Termos de uso e a Política de privacidade")
    u = User(email=email, name=body.name, password_hash=hash_password(body.password), role="user",
             marketing_opt_in=body.marketing_opt_in,
             signup_utm={k: str(v)[:80] for k, v in (body.utm or {}).items() if k in ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")} or None)
    db.add(u)
    db.flush()
    for d in docs:
        if d:
            db.add(LegalAcceptance(user_id=u.id, document_id=d.id, context="cadastro", ip_hash=ip_hash(request)))
    link = _send_verification(db, u)
    mail.queue(db, "welcome", u.email, u.id, dedup_key=f"welcome:{u.id}", name=u.name)
    _event(db, request, "signup", u, email)
    db.commit()
    _set_cookie(response, create_token(u))
    out = _user(u)
    if _sandbox_reveal():
        out["sandbox_verification_link"] = link
    return out


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(max_length=200)


@router.post("/verify-email")
def verify_email(body: VerifyIn, db: Session = Depends(get_db)):
    t = _consume(db, body.token, "verify")
    u = db.get(User, t.user_id)
    u.email_verified_at = u.email_verified_at or now()
    db.commit()
    return {"verified": True}


@router.post("/resend-verification")
@limiter.limit(S.rate_limit_email)
def resend(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if user.email_verified_at:
        return {"verified": True}
    link = _send_verification(db, user)
    db.commit()
    return {"sent": True, **({"sandbox_verification_link": link} if _sandbox_reveal() else {})}


class LoginFullIn(LoginIn):
    mfa_code: str | None = Field(None, max_length=10)


@router.post("/login")
@limiter.limit(S.rate_limit_auth)
def login(request: Request, body: LoginFullIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    u = db.scalar(select(User).where(User.email == email))
    if u and u.locked_until and _aware(u.locked_until) > now():
        _event(db, request, "login_blocked", u, email)
        db.commit()
        raise HTTPException(429, "Muitas tentativas. Tente novamente em alguns minutos ou redefina a senha.")
    if not u or u.role == "deleted" or not verify_password(body.password, u.password_hash):
        if u:
            u.failed_logins = (u.failed_logins or 0) + 1
            if u.failed_logins >= S.login_max_failures:
                u.locked_until, u.failed_logins = now() + timedelta(minutes=S.login_lock_minutes), 0
        _event(db, request, "login_failed", u, email)
        db.commit()
        raise HTTPException(401, "Credenciais inválidas")
    mfa_ok = False
    if u.mfa_enabled:
        if not body.mfa_code:
            db.commit()
            return {"mfa_required": True}
        sec = totp.decrypt(u.mfa_secret_enc or "")
        if not sec or not totp.verify(sec, body.mfa_code):
            u.failed_logins = (u.failed_logins or 0) + 1
            _event(db, request, "mfa_failed", u, email)
            db.commit()
            raise HTTPException(401, "Código MFA inválido")
        mfa_ok = True
    u.failed_logins, u.locked_until = 0, None
    _event(db, request, "login", u, email)
    db.commit()
    _set_cookie(response, create_token(u, mfa=mfa_ok))
    return _user(u)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return _user(user)


class ForgotIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr


@router.post("/forgot-password")
@limiter.limit(S.rate_limit_email)
def forgot(request: Request, body: ForgotIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email.lower(), User.role != "deleted"))
    out = {"ok": True, "message": "Se o e-mail estiver cadastrado, enviaremos as instruções."}
    if u:
        raw = _token(db, u, "reset", 1)
        link = f"{S.public_base_url.rstrip('/')}/redefinir-senha?token={raw}"
        mail.queue(db, "password_reset", u.email, u.id, name=u.name, link=link)
        _event(db, request, "password_reset_requested", u, u.email)
        db.commit()
        if _sandbox_reveal():
            out["sandbox_reset_link"] = link
    return out


class ResetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(max_length=200)
    password: str = Field(min_length=10, max_length=128)


@router.post("/reset-password")
@limiter.limit(S.rate_limit_email)
def reset(request: Request, body: ResetIn, db: Session = Depends(get_db)):
    t = _consume(db, body.token, "reset")
    u = db.get(User, t.user_id)
    u.password_hash, u.failed_logins, u.locked_until = hash_password(body.password), 0, None
    u.email_verified_at = u.email_verified_at or now()  # o link chegou ao e-mail: comprova posse
    _event(db, request, "password_reset", u, u.email)
    db.commit()
    return {"ok": True}


# ---------------- MFA ----------------

class CodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(max_length=10)


@router.post("/mfa/setup")
def mfa_setup(_: dict | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if user.mfa_enabled:
        raise HTTPException(409, "MFA já está ativo")
    sec = totp.new_secret()
    user.mfa_secret_enc = totp.encrypt(sec)
    db.commit()
    return {"secret": sec, "otpauth_uri": totp.otpauth_uri(sec, user.email),
            "instructions": "Adicione no aplicativo autenticador e confirme com o código de 6 dígitos."}


@router.post("/mfa/enable")
def mfa_enable(request: Request, body: CodeIn, response: Response, db: Session = Depends(get_db), user: User = Depends(current_user)):
    sec = totp.decrypt(user.mfa_secret_enc or "")
    if not sec or not totp.verify(sec, body.code):
        raise HTTPException(401, "Código inválido")
    user.mfa_enabled = True
    _event(db, request, "mfa_enabled", user, user.email)
    db.commit()
    _set_cookie(response, create_token(user, mfa=True))
    return {"mfa_enabled": True}


@router.post("/mfa/disable")
def mfa_disable(request: Request, body: CodeIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    sec = totp.decrypt(user.mfa_secret_enc or "")
    if not user.mfa_enabled or not sec or not totp.verify(sec, body.code):
        raise HTTPException(401, "Código inválido")
    if user.role == "admin" and S.admin_mfa_required:
        raise HTTPException(409, "MFA é obrigatório para administradores")
    user.mfa_enabled, user.mfa_secret_enc = False, None
    _event(db, request, "mfa_disabled", user, user.email)
    db.commit()
    return {"mfa_enabled": False}


@router.get("/history")
def history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(AuthEvent).where(AuthEvent.user_id == user.id).order_by(AuthEvent.id.desc()).limit(50)).all()
    return [{"kind": e.kind, "at": e.created_at.isoformat(), "user_agent": e.user_agent} for e in rows]


class PrefsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    marketing_opt_in: bool


@router.post("/preferences")
def preferences(body: PrefsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    user.marketing_opt_in = body.marketing_opt_in
    db.commit()
    return _user(user)


# ---------------- LGPD ----------------

@router.get("/export")
def export(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Portabilidade: todos os dados pessoais associados à conta, em JSON."""
    def rows(model, col):
        return db.scalars(select(model).where(col == user.id)).all()
    subs = rows(Subscription, Subscription.user_id)
    return {
        "generated_at": now().isoformat(),
        "account": {**_user(user), "created_at": user.created_at.isoformat(), "signup_utm": user.signup_utm, "tax_id": user.tax_id},
        "my_games": [{"id": g.id, "contest": g.reference_contest, "numbers": g.numbers, "type": g.record_type,
                      "created_at": g.created_at.isoformat()} for g in rows(UserGame, UserGame.owner_id)],
        "hypotheses": [{"id": h.id, "title": h.title, "created_at": h.created_at.isoformat()} for h in rows(ScienceHypothesis, ScienceHypothesis.owner_id)],
        "strategy_records": [{"id": r.id, "created_at": r.created_at.isoformat(), "hash": r.hash} for r in rows(StrategyRecord, StrategyRecord.owner_id)],
        "notifications": [{"title": n.title, "created_at": n.created_at.isoformat()} for n in rows(Notification, Notification.user_id)],
        "subscriptions": [{"id": s.id, "status": s.status, "amount_cents": s.amount_cents, "interval": s.interval,
                           "created_at": s.created_at.isoformat()} for s in subs],
        "invoices": [{"id": i.id, "amount_cents": i.amount_cents, "status": i.status, "paid_at": i.paid_at.isoformat() if i.paid_at else None}
                     for i in db.scalars(select(Invoice).where(Invoice.subscription_id.in_([s.id for s in subs])))] if subs else [],
        "legal_acceptances": [{"document_id": a.document_id, "context": a.context, "at": a.accepted_at.isoformat()}
                              for a in rows(LegalAcceptance, LegalAcceptance.user_id)],
        "access_history": [{"kind": e.kind, "at": e.created_at.isoformat()} for e in rows(AuthEvent, AuthEvent.user_id)],
        "note": "Dados de cartão não são armazenados pela plataforma. Registros de auditoria científica são imutáveis.",
    }


@router.delete("/me")
def delete_me(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Exclusão de dados pessoais (LGPD). Assinatura vigente é cancelada no provedor (sem novas cobranças).
    Registros com obrigação de guarda (auditoria, faturas) são preservados de forma anonimizada."""
    from app.billing import service as billing
    from app.billing.entitlements import active_subscription

    if active_subscription(db, user.id):
        billing.cancel(db, user, reason="exclusão da conta")
    keep = db.scalar(select(StrategyRecord.seq).where(StrategyRecord.owner_id == user.id).limit(1)) or \
        db.scalar(select(Subscription.id).where(Subscription.user_id == user.id).limit(1)) or \
        db.scalar(select(UserGame.id).where(UserGame.owner_id == user.id).limit(1)) or \
        db.scalar(select(ScienceHypothesis.id).where(ScienceHypothesis.owner_id == user.id).limit(1))
    db.query(MarketingEvent).filter(MarketingEvent.user_id == user.id).update({"user_id": None})
    if keep:
        user.email = f"deleted-{user.id}@anon.invalid"
        user.name, user.password_hash, user.role, user.tax_id = "", "!", "deleted", None
        user.mfa_secret_enc, user.signup_utm = None, None
    else:
        db.delete(user)
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"deleted": True, "anonymized_audit_records": bool(keep)}
