"""Conferência automática dos registros de MEUS JOGOS.

- Usa a matemática existente (``multiple_bet_tier_counts``) para apostas com mais de 15
  dezenas: distingue dezenas coincidentes de combinações premiadas por faixa.
- Conferência contra resultado de fonte independente é PRELIMINAR.
- Cada conferência tem uma impressão digital (concurso + dezenas sorteadas + status);
  a mesma conferência nunca é gravada duas vezes. Se o resultado for corrigido ou
  validado oficialmente, uma nova conferência é gravada e a anterior fica marcada como
  substituída (histórico auditável, nada é apagado).
- Estimativas financeiras: só com valores oficiais (prêmios fixos da regra vigente) ou
  informados pela fonte, sempre identificados como ESTIMATIVA. Simulações nunca são
  apresentadas como prêmio recebido.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.probability import multiple_bet_tier_counts
from app.ingestion.service import STATUS_LABELS, STATUS_OFFICIAL, source_is_official
from app.lotteries.registry import NoRuleInForce, get_rules
from app.models import Draw, GameCheck, UserGame


def fingerprint(contest: int, numbers, status: str) -> str:
    return hashlib.sha256(f"{contest}|{','.join(map(str, sorted(numbers)))}|{status}".encode()).hexdigest()


def numbers_hash(numbers) -> str:
    return hashlib.sha256(",".join(map(str, sorted(numbers))).encode()).hexdigest()


def _estimate(rules, d: Draw, combos: dict[int, int], record_type: str, draw_no: int = 1) -> dict | None:
    if not any(combos.values()):
        return None
    lines, total, complete = [], 0.0, True
    try:
        rule = rules.rule_for(contest=d.contest)
        fixed = {int(k): float(v) for k, v in rule.fixed_prizes.items()}
        rule_id = rule.version
    except NoRuleInForce:
        fixed, rule_id = {}, None
    informed = {p["hits"]: p for p in (d.prizes or []) if p.get("hits") is not None and p.get("draw", 1) == draw_no}
    for hits, count in sorted(combos.items(), reverse=True):
        if not count:
            continue
        if hits in fixed:
            value, origin = fixed[hits], f"prêmio fixo da regra {rule_id}"
        elif informed.get(hits, {}).get("prize") is not None:
            value = float(informed[hits]["prize"])
            origin = "rateio informado pela fonte oficial" if source_is_official(d.prizes_source or "") else \
                "rateio informado por fonte independente (não oficial)"
        else:
            value, origin, complete = None, "valor não disponível", False
        lines.append({"hits": hits, "combinations": count, "unit_value": value, "origin": origin,
                      "subtotal": round(value * count, 2) if value is not None else None})
        if value is not None:
            total += value * count
    return {"kind": "ESTIMATIVA", "total": round(total, 2), "complete": complete, "lines": lines,
            "note": ("Simulação: nenhum valor é recebido; estimativa apenas ilustrativa." if record_type == "simulacao" else
                     "Estimativa calculada a partir dos valores disponíveis; não substitui a conferência na CAIXA. "
                     "Prêmios não são pagos por este sistema.")}


def check_game(db: Session, g: UserGame, d: Draw, reason: str = "automática") -> GameCheck | None:
    """Confere um registro. Retorna a nova conferência ou None se ela já existia."""
    fp = fingerprint(d.contest, d.numbers, d.validation_status)
    if db.scalar(select(GameCheck.id).where(GameCheck.game_id == g.id, GameCheck.fingerprint == fp)):
        return None
    rules = get_rules(g.lottery)
    drawn = set(d.numbers)
    nums = sorted(g.numbers)
    matched = [n for n in nums if n in drawn]
    combos = {str(k): v for k, v in multiple_bet_tier_counts(rules, len(nums), len(matched)).items()}
    estimate = _estimate(rules, d, {int(k): v for k, v in combos.items()}, g.record_type)
    second = (d.extra or {}).get("second_draw")
    if second:  # Dupla Sena: a mesma aposta concorre no 2º sorteio
        s2 = set(second)
        m2 = [n for n in nums if n in s2]
        c2 = {str(k): v for k, v in multiple_bet_tier_counts(rules, len(nums), len(m2)).items()}
        e2 = _estimate(rules, d, {int(k): v for k, v in c2.items()}, g.record_type, draw_no=2)
        estimate = dict(estimate or {"kind": "ESTIMATIVA", "total": 0.0, "complete": True, "lines": [], "note": ""})
        estimate["second_draw"] = {"numbers": sorted(second), "hits": len(m2), "matched": m2, "combos_by_tier": c2,
                                   "estimate": e2}
        if e2:
            estimate["total"] = round(float(estimate.get("total") or 0) + float(e2.get("total") or 0), 2)
            estimate["complete"] = bool(estimate.get("complete", True)) and bool(e2.get("complete", True))
    t = datetime.now(timezone.utc)
    for old in db.scalars(select(GameCheck).where(GameCheck.game_id == g.id, GameCheck.superseded_at.is_(None))):
        old.superseded_at = t
    c = GameCheck(game_id=g.id, contest=d.contest, draw_numbers=sorted(d.numbers), draw_status=d.validation_status,
                  draw_source=d.official_source or d.source, fingerprint=fp, preliminary=d.validation_status != STATUS_OFFICIAL,
                  hits=len(matched), matched=matched, unmatched=[n for n in nums if n not in drawn], combos_by_tier=combos,
                  estimate=estimate, reason=reason,
                  checked_at=t)
    db.add(c)
    db.flush()
    return c


def check_contests(db: Session, lottery: str, contests, reason: str = "automática") -> dict:
    """Confere todos os registros vinculados aos concursos informados. Resumo por usuário."""
    contests = sorted(set(contests))
    per_user: dict[int, dict] = defaultdict(lambda: {"contests": defaultdict(list)})
    created = 0
    if not contests:
        return {"created": 0, "per_user": {}}
    draws = {d.contest: d for d in db.scalars(select(Draw).where(Draw.lottery == lottery, Draw.contest.in_(contests)))}
    games = db.scalars(select(UserGame).where(UserGame.lottery == lottery, UserGame.reference_contest.in_(list(draws))))
    for g in games:
        c = check_game(db, g, draws[g.reference_contest], reason)
        if c:
            created += 1
            per_user[g.owner_id]["contests"][g.reference_contest].append(c)
    db.commit()
    out = {}
    for uid, v in per_user.items():
        out[uid] = {}
        for contest, checks in v["contests"].items():
            dist = defaultdict(int)
            for c in checks:
                dist[c.hits] += 1
            out[uid][contest] = {"records": len(checks), "best": max(c.hits for c in checks), "lottery": lottery,
                                 "distribution": dict(sorted(dist.items(), reverse=True)),
                                 "preliminary": any(c.preliminary for c in checks),
                                 "status": draws[contest].validation_status}
    return {"created": created, "per_user": out}


def check_dict(c: GameCheck | None) -> dict | None:
    if not c:
        return None
    return {"id": c.id, "contest": c.contest, "draw_numbers": c.draw_numbers, "draw_status": c.draw_status,
            "draw_status_label": STATUS_LABELS.get(c.draw_status, c.draw_status), "draw_source": c.draw_source,
            "preliminary": c.preliminary, "hits": c.hits, "matched": c.matched, "unmatched": c.unmatched,
            "combos_by_tier": c.combos_by_tier, "estimate": c.estimate, "reason": c.reason,
            "checked_at": c.checked_at.isoformat(), "superseded_at": c.superseded_at.isoformat() if c.superseded_at else None}
