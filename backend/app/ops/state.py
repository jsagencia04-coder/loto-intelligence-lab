"""Estado operacional persistido no PostgreSQL (sobrevive a reinicializações)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import SystemState

DEFAULT_SCHEDULE = {
    "version": 2,
    "timezone": "America/Sao_Paulo",
    # Calendário CAIXA vigente desde 19/07/2026: sorteios de segunda a sexta às 21h e aos domingos às 11h;
    # sem sorteios aos sábados e feriados nacionais (fonte: loterias.caixa.gov.br/Paginas/regras-sorteios.aspx).
    # Dias: 0=segunda … 6=domingo. Sábado fica no intervalo padrão (de hora em hora).
    "windows": [
        {"name": "sorteios noturnos (seg–sex, 21h)", "days": [0, 1, 2, 3, 4], "start": "20:00", "end": "23:59", "every_min": 10},
        {"name": "sorteio de domingo (11h)", "days": [6], "start": "10:00", "end": "14:00", "every_min": 10},
    ],
    "default_every_min": 60,
    # exceções (concursos especiais, feriados, mudanças de calendário): {"date": "AAAA-MM-DD", "start", "end", "every_min"}
    "special": [],
    "source": "https://loterias.caixa.gov.br/Paginas/regras-sorteios.aspx",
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
    return get(db, "schedule", None) or DEFAULT_SCHEDULE


def paused(db: Session) -> bool:
    return bool((get(db, "sync_control", {}) or {}).get("paused"))
