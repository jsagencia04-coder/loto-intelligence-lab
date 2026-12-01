"""API do LOTO SCIENCE ENGINE."""
from __future__ import annotations

import threading
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.data import rules_or_404 as _rules_or_404
from app.engine.probability import require_enumerable


def rules_or_404(lottery: str):
    r = _rules_or_404(lottery)
    require_enumerable(r, "o Science Lab")
    return r

from app.db import get_db
from app.limiter import limiter
from app.models import ScienceExperiment, ScienceHypothesis, ScienceTask, User
from app.ops import state
from app.science import ALGORITHM_VERSION, dna, evidence, hypotheses, patterns, registry, reports, service, theory
from app.science.common import clean, data_version, load
from app.security import current_user, optional_user, require_admin

from app.billing import entitlements as ent  # noqa: E402
from app.billing.entitlements import require_feature  # noqa: E402

router = APIRouter(prefix="/api/science", tags=["LOTO SCIENCE ENGINE"])
_sem = threading.BoundedSemaphore(get_settings().science_api_max_concurrent)
ANALYSES = {"cooccurrence": patterns.cooccurrence, "triplets": patterns.triplets, "intervals": patterns.intervals,
            "autocorrelation": patterns.autocorrelation, "persistence": patterns.persistence, "windows": patterns.windows,
            "change_point": lambda ds: patterns.change_point(ds, reps=100)}


class _Light:
    """Cálculo leve sob demanda com limite de concorrência (não prejudica a API)."""

    def __enter__(self):
        if not _sem.acquire(blocking=False):
            raise HTTPException(429, "Laboratório ocupado: tente novamente em instantes")

    def __exit__(self, *a):
        _sem.release()


def _visible(q, me: User | None):
    if me and me.role == "admin":
        return q
    cond = ScienceExperiment.is_public.is_(True)
    if me:
        cond = or_(cond, ScienceExperiment.owner_id == me.id)
    return q.where(cond)


@router.get("/methodology")
def methodology():
    return {
        "algorithm_version": ALGORITHM_VERSION,
        "null_model": "Sorteio uniforme de 15 dezenas entre 25, SEM reposição (dezenas de um mesmo concurso não são "
                      "independentes), com concursos independentes entre si.",
        "formulas": {
            "P(dezena)": "15/25 = 0,6", "P(par)": "15·14/(25·24) = 0,35", "P(trinca)": "15·14·13/(25·24·23) ≈ 0,1978",
            "repetições": "P(R=k) = C(15,k)·C(10,15−k)/C(25,15); E[R] = 9",
            "mínimo": "P(min=m) = C(25−m,14)/C(25,15)", "máximo": "P(max=m) = C(m−1,14)/C(25,15)",
            "mediana (8ª)": "P(X₍₈₎=m) = C(m−1,7)·C(25−m,7)/C(25,15)", "amplitude": "P(A=r) = (25−r)·C(r−1,13)/C(25,15)",
            "demais características": "enumeração completa das 3.268.760 combinações",
            "intervalos": "Geométrica(0,6) sob independência", "autocorrelação": "r_k·√n ~ N(0,1); Ljung–Box Q ~ χ²(h)",
            "uniformidade": "χ² com fator de correção (1−p)·N/(N−1) para amostragem sem reposição",
            "BH": "p₍ᵢ₎·m/i com monotonicidade (FDR)", "Bonferroni": "min(1, p·m)", "Holm": "passo a passo descendente",
            "Wilson": "IC de proporções", "h de Cohen": "2·asin√p₁ − 2·asin√p₀",
            "arena": "log-loss de Bernoulli médio nas 25 dezenas; Δ pareado vs. uniforme; inversão de sinais; Holm",
        },
        "principles": [
            "Associação histórica não é capacidade de previsão.",
            "Descoberta e confirmação usam dados disjuntos; confirmação prospectiva usa só concursos posteriores ao registro.",
            "Todos os experimentos são registrados (positivos, negativos e inconclusivos) em cadeia imutável.",
            "Todo teste é calibrado em dados sintéticos de distribuição conhecida (taxa de falsos positivos).",
            "Anomalias são sinais que exigem investigação adicional, nunca prova de manipulação ou fraude.",
            "Resultados oficiais, independentes e simulados são sempre identificados separadamente.",
        ],
        "evidence": evidence.criteria(),
        "templates": {k: {"label": v["label"], "params": v["params"], "h0": v["h0"]} for k, v in hypotheses.TEMPLATES.items()},
        "dna_features": theory.DNA_FEATURES,
    }


@router.get("/evidence/criteria")
def evidence_criteria():
    return evidence.criteria()


@router.get("/{lottery}/overview")
def overview(lottery: str, db: Session = Depends(get_db), me: User | None = Depends(optional_user)):
    rules_or_404(lottery)
    ds = load(db, lottery)
    caches = {k: {kk: vv for kk, vv in service.cached(db, k, lottery).items() if kk != "payload"}
              for k in ("dna_period", "patterns", "randomness", "arena", "calibration")}
    rnd = service.cached(db, "randomness", lottery)["payload"]
    ar = service.cached(db, "arena", lottery)["payload"]
    cal = service.cached(db, "calibration", lottery)["payload"]
    q = _visible(select(ScienceExperiment.evidence_class, ScienceExperiment.outcome, func.count())
                 .where(ScienceExperiment.lottery == lottery), me).group_by(ScienceExperiment.evidence_class, ScienceExperiment.outcome)
    counts = [{"class": c, "class_label": evidence.CLASSES[c], "outcome": o, "count": n} for c, o, n in db.execute(q).all()]
    w = state.get(db, "science_worker", {}) or {}
    return clean({
        "lottery": lottery, "draws": ds.T, "period": ds.period(), "provenance": ds.provenance(), "data_version": data_version(db, lottery),
        "algorithm_version": ALGORITHM_VERSION, "caches": caches, "experiment_counts": counts,
        "randomness_signals": [t for t in (rnd or {}).get("tests", []) if t.get("signal")],
        "randomness_battery_fpr": (rnd or {}).get("battery_false_positive_rate"),
        "arena_conclusion": (ar or {}).get("conclusion"), "calibration_approved": (cal or {}).get("approved"),
        "worker": {"heartbeat_at": w.get("heartbeat_at"), "last_task": w.get("last_task"), "limits": w.get("limits")},
        "queue": {s: n for s, n in db.execute(select(ScienceTask.status, func.count()).group_by(ScienceTask.status)).all()},
        "disclaimer": "Ciência de dados para compreender o acaso: nenhuma análise aqui prevê resultados ou indica apostas.",
    })


@router.get("/{lottery}/dna/compare")
@limiter.limit("60/minute")
def dna_compare(request: Request, lottery: str, a: int = Query(..., ge=1), b: int = Query(..., ge=1), db: Session = Depends(get_db), _ent: User = Depends(require_feature("science_lab"))):
    rules_or_404(lottery)
    with _Light():
        ds = load(db, lottery)
        try:
            return clean(dna.compare_contests(ds, a, b))
        except KeyError as e:
            raise HTTPException(404, f"Concurso {e.args[0]} não está na base") from e


@router.get("/{lottery}/dna/{contest}")
@limiter.limit("60/minute")
def dna_one(request: Request, lottery: str, contest: int, db: Session = Depends(get_db), _ent: User = Depends(require_feature("science_lab"))):
    rules_or_404(lottery)
    with _Light():
        ds = load(db, lottery)
        try:
            return clean(dna.contest_dna(ds, contest))
        except KeyError as e:
            raise HTTPException(404, "Concurso não está na base") from e


@router.get("/{lottery}/dna-period")
@limiter.limit("30/minute")
def dna_period(request: Request, lottery: str, from_contest: int | None = Query(None, ge=1), to_contest: int | None = Query(None, ge=1),
               db: Session = Depends(get_db), _ent: User = Depends(require_feature("science_lab"))):
    rules_or_404(lottery)
    if from_contest is None and to_contest is None:
        c = service.cached(db, "dna_period", lottery)
        if c["payload"]:
            return c
    with _Light():
        ds = load(db, lottery).slice_contests(from_contest, to_contest)
        if ds.T < 30:
            raise HTTPException(409, {"code": "insufficient_data", "message": "Período com menos de 30 concursos"})
        return {"status": "sob demanda", "payload": {"full": clean(dna.period_vs_theory(ds))}}


@router.get("/{lottery}/patterns/{analysis}")
@limiter.limit("30/minute")
def pattern(request: Request, lottery: str, analysis: str, from_contest: int | None = Query(None, ge=1),
            to_contest: int | None = Query(None, ge=1), db: Session = Depends(get_db), _ent: User = Depends(require_feature("science_lab"))):
    rules_or_404(lottery)
    if analysis not in ANALYSES:
        raise HTTPException(404, f"Análises disponíveis: {list(ANALYSES)}")
    if from_contest is None and to_contest is None:
        c = service.cached(db, "patterns", lottery)
        if c["payload"]:
            return {**{k: v for k, v in c.items() if k != "payload"}, "payload": c["payload"].get(analysis),
                    "provenance": c["payload"].get("provenance"), "period": c["payload"].get("period")}
    with _Light():
        ds = load(db, lottery).slice_contests(from_contest, to_contest)
        if ds.T < 100:
            raise HTTPException(409, {"code": "insufficient_data", "message": "Período com menos de 100 concursos"})
        return {"status": "sob demanda", "payload": clean(ANALYSES[analysis](ds)), "provenance": ds.provenance(), "period": ds.period()}


# ---------------- experimentos ----------------

@router.get("/experiments/list")
def experiments(lottery: str = "lotofacil", kind: str | None = None, evidence_class: str | None = None, stage: str | None = None,
                outcome: str | None = None, q: str | None = Query(None, max_length=80), hypothesis_id: str | None = None,
                limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db),
                me: User | None = Depends(optional_user)):
    s = _visible(select(ScienceExperiment).where(ScienceExperiment.lottery == lottery), me)
    for col, v in ((ScienceExperiment.kind, kind), (ScienceExperiment.evidence_class, evidence_class),
                   (ScienceExperiment.stage, stage), (ScienceExperiment.outcome, outcome), (ScienceExperiment.hypothesis_id, hypothesis_id)):
        if v:
            s = s.where(col == v)
    if q:
        s = s.where(ScienceExperiment.title.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(s.subquery()))
    rows = db.scalars(s.order_by(ScienceExperiment.seq.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "items": [registry.as_dict(e, full=False) for e in rows]}


@router.get("/experiments/verify")
def experiments_verify(db: Session = Depends(get_db)):
    return registry.verify(db)


def _get_exp(db, eid: str, me) -> ScienceExperiment:
    e = db.scalar(select(ScienceExperiment).where(ScienceExperiment.id == eid))
    if not e or (not e.is_public and not (me and (me.role == "admin" or me.id == e.owner_id))):
        raise HTTPException(404, "Experimento não encontrado")
    return e


@router.get("/experiments/{eid}")
def experiment(eid: str, db: Session = Depends(get_db), me: User | None = Depends(optional_user)):
    return registry.as_dict(_get_exp(db, eid, me))


# ---------------- hipóteses ----------------

class HypothesisIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lottery: str = "lotofacil"
    title: str = Field(min_length=4, max_length=160)
    statement: str = Field(min_length=10, max_length=2000)
    template: str
    params: dict = Field(default_factory=dict)
    kind: Literal["exploratoria", "pre_registrada"]
    alternative: Literal["two-sided", "greater", "less"] = "two-sided"
    discovery_from: int = Field(1, ge=1)
    discovery_to: int | None = Field(None, ge=1)
    confirmation_from: int | None = Field(None, ge=1)
    confirmation_to: int | None = Field(None, ge=1)
    confirmation_min_draws: int = Field(100, ge=30, le=5000)
    prospective: bool = False
    is_public: bool = False


@router.get("/templates")
def templates():
    return {k: {"label": v["label"], "params": v["params"], "h0": v["h0"]} for k, v in hypotheses.TEMPLATES.items()}


@router.post("/hypotheses", status_code=201)
@limiter.limit("20/hour")
def create_hypothesis(request: Request, body: HypothesisIn, db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("science_lab"))):
    ent.check_limit(db, _ent, "hypotheses_month", "hypotheses", "month")
    ent.record_usage(db, getattr(_ent, "id", None), "hypotheses")
    rules_or_404(body.lottery)
    try:
        h = hypotheses.create(db, owner_id=user.id, **body.model_dump())
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(422, str(e)) from e
    t = service.enqueue(db, "hypothesis_eval", h.lottery, {"hypothesis_id": h.id}, dedup_key=f"hyp:{h.id}", requested_by=user.id)
    return {"hypothesis": hypotheses.as_dict(h), "task": service.task_dict(t) if t else None}


@router.get("/hypotheses")
def list_hypotheses(public: bool = False, db: Session = Depends(get_db), me: User | None = Depends(optional_user)):
    q = select(ScienceHypothesis)
    if public or not me:
        q = q.where(ScienceHypothesis.is_public.is_(True))
    else:
        q = q.where(ScienceHypothesis.owner_id == me.id)
    return [hypotheses.as_dict(h) for h in db.scalars(q.order_by(ScienceHypothesis.created_at.desc()).limit(200))]


def _get_hyp(db, hid, me) -> ScienceHypothesis:
    h = db.get(ScienceHypothesis, hid)
    if not h or (not h.is_public and not (me and (me.role == "admin" or me.id == h.owner_id))):
        raise HTTPException(404, "Hipótese não encontrada")
    return h


@router.get("/hypotheses/{hid}")
def get_hypothesis(hid: str, db: Session = Depends(get_db), me: User | None = Depends(optional_user)):
    h = _get_hyp(db, hid, me)
    exps = db.scalars(select(ScienceExperiment).where(ScienceExperiment.hypothesis_id == h.id).order_by(ScienceExperiment.seq)).all()
    tasks = db.scalars(select(ScienceTask).where(ScienceTask.kind == "hypothesis_eval").order_by(ScienceTask.id.desc()).limit(50)).all()
    pending = [service.task_dict(t) for t in tasks if (t.params or {}).get("hypothesis_id") == h.id and t.status in ("queued", "running")]
    return {"hypothesis": hypotheses.as_dict(h), "experiments": [registry.as_dict(e) for e in exps], "pending_tasks": pending}


@router.post("/hypotheses/{hid}/evaluate", status_code=202)
def evaluate_hypothesis(hid: str, _: dict | None = None, db: Session = Depends(get_db), user: User = Depends(current_user), _ent: User = Depends(require_feature("science_lab"))):
    h = _get_hyp(db, hid, user)
    if h.owner_id != user.id and user.role != "admin":
        raise HTTPException(404, "Hipótese não encontrada")
    t = service.enqueue(db, "hypothesis_eval", h.lottery, {"hypothesis_id": h.id}, dedup_key=f"hyp:{h.id}", requested_by=user.id)
    return {"queued": bool(t), "task": service.task_dict(t) if t else None}


# ---------------- relatórios ----------------

def _send(rep: dict, fmt: str, name: str) -> Response:
    if fmt == "csv":
        return Response(reports.to_csv(rep), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    if fmt == "pdf":
        return Response(reports.to_pdf(rep), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    raise HTTPException(404, "Formato deve ser pdf ou csv")


@router.get("/reports/experiment/{eid}.{fmt}")
@limiter.limit("30/minute")
def report_experiment(request: Request, eid: str, fmt: str, db: Session = Depends(get_db), me: User | None = Depends(optional_user), _ent: User = Depends(require_feature("reports_advanced"))):
    ent.check_limit(db, _ent, "reports_day", "reports", "day")
    ent.record_usage(db, getattr(_ent, "id", None), "reports")
    e = registry.as_dict(_get_exp(db, eid, me))
    return _send(reports.from_experiment(e), fmt, f"experimento-{eid[:8]}")


@router.get("/reports/{lottery}/{kind}.{fmt}")
@limiter.limit("30/minute")
def report_kind(request: Request, lottery: str, kind: str, fmt: str, db: Session = Depends(get_db), _ent: User = Depends(require_feature("reports_advanced"))):
    ent.check_limit(db, _ent, "reports_day", "reports", "day")
    ent.record_usage(db, getattr(_ent, "id", None), "reports")
    rules_or_404(lottery)
    c = service.cached(db, kind, lottery) if kind in ("randomness", "arena") else None
    if not c or not c["payload"]:
        raise HTTPException(404, "Relatório ainda não calculado pelo worker científico")
    rep = (reports.from_randomness if kind == "randomness" else reports.from_arena)(c["payload"])
    rep["executed_at"] = c.get("computed_at")
    return _send(rep, fmt, f"{kind}-{lottery}")


# ---------------- operação (admin) ----------------

@router.get("/admin/tasks")
def tasks(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.scalars(select(ScienceTask).order_by(ScienceTask.id.desc()).limit(limit)).all()
    return {"items": [service.task_dict(t) for t in rows], "worker": state.get(db, "science_worker", {})}


@router.post("/admin/{lottery}/run/{kind}", status_code=202)
def run_kind(lottery: str, kind: str, _: dict | None = None, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    rules_or_404(lottery)
    if kind not in ("refresh", "patterns", "dna_period", "randomness", "arena", "calibration", "evaluate_prospective"):
        raise HTTPException(422, "Tarefa desconhecida")
    dv = data_version(db, lottery)
    t = service.enqueue(db, kind, lottery, {"manual": True}, dedup_key=f"{kind}:{lottery}:{dv}:manual", requested_by=admin.id)
    return {"queued": bool(t), "task": service.task_dict(t) if t else None}


# rota genérica por último (não captura /experiments, /hypotheses, /reports, /admin)
@router.get("/{lottery}/{kind}")
def cached_kind(lottery: str, kind: Literal["randomness", "arena", "calibration", "patterns"], db: Session = Depends(get_db), _ent: User = Depends(require_feature("science_lab"))):
    if kind == "arena" and get_settings().entitlements_enforced and not ent.has_feature(db, _ent, "arena"):
        raise HTTPException(402, {"code": "plan_required", "feature": "arena", "label": "Arena científica",
                                  "message": "Disponível nos planos que incluem: Arena científica."})
    rules_or_404(lottery)
    return service.cached(db, kind, lottery)
