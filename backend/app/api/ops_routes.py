"""Central operacional (somente administradores)."""
from __future__ import annotations

import threading
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.data import rules_or_404
from app.db import SessionLocal, get_db
from app.ingestion import independent, service
from app.models import Draw, GameCheck, ImportJob, ImportLog, User, UserGame
from app.ops import pipeline, schedule, state, worker
from app.results import conference
from app.security import require_admin

router = APIRouter(prefix="/api/ops", tags=["central operacional"])
_bg_lock = threading.Lock()


def _age_s(iso: str | None) -> float | None:
    if not iso:
        return None
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()


def _check_http(url: str) -> dict:
    try:
        r = httpx.get(url, timeout=3)
        return {"ok": r.status_code < 500, "http_status": r.status_code}
    except httpx.HTTPError as e:
        return {"ok": False, "error": type(e).__name__}


@router.get("/{lottery}/status")
def status(lottery: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rules_or_404(lottery)
    s = get_settings()
    integ = service.integrity(db, lottery)
    w = state.get(db, "worker", {}) or {}
    wl = state.get(db, f"worker:{lottery}", {}) or {}
    hb_age = _age_s(w.get("heartbeat_at"))
    try:
        pg = {"ok": True, "version": db.execute(text("SHOW server_version")).scalar(),
              "size": db.execute(text("SELECT pg_size_pretty(pg_database_size(current_database()))")).scalar()}
    except Exception as e:  # noqa: BLE001
        pg = {"ok": False, "error": type(e).__name__}
    jobs = db.scalars(select(ImportJob).where(ImportJob.lottery == lottery).order_by(ImportJob.id.desc()).limit(5)).all()
    logs = db.scalars(select(ImportLog).where(ImportLog.lottery == lottery).order_by(ImportLog.id.desc()).limit(30)).all()
    providers = integ["providers"]
    latest_available = max([p.get("latest_contest_seen") or 0 for p in providers] or [0]) or None
    last_err = next(({"provider": l.provider, "at": service._iso(l.started_at), "kind": l.error_kind, "http_status": l.http_status,
                      "message": l.message} for l in logs if l.status == "failed"), None)
    resp = [{"provider": l.provider, "at": service._iso(l.started_at), "duration_ms": l.duration_ms,
             "elapsed_ms": (l.diagnostics or {}).get("elapsed_ms")} for l in logs if l.status in ("success", "partial")][:10]
    return {
        "lottery": lottery, "now": datetime.now(timezone.utc).isoformat(),
        "providers": providers, "latest_available_contest": latest_available,
        "last_official_contest": integ["last_official_contest"], "total_draws": integ["total_draws"],
        "last_contest": integ["last_contest"], "missing_count": integ["missing_count"] + (integ["missing_before_first"] or 0),
        "pending_contests": integ["pending_contests"], "divergences": integ["divergences"],
        "pending_conflicts": integ["pending_conflicts"], "by_status": integ["by_status"],
        "worker": {"heartbeat_at": w.get("heartbeat_at"), "heartbeat_age_s": hb_age,
                   "alive": hb_age is not None and hb_age < max(180, 4 * s.worker_tick_s),
                   "next_run_at": wl.get("next_run_at") or w.get("next_run_at"), "interval_reason": w.get("interval_reason"),
                   "last_run": wl.get("last_run"), "paused": state.paused(db), "host": w.get("host")},
        "runs": (state.get(db, f"runs:{lottery}", {}) or {}).get("items", [])[::-1][:30],
        "last_error": last_err, "response_times": resp,
        "jobs": [independent.job_dict(j) for j in jobs],
        "import_logs": [service._log_dict(l) for l in logs[:15]],
        "services": {
            "backend": {"ok": True},
            "postgres": pg,
            "worker": {"ok": hb_age is not None and hb_age < max(180, 4 * s.worker_tick_s),
                       "note": "inferido pelo heartbeat gravado no PostgreSQL"},
            "frontend": _check_http(s.frontend_internal_url) if s.frontend_internal_url else {"ok": None, "note": "não configurado"},
            "docker": {"note": "O backend não tem acesso ao Docker (por segurança, sem montar o socket); "
                               "o estado de cada serviço é inferido pelas verificações acima."},
        },
        "ai": {"provider": s.ai_provider, "configured": bool(s.anthropic_api_key), "model": s.anthropic_model if s.anthropic_api_key else None},
        "schedule": state.schedule(db),
        "counts": {"user_games": db.scalar(select(func.count()).select_from(UserGame)),
                   "game_checks": db.scalar(select(func.count()).select_from(GameCheck))},
    }


@router.post("/{lottery}/sync-now")
def sync_now(lottery: str, _: dict | None = None, admin: User = Depends(require_admin)):
    rules_or_404(lottery)
    out = worker.run_once(lottery, trigger="manual", user_id=admin.id)
    if out["status"] == "ocupado":
        raise HTTPException(409, out["message"])
    return out


class ConnIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = "independente"


@router.post("/{lottery}/test-connection")
def test_connection(lottery: str, body: ConnIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    rules_or_404(lottery)
    if body.provider == "caixa":
        return service.test_connection(db, lottery, user_id=admin.id)
    if body.provider == "independente":
        try:
            return independent.test_connection(db, lottery, user_id=admin.id)
        except RuntimeError as e:
            raise HTTPException(409, str(e)) from e
    raise HTTPException(422, "provider deve ser 'independente' ou 'caixa'")


def _bg_history(lottery: str, user_id: int):
    try:
        with worker.run_lock(), SessionLocal() as db:
            job = independent.run_history_import(db, lottery, user_id=user_id, force=True)
            pipeline.after_ingest(db, lottery, getattr(job, "result", None), history=True)
    except worker.Busy:
        pass
    finally:
        _bg_lock.release()


@router.post("/{lottery}/import-history", status_code=202)
def import_history(lottery: str, _: dict | None = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Inicia (ou retoma do checkpoint) a importação histórica em segundo plano."""
    rules_or_404(lottery)
    if not get_settings().independent_enabled:
        raise HTTPException(409, "Fonte independente desabilitada")
    if not _bg_lock.acquire(blocking=False):
        raise HTTPException(409, "Importação já em andamento")
    threading.Thread(target=_bg_history, args=(lottery, admin.id), daemon=True).start()
    return {"started": True, "job": independent.job_dict(independent.active_job(db, lottery))}


@router.get("/jobs/{jid}")
def job(jid: int, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    j = db.get(ImportJob, jid)
    if not j:
        raise HTTPException(404, "Job não encontrado")
    return independent.job_dict(j)


@router.get("/{lottery}/jobs/latest")
def latest_job(lottery: str, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    j = db.scalar(select(ImportJob).where(ImportJob.lottery == lottery).order_by(ImportJob.id.desc()).limit(1))
    return independent.job_dict(j)


@router.post("/{lottery}/reprocess-checks")
def reprocess(lottery: str, _: dict | None = None, contest: int | None = Query(None, ge=1), db: Session = Depends(get_db),
              admin: User = Depends(require_admin)):
    """Reconfere registros. Só grava nova conferência quando o resultado mudou (impressão digital diferente)."""
    rules_or_404(lottery)
    q = select(UserGame.reference_contest).where(UserGame.lottery == lottery).distinct()
    if contest:
        q = q.where(UserGame.reference_contest == contest)
    contests = list(db.scalars(q))
    out = conference.check_contests(db, lottery, contests, reason=f"reprocessamento manual (admin #{admin.id})")
    return {"contests": len(contests), "checks_created": out["created"]}


@router.post("/sync/pause")
def pause(_: dict | None = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return state.merge(db, "sync_control", paused=True, by=admin.id, at=datetime.now(timezone.utc).isoformat())


@router.post("/sync/resume")
def resume(_: dict | None = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return state.merge(db, "sync_control", paused=False, by=admin.id, at=datetime.now(timezone.utc).isoformat())


@router.get("/schedule")
def get_schedule(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return state.schedule(db)


@router.post("/schedule")
def set_schedule(cfg: dict, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    try:
        schedule.validate(cfg)
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(422, f"Agenda inválida: {e}") from e
    return state.put(db, "schedule", cfg)


@router.post("/schedule/reset")
def reset_schedule(_: dict | None = None, db: Session = Depends(get_db), __: User = Depends(require_admin)):
    return state.put(db, "schedule", state.DEFAULT_SCHEDULE)
