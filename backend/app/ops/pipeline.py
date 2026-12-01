"""Pós-processamento após qualquer importação: conferências, estratégias pré-registradas e avisos."""
from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.engine.audit import evaluate_pending
from app.ingestion.service import STATUS_LABELS, STATUS_OFFICIAL
from app.lotteries.registry import get_rules
from app.models import Draw, UserGame
from app.results import conference, notify

log = logging.getLogger("loto.pipeline")


def _status_phrase(status: str) -> str:
    if status == STATUS_OFFICIAL:
        return "Resultado oficial validado."
    return f"Origem: {STATUS_LABELS.get(status, status).lower()} (não oficial); confira também no canal oficial da CAIXA."


def after_ingest(db: Session, lottery: str, result: dict | None, history: bool = False, notify_users: bool = True) -> dict:
    result = result or {}
    inserted = sorted(set(result.get("inserted", [])))
    validated = sorted(set(result.get("validated", [])))
    diverged = sorted(set(result.get("diverged", [])))
    touched = sorted(set(inserted) | set(validated) | set(diverged))
    # 1) estratégias pré-registradas (cadeia de auditoria): só registra o resultado, nunca altera o registro
    strategies = evaluate_pending(db, lottery) if inserted else 0
    # 2) conferência de MEUS JOGOS (inclui reprocessamento de validação/correção)
    conf = conference.check_contests(db, lottery, touched, reason="validação oficial" if validated and not inserted else "automática")
    if touched:  # atualização científica no worker separado (não bloqueia a sincronização)
        try:
            from app.science.service import enqueue_refresh

            enqueue_refresh(db, lottery, reason="novos dados" if inserted else "validação/correção")
        except Exception:  # noqa: BLE001 — a sincronização não depende do motor científico
            log.exception("falha ao enfileirar atualização científica")
            db.rollback()
    out = {"inserted": len(inserted), "validated": len(validated), "diverged": len(diverged),
           "strategy_outcomes": strategies, "checks_created": conf["created"], "notifications": 0}
    if not notify_users:
        return out
    n = 0
    draws = {d.contest: d for d in db.scalars(select(Draw).where(Draw.lottery == lottery, Draw.contest.in_(touched)))} if touched else {}
    # 3) novos resultados: só os mais recentes geram aviso (uma carga histórica não gera milhares de avisos)
    if inserted:
        top = db.scalar(select(func.max(Draw.contest)).where(Draw.lottery == lottery)) or 0
        recent = [c for c in inserted if c > top - get_settings().notify_recent_contests] if not history else []
        users = notify.audience(db)
        if lottery != "lotofacil":  # demais modalidades: só quem tem registros nelas (evita avisos em excesso)
            players = set(db.scalars(select(UserGame.owner_id).where(UserGame.lottery == lottery)))
            users = [u for u in users if u in players] + [u for u in notify.audience(db, admins_only=True) if u not in players]
        name = get_rules(lottery).name
        for c in recent:
            d = draws[c]
            mine = conf["per_user"]
            for uid in users:
                s = mine.get(uid, {}).get(c)
                body = f"Dezenas: {' '.join(f'{x:02d}' for x in sorted(d.numbers))}. {_status_phrase(d.validation_status)}"
                n += notify.notify(db, [uid], "novo_resultado", f"{name} — concurso {c} disponível", body, f"novo:{lottery}:{c}",
                                   link=f"/lab/resultados?concurso={c}", lottery=lottery, contest=c,
                                   data={"status": d.validation_status})
                if s:
                    dist = ", ".join(f"{k} acertos: {v}" for k, v in s["distribution"].items())
                    pre = " (preliminar)" if s["preliminary"] else ""
                    n += notify.notify(db, [uid], "conferencia", f"{name} — concurso {c}: conferência dos seus registros concluída{pre}",
                                       f"{s['records']} registro(s) conferido(s). Melhor resultado: {s['best']} acertos. {dist}.",
                                       f"conf:{lottery}:{c}:{d.validation_status}", link=f"/lab/meus-jogos?concurso={c}",
                                       lottery=lottery, contest=c, data=s)
        if history:
            n += notify.notify(db, notify.audience(db, admins_only=True), "historico_atualizado", "Histórico atualizado",
                               f"{len(inserted)} concurso(s) gravado(s), do {inserted[0]} ao {inserted[-1]}. "
                               f"{_status_phrase(draws[inserted[-1]].validation_status) if inserted[-1] in draws else ''}",
                               f"hist:{lottery}:{inserted[0]}-{inserted[-1]}", link="/lab/resultados", lottery=lottery)
    # 4) validação oficial: avisa quem tinha conferência preliminar nesses concursos
    if validated:
        owners = set(db.scalars(select(UserGame.owner_id).where(UserGame.lottery == lottery,
                                                                 UserGame.reference_contest.in_(validated))))
        rng = f"{validated[0]}" if len(validated) == 1 else f"{validated[0]} a {validated[-1]} ({len(validated)} concursos)"
        n += notify.notify(db, owners | set(notify.audience(db, admins_only=True)), "validacao_oficial",
                           f"Resultado validado oficialmente: concurso {rng}",
                           "Concurso, data e dezenas conferem com a fonte oficial da CAIXA. Conferências preliminares "
                           "desses concursos foram refeitas como definitivas.",
                           f"valid:{lottery}:{validated[0]}-{validated[-1]}:{len(validated)}", link="/lab/resultados", lottery=lottery,
                           contest=validated[-1] if len(validated) == 1 else None)
    # 5) divergências: administradores
    if diverged:
        n += notify.notify(db, notify.audience(db, admins_only=True), "divergencia",
                           f"Divergência encontrada em {len(diverged)} concurso(s)",
                           f"Concursos: {', '.join(map(str, diverged[:20]))}{'…' if len(diverged) > 20 else ''}. "
                           "Os dados atuais não foram sobrescritos; revise em Integridade.",
                           f"div:{lottery}:{','.join(map(str, diverged[:50]))}", link="/lab/integridade", lottery=lottery)
    out["notifications"] = n
    log.info("pós-processamento", extra=out)
    return out


def notify_unavailable(db: Session, lottery: str, provider: str, kind: str | None, message: str | None, day: str) -> int:
    return notify.notify(db, notify.audience(db, admins_only=True), "sincronizacao_indisponivel",
                         f"Sincronização indisponível: {provider}", f"{kind or 'erro'}: {message or ''}"[:500],
                         f"indisp:{lottery}:{provider}:{kind}:{day}", link="/lab/operacoes", lottery=lottery)
