"""Fonte independente: sincronização incremental e importação histórica em lotes.

- Os resultados gravados por esta fonte ficam classificados como FONTE INDEPENDENTE
  até a conferência documental com a CAIXA (arquivo oficial ou API oficial).
- Importação histórica: uma única consulta de histórico completo quando o fornecedor
  suporta; caso contrário, consultas sequenciais por concurso (nunca simultâneas),
  com pausa entre requisições. Em ambos os casos o processamento é feito em lotes,
  com checkpoint gravado após cada lote: uma interrupção retoma do último lote salvo.
- Idempotente: concursos já existentes iguais são contados como duplicados; diferentes
  viram divergência (sem sobrescrever).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ingestion import service as S
from app.ingestion.providers import (
    DrawIn,
    IndependentApiProvider,
    ProviderError,
    ValidationError,
    independent_provider,
    parse_loteriascaixa,
)
from app.lotteries.registry import get_rules
from app.models import Draw, ImportJob, ImportLog

log = logging.getLogger("loto.independent")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _provider(lottery: str, provider: IndependentApiProvider | None) -> IndependentApiProvider:
    p = provider or independent_provider(lottery)
    if p is None:
        raise RuntimeError("Fonte independente desabilitada (INDEPENDENT_ENABLED=false)")
    return p


def test_connection(db: Session, lottery: str, provider: IndependentApiProvider | None = None,
                    user_id: int | None = None) -> dict:
    """Uma requisição (sem novas tentativas), sem gravar resultados."""
    rules = get_rules(lottery)
    p = _provider(lottery, provider)
    p.max_retries = 0
    st = S.provider_state(db, lottery, p.name)
    lg = ImportLog(lottery=lottery, source=p.name, provider=p.name, errors=[], user_id=user_id, started_at=S.now(), dry_run=True)
    db.add(lg)
    db.commit()
    try:
        d = S.validate_draw(rules, p.fetch_latest())
        S._record_success(db, st, records=0, latest=d.contest)
        lg.status, lg.http_status = "success", 200
        res = {"ok": True, "latest_contest": d.contest, "latest_date": str(d.draw_date) if d.draw_date else None,
               "has_draw_order": bool(d.draw_order), "has_prizes": bool(d.prizes)}
    except ProviderError as e:
        S._record_failure(db, st, e)
        lg.status, lg.http_status, lg.error_kind, lg.errors = "failed", e.http_status, e.kind, [str(e)]
        res = {"ok": False, "error_kind": e.kind, "http_status": e.http_status, "message": str(e)}
    except ValidationError as e:
        S._record_failure(db, st, ProviderError("invalid_response", str(e), 200))
        lg.status, lg.http_status, lg.error_kind, lg.errors = "failed", 200, "invalid_response", [str(e)]
        res = {"ok": False, "error_kind": "invalid_response", "http_status": 200, "message": str(e)}
    lg.diagnostics = p.last_diagnostics
    S._finish(db, lg, "Teste de conexão da fonte independente (nenhum resultado gravado)")
    return {**res, "diagnostics": p.last_diagnostics, "provider": S.provider_status_dict(st), "import_id": lg.id}


# ---------------------------------------------------------------------------
# Importação histórica com checkpoint
# ---------------------------------------------------------------------------


def active_job(db: Session, lottery: str) -> ImportJob | None:
    return db.scalar(select(ImportJob).where(ImportJob.lottery == lottery, ImportJob.kind == "history",
                                             ImportJob.status.in_(("running", "interrupted", "failed")))
                     .order_by(ImportJob.id.desc()).limit(1))


def recover_interrupted(db: Session, stale_minutes: float = 10) -> int:
    """Na inicialização: jobs 'running' sem atualização recente foram interrompidos (retomáveis)."""
    lim = _now() - timedelta(minutes=stale_minutes)
    n = 0
    for j in db.scalars(select(ImportJob).where(ImportJob.status == "running")):
        if S._aware(j.updated_at) < lim:
            j.status, j.error = "interrupted", "Interrompido (reinicialização); será retomado do checkpoint."
            n += 1
    db.commit()
    return n


def job_dict(j: ImportJob | None) -> dict | None:
    if not j:
        return None
    total = (j.expected_last or 0) - (j.expected_first or 1) + 1 if j.expected_last else None
    return {"id": j.id, "lottery": j.lottery, "provider": j.provider, "status": j.status, "mode": j.mode,
            "expected_first": j.expected_first, "expected_last": j.expected_last, "expected_total": total,
            "checkpoint_contest": j.checkpoint_contest, "processed": j.processed,
            "progress": round(min(1.0, j.processed / total), 4) if total else None,
            "inserted": j.inserted, "duplicates": j.duplicates, "conflicts": j.conflicts, "rejected": j.rejected,
            "rejections": (j.rejections or [])[:50], "batch_size": j.batch_size, "report": j.report, "error": j.error,
            "started_at": S._iso(j.started_at), "updated_at": S._iso(j.updated_at), "finished_at": S._iso(j.finished_at)}


def run_history_import(db: Session, lottery: str, provider: IndependentApiProvider | None = None, user_id: int | None = None,
                       batch_size: int | None = None, max_batches: int | None = None, delay_s: float | None = None,
                       on_progress=None, force: bool = False) -> ImportJob:
    """Importa (ou retoma) o histórico completo. ``max_batches`` permite interromper de propósito (testes)."""
    rules = get_rules(lottery)
    p = _provider(lottery, provider)
    cfg = get_settings()
    st = S.provider_state(db, lottery, p.name)
    job = active_job(db, lottery)
    if S.is_suspended(st) and not force:
        if job:
            job.error = f"Fonte suspensa até {S._aware(st.suspended_until).isoformat()} ({st.last_error_kind}); será retomado."
            db.commit()
            job.result = {"inserted": [], "validated": [], "diverged": []}
            return job
        j = ImportJob(lottery=lottery, provider=p.name, status="failed", error="Fonte suspensa (circuit breaker); nada importado.",
                      started_at=_now(), updated_at=_now(), rejections=[])
        j.result = {"inserted": [], "validated": [], "diverged": []}
        return j  # não persistido: nenhuma tentativa foi feita
    if job is None:
        job = ImportJob(lottery=lottery, provider=p.name, kind="history", status="running", batch_size=batch_size or cfg.history_batch_size,
                        checkpoint_contest=0, processed=0, inserted=0, duplicates=0, conflicts=0, rejected=0, rejections=[],
                        user_id=user_id, started_at=_now(), updated_at=_now())
        db.add(job)
    else:
        job.status, job.error = "running", None
        if batch_size:
            job.batch_size = batch_size
    job.updated_at = _now()
    db.commit()
    lg = ImportLog(lottery=lottery, source=p.name, provider=p.name, errors=[], user_id=user_id, started_at=S.now(),
                   validation={"job_id": job.id, "resumed_from": job.checkpoint_contest})
    db.add(lg)
    db.commit()
    delay_s = cfg.independent_fetch_delay_s if delay_s is None else delay_s
    result = {"inserted": [], "validated": [], "diverged": []}

    def fail(e: ProviderError | Exception, kind: str) -> ImportJob:
        job.status, job.error, job.updated_at = "failed", f"{kind}: {e}"[:1000], _now()
        lg.status, lg.error_kind = "failed", kind
        lg.http_status = getattr(e, "http_status", None)
        lg.errors = [*lg.errors, str(e)[:500]]
        if isinstance(e, ProviderError):
            S._record_failure(db, st, e)
        lg.diagnostics = p.last_diagnostics
        S._finish(db, lg, f"Importação histórica interrompida no concurso {job.checkpoint_contest}; retomável.")
        job.result = result
        db.commit()
        return job

    # 1) descobrir o último concurso e obter o histórico
    raw_items: list[dict] | None = None
    try:
        latest = S.validate_draw(rules, p.fetch_latest())
        try:
            raw_items = p.fetch_all()
            job.mode = "bulk"
        except ProviderError as e:
            if e.kind in ("forbidden", "dns", "tls"):
                raise
            job.mode = "per_contest"  # histórico completo indisponível: uma consulta por vez
    except ProviderError as e:
        return fail(e, e.kind)
    except ValidationError as e:
        return fail(e, "invalid_response")
    job.expected_first, job.expected_last = 1, latest.contest
    lg.http_status = 200
    db.commit()

    by_contest: dict[int, dict] = {}
    if raw_items is not None:
        for it in raw_items:
            try:
                by_contest[int(it.get("concurso"))] = it
            except (TypeError, ValueError):
                job.rejected += 1
                job.rejections = [*(job.rejections or []), {"contest": None, "reason": "item sem número de concurso"}][:500]

    # 2) lotes a partir do checkpoint
    batches = 0
    start = job.checkpoint_contest + 1
    while start <= latest.contest:
        end = min(latest.contest, start + job.batch_size - 1)
        items: list[DrawIn] = []
        for n in range(start, end + 1):
            try:
                if raw_items is not None:
                    it = by_contest.get(n)
                    if it is None:
                        continue  # lacuna na fonte: reportada ao final
                    d = parse_loteriascaixa(it, lottery)
                else:
                    d = p.fetch_contest(n)
                    if delay_s:
                        time.sleep(delay_s)
                if d.contest != n:
                    raise ValidationError(f"concurso {n}: a fonte devolveu o concurso {d.contest}")
                items.append(S.validate_draw(rules, d))
            except ValidationError as e:
                job.rejected += 1
                job.rejections = [*(job.rejections or []), {"contest": n, "reason": str(e)[:300]}][:500]
            except ProviderError as e:
                if e.kind == "not_found":
                    continue
                db.rollback()
                return fail(e, e.kind)
        before = (lg.inserted, lg.duplicates, lg.conflicts)
        out = S.store(db, rules, items, lg, p.name, p.base, official=False, commit=False)
        for k in result:
            result[k].extend(out[k])
        job.inserted += lg.inserted - before[0]
        job.duplicates += lg.duplicates - before[1]
        job.conflicts += lg.conflicts - before[2]
        job.processed += end - start + 1
        job.checkpoint_contest = end
        job.updated_at = _now()
        db.commit()  # checkpoint do lote junto com os dados do lote (mesma transação)
        log.info("lote importado", extra={"job": job.id, "until": end, "inserted": job.inserted})
        if on_progress:
            on_progress(job_dict(job))
        batches += 1
        start = end + 1
        if max_batches and batches >= max_batches and start <= latest.contest:
            job.status, job.error = "interrupted", "Interrompido após o limite de lotes; retomável do checkpoint."
            db.commit()
            S._finish(db, lg, f"Importação parcial até o concurso {job.checkpoint_contest}.")
            job.result = result
            return job

    # 3) relatório final
    have = set(db.scalars(select(Draw.contest).where(Draw.lottery == lottery)))
    missing = [n for n in range(1, latest.contest + 1) if n not in have]
    pending_div = db.scalar(select(func.count()).select_from(Draw).where(Draw.lottery == lottery,
                                                                       Draw.validation_status == S.STATUS_DIVERGENT))
    job.report = {
        "expected": latest.contest, "stored_total": len(have), "inserted_this_job": job.inserted,
        "duplicates": job.duplicates, "conflicts": job.conflicts, "rejected": job.rejected,
        "missing_count": len(missing), "missing": missing[:500], "divergent_now": pending_div,
        "complete": not missing and not job.rejected,
        "statement": ("Histórico completo de 1 a %d, sem lacunas." % latest.contest) if not missing and not job.rejected
        else "Histórico INCOMPLETO: há concursos ausentes ou rejeitados (ver lista).",
        "source": p.name, "source_classification": S.STATUS_LABELS[S.STATUS_INDEPENDENT],
    }
    job.status, job.finished_at, job.updated_at = "completed", _now(), _now()
    S._record_success(db, st, records=job.inserted, latest=latest.contest)
    lg.diagnostics = p.last_diagnostics
    S._finish(db, lg, job.report["statement"])
    job.result = result
    db.commit()
    return job


# ---------------------------------------------------------------------------
# Sincronização incremental
# ---------------------------------------------------------------------------


def sync_independent(db: Session, lottery: str, provider: IndependentApiProvider | None = None, user_id: int | None = None,
                     max_fetch: int = 30, delay_s: float | None = None, force: bool = False) -> ImportLog:
    rules = get_rules(lottery)
    p = _provider(lottery, provider)
    st = S.provider_state(db, lottery, p.name)
    lg = ImportLog(lottery=lottery, source=p.name, provider=p.name, errors=[], user_id=user_id, started_at=S.now())
    db.add(lg)
    db.commit()
    lg.result = {"inserted": [], "validated": [], "diverged": []}
    if S.is_suspended(st) and not force:
        lg.status, lg.error_kind, lg.http_status = "skipped", "circuit_open", st.last_http_status
        return S._finish(db, lg, f"Fonte independente suspensa até {S._aware(st.suspended_until).isoformat()} "
                                 f"após falhas seguidas ({st.last_error_kind}).")
    delay_s = get_settings().independent_fetch_delay_s if delay_s is None else delay_s
    try:
        latest = S.validate_draw(rules, p.fetch_latest())
    except ProviderError as e:
        return S._fail(db, lg, st, e)
    except ValidationError as e:
        lg.status, lg.error_kind, lg.http_status = "failed", "invalid_response", 200
        lg.errors = [f"Resposta reprovada na validação: {e}"]
        S._record_failure(db, st, ProviderError("invalid_response", str(e), 200))
        return S._finish(db, lg, "A fonte respondeu com dados inválidos; nada foi gravado.")
    lg.http_status = 200
    have = set(db.scalars(select(Draw.contest).where(Draw.lottery == lottery)))
    missing = [n for n in range(1, latest.contest) if n not in have]
    items, stopped = [latest], None
    for n in missing[-max_fetch:]:
        try:
            d = p.fetch_contest(n)
            items.append(S.validate_draw(rules, d))
        except ProviderError as e:
            lg.errors = [*lg.errors, f"concurso {n}: {e.kind}: {e}"]
            if e.kind in ("forbidden", "rate_limited", "dns", "tls", "network", "timeout"):
                stopped = e
                break
        except ValidationError as e:
            lg.rejected += 1
            lg.errors = [*lg.errors, f"concurso {n}: {e}"]
        if delay_s:
            time.sleep(delay_s)
    lg.result = S.store(db, rules, items, lg, p.name, p.base, official=False)
    if stopped:
        S._record_failure(db, st, stopped)
        lg.error_kind = stopped.kind
    else:
        S._record_success(db, st, records=lg.inserted, latest=latest.contest)
    lg.diagnostics = p.last_diagnostics
    remaining = len(missing) - min(len(missing), max_fetch)
    return S._finish(db, lg, f"{remaining} concursos antigos ainda ausentes: use a importação histórica." if remaining > 0 else None)
