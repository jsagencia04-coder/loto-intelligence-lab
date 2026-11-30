"""Registro imutável de estratégias.

Cada registro é encadeado ao anterior: hash = SHA-256(JSON canônico do
conteúdo + prev_hash). Alterar qualquer campo de qualquer registro quebra a
cadeia a partir dele, e ``verify_chain`` aponta o primeiro registro
inconsistente. No PostgreSQL, gatilhos impedem UPDATE/DELETE.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.engine.probability import validate_ticket
from app.lotteries.registry import get_rules
from app.models import Draw, StrategyOutcome, StrategyRecord

GENESIS = "0" * 64


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def record_payload(r: StrategyRecord) -> dict:
    return {
        "id": r.id,
        "version": r.version,
        "parent_id": r.parent_id,
        "owner_id": r.owner_id,
        "is_public": r.is_public,
        "created_at": r.created_at.astimezone(timezone.utc).isoformat(),
        "lottery": r.lottery,
        "algorithm": r.algorithm,
        "parameters": r.parameters,
        "games": r.games,
        "reference_contest": r.reference_contest,
        "prev_hash": r.prev_hash,
    }


def outcome_payload(o: StrategyOutcome) -> dict:
    return {
        "record_id": o.record_id,
        "contest": o.contest,
        "evaluated_at": o.evaluated_at.astimezone(timezone.utc).isoformat(),
        "draw_numbers": o.draw_numbers,
        "hits": o.hits,
        "summary": o.summary,
        "prev_hash": o.prev_hash,
    }


def _lock(db: Session, key: int) -> None:
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": key})


def next_contest(db: Session, lottery: str) -> int:
    last = db.scalar(select(Draw.contest).where(Draw.lottery == lottery).order_by(Draw.contest.desc()).limit(1))
    return (last or 0) + 1


def create_record(db: Session, *, lottery: str, algorithm: str, parameters: dict, games: list[list[int]],
                  owner_id: int | None, is_public: bool = False, parent_id: str | None = None,
                  reference_contest: int | None = None) -> StrategyRecord:
    rules = get_rules(lottery)
    if not games:
        raise ValueError("Registro sem jogos")
    games = [sorted(int(x) for x in g) for g in games]
    for g in games:
        validate_ticket(rules, g)
    nxt = next_contest(db, lottery)
    ref = reference_contest or nxt
    if ref < nxt:
        raise ValueError("Não é permitido registrar estratégia para concurso já sorteado")
    version = 1
    if parent_id:
        parent = db.scalar(select(StrategyRecord).where(StrategyRecord.id == parent_id))
        if not parent or parent.owner_id != owner_id:
            raise ValueError("Registro-pai inexistente")
        version = 1 + (db.scalar(select(StrategyRecord.version).where(
            (StrategyRecord.parent_id == parent_id) | (StrategyRecord.id == parent_id)).order_by(StrategyRecord.version.desc()).limit(1)) or 1)
    _lock(db, 7301)
    prev = db.scalar(select(StrategyRecord.hash).order_by(StrategyRecord.seq.desc()).limit(1)) or GENESIS
    r = StrategyRecord(
        id=str(uuid.uuid4()), version=version, parent_id=parent_id, owner_id=owner_id, is_public=is_public,
        created_at=datetime.now(timezone.utc).replace(microsecond=0), lottery=lottery, algorithm=algorithm,
        parameters=parameters, games=games, reference_contest=ref, prev_hash=prev,
    )
    r.hash = sha256(canonical(record_payload(r)))
    db.add(r)
    db.commit()
    return r


def evaluate_pending(db: Session, lottery: str) -> int:
    """Grava o resultado posterior de registros cujo concurso de referência já foi sorteado."""
    rules = get_rules(lottery)
    done = select(StrategyOutcome.record_id)
    pending = db.scalars(select(StrategyRecord).where(StrategyRecord.lottery == lottery, StrategyRecord.id.not_in(done))
                         .order_by(StrategyRecord.seq)).all()
    n = 0
    for r in pending:
        d = db.scalar(select(Draw).where(Draw.lottery == lottery, Draw.contest == r.reference_contest))
        if not d:
            continue
        drawn = set(d.numbers)
        hits = [len(drawn & set(g)) for g in r.games]
        tiers = {str(t.hits): sum(1 for h in hits if h == t.hits) for t in rules.prize_tiers}
        _lock(db, 7302)
        prev = db.scalar(select(StrategyOutcome.hash).order_by(StrategyOutcome.seq.desc()).limit(1)) or GENESIS
        o = StrategyOutcome(record_id=r.id, contest=d.contest, evaluated_at=datetime.now(timezone.utc).replace(microsecond=0),
                            draw_numbers=sorted(d.numbers), hits=hits,
                            summary={"best": max(hits), "tiers": tiers, "games": len(hits)}, prev_hash=prev)
        o.hash = sha256(canonical(outcome_payload(o)))
        db.add(o)
        db.commit()
        n += 1
    return n


def verify_chain(db: Session) -> dict:
    out = {}
    for name, model, payload in (("records", StrategyRecord, record_payload), ("outcomes", StrategyOutcome, outcome_payload)):
        prev = GENESIS
        count = 0
        broken = None
        for row in db.scalars(select(model).order_by(model.seq)):
            count += 1
            if row.prev_hash != prev or sha256(canonical(payload(row))) != row.hash:
                broken = getattr(row, "id", None) or row.record_id
                break
            prev = row.hash
        out[name] = {"count": count, "valid": broken is None, "first_invalid": broken, "head": prev}
    out["valid"] = out["records"]["valid"] and out["outcomes"]["valid"]
    return out
