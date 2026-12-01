"""Carrega resultados oficiais do banco para os motores."""
from __future__ import annotations

import numpy as np
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.lotteries.registry import LotteryNotValidated, LotteryRules, get_rules
from app.models import Draw

ALLOWED_WINDOWS = {10, 50, 100, 500}


def rules_or_404(slug: str) -> LotteryRules:
    try:
        return get_rules(slug)
    except LotteryNotValidated as e:
        raise HTTPException(409, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, "Modalidade desconhecida") from e


def load_draws(db: Session, lottery: str, last: int | None = None, min_draws: int = 1):
    if last is not None and last not in ALLOWED_WINDOWS:
        raise HTTPException(422, f"Janela deve ser uma de {sorted(ALLOWED_WINDOWS)} ou omitida (histórico completo)")
    q = select(Draw.contest, Draw.draw_date, Draw.numbers).where(Draw.lottery == lottery).order_by(Draw.contest.desc())
    if last:
        q = q.limit(last)
    rows = db.execute(q).all()[::-1]
    if len(rows) < min_draws:
        raise HTTPException(409, {
            "code": "insufficient_data",
            "message": f"A base possui {len(rows)} concursos oficiais; são necessários ao menos {min_draws}. "
                       "A sincronização automática com a fonte de resultados preenche a base em alguns minutos.",
        })
    contests = np.array([r[0] for r in rows])
    dates = [r[1] for r in rows]
    draws = np.array([sorted(r[2]) for r in rows], dtype=np.int16).reshape(len(rows), -1)
    return draws, contests, dates
