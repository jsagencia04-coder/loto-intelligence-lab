"""Worker científico (processo e contêiner próprios, separado do worker de sincronização).

Controle de recursos:
- prioridade de CPU reduzida (nice), limite de memória virtual do processo (RLIMIT_AS),
  limites de CPU/memória do contêiner (docker-compose), uma tarefa por vez;
- cada tarefa tem tempo máximo; tarefas longas gravam checkpoint e são retomadas;
- fila no PostgreSQL com FOR UPDATE SKIP LOCKED (seguro com mais de um worker).
"""
from __future__ import annotations

import logging
import os
import signal
import time
from datetime import datetime, timezone

from app.config import get_settings
from app.db import SessionLocal
from app.ops import state
from app.science import service

log = logging.getLogger("loto.science.worker")
_stop = False


def apply_limits() -> dict:
    import resource

    s = get_settings()
    out = {"nice": None, "max_memory_mb": s.science_max_memory_mb}
    try:
        out["nice"] = os.nice(s.science_nice)
    except OSError:
        pass
    lim = s.science_max_memory_mb * 1024 * 1024
    try:
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        resource.setrlimit(resource.RLIMIT_AS, (lim if hard in (-1, resource.RLIM_INFINITY) else min(lim, hard), hard))
    except (ValueError, OSError) as e:
        out["rlimit_error"] = str(e)
    return out


def main() -> None:
    from app.logging_setup import setup_logging

    setup_logging()
    s = get_settings()

    def _sig(*_):
        global _stop
        _stop = True
    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    limits = apply_limits()
    with SessionLocal() as db:
        n = service.recover_stale(db, minutes=0)  # na inicialização, tarefas 'running' ficaram órfãs
        from app.ops.worker import lotteries

        for lot in lotteries():
            service.enqueue_refresh(db, lot, reason="inicialização")
    log.info("worker científico iniciado", extra={"limits": limits, "recovered": n})
    while not _stop:
        with SessionLocal() as db:
            state.merge(db, "science_worker", heartbeat_at=datetime.now(timezone.utc).isoformat(), pid=os.getpid(), limits=limits)
            t = service.claim(db)
            if t:
                log.info("tarefa iniciada", extra={"task": t.id, "kind": t.kind, "attempt": t.attempts})
                out = service.execute(db, t)
                log.info("tarefa finalizada", extra={"task": t.id, "kind": t.kind, "status": t.status,
                                                     "ms": t.duration_ms, "cpu_s": t.cpu_seconds, "rss_mb": t.peak_rss_mb,
                                                     "error": out.get("error")})
                state.merge(db, "science_worker", last_task={"id": t.id, "kind": t.kind, "status": t.status,
                                                             "duration_ms": t.duration_ms, "at": datetime.now(timezone.utc).isoformat()})
                continue
        for _ in range(int(s.science_poll_s)):
            if _stop:
                break
            time.sleep(1)
    log.info("worker científico encerrado")


if __name__ == "__main__":
    main()
