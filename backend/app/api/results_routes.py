"""RESULTADOS: consulta pública dos concursos armazenados, com fonte e status de validação."""
from __future__ import annotations

import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.data import rules_or_404
from app.db import get_db
from app.ingestion.service import PROVIDERS, STATUS_LABELS
from app.models import Draw, User

from app.billing.entitlements import require_feature  # noqa: E402

router = APIRouter(prefix="/api/results", tags=["resultados"])


def source_label(source: str | None) -> str | None:
    if not source:
        return None
    return PROVIDERS.get(source, {}).get("label", source)


def draw_dict(d: Draw, full: bool = True) -> dict:
    out = {"contest": d.contest, "date": str(d.draw_date) if d.draw_date else None, "numbers": sorted(d.numbers),
           "draw_order": d.numbers_draw_order, "source": d.source, "source_label": source_label(d.source),
           "validation_status": d.validation_status, "validation_label": STATUS_LABELS.get(d.validation_status, d.validation_status),
           "official_source": d.official_source, "official_source_label": source_label(d.official_source),
           "official_validated_at": d.official_validated_at.isoformat() if d.official_validated_at else None,
           "imported_at": d.imported_at.isoformat() if d.imported_at else None}
    if full:
        out.update(prizes=d.prizes, prizes_source=d.prizes_source, prizes_source_label=source_label(d.prizes_source),
                   location=d.location, source_detail=d.source_detail, official_detail=d.official_detail, extra=d.extra)
    return out


def _query(lottery, contest, from_contest, to_contest, from_date, to_date, status):
    q = select(Draw).where(Draw.lottery == lottery)
    if contest is not None:
        q = q.where(Draw.contest == contest)
    if from_contest is not None:
        q = q.where(Draw.contest >= from_contest)
    if to_contest is not None:
        q = q.where(Draw.contest <= to_contest)
    if from_date is not None:
        q = q.where(Draw.draw_date >= from_date)
    if to_date is not None:
        q = q.where(Draw.draw_date <= to_date)
    if status:
        if status not in STATUS_LABELS:
            raise HTTPException(422, f"status deve ser um de {sorted(STATUS_LABELS)}")
        q = q.where(Draw.validation_status == status)
    return q


@router.get("/{lottery}/latest")
def latest(lottery: str, db: Session = Depends(get_db)):
    rules_or_404(lottery)
    d = db.scalar(select(Draw).where(Draw.lottery == lottery).order_by(Draw.contest.desc()).limit(1))
    if not d:
        raise HTTPException(404, {"code": "empty", "message": "Nenhum concurso armazenado ainda."})
    last_update = db.scalar(select(func.max(Draw.imported_at)).where(Draw.lottery == lottery))
    return {**draw_dict(d), "last_update": last_update.isoformat() if last_update else None}


@router.get("/{lottery}")
def search(lottery: str, contest: int | None = Query(None, ge=1), from_contest: int | None = Query(None, ge=1),
           to_contest: int | None = Query(None, ge=1), from_date: date | None = None, to_date: date | None = None,
           status: str | None = None, limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
           db: Session = Depends(get_db), _ent: User = Depends(require_feature("history_full"))):
    rules_or_404(lottery)
    q = _query(lottery, contest, from_contest, to_contest, from_date, to_date, status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Draw.contest.desc()).offset(offset).limit(limit)).all()
    by_status = dict(db.execute(select(Draw.validation_status, func.count()).where(Draw.lottery == lottery)
                                .group_by(Draw.validation_status)).all())
    return {"total": total, "offset": offset, "limit": limit, "items": [draw_dict(d, full=False) for d in rows],
            "by_status": {k: {"count": v, "label": STATUS_LABELS.get(k, k)} for k, v in by_status.items()}}


@router.get("/{lottery}/export.csv")
def export_csv(lottery: str, from_contest: int | None = Query(None, ge=1), to_contest: int | None = Query(None, ge=1),
               from_date: date | None = None, to_date: date | None = None, status: str | None = None,
               db: Session = Depends(get_db), _ent: User = Depends(require_feature("history_full"))):
    from app.billing import entitlements as ent
    ent.check_limit(db, _ent, "exports_day", "exports", "day")
    ent.record_usage(db, getattr(_ent, "id", None), "exports")
    rules = rules_or_404(lottery)
    rows = db.scalars(_query(lottery, None, from_contest, to_contest, from_date, to_date, status).order_by(Draw.contest)).all()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["concurso", "data"] + [f"d{i}" for i in range(1, rules.drawn + 1)] +
               ["ordem_do_sorteio", "fonte_original", "status_validacao", "fonte_oficial", "validado_em"])
    for d in rows:
        w.writerow([d.contest, d.draw_date.strftime("%d/%m/%Y") if d.draw_date else ""] + sorted(d.numbers) +
                   [" ".join(map(str, d.numbers_draw_order)) if d.numbers_draw_order else "", d.source,
                    STATUS_LABELS.get(d.validation_status, d.validation_status), d.official_source or "",
                    d.official_validated_at.isoformat() if d.official_validated_at else ""])
    data = "﻿" + buf.getvalue()  # BOM: abre corretamente no Excel
    return StreamingResponse(iter([data]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="resultados-{lottery}.csv"'})


@router.get("/{lottery}/{contest}")
def one(lottery: str, contest: int, db: Session = Depends(get_db)):
    rules_or_404(lottery)
    d = db.scalar(select(Draw).where(Draw.lottery == lottery, Draw.contest == contest))
    if not d:
        raise HTTPException(404, "Concurso não encontrado na base (não é inventado quando ausente)")
    return draw_dict(d)
