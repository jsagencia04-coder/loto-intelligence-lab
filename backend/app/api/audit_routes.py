from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.engine import audit
from app.limiter import limiter
from app.lotteries.registry import LotteryNotValidated
from app.models import AnalyticsEvent, Lead, StrategyOutcome, StrategyRecord, User
from app.schemas import EventIn, LeadIn, RecordIn
from app.security import current_user, ip_hash, optional_user, require_admin

from app.billing.entitlements import require_feature  # noqa: E402

router = APIRouter(prefix="/api", tags=["auditoria e conversão"])
S = get_settings()


def _rec(r: StrategyRecord, o: StrategyOutcome | None, me: User | None) -> dict:
    return {
        "id": r.id, "version": r.version, "parent_id": r.parent_id, "created_at": r.created_at.isoformat(),
        "lottery": r.lottery, "algorithm": r.algorithm, "parameters": r.parameters, "games": r.games,
        "reference_contest": r.reference_contest, "hash": r.hash, "prev_hash": r.prev_hash, "is_public": r.is_public,
        "owner": "você" if me and r.owner_id == me.id else f"usuário #{r.owner_id}" if r.owner_id else "sistema",
        "outcome": None if not o else {"contest": o.contest, "evaluated_at": o.evaluated_at.isoformat(),
                                       "draw_numbers": o.draw_numbers, "hits": o.hits, "summary": o.summary, "hash": o.hash},
    }


def _with_outcomes(db, rows, me):
    ids = [r.id for r in rows]
    outs = {o.record_id: o for o in db.scalars(select(StrategyOutcome).where(StrategyOutcome.record_id.in_(ids)))} if ids else {}
    return [_rec(r, outs.get(r.id), me) for r in rows]


@router.post("/audit/records", status_code=201)
@limiter.limit("30/minute")
def create(request: Request, body: RecordIn, db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("combinatorial"))):
    try:
        r = audit.create_record(db, lottery=body.lottery, algorithm=body.algorithm, parameters=body.parameters,
                                games=body.games, owner_id=user.id, is_public=body.is_public, parent_id=body.parent_id,
                                reference_contest=body.reference_contest)
    except LotteryNotValidated as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return _rec(r, None, user)


@router.get("/audit/records")
def mine(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(StrategyRecord).where(StrategyRecord.owner_id == user.id).order_by(StrategyRecord.seq.desc()).limit(200)).all()
    return _with_outcomes(db, rows, user)


@router.get("/audit/public")
def public(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), me: User | None = Depends(optional_user)):
    rows = db.scalars(select(StrategyRecord).where(StrategyRecord.is_public.is_(True)).order_by(StrategyRecord.seq.desc()).limit(limit)).all()
    return _with_outcomes(db, rows, me)


@router.get("/audit/records/{rid}")
def one(rid: str, db: Session = Depends(get_db), me: User | None = Depends(optional_user)):
    r = db.scalar(select(StrategyRecord).where(StrategyRecord.id == rid))
    if not r or (not r.is_public and (not me or (me.id != r.owner_id and me.role != "admin"))):
        raise HTTPException(404, "Registro não encontrado")
    out = _with_outcomes(db, [r], me)[0]
    out["canonical_payload"] = audit.canonical(audit.record_payload(r))
    return out


@router.get("/audit/verify")
def verify(db: Session = Depends(get_db)):
    return audit.verify_chain(db)


# ---------------- leads (LGPD) ----------------

@router.post("/leads", status_code=201)
@limiter.limit(S.rate_limit_leads)
def lead(request: Request, body: LeadIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    existing = db.scalar(select(Lead).where(Lead.email == email))
    if existing:
        existing.name, existing.lottery_interest = body.name, body.lottery_interest
        existing.consent_version = S.lgpd_consent_version
    else:
        db.add(Lead(name=body.name, email=email, lottery_interest=body.lottery_interest, consent=True,
                    consent_version=S.lgpd_consent_version, ip_hash=ip_hash(request)))
    db.commit()
    return {"ok": True, "message": "Cadastro recebido. Você será avisado sobre novidades do LOTO INTELLIGENCE LAB."}


@router.get("/leads")
def list_leads(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [{"id": l.id, "name": l.name, "email": l.email, "lottery_interest": l.lottery_interest,
             "consent_version": l.consent_version, "created_at": l.created_at.isoformat()}
            for l in db.scalars(select(Lead).order_by(Lead.id.desc()).limit(1000))]


@router.delete("/leads/{lid}")
def delete_lead(lid: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    l = db.get(Lead, lid)
    if not l:
        raise HTTPException(404, "Contato não encontrado")
    db.delete(l)
    db.commit()
    return {"deleted": True}


# ---------------- experimentos A/B ----------------

@router.post("/events", status_code=202)
@limiter.limit("60/minute")
def event(request: Request, body: EventIn, db: Session = Depends(get_db)):
    """Recebe apenas eventos anônimos; o frontend só envia após consentimento de analytics."""
    db.add(AnalyticsEvent(**body.model_dump()))
    db.commit()
    return {"ok": True}


@router.get("/events/summary")
def events_summary(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from sqlalchemy import func

    rows = db.execute(select(AnalyticsEvent.experiment, AnalyticsEvent.variant, AnalyticsEvent.event, func.count())
                      .group_by(AnalyticsEvent.experiment, AnalyticsEvent.variant, AnalyticsEvent.event)).all()
    return [{"experiment": e, "variant": v, "event": ev, "count": c} for e, v, ev, c in rows]
