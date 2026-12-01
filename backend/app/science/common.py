"""Utilidades comuns: carga dos dados com proveniência, versão dos dados, hashes e envelope de experimento."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.lotteries.registry import LotteryRules, get_rules
from app.models import Draw, DrawRevision

STATUS_QUALITY = {"oficial_validado": 1.0, "independente": 0.6, "aguardando_validacao": 0.3, "divergencia": 0.0}
SOURCE_NOTE = {
    "oficial_validado": "resultados oficiais validados com a CAIXA",
    "independente": "resultados de fonte independente (não oficial), ainda não conferidos com a CAIXA",
    "aguardando_validacao": "resultados aguardando validação",
    "divergencia": "resultados com divergência entre fontes",
}


@dataclass
class Dataset:
    rules: LotteryRules
    draws: np.ndarray  # (T, 15) ordenado
    contests: np.ndarray
    dates: list
    orders: list
    statuses: list[str]

    @property
    def T(self) -> int:
        return int(self.draws.shape[0])

    def slice_contests(self, c_from: int | None = None, c_to: int | None = None) -> "Dataset":
        m = np.ones(self.T, bool)
        if c_from is not None:
            m &= self.contests >= c_from
        if c_to is not None:
            m &= self.contests <= c_to
        idx = np.nonzero(m)[0]
        return Dataset(self.rules, self.draws[idx], self.contests[idx], [self.dates[i] for i in idx],
                       [self.orders[i] for i in idx], [self.statuses[i] for i in idx])

    def provenance(self) -> dict:
        from collections import Counter

        c = Counter(self.statuses)
        quality = sum(STATUS_QUALITY.get(k, 0) * v for k, v in c.items()) / max(1, self.T)
        return {"by_status": dict(c), "quality": round(quality, 3),
                "note": "; ".join(f"{v} {SOURCE_NOTE.get(k, k)}" for k, v in c.items()),
                "simulated": False}

    def period(self) -> dict:
        if not self.T:
            return {}
        return {"first_contest": int(self.contests[0]), "last_contest": int(self.contests[-1]),
                "first_date": str(self.dates[0]) if self.dates[0] else None,
                "last_date": str(self.dates[-1]) if self.dates[-1] else None, "draws": self.T}


def load(db: Session, lottery: str) -> Dataset:
    rules = get_rules(lottery)
    rows = db.execute(select(Draw.contest, Draw.draw_date, Draw.numbers, Draw.numbers_draw_order, Draw.validation_status)
                      .where(Draw.lottery == lottery).order_by(Draw.contest)).all()
    draws = np.array([sorted(r[2]) for r in rows], dtype=np.int16).reshape(len(rows), rules.drawn) if rows else \
        np.zeros((0, rules.drawn), dtype=np.int16)
    return Dataset(rules, draws, np.array([r[0] for r in rows], dtype=np.int32), [r[1] for r in rows],
                   [r[3] for r in rows], [r[4] for r in rows])


def synthetic(rules: LotteryRules, T: int, seed: int) -> Dataset:
    """Dados SINTÉTICOS uniformes (modelo nulo). Nunca gravados na base de produção."""
    rng = np.random.default_rng(seed)
    draws = np.sort(np.argsort(rng.random((T, rules.universe)), axis=1)[:, : rules.drawn] + 1, axis=1).astype(np.int16)
    return Dataset(rules, draws, np.arange(1, T + 1, dtype=np.int32), [None] * T, [None] * T, ["simulado"] * T)


def data_version(db: Session, lottery: str) -> str:
    n, last = db.execute(select(func.count(), func.max(Draw.contest)).where(Draw.lottery == lottery)).one()
    rev = db.scalar(select(func.count()).select_from(DrawRevision).where(DrawRevision.status == "applied")) or 0
    official = db.scalar(select(func.count()).select_from(Draw).where(Draw.lottery == lottery,
                                                                      Draw.validation_status == "oficial_validado")) or 0
    return hashlib.sha256(f"{lottery}|{n}|{last}|{rev}|{official}".encode()).hexdigest()[:32]


def canonical(o) -> str:
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=_default)


def _default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, date):
        return o.isoformat()
    raise TypeError(type(o))


def clean(o):
    return json.loads(canonical(o))


def sha(o) -> str:
    return hashlib.sha256(canonical(o).encode()).hexdigest()


def indicator(draws: np.ndarray, universe: int) -> np.ndarray:
    X = np.zeros((draws.shape[0], universe), dtype=np.int8)
    if draws.size:
        np.put_along_axis(X, draws.astype(np.int64) - 1, 1, axis=1)
    return X
