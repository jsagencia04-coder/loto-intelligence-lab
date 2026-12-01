"""Registro imutável de experimentos (append-only, encadeado por SHA-256).

Todo experimento é gravado — positivo, negativo, inconclusivo ou reprovado —, e nunca é
editado ou apagado (ORM + gatilho no banco). Não há seleção retrospectiva de resultados.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import ScienceExperiment
from app.science import ALGORITHM_VERSION
from app.science.common import clean, sha
from app.science.evidence import CLASSES

GENESIS = "0" * 64
FIELDS = ("id", "lottery", "kind", "title", "hypothesis", "null_hypothesis", "method", "params", "seed", "algorithm_version",
          "sample", "period", "result", "ci", "effect_size", "correction", "limitations", "outcome", "evidence_class",
          "evidence_score", "evidence_breakdown", "stage", "hypothesis_id", "owner_id", "is_public", "data_version",
          "result_hash", "created_at", "prev_hash")


def payload(e: ScienceExperiment) -> dict:
    d = {f: getattr(e, f) for f in FIELDS}
    d["created_at"] = e.created_at.isoformat()
    return clean(d)


def record(db: Session, *, lottery: str, kind: str, title: str, hypothesis: str, null_hypothesis: str, method: str,
           params: dict, seed: int | None, sample: dict, period: dict, result: dict, ci: dict | None, effect_size: dict | None,
           correction: dict | None, limitations: str, outcome: str, evidence: dict, evidence_class: str, stage: str,
           data_version: str, hypothesis_id: str | None = None, owner_id: int | None = None, is_public: bool = True,
           started: float | None = None) -> ScienceExperiment:
    assert evidence_class in CLASSES, evidence_class
    import uuid

    db.execute(text("SELECT pg_advisory_xact_lock(7311)"))
    prev = db.scalar(select(ScienceExperiment.hash).order_by(ScienceExperiment.seq.desc()).limit(1)) or GENESIS
    res = clean(result)
    e = ScienceExperiment(
        id=str(uuid.uuid4()), lottery=lottery, kind=kind, title=title[:200], hypothesis=hypothesis, null_hypothesis=null_hypothesis,
        method=method, params=clean(params), seed=seed, algorithm_version=ALGORITHM_VERSION, sample=clean(sample),
        period=clean(period), result=res, ci=clean(ci) if ci else None, effect_size=clean(effect_size) if effect_size else None,
        correction=clean(correction) if correction else None, limitations=limitations, outcome=outcome,
        evidence_class=evidence_class, evidence_score=int(evidence["score"]), evidence_breakdown=clean(evidence),
        stage=stage, hypothesis_id=hypothesis_id, owner_id=owner_id, is_public=is_public, data_version=data_version,
        result_hash=sha(res), created_at=datetime.now(timezone.utc).replace(microsecond=0), prev_hash=prev,
        duration_ms=int((time.monotonic() - started) * 1000) if started else 0)
    e.hash = sha(payload(e))
    db.add(e)
    db.commit()
    return e


def verify(db: Session) -> dict:
    prev, n, broken = GENESIS, 0, None
    for e in db.scalars(select(ScienceExperiment).order_by(ScienceExperiment.seq)):
        n += 1
        if e.prev_hash != prev or sha(payload(e)) != e.hash or sha(e.result) != e.result_hash:
            broken = e.id
            break
        prev = e.hash
    return {"count": n, "valid": broken is None, "first_invalid": broken, "head": prev}


def as_dict(e: ScienceExperiment, full: bool = True) -> dict:
    d = {"id": e.id, "seq": e.seq, "lottery": e.lottery, "kind": e.kind, "title": e.title, "stage": e.stage,
         "outcome": e.outcome, "evidence_class": e.evidence_class, "evidence_class_label": CLASSES[e.evidence_class],
         "evidence_score": e.evidence_score, "algorithm_version": e.algorithm_version, "seed": e.seed,
         "created_at": e.created_at.isoformat(), "hypothesis_id": e.hypothesis_id, "is_public": e.is_public,
         "period": e.period, "sample": e.sample, "hash": e.hash, "duration_ms": e.duration_ms}
    if full:
        d.update(hypothesis=e.hypothesis, null_hypothesis=e.null_hypothesis, method=e.method, params=e.params,
                 result=e.result, ci=e.ci, effect_size=e.effect_size, correction=e.correction, limitations=e.limitations,
                 evidence_breakdown=e.evidence_breakdown, data_version=e.data_version, result_hash=e.result_hash,
                 prev_hash=e.prev_hash)
    return d
