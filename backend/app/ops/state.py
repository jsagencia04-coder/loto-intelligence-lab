"""Estado operacional persistido no PostgreSQL (sobrevive a reinicializações)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import SystemState

SCHEDULE_VERSION = 3
DEFAULT_SCHEDULE = {
    "version": SCHEDULE_VERSION,
    "timezone": "America/Sao_Paulo",
    # Todas as modalidades são verificadas a cada 30 minutos, 24 horas por dia. Nas janelas de sorteio
    # (noites de segunda a sábado e domingo de manhã) a verificação passa a cada 10 minutos, para que
    # o resultado apareça poucos minutos depois de publicado. Dias: 0=segunda … 6=domingo.
    "windows": [
        {"name": "sorteios noturnos (seg–sáb)", "days": [0, 1, 2, 3, 4, 5], "start": "20:00", "end": "23:59", "every_min": 10},
        {"name": "sorteio de domingo", "days": [6], "start": "10:00", "end": "14:00", "every_min": 10},
    ],
    "default_every_min": 30,
    # exceções (concursos especiais, feriados, mudanças de calendário): {"date": "AAAA-MM-DD", "start", "end", "every_min"}
    "special": [],
}


def get(db: Session, key: str, default=None):
    row = db.get(SystemState, key)
    return row.value if row else default


def put(db: Session, key: str, value: dict) -> dict:
    db.execute(pg_insert(SystemState).values(key=key, value=value, updated_at=datetime.now(timezone.utc))
               .on_conflict_do_update(index_elements=["key"], set_={"value": value, "updated_at": datetime.now(timezone.utc)}))
    db.commit()
    return value


def merge(db: Session, key: str, **fields) -> dict:
    v = dict(get(db, key, {}) or {})
    v.update(fields)
    return put(db, key, v)


def schedule(db: Session) -> dict:
    """Agenda vigente. Versões antigas gravadas no banco (antes da multimodalidade) são substituídas."""
    cur = get(db, "schedule", None)
    if not cur or int(cur.get("version", 0)) < SCHEDULE_VERSION:
        return DEFAULT_SCHEDULE
    return cur


def paused(db: Session) -> bool:
    return bool((get(db, "sync_control", {}) or {}).get("paused"))
