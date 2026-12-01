"""Central de notificações (somente no painel).

Regras: nada de incentivo a gastos ou a novas apostas; toda notificação de resultado
informa a classificação da fonte; deduplicação por (usuário, chave).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import Notification, NotificationPref, User

CATEGORIES = {
    "novo_resultado": "Novo resultado disponível",
    "conferencia": "Conferência concluída",
    "validacao_oficial": "Resultado validado oficialmente",
    "divergencia": "Divergência encontrada",
    "sincronizacao_indisponivel": "Sincronização indisponível",
    "historico_atualizado": "Histórico atualizado",
}
ADMIN_ONLY = {"sincronizacao_indisponivel", "historico_atualizado"}


def prefs(db: Session, user_id: int) -> dict[str, bool]:
    p = db.get(NotificationPref, user_id)
    base = {c: True for c in CATEGORIES}
    if p and p.categories:
        base.update({k: bool(v) for k, v in p.categories.items() if k in CATEGORIES})
    return base


def set_prefs(db: Session, user_id: int, values: dict) -> dict[str, bool]:
    clean = {k: bool(v) for k, v in values.items() if k in CATEGORIES}
    p = db.get(NotificationPref, user_id)
    if p:
        p.categories = {**(p.categories or {}), **clean}
        p.updated_at = datetime.now(timezone.utc)
    else:
        db.add(NotificationPref(user_id=user_id, categories=clean, updated_at=datetime.now(timezone.utc)))
    db.commit()
    return prefs(db, user_id)


def audience(db: Session, admins_only: bool = False) -> list[int]:
    q = select(User.id).where(User.role != "deleted")
    if admins_only:
        q = q.where(User.role == "admin")
    return list(db.scalars(q))


def notify(db: Session, user_ids, category: str, title: str, body: str, dedup_key: str, link: str | None = None,
           lottery: str | None = None, contest: int | None = None, data: dict | None = None) -> int:
    """Cria notificações respeitando preferências; duplicadas (mesma chave) são ignoradas no banco."""
    assert category in CATEGORIES
    created = 0
    t = datetime.now(timezone.utc)
    for uid in set(user_ids):
        if not prefs(db, uid).get(category, True):
            continue
        r = db.execute(pg_insert(Notification).values(
            user_id=uid, category=category, title=title[:200], body=body, link=link, lottery=lottery, contest=contest,
            dedup_key=dedup_key[:160], data=data, created_at=t).on_conflict_do_nothing(constraint="uq_notification_dedup")
            .returning(Notification.id))
        created += len(r.fetchall())  # rowcount não é confiável com ON CONFLICT neste driver
    db.commit()
    return created


def as_dict(n: Notification) -> dict:
    return {"id": n.id, "category": n.category, "category_label": CATEGORIES.get(n.category, n.category), "title": n.title,
            "body": n.body, "link": n.link, "lottery": n.lottery, "contest": n.contest, "data": n.data,
            "created_at": n.created_at.isoformat(), "read_at": n.read_at.isoformat() if n.read_at else None}
