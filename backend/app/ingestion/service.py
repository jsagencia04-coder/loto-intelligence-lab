"""Coleta, validação e gravação de resultados oficiais.

Regras:
- Nunca inventar resultados. Se a fonte falhar, o ImportLog registra a falha.
- Concurso já existente com as mesmas dezenas = duplicado (ignorado).
- Concurso existente com dezenas/data divergentes = conflito: registrado em
  ``draw_revisions`` como pendente, sem sobrescrever o dado atual.
"""
from __future__ import annotations

import csv
import io
import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.lotteries.registry import LotteryRules, get_rules
from app.models import Draw, DrawRevision, ImportLog

log = logging.getLogger("loto.ingestion")


@dataclass
class DrawIn:
    contest: int
    draw_date: date | None
    numbers: list[int]
    draw_order: list[int] | None = None


class ValidationError(ValueError):
    pass


def validate_draw(rules: LotteryRules, d: DrawIn) -> DrawIn:
    if d.contest < 1:
        raise ValidationError(f"Concurso inválido: {d.contest}")
    if len(d.numbers) != rules.drawn:
        raise ValidationError(f"Concurso {d.contest}: esperado {rules.drawn} dezenas, recebido {len(d.numbers)}")
    if len(set(d.numbers)) != len(d.numbers):
        raise ValidationError(f"Concurso {d.contest}: dezenas repetidas")
    if any(not 1 <= n <= rules.universe for n in d.numbers):
        raise ValidationError(f"Concurso {d.contest}: dezena fora do intervalo 1–{rules.universe}")
    if d.draw_date and d.draw_date > date.today():
        raise ValidationError(f"Concurso {d.contest}: data no futuro")
    d.numbers = sorted(d.numbers)
    return d


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    s = s.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValidationError(f"Data inválida: {s}")


# ---------------------------------------------------------------------------
# Fonte primária: API pública do portal de loterias da CAIXA
# ---------------------------------------------------------------------------


def parse_caixa(payload: dict) -> DrawIn:
    """Converte a resposta JSON do portal da CAIXA.

    Campos usados: ``numero``, ``dataApuracao`` (dd/mm/aaaa), ``listaDezenas``
    e, se presente, ``dezenasSorteadasOrdemSorteio``.
    """
    try:
        contest = int(payload["numero"])
        nums = [int(x) for x in payload["listaDezenas"]]
    except (KeyError, TypeError, ValueError) as e:
        raise ValidationError(f"Resposta da CAIXA em formato inesperado: {e}") from e
    order = payload.get("dezenasSorteadasOrdemSorteio")
    return DrawIn(contest, parse_date(payload.get("dataApuracao")), nums, [int(x) for x in order] if order else None)


class CaixaClient:
    def __init__(self, lottery: str, client: httpx.Client | None = None):
        s = get_settings()
        self.base = f"{s.caixa_api_base}/{lottery}"
        self.http = client or httpx.Client(timeout=s.caixa_timeout_s, headers={"Accept": "application/json",
                                                                             "User-Agent": "LotoIntelligenceLab/1.0"})

    def latest(self) -> dict:
        r = self.http.get(self.base)
        r.raise_for_status()
        return r.json()

    def contest(self, n: int) -> dict:
        r = self.http.get(f"{self.base}/{n}")
        r.raise_for_status()
        return r.json()


# ---------------------------------------------------------------------------
# Gravação
# ---------------------------------------------------------------------------


def _finish(db: Session, lg: ImportLog, message: str | None = None) -> ImportLog:
    lg.finished_at = datetime.now(timezone.utc)
    if lg.status == "running":
        if lg.errors and lg.inserted:
            lg.status = "partial"
        elif lg.errors and not lg.inserted and not lg.duplicates:
            lg.status = "failed"
        else:
            lg.status = "success"
    lg.message = message
    db.commit()
    log.info("import finished", extra={"import_id": lg.id, "status": lg.status, "inserted": lg.inserted})
    return lg


def store(db: Session, rules: LotteryRules, items: list[DrawIn], lg: ImportLog, source: str, detail: str | None = None) -> None:
    for d in items:
        existing = db.scalar(select(Draw).where(Draw.lottery == rules.slug, Draw.contest == d.contest))
        if existing:
            if sorted(existing.numbers) == d.numbers and (d.draw_date is None or existing.draw_date == d.draw_date):
                lg.duplicates += 1
            else:
                pending = db.scalars(select(DrawRevision.new_numbers).where(DrawRevision.draw_id == existing.id,
                                                                            DrawRevision.status == "pending")).all()
                if d.numbers not in [sorted(p) for p in pending]:
                    db.add(DrawRevision(draw_id=existing.id, old_numbers=existing.numbers, new_numbers=d.numbers,
                                        old_date=existing.draw_date, new_date=d.draw_date, source=source))
                lg.conflicts += 1
            continue
        db.add(Draw(lottery=rules.slug, contest=d.contest, draw_date=d.draw_date, numbers=d.numbers,
                    numbers_draw_order=d.draw_order, source=source, source_detail=detail, import_log_id=lg.id))
        lg.inserted += 1
    db.commit()


def import_csv(db: Session, lottery: str, content: str, filename: str = "upload.csv", strict: bool = True) -> ImportLog:
    """Formatos aceitos (cabeçalho obrigatório, separador , ou ;):
    ``concurso,data,dezenas`` (dezenas separadas por espaço ou -) ou
    ``concurso,data,d1..d15`` / ``bola1..bola15``.
    """
    rules = get_rules(lottery)
    lg = ImportLog(lottery=lottery, source="csv_manual", errors=[])
    db.add(lg)
    db.commit()
    sample = content[:2048]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(content), delimiter=delim)
    fields = [f.strip().lower() for f in (reader.fieldnames or [])]
    reader.fieldnames = fields
    if "concurso" not in fields:
        lg.status = "failed"
        lg.errors = ["Cabeçalho sem coluna 'concurso'"]
        return _finish(db, lg, "Arquivo rejeitado")
    ball_cols = [c for c in fields if c.startswith(("bola", "d")) and c[-1].isdigit() and c not in ("data",)]
    items, errors, seen = [], [], set()
    for line, row in enumerate(reader, start=2):
        try:
            if "dezenas" in row and row["dezenas"]:
                nums = [int(x) for x in row["dezenas"].replace("-", " ").replace(",", " ").split()]
            else:
                nums = [int(row[c]) for c in ball_cols if row.get(c)]
            d = validate_draw(rules, DrawIn(int(row["concurso"]), parse_date(row.get("data")), nums))
            if d.contest in seen:
                raise ValidationError(f"Concurso {d.contest} repetido no arquivo")
            seen.add(d.contest)
            items.append(d)
        except (ValueError, KeyError) as e:
            errors.append(f"linha {line}: {e}")
    lg.errors = errors[:200]
    lg.rejected = len(errors)
    if strict and errors:
        lg.status = "failed"
        return _finish(db, lg, "Arquivo rejeitado por erros de validação (modo estrito)")
    store(db, rules, items, lg, "csv_manual", filename)
    return _finish(db, lg)


def sync_caixa(db: Session, lottery: str, client: CaixaClient | None = None, max_fetch: int = 100, delay_s: float = 0.3) -> ImportLog:
    rules = get_rules(lottery)
    lg = ImportLog(lottery=lottery, source="caixa_api", errors=[])
    db.add(lg)
    db.commit()
    client = client or CaixaClient(lottery)
    try:
        latest = validate_draw(rules, parse_caixa(client.latest()))
    except Exception as e:  # noqa: BLE001 — qualquer falha da fonte é registrada
        lg.status = "failed"
        lg.errors = [f"Fonte oficial indisponível: {type(e).__name__}: {e}"]
        log.warning("caixa unavailable", extra={"error": str(e)})
        return _finish(db, lg, "Fonte oficial indisponível. Utilize a importação manual por CSV.")
    have = set(db.scalars(select(Draw.contest).where(Draw.lottery == lottery)))
    missing = [n for n in range(1, latest.contest) if n not in have][-max_fetch:]
    items = [latest]
    for n in missing:
        try:
            items.append(validate_draw(rules, parse_caixa(client.contest(n))))
        except Exception as e:  # noqa: BLE001
            lg.errors = [*lg.errors, f"concurso {n}: {type(e).__name__}: {e}"]
        if delay_s:
            time.sleep(delay_s)
    store(db, rules, items, lg, "caixa_api", client.base)
    remaining = len([n for n in range(1, latest.contest) if n not in have]) - len(missing)
    return _finish(db, lg, f"{remaining} concursos ainda pendentes; execute novamente." if remaining > 0 else None)


def integrity(db: Session, lottery: str) -> dict:
    rules = get_rules(lottery)
    contests = sorted(db.scalars(select(Draw.contest).where(Draw.lottery == lottery)))
    gaps = []
    if contests:
        s = set(contests)
        gaps = [n for n in range(contests[0], contests[-1] + 1) if n not in s]
    invalid = 0
    for nums in db.scalars(select(Draw.numbers).where(Draw.lottery == lottery)):
        if len(nums) != rules.drawn or len(set(nums)) != rules.drawn or any(not 1 <= n <= rules.universe for n in nums):
            invalid += 1
    by_source = dict(db.execute(select(Draw.source, func.count()).where(Draw.lottery == lottery).group_by(Draw.source)).all())
    last = db.scalar(select(ImportLog).where(ImportLog.lottery == lottery).order_by(ImportLog.id.desc()).limit(1))
    last_ok = db.scalar(select(ImportLog).where(ImportLog.lottery == lottery, ImportLog.status.in_(("success", "partial")))
                        .order_by(ImportLog.id.desc()).limit(1))
    pending = db.scalar(select(func.count()).select_from(DrawRevision).join(Draw, Draw.id == DrawRevision.draw_id)
                        .where(Draw.lottery == lottery, DrawRevision.status == "pending"))
    dates = db.execute(select(func.min(Draw.draw_date), func.max(Draw.draw_date)).where(Draw.lottery == lottery)).one()
    return {
        "lottery": lottery,
        "total_draws": len(contests),
        "first_contest": contests[0] if contests else None,
        "last_contest": contests[-1] if contests else None,
        "first_date": str(dates[0]) if dates[0] else None,
        "last_date": str(dates[1]) if dates[1] else None,
        "missing_contests": gaps[:500],
        "missing_count": len(gaps),
        "missing_before_first": contests[0] - 1 if contests else None,
        "invalid_draws": invalid,
        "pending_conflicts": pending,
        "by_source": by_source,
        "last_import": _log_dict(last),
        "last_successful_import": _log_dict(last_ok),
        "status": "empty" if not contests else ("ok" if not gaps and not invalid and not pending and contests[0] == 1 else "attention"),
    }


def _log_dict(lg: ImportLog | None) -> dict | None:
    if not lg:
        return None
    return {"id": lg.id, "source": lg.source, "status": lg.status, "started_at": lg.started_at.isoformat(),
            "finished_at": lg.finished_at.isoformat() if lg.finished_at else None, "inserted": lg.inserted,
            "duplicates": lg.duplicates, "conflicts": lg.conflicts, "rejected": lg.rejected,
            "errors": lg.errors[:20], "message": lg.message}


def apply_revision(db: Session, revision_id: int, user_id: int, accept: bool) -> DrawRevision:
    rev = db.get(DrawRevision, revision_id)
    if not rev or rev.status != "pending":
        raise ValueError("Revisão inexistente ou já resolvida")
    if accept:
        d = db.get(Draw, rev.draw_id)
        d.numbers = rev.new_numbers
        if rev.new_date:
            d.draw_date = rev.new_date
    rev.status = "applied" if accept else "rejected"
    rev.resolved_at = datetime.now(timezone.utc)
    rev.resolved_by = user_id
    db.commit()
    return rev


if __name__ == "__main__":  # rotina de atualização (cron / systemd timer)
    import argparse

    from app.db import SessionLocal
    from app.engine.audit import evaluate_pending
    from app.logging_setup import setup_logging

    setup_logging()
    ap = argparse.ArgumentParser(description="Sincroniza resultados oficiais da CAIXA")
    ap.add_argument("--lottery", default="lotofacil")
    ap.add_argument("--max-fetch", type=int, default=100)
    a = ap.parse_args()
    with SessionLocal() as db:
        lg = sync_caixa(db, a.lottery, max_fetch=a.max_fetch)
        evaluated = evaluate_pending(db, a.lottery)
        print({"status": lg.status, "inserted": lg.inserted, "errors": lg.errors[:5], "message": lg.message, "evaluated": evaluated})
