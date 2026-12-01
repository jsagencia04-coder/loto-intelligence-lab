"""MEUS JOGOS e NOTIFICAÇÕES — sempre isolados por usuário."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.data import rules_or_404
from app.db import get_db
from app.models import Draw, GameCheck, Notification, StrategyRecord, User, UserGame
from app.results import conference, notify
from app.results.conference import check_dict, numbers_hash
from app.security import current_user

from app.billing.entitlements import require_feature  # noqa: E402

router = APIRouter(prefix="/api", tags=["meus jogos e notificações"])
RecordType = Literal["simulacao", "aposta_informada"]


class GameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lottery: str = "lotofacil"
    reference_contest: int | None = Field(None, ge=1)
    numbers: list[int]
    record_type: RecordType
    method: str = Field("manual", max_length=60)
    label: str | None = Field(None, max_length=120)
    strategy_record_id: str | None = Field(None, max_length=36)
    algorithm_version: str | None = Field(None, max_length=60)


class FromRecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_type: RecordType = "simulacao"


def _next_contest(db, lottery) -> int:
    return (db.scalar(select(func.max(Draw.contest)).where(Draw.lottery == lottery)) or 0) + 1


def _game_dict(g: UserGame, check: GameCheck | None, history: list[GameCheck] | None = None) -> dict:
    status = "conferido" if check and not check.preliminary else "preliminar" if check else "aguardando resultado"
    out = {"id": g.id, "lottery": g.lottery, "reference_contest": g.reference_contest, "numbers": sorted(g.numbers),
           "picked": len(g.numbers), "created_at": g.created_at.isoformat(), "record_type": g.record_type,
           "record_type_label": "Simulação" if g.record_type == "simulacao" else "Aposta informada pelo usuário",
           "method": g.method, "strategy_record_id": g.strategy_record_id, "algorithm_version": g.algorithm_version,
           "label": g.label, "check_status": status, "check": check_dict(check)}
    if history is not None:
        out["check_history"] = [check_dict(c) for c in history]
    return out


def _validate_numbers(rules, nums: list[int]) -> list[int]:
    nums = sorted(int(x) for x in nums)
    if not rules.min_pick <= len(nums) <= rules.max_pick:
        raise HTTPException(422, f"{rules.name}: informe de {rules.min_pick} a {rules.max_pick} dezenas")
    if len(set(nums)) != len(nums):
        raise HTTPException(422, "Dezenas repetidas")
    if any(not 1 <= n <= rules.universe for n in nums):
        raise HTTPException(422, f"Dezenas devem estar entre 1 e {rules.universe}")
    return nums


def _create(db, user, rules, nums, contest, record_type, method, label=None, rid=None, algo=None) -> UserGame:
    g = UserGame(owner_id=user.id, lottery=rules.slug, reference_contest=contest, numbers=nums, record_type=record_type,
                 method=method, label=label, strategy_record_id=rid, algorithm_version=algo, numbers_hash=numbers_hash(nums))
    db.add(g)
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(409, "Este registro já existe em Meus Jogos para o mesmo concurso") from e
    d = db.scalar(select(Draw).where(Draw.lottery == rules.slug, Draw.contest == contest))
    if d:  # concurso já sorteado: confere na hora
        conference.check_game(db, g, d, reason="cadastro após o sorteio")
    db.commit()
    return g


def _latest_checks(db, ids) -> dict[str, GameCheck]:
    if not ids:
        return {}
    rows = db.scalars(select(GameCheck).where(GameCheck.game_id.in_(ids), GameCheck.superseded_at.is_(None)))
    return {c.game_id: c for c in rows}


@router.get("/my-games")
def list_games(lottery: str = "lotofacil", contest: int | None = None, record_type: RecordType | None = None,
               limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("my_games"))):
    rules_or_404(lottery)
    q = select(UserGame).where(UserGame.owner_id == user.id, UserGame.lottery == lottery)
    if contest:
        q = q.where(UserGame.reference_contest == contest)
    if record_type:
        q = q.where(UserGame.record_type == record_type)
    games = db.scalars(q.order_by(UserGame.reference_contest.desc(), UserGame.created_at.desc()).limit(limit)).all()
    checks = _latest_checks(db, [g.id for g in games])
    items = [_game_dict(g, checks.get(g.id)) for g in games]
    by_contest: dict[int, dict] = {}
    for it in items:
        c = it["check"]
        b = by_contest.setdefault(it["reference_contest"], {"contest": it["reference_contest"], "records": 0, "checked": 0,
                                                            "best": None, "distribution": {}, "preliminary": False})
        b["records"] += 1
        if c:
            b["checked"] += 1
            b["best"] = max(b["best"] or 0, c["hits"])
            b["distribution"][str(c["hits"])] = b["distribution"].get(str(c["hits"]), 0) + 1
            b["preliminary"] |= c["preliminary"]
    return {"items": items, "by_contest": sorted(by_contest.values(), key=lambda x: -x["contest"]),
            "next_contest": _next_contest(db, lottery)}


@router.get("/my-games/{gid}")
def get_game(gid: str, db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("my_games"))):
    g = db.get(UserGame, gid)
    if not g or g.owner_id != user.id:
        raise HTTPException(404, "Registro não encontrado")
    hist = db.scalars(select(GameCheck).where(GameCheck.game_id == g.id).order_by(GameCheck.id)).all()
    cur = next((c for c in hist if c.superseded_at is None), None)
    return _game_dict(g, cur, hist)


@router.post("/my-games", status_code=201)
def create_game(body: GameIn, db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("my_games"))):
    rules = rules_or_404(body.lottery)
    nums = _validate_numbers(rules, body.numbers)
    contest = body.reference_contest or _next_contest(db, rules.slug)
    if body.strategy_record_id:
        r = db.scalar(select(StrategyRecord).where(StrategyRecord.id == body.strategy_record_id))
        if not r or r.owner_id != user.id:
            raise HTTPException(404, "Estratégia vinculada não encontrada")
    g = _create(db, user, rules, nums, contest, body.record_type, body.method, body.label, body.strategy_record_id,
                body.algorithm_version)
    return _game_dict(g, _latest_checks(db, [g.id]).get(g.id))


@router.post("/my-games/from-record/{rid}", status_code=201)
def from_record(rid: str, body: FromRecordIn, db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("my_games"))):
    """Copia os jogos de um registro de auditoria (estratégia pré-registrada) para Meus Jogos."""
    r = db.scalar(select(StrategyRecord).where(StrategyRecord.id == rid))
    if not r or r.owner_id != user.id:
        raise HTTPException(404, "Registro não encontrado")
    rules = rules_or_404(r.lottery)
    created, skipped = [], 0
    for nums in r.games:
        nums = _validate_numbers(rules, nums)
        exists = db.scalar(select(UserGame.id).where(UserGame.owner_id == user.id, UserGame.lottery == rules.slug,
                                                     UserGame.reference_contest == r.reference_contest,
                                                     UserGame.numbers_hash == numbers_hash(nums),
                                                     UserGame.record_type == body.record_type))
        if exists:
            skipped += 1
            continue
        created.append(_create(db, user, rules, nums, r.reference_contest, body.record_type, f"auditoria:{r.algorithm}"[:60],
                               f"Registro {r.id[:8]} v{r.version}", r.id, f"{r.algorithm} v{r.version}").id)
    return {"created": len(created), "skipped_existing": skipped, "ids": created}


@router.delete("/my-games/{gid}")
def delete_game(gid: str, db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("my_games"))):
    g = db.get(UserGame, gid)
    if not g or g.owner_id != user.id:
        raise HTTPException(404, "Registro não encontrado")
    if db.scalar(select(GameCheck.id).where(GameCheck.game_id == g.id).limit(1)) or \
            db.scalar(select(Draw.id).where(Draw.lottery == g.lottery, Draw.contest == g.reference_contest)):
        raise HTTPException(409, "O concurso já foi sorteado: o registro original é preservado e não pode ser excluído")
    db.delete(g)
    db.commit()
    return {"deleted": True}


# ---------------- notificações ----------------

class PrefsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    categories: dict[str, bool]


@router.get("/notifications")
def notifications(unread_only: bool = False, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                  db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("notifications"))):
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    rows = db.scalars(q.order_by(Notification.id.desc()).offset(offset).limit(limit)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id,
                                                                            Notification.read_at.is_(None)))
    return {"unread": unread, "items": [notify.as_dict(n) for n in rows]}


@router.get("/notifications/unread-count")
def unread_count(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return {"unread": db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)))}


@router.post("/notifications/{nid}/read")
def mark_read(nid: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notificação não encontrada")
    if not n.read_at:
        n.read_at = func.now()
        db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all(db: Session = Depends(get_db), user: User = Depends(current_user)):
    from sqlalchemy import update

    r = db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
                   .values(read_at=func.now()))
    db.commit()
    return {"marked": r.rowcount}


@router.get("/notifications/preferences")
def get_prefs(db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = notify.prefs(db, user.id)
    cats = {k: v for k, v in notify.CATEGORIES.items() if user.role == "admin" or k not in notify.ADMIN_ONLY}
    return {"categories": [{"key": k, "label": v, "enabled": p[k]} for k, v in cats.items()]}


@router.post("/notifications/preferences")
def save_prefs(body: PrefsIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    unknown = set(body.categories) - set(notify.CATEGORIES)
    if unknown:
        raise HTTPException(422, f"Categorias desconhecidas: {sorted(unknown)}")
    notify.set_prefs(db, user.id, body.categories)
    return get_prefs(db, user)
