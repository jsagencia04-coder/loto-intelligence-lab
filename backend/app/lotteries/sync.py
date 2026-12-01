"""Replica a tabela versionada de regras (código) no banco, sem nunca alterar versões existentes."""
from __future__ import annotations

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.lotteries.registry import REGISTRY
from app.models import RuleVersionRow


class RuleVersionConflict(RuntimeError):
    pass


def _hash(d: dict) -> str:
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def sync_rules(db: Session) -> dict:
    inserted, unchanged = 0, 0
    for rules in REGISTRY.values():
        for rv in rules.rule_versions:
            d = rv.as_dict()
            h = _hash(d)
            row = db.scalar(select(RuleVersionRow).where(RuleVersionRow.version == rv.version))
            if row:
                if row.content_hash != h:
                    raise RuleVersionConflict(
                        f"A versão {rv.version} já está gravada com conteúdo diferente. "
                        "Versões são imutáveis: crie uma nova versão com nova vigência."
                    )
                unchanged += 1
                continue
            db.add(RuleVersionRow(
                version=rv.version, lottery=rv.lottery, contest_type=rv.contest_type, valid_from=rv.valid_from,
                valid_to=rv.valid_to, from_contest=rv.from_contest, to_contest=rv.to_contest,
                price_per_combination=str(rv.price_per_combination), fixed_prizes=d["fixed_prizes"],
                distribution=rv.distribution, rollover=rv.rollover, source=rv.source, consulted_on=rv.consulted_on,
                confidence=rv.confidence, notes=rv.notes, content_hash=h,
            ))
            inserted += 1
    db.commit()
    return {"inserted": inserted, "unchanged": unchanged}
