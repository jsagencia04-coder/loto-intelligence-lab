"""Worker de sincronização (processo próprio, independente do frontend e do navegador).

- Agenda em America/Sao_Paulo (configurável pelo painel); sincroniza também na inicialização.
- Uma execução por vez: bloqueio consultivo do PostgreSQL (vale entre processos e réplicas).
- Retentativas, Retry-After, timeout e circuit breaker ficam na camada de provedores.
- Estado (última execução, próxima, resultado, erro) persistido em ``system_state``.
- Retomada automática após reinicialização: jobs interrompidos continuam do checkpoint.
"""
from __future__ import annotations

import logging
import os
import signal
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import func, select, text

from app.config import get_settings
from app.db import SessionLocal, engine
from app.ingestion import independent
from app.lotteries.registry import REGISTRY, get_rules
from app.models import Draw
from app.ops import pipeline, schedule, state

log = logging.getLogger("loto.worker")
LOCK_KEY = 8_100_001
_stop = False


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Busy(RuntimeError):
    pass


@contextmanager
def run_lock():
    """Bloqueio de execuções concorrentes (worker, botão 'Sincronizar agora', importação histórica)."""
    conn = engine().connect()
    try:
        got = conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY}).scalar()
        if not got:
            raise Busy("Já existe uma sincronização em andamento")
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
    finally:
        conn.close()


def _needs_history(db, lottery: str) -> bool:
    n, last = db.execute(select(func.count(), func.max(Draw.contest)).where(Draw.lottery == lottery)).one()
    if independent.active_job(db, lottery):
        return True
    return n == 0 or (last or 0) - n > 30  # base vazia ou muitas lacunas: carga em lotes


def run_once(lottery: str = "lotofacil", trigger: str = "agendada", user_id: int | None = None,
             independent_provider=None) -> dict:
    """Uma rodada completa de sincronização. Retorna um resumo (também gravado em system_state)."""
    cfg = get_settings()
    t0 = time.monotonic()
    summary: dict = {"trigger": trigger, "lottery": lottery, "started_at": utcnow().isoformat(), "steps": []}
    with SessionLocal() as db:
        if trigger != "manual" and state.paused(db):
            summary.update(status="pausada", message="Sincronização automática pausada pelo administrador")
            state.merge(db, f"worker:{lottery}", last_skip=summary)
            return summary
    try:
        with run_lock(), SessionLocal() as db:
            get_rules(lottery)
            agg = {"inserted": [], "validated": [], "diverged": []}
            history_job = None
            ok_any = False
            # 1) carga histórica / retomada
            if cfg.independent_enabled and _needs_history(db, lottery):
                job = independent.run_history_import(db, lottery, provider=independent_provider, user_id=user_id)
                history_job = independent.job_dict(job)
                summary["steps"].append({"step": "historico", "status": job.status, "inserted": job.inserted,
                                         "error": job.error})
                ok_any |= job.status == "completed"
                hres = getattr(job, "result", None) or {}
                pipeline_out = pipeline.after_ingest(db, lottery, hres, history=True)
                summary["steps"].append({"step": "pos-historico", **pipeline_out})
            if time.monotonic() - t0 > cfg.worker_run_timeout_s:
                raise TimeoutError("tempo máximo da rodada excedido")
            # 2) fonte independente (a integração direta com a API interna da CAIXA foi removida)
            if cfg.independent_enabled:
                lg2 = independent.sync_independent(db, lottery, provider=independent_provider, user_id=user_id)
                summary["steps"].append({"step": "independente", "status": lg2.status, "http_status": lg2.http_status,
                                         "error_kind": lg2.error_kind, "inserted": lg2.inserted,
                                         "duration_ms": lg2.duration_ms})
                ok_any |= lg2.status in ("success", "partial")
                for k in agg:
                    agg[k] += (getattr(lg2, "result", None) or {}).get(k, [])
                if lg2.status == "failed":
                    pipeline.notify_unavailable(db, lottery, lg2.provider, lg2.error_kind, lg2.message,
                                                utcnow().date().isoformat())
            post = pipeline.after_ingest(db, lottery, agg)
            summary["steps"].append({"step": "pos-processamento", **post})
            have = sorted(db.scalars(select(Draw.contest).where(Draw.lottery == lottery)))
            hs = set(have)
            missing = [n for n in range(1, (have[-1] if have else 0) + 1) if n not in hs]
            summary.update(status="ok" if ok_any else "falha", new_contests=sorted(set(agg["inserted"])),
                           history_job=history_job, total=len(have), last_contest=have[-1] if have else None,
                           missing_count=len(missing), missing=missing[:50])
    except Busy as e:
        summary.update(status="ocupado", message=str(e))
    except Exception as e:  # nunca derruba o worker; registra
        log.exception("falha na rodada")
        summary.update(status="erro", message=f"{type(e).__name__}: {e}"[:500])
    summary["finished_at"] = utcnow().isoformat()
    summary["duration_ms"] = int((time.monotonic() - t0) * 1000)
    with SessionLocal() as db:
        if summary["status"] != "ocupado":
            hist = list((state.get(db, f"runs:{lottery}", {}) or {}).get("items", []))[-49:]
            hist.append({k: summary.get(k) for k in ("trigger", "started_at", "finished_at", "duration_ms", "status",
                                                     "message", "new_contests", "last_contest", "missing_count")})
            state.put(db, f"runs:{lottery}", {"items": hist})
            state.merge(db, f"worker:{lottery}", last_run=summary)
    log.info("rodada de sincronização", extra={k: summary.get(k) for k in ("trigger", "status", "duration_ms", "last_contest")})
    return summary


def heartbeat(db, lottery: str, next_at: datetime, reason: str) -> None:
    state.merge(db, "worker", heartbeat_at=utcnow().isoformat(), pid=os.getpid(), next_run_at=next_at.isoformat(),
                interval_reason=reason, host=os.uname().nodename)
    state.merge(db, f"worker:{lottery}", next_run_at=next_at.isoformat())


_last_commercial = 0.0


def _commercial_tick() -> None:
    """A cada ~5 min: envio de e-mails pendentes e manutenção das assinaturas (expirações, tolerância, reconciliação)."""
    global _last_commercial
    if time.monotonic() - _last_commercial < 300:
        return
    _last_commercial = time.monotonic()
    try:
        from app.billing import service as billing
        from app.comms import email as mail

        with SessionLocal() as db:
            hk = billing.housekeeping(db)
            fl = mail.flush(db)
        if any(hk.values()) or fl.get("sent") or fl.get("failed"):
            log.info("rotina comercial", extra={"housekeeping": hk, "emails": fl})
    except Exception:  # noqa: BLE001 — nunca derruba o agendador de resultados
        log.exception("rotina comercial falhou")


def lotteries() -> list[str]:
    env = os.environ.get("WORKER_LOTTERIES", "").strip()
    if env and env.lower() != "all":
        return [x.strip() for x in env.split(",") if x.strip() in REGISTRY]
    return [r.slug for r in REGISTRY.values() if r.validated]


def run_round(trigger: str) -> list[dict]:
    """Uma rodada para todas as modalidades (uma de cada vez, com o mesmo bloqueio)."""
    out = []
    for lot in lotteries():
        if _stop:
            break
        out.append(run_once(lot, trigger=trigger))
    return out


def main() -> None:
    from app.logging_setup import setup_logging

    setup_logging()
    cfg = get_settings()

    def _sig(*_):
        global _stop
        _stop = True
    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    with SessionLocal() as db:
        n = independent.recover_interrupted(db, stale_minutes=2)
        if n:
            log.warning("jobs interrompidos serão retomados", extra={"jobs": n})
    last_run: datetime | None = None  # None => executa já na inicialização
    lots = lotteries()
    log.info("worker iniciado", extra={"lotteries": lots, "tick_s": cfg.worker_tick_s})
    while not _stop:
        now = utcnow()
        with SessionLocal() as db:
            sch = state.schedule(db)
            nxt = schedule.next_run(last_run, now, sch)
            for lot in lots:
                heartbeat(db, lot, nxt, schedule.interval_minutes(now, sch)[1])
        _commercial_tick()
        if now >= nxt:
            run_round("agendada" if last_run else "inicialização")
            last_run = utcnow()
            with SessionLocal() as db:
                nxt = schedule.next_run(last_run, last_run, state.schedule(db))
                for lot in lots:
                    heartbeat(db, lot, nxt, "após execução")
        for _ in range(int(cfg.worker_tick_s)):
            if _stop:
                break
            time.sleep(1)
    log.info("worker encerrado")


if __name__ == "__main__":
    main()
