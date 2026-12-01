from decimal import Decimal
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.data import load_draws, rules_or_404
from app.db import get_db
from app.engine import backtest, generator, hypothesis, montecarlo, probability, stats
from app.engine.features import FEATURES
from app.limiter import limiter
from app.models import User
from app.schemas import BacktestIn, GenerateIn, HypothesisIn, PortfolioIn, SimulateIn, clean
from app.security import current_user

from app.billing import entitlements as ent  # noqa: E402
from app.billing.entitlements import require_feature  # noqa: E402

router = APIRouter(prefix="/api", tags=["análise"])

ANALYSES = {
    "frequency": stats.frequency,
    "gaps": stats.gaps,
    "repeats": stats.repeats,
    "pairs": stats.pairs_trios,
    "uniformity": stats.uniformity_test,
    "runs": stats.runs_test,
    "windows": stats.window_comparison,
    "anomalies": stats.anomalies,
    "stability": stats.temporal_stability,
}
_cache: dict = {}
_cache_lock = Lock()


def _cached(key, fn):
    with _cache_lock:
        if key in _cache:
            return _cache[key]
    val = fn()
    with _cache_lock:
        if len(_cache) > 256:
            _cache.clear()
        _cache[key] = val
    return val


def _data_version(db) -> int:
    """Muda quando uma correção de concurso é aplicada (invalida o cache)."""
    from sqlalchemy import func, select

    from app.models import DrawRevision

    return int(db.scalar(select(func.count()).select_from(DrawRevision).where(DrawRevision.status == "applied")) or 0)


def _run(db, lottery, analysis, last, fn):
    rules = rules_or_404(lottery)
    draws, contests, dates = load_draws(db, lottery, last, min_draws=2)
    key = (lottery, analysis, last, int(contests[-1]), len(contests), _data_version(db))
    try:
        return _cached(key, lambda: clean(fn(rules, draws, contests=contests, dates=dates)))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/stats/{lottery}/overview")
def overview(lottery: str, last: int | None = None, db: Session = Depends(get_db)):
    rules = rules_or_404(lottery)
    draws, contests, dates = load_draws(db, lottery, last, min_draws=2)

    def build():
        freq = stats.frequency(rules, draws, contests, dates)
        return clean({
            "official_data": True,
            "draws": len(contests),
            "period": freq["period"],
            "frequency": freq,
            "uniformity": stats.uniformity_test(rules, draws, contests, dates),
            "repeats": stats.repeats(rules, draws, contests, dates),
            "odd_count": stats.feature_distribution(rules, draws, "odd_count", contests, dates),
            "sum": stats.feature_distribution(rules, draws, "sum", contests, dates),
            "latest": [{"contest": int(c), "date": str(d) if d else None, "numbers": n.tolist()}
                       for c, d, n in list(zip(contests, dates, draws))[-10:][::-1]],
        })

    out = _cached((lottery, "overview", last, int(contests[-1]), len(contests), _data_version(db)), build)
    from sqlalchemy import func, select

    from app.ingestion.service import STATUS_LABELS
    from app.models import Draw

    by_status = dict(db.execute(select(Draw.validation_status, func.count()).where(Draw.lottery == lottery)
                                .group_by(Draw.validation_status)).all())
    return {**out, "official_data": set(by_status) == {"oficial_validado"},
            "data_status": {k: {"count": v, "label": STATUS_LABELS.get(k, k)} for k, v in by_status.items()}}


@router.get("/stats/{lottery}/feature/{feature}")
def feature(lottery: str, feature: str, last: int | None = None, db: Session = Depends(get_db), _ent: User = Depends(require_feature("dashboard"))):
    if feature not in FEATURES:
        raise HTTPException(404, f"Características disponíveis: {list(FEATURES)}")
    return _run(db, lottery, f"feature:{feature}", last, lambda r, d, contests, dates: stats.feature_distribution(r, d, feature, contests, dates))


@router.get("/stats/{lottery}/{analysis}")
def analysis(lottery: str, analysis: str, last: int | None = None, db: Session = Depends(get_db), _ent: User = Depends(require_feature("dashboard"))):
    if analysis not in ANALYSES:
        raise HTTPException(404, f"Análises disponíveis: {list(ANALYSES)}")
    return _run(db, lottery, analysis, last, ANALYSES[analysis])


@router.get("/features")
def features():
    return FEATURES


# ---------------- probabilidade ----------------

@router.get("/probability/{lottery}/bet")
def bet(lottery: str, picked: int = Query(..., ge=1, le=80)):
    rules = rules_or_404(lottery)
    try:
        return clean(probability.multiple_bet_report(rules, picked))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/probability/{lottery}/table")
def table(lottery: str):
    rules = rules_or_404(lottery)
    p = rules.current_price()
    return clean({
        "lottery": lottery,
        "universe": rules.universe, "drawn": rules.drawn, "total_combinations": rules.total_combinations,
        "price_table": {"version": p.version, "price_per_combination": p.price_per_combination,
                        "valid_from": str(p.valid_from), "source": p.source, "verified_on": str(p.verified_on), "notes": p.notes},
        "bets": [probability.multiple_bet_report(rules, n) for n in range(rules.min_pick, rules.max_pick + 1)],
    })


@router.get("/rules/{lottery}")
def rule_table(lottery: str, db: Session = Depends(get_db)):
    """Tabela versionada de regras (preço, prêmios fixos, distribuição, fonte, consulta)."""
    from sqlalchemy import select

    from app.models import RuleVersionRow

    rules = rules_or_404(lottery)
    stored = {r.version: r.content_hash for r in db.scalars(select(RuleVersionRow).where(RuleVersionRow.lottery == lottery))}
    return {
        "lottery": lottery,
        "versions": [{**rv.as_dict(), "stored_in_db": rv.version in stored, "content_hash": stored.get(rv.version)}
                     for rv in rules.rule_versions],
        "special_contests": rules.special_contests,
        "non_retroactive": "Concursos fora das vigências listadas não recebem valores em R$.",
    }


@router.get("/probability/{lottery}/budget")
def budget(lottery: str, value: Decimal = Query(..., gt=0, le=10_000_000)):
    return clean(probability.budget_coverage(rules_or_404(lottery), value))


@router.post("/probability/portfolio")
@limiter.limit("30/minute")
def portfolio(request: Request, body: PortfolioIn, _ent: User = Depends(require_feature("probability_calculator"))):
    try:
        return clean(probability.portfolio_exact(rules_or_404(body.lottery), body.games))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


# ---------------- gerador / simulador ----------------

def _filters(f):
    return generator.Filters(**f.model_dump()) if f else None


@router.post("/generator")
@limiter.limit("30/minute")
def generate(request: Request, body: GenerateIn, _ent: User = Depends(require_feature("combinatorial"))):
    rules = rules_or_404(body.lottery)
    try:
        return clean(generator.generate(rules, body.mode, body.games, _filters(body.filters), body.budget,
                                        body.seed, body.time_limit_s, body.balance))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/simulator")
@limiter.limit("10/minute")
def simulate(request: Request, body: SimulateIn, db: Session = Depends(get_db), _ent: User = Depends(require_feature("monte_carlo"))):
    rules = rules_or_404(body.lottery)
    cap = ent.limit_value(db, _ent, "simulator_max_sims", body.simulations)
    if body.simulations > cap:
        raise HTTPException(402, {"code": "plan_limit", "message": f"Seu plano permite até {cap:,} simulações por execução.".replace(",", ".")})
    ent.check_limit(db, _ent, "simulations_day", "simulations", "day")
    ent.record_usage(db, getattr(_ent, "id", None), "simulations")
    try:
        if body.games:
            return clean(montecarlo.simulate(rules, body.games, body.simulations, seed=body.seed))
        if body.strategy and body.n_games:
            return clean(montecarlo.simulate_strategy(rules, body.strategy, body.n_games, body.simulations,
                                                      _filters(body.filters), body.budget, body.seed))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    raise HTTPException(422, "Informe 'games' ou 'strategy' + 'n_games'")


# ---------------- laboratório / backtesting (autenticado) ----------------

@router.get("/hypotheses/types")
def hypothesis_types():
    return {"types": hypothesis.HYPOTHESIS_TYPES, "classifications": hypothesis.CLASSIFICATIONS, "features": FEATURES}


@router.post("/hypotheses")
@limiter.limit("20/minute")
def run_hypothesis(request: Request, body: HypothesisIn, db: Session = Depends(get_db), _: User = Depends(current_user), _ent: User = Depends(require_feature("backtest"))):
    rules = rules_or_404(body.lottery)
    draws, contests, _d = load_draws(db, body.lottery, min_draws=60)
    spec = hypothesis.HypothesisSpec(**body.model_dump(exclude={"lottery"}))
    try:
        return clean(hypothesis.run_hypothesis(rules, draws, spec, contests))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.post("/backtest")
@limiter.limit("10/minute")
def run_backtest(request: Request, body: BacktestIn, db: Session = Depends(get_db), _: User = Depends(current_user), _ent: User = Depends(require_feature("backtest"))):
    rules = rules_or_404(body.lottery)
    ent.check_limit(db, _ent, "backtests_day", "backtests", "day")
    draws, contests, _d = load_draws(db, body.lottery, min_draws=body.train_size + 1)
    ent.record_usage(db, getattr(_ent, "id", None), "backtests")
    try:
        return clean(backtest.walk_forward(rules, draws, contests, body.strategy, body.params, body.games,
                                           body.train_size, body.seed, body.baseline_reps, body.max_steps,
                                           family_size=body.family_size))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
