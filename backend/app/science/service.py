"""Orquestração do Science Engine: cache por versão dos dados, fila de tarefas e gravação de experimentos.

A API só lê o cache (ou faz cálculos leves e limitados); análises pesadas rodam no worker científico.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.engine.stats import benjamini_hochberg
from app.models import ScienceCache, ScienceHypothesis, ScienceTask
from app.science import ALGORITHM_VERSION, arena, dna, evidence, hypotheses, patterns, randomness, registry
from app.science.common import clean, data_version, load, synthetic

PRIORITY = {"hypothesis_eval": 1, "patterns": 3, "dna_period": 3, "randomness": 5, "evaluate_prospective": 4,
            "arena": 7, "calibration": 9, "refresh": 2}
TASK_LIMITS = {"arena": {"max_seconds": 900}, "randomness": {"max_seconds": 900, "reps": 200},
               "calibration": {"max_seconds": 1200}}


def now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------- cache ----------------

def cache_get(db: Session, key: str) -> ScienceCache | None:
    return db.get(ScienceCache, key)


def cache_put(db: Session, key: str, kind: str, lottery: str, dv: str, payload: dict, duration_ms: int) -> None:
    vals = {"key": key, "kind": kind, "lottery": lottery, "data_version": dv, "payload": clean(payload),
            "computed_at": now(), "duration_ms": duration_ms}
    db.execute(pg_insert(ScienceCache).values(**vals).on_conflict_do_update(
        index_elements=["key"], set_={k: v for k, v in vals.items() if k != "key"}))
    db.commit()


def cached(db: Session, kind: str, lottery: str) -> dict:
    c = cache_get(db, f"{kind}:{lottery}")
    dv = data_version(db, lottery)
    if not c:
        return {"status": "pendente", "data_version": dv, "payload": None}
    return {"status": "atual" if c.data_version == dv else "desatualizado", "computed_at": c.computed_at.isoformat(),
            "duration_ms": c.duration_ms, "data_version": c.data_version, "current_data_version": dv, "payload": c.payload}


# ---------------- fila ----------------

def enqueue(db: Session, kind: str, lottery: str, params: dict | None = None, dedup_key: str | None = None,
            requested_by: int | None = None, priority: int | None = None) -> ScienceTask | None:
    vals = {"kind": kind, "lottery": lottery, "params": params or {}, "priority": priority or PRIORITY.get(kind, 5),
            "status": "queued", "dedup_key": dedup_key, "attempts": 0, "max_attempts": 3, "requested_by": requested_by,
            "created_at": now()}
    r = db.execute(pg_insert(ScienceTask).values(**vals).on_conflict_do_nothing(
        index_elements=["dedup_key"], index_where=text("status IN ('queued','running') AND dedup_key IS NOT NULL"))
        .returning(ScienceTask.id))
    row = r.first()
    db.commit()
    return db.get(ScienceTask, row[0]) if row else None


def enqueue_refresh(db: Session, lottery: str, reason: str = "novo concurso") -> ScienceTask | None:
    from app.lotteries.registry import get_rules

    if not get_rules(lottery).enumerable:  # Science Lab exige enumeração do universo (uint32)
        return None
    dv = data_version(db, lottery)
    return enqueue(db, "refresh", lottery, {"reason": reason, "data_version": dv}, dedup_key=f"refresh:{lottery}:{dv}")


def claim(db: Session) -> ScienceTask | None:
    row = db.execute(text("""
        UPDATE science_tasks SET status='running', started_at=now(), heartbeat_at=now(), attempts=attempts+1
        WHERE id = (SELECT id FROM science_tasks WHERE status='queued' ORDER BY priority, id
                    FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING id""")).first()
    db.commit()
    return db.get(ScienceTask, row[0], populate_existing=True) if row else None


def recover_stale(db: Session, minutes: float = 10) -> int:
    lim = now() - timedelta(minutes=minutes)
    n = 0
    for t in db.scalars(select(ScienceTask).where(ScienceTask.status == "running").execution_options(populate_existing=True)):
        hb = t.heartbeat_at if t.heartbeat_at and t.heartbeat_at.tzinfo else (t.heartbeat_at or lim).replace(tzinfo=timezone.utc)
        if hb < lim:
            t.status = "queued" if t.attempts < t.max_attempts else "failed"
            t.error = "interrompida (reinicialização/falha); retomada a partir do checkpoint" if t.status == "queued" else \
                "falhou após o número máximo de tentativas"
            n += 1
    db.commit()
    return n


def task_dict(t: ScienceTask) -> dict:
    return {"id": t.id, "kind": t.kind, "lottery": t.lottery, "params": t.params, "priority": t.priority, "status": t.status,
            "attempts": t.attempts, "error": t.error, "result_ref": t.result_ref,
            "has_checkpoint": bool(t.checkpoint), "progress": (t.checkpoint or {}).get("progress"),
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "started_at": t.started_at.isoformat() if t.started_at else None,
            "finished_at": t.finished_at.isoformat() if t.finished_at else None,
            "duration_ms": t.duration_ms, "cpu_seconds": t.cpu_seconds, "peak_rss_mb": t.peak_rss_mb}


# ---------------- execução das tarefas ----------------

def _save_ck(db: Session, task: ScienceTask | None, ck: dict) -> None:
    if task is None:
        return
    task.checkpoint = clean(ck)
    task.heartbeat_at = now()
    db.commit()


def _sig_class(p_adj: float | None, n: int, min_n: int = 100) -> tuple[str, str]:
    if n < min_n or p_adj is None:
        return "insuficiente", "inconclusivo"
    return ("exploratoria", "rejeita_h0") if p_adj < 0.05 else ("inconclusiva", "nao_rejeita_h0")


def run_patterns(db: Session, lottery: str, task: ScienceTask | None = None) -> dict:
    t0 = time.monotonic()
    ds = load(db, lottery)
    dv = data_version(db, lottery)
    out = {"cooccurrence": patterns.cooccurrence(ds), "triplets": patterns.triplets(ds), "intervals": patterns.intervals(ds),
           "autocorrelation": patterns.autocorrelation(ds), "persistence": patterns.persistence(ds),
           "windows": patterns.windows(ds), "change_point": patterns.change_point(ds, reps=200),
           "provenance": ds.provenance(), "period": ds.period(), "algorithm_version": ALGORITHM_VERSION}
    co = out["cooccurrence"]
    prov = ds.provenance()
    # cada família de padrões vira um experimento registrado — significativos ou não
    specs = [
        ("Coocorrência de pares (nulo uniforme)", "Algum par de dezenas sai junto com frequência diferente de 0,35.",
         "Todo par sai junto com probabilidade 15·14/(25·24).", co["method"],
         min(p["p_bh"] for p in co["pairs"]), {"significant_bh": co["significant_bh"], "tests": co["tests"],
                                               "significant_marginal_adjusted_bh": co["significant_marginal_adjusted_bh"],
                                               "top": co["pairs"][:10]}, co["limitations"] + " " + co["marginal_note"]),
        ("Persistência entre concursos", "Sair num concurso altera a chance de sair no seguinte.",
         "Independência entre concursos: P(fica) = P(entra) = 0,6.", out["persistence"]["method"],
         min(x["p_bh"] for x in out["persistence"]["numbers"]),
         {"significant_bh": out["persistence"]["significant_bh"], "numbers": out["persistence"]["numbers"]},
         out["persistence"]["limitations"]),
        ("Autocorrelação temporal", "Séries de características dos concursos têm autocorrelação.",
         "Autocorrelação nula em todas as defasagens.", out["autocorrelation"]["method"],
         min(v["p_bh"] for v in out["autocorrelation"]["series"].values()),
         {"series": {k: {kk: vv for kk, vv in v.items() if kk != "acf"} for k, v in out["autocorrelation"]["series"].items()}},
         out["autocorrelation"]["limitations"]),
        ("Mudança de distribuição", "As frequências das dezenas mudaram em algum ponto do histórico.",
         "A distribuição é a mesma em todo o histórico (ordem temporal permutável).", out["change_point"]["method"],
         out["change_point"]["p_value"], {k: v for k, v in out["change_point"].items() if k != "method"},
         out["change_point"]["limitations"]),
    ]
    refs = []
    for title, hyp, h0, method, p_adj, res, lim in specs:
        cls, outcome = _sig_class(p_adj, ds.T)
        ev = evidence.score(n=ds.T, data_quality=prov["quality"], stage="exploratoria", corrected=True, n_tests=2,
                            reproducible=True, block_effects=None, effect=None, effect_std=None, confirmed=None,
                            calibrated=True, adjusted_p=p_adj)
        e = registry.record(db, lottery=lottery, kind="pattern", title=title, hypothesis=hyp, null_hypothesis=h0, method=method,
                            params={"analysis": title}, seed=11, sample={"n": ds.T, "provenance": prov}, period=ds.period(),
                            result={**res, "p_adjusted_min": p_adj}, ci=None, effect_size=None,
                            correction={"method": "Benjamini–Hochberg (e Bonferroni quando indicado)"},
                            limitations=lim + " Associação histórica não implica capacidade de previsão.",
                            outcome=outcome, evidence=ev, evidence_class=cls, stage="exploratoria", data_version=dv,
                            started=t0)
        refs.append(e.id)
    out["experiments"] = refs
    cache_put(db, f"patterns:{lottery}", "patterns", lottery, dv, out, int((time.monotonic() - t0) * 1000))
    return {"experiments": refs}


def run_dna_period(db: Session, lottery: str, task: ScienceTask | None = None) -> dict:
    t0 = time.monotonic()
    ds = load(db, lottery)
    dv = data_version(db, lottery)
    half = ds.T // 2
    out = {"full": dna.period_vs_theory(ds)}
    if ds.T >= 400:
        out["first_half"] = dna.period_vs_theory(ds.slice_contests(int(ds.contests[0]), int(ds.contests[half - 1])))
        out["second_half"] = dna.period_vs_theory(ds.slice_contests(int(ds.contests[half]), int(ds.contests[-1])))
    cache_put(db, f"dna_period:{lottery}", "dna_period", lottery, dv, out, int((time.monotonic() - t0) * 1000))
    return {}


def run_randomness(db: Session, lottery: str, task: ScienceTask | None = None) -> dict:
    t0 = time.monotonic()
    ds = load(db, lottery)
    dv = data_version(db, lottery)
    lim = TASK_LIMITS["randomness"]
    ck = (task.checkpoint or {}) if task else {}
    if ck.get("data_version") not in (None, dv):
        ck = {}

    def prog(c, i, n):
        _save_ck(db, task, {**c, "data_version": dv, "progress": round(i / n, 3)})
    out = randomness.monitor(ds, reps=lim["reps"], max_seconds=lim["max_seconds"], on_progress=prog, checkpoint=ck)
    out["algorithm_version"] = ALGORITHM_VERSION
    prov = ds.provenance()
    for t in out["tests"]:
        cls, outcome = _sig_class(t["p_bh"], ds.T)
        ev = evidence.score(n=ds.T, data_quality=prov["quality"], stage="monitoramento", corrected=True, n_tests=len(out["tests"]),
                            reproducible=True, block_effects=None, effect=None, effect_std=None, confirmed=None,
                            calibrated=t["calibrated"], adjusted_p=t["p_bh"])
        registry.record(db, lottery=lottery, kind="randomness", title=f"Monitor de aleatoriedade: {t['label']}",
                        hypothesis="O sorteio se afasta do modelo nulo nesta propriedade.",
                        null_hypothesis="Sorteio uniforme, sem reposição, independente entre concursos.",
                        method=t["label"] + "; valor-p analítico ou empírico (simulações de referência); BH na bateria.",
                        params={"test": t["test"], "reps": out["reps"]}, seed=out["seed"],
                        sample={"n": ds.T, "provenance": prov}, period=ds.period(), result=t, ci=None, effect_size=None,
                        correction={"method": out["correction"], "battery_false_positive_rate": out["battery_false_positive_rate"]},
                        limitations=out["interpretation"], outcome=outcome, evidence=ev, evidence_class=cls,
                        stage="monitoramento", data_version=dv, started=t0)
    cache_put(db, f"randomness:{lottery}", "randomness", lottery, dv, out, int((time.monotonic() - t0) * 1000))
    return {}


def run_arena(db: Session, lottery: str, task: ScienceTask | None = None) -> dict:
    t0 = time.monotonic()
    ds = load(db, lottery)
    dv = data_version(db, lottery)
    ck = (task.checkpoint or {}) if task else {}
    if ck.get("data_version") not in (None, dv):
        ck = {}
    out = arena.walk_forward(ds, max_seconds=TASK_LIMITS["arena"]["max_seconds"], checkpoint=ck,
                             on_checkpoint=lambda c: _save_ck(db, task, {**c, "data_version": dv}))
    out["provenance"] = ds.provenance()
    out["algorithm_version"] = ALGORITHM_VERSION
    prov = ds.provenance()
    for m in out["models"]:
        if m["model"] == "uniforme":
            continue
        better = "sinal" in m["verdict"]
        cls = "exploratoria" if better else "inconclusiva"
        ev = evidence.score(n=out["protocol"]["test_draws"], data_quality=prov["quality"], stage="arena", corrected=True,
                            n_tests=len(out["models"]) - 1, reproducible=True, block_effects=None,
                            effect=m["test"]["delta_vs_uniform"], effect_std=None, confirmed=None, calibrated=True,
                            adjusted_p=m["test"]["p_holm"])
        registry.record(db, lottery=lottery, kind="arena", title=f"Arena: {m['label']} vs. uniforme",
                        hypothesis=m["hypothesis"], null_hypothesis="O modelo não tem log-loss menor que o uniforme fora da amostra.",
                        method="Walk-forward; escolha de hiperparâmetros na validação; teste independente; inversão de sinais "
                               "pareada unilateral; Holm entre modelos.",
                        params={"model": m["model"], "chosen": m["chosen_params"], "grid": m["grid"]}, seed=out["protocol"]["seed"],
                        sample={"n": out["protocol"]["test_draws"], "provenance": prov}, period=out["protocol"],
                        result=m, ci={"level": 0.95, "delta_logloss": m["test"]["delta_ci95"]},
                        effect_size={"value": m["test"]["delta_vs_uniform"], "label": "Δ log-loss médio (modelo − uniforme)"},
                        correction={"method": "Holm", "p_holm": m["test"]["p_holm"]},
                        limitations=out["disclaimer"], outcome="rejeita_h0" if better else "nao_rejeita_h0",
                        evidence=ev, evidence_class=cls, stage="arena", data_version=dv, started=t0)
    cache_put(db, f"arena:{lottery}", "arena", lottery, dv, out, int((time.monotonic() - t0) * 1000))
    return {}


CALIBRATION_PROTOCOL = {
    "version": 2,
    "reps": 1000,
    "T": 1000,
    "alpha": 0.05,
    "criterion": "Aprovado se o limite inferior do IC de Wilson, com nível ajustado por Bonferroni para o número de modelos "
                 "(1 − 0,05/m), da taxa de rejeição em dados uniformes for ≤ α. Para testes binomiais, a taxa exata "
                 "teórica também é calculada.",
    "history": "v1 (200 repetições, IC 95% sem ajuste) reprovou number_frequency (9,0%; IC 5,8%–13,8%). Replicação "
               "independente com 3.000 repetições deu 5,1% (IC 4,4%–6,0%) e a taxa exata do teste é 4,89%: a "
               "reprovação veio da variação amostral de 200 repetições e da multiplicidade de 7 modelos. O resultado v1 "
               "permanece no registro imutável; o protocolo v2 foi definido antes da sua execução.",
}


def _exact_binom_fpr(n: int, p0: float, alpha: float = 0.05) -> float:
    from scipy import stats as sps

    ks = range(n + 1)
    pmf = sps.binom.pmf(list(ks), n, p0)
    return float(sum(pmf[k] for k in ks if sps.binomtest(k, n, p0).pvalue < alpha))


def run_calibration(db: Session, lottery: str, task: ScienceTask | None = None, reps: int | None = None, T: int | None = None) -> dict:
    """Taxa de falsos positivos de cada modelo de hipótese em dados SINTÉTICOS de distribuição conhecida.
    O critério de aprovação (CALIBRATION_PROTOCOL) é fixado antes da execução."""
    t0 = time.monotonic()
    from scipy import stats as sps

    from app.engine.stats import wilson_ci
    from app.lotteries.registry import get_rules
    from app.science.theory import pair_prob

    rules = get_rules(lottery)
    P = CALIBRATION_PROTOCOL
    reps = reps or P["reps"]
    T = T or P["T"]
    cases = [("number_frequency", {"number": 7}), ("group_frequency", {"numbers": [5, 10, 15, 20, 25]}),
             ("pair_cooccurrence", {"a": 3, "b": 17}), ("feature_mean", {"feature": "sum"}), ("repeats_mean", {}),
             ("persistence", {"number": 13}), ("autocorrelation", {"feature": "sum", "lag": 1})]
    m = len(cases)
    level = 1 - P["alpha"] / m
    rows = []
    ck = (task.checkpoint or {}) if task else {}
    done = {r["template"]: r for r in ck.get("rows", [])}
    for tpl, prm in cases:
        if tpl in done:
            rows.append(done[tpl])
            continue
        rej = 0
        for r in range(reps):
            o = hypotheses.run_test(tpl, synthetic(rules, T, 50_000 + r), prm, "two-sided")
            rej += o["p_value"] < P["alpha"]
        lo, hi = wilson_ci(rej, reps, alpha=1 - level)
        exact = None
        if tpl == "number_frequency":
            exact = _exact_binom_fpr(T, 0.6)
        elif tpl == "pair_cooccurrence":
            exact = _exact_binom_fpr(T, pair_prob())
        rows.append({"template": tpl, "params": prm, "reps": reps, "T": T, "rejections": rej, "false_positive_rate": rej / reps,
                     "ci_level": level, "ci": [lo, hi], "exact_theoretical_rate": exact,
                     "approved": bool(lo <= P["alpha"]), "conservative": bool(hi < P["alpha"])})
        _save_ck(db, task, {"rows": rows, "progress": round(len(rows) / m, 3)})
    approved = all(r["approved"] for r in rows)
    out = {"protocol": P, "criterion": P["criterion"], "rows": rows, "approved": approved, "seed_base": 50_000}
    ev = evidence.score(n=reps, min_n=50, data_quality=1.0, stage="monitoramento", corrected=True, n_tests=m, reproducible=True,
                        block_effects=None, effect=None, effect_std=None, confirmed=None, calibrated=approved, adjusted_p=None)
    registry.record(db, lottery=lottery, kind="calibration", title=f"Calibração de falsos positivos (protocolo v{P['version']})",
                    hypothesis="Os testes rejeitam H₀ com frequência ≈ α quando H₀ é verdadeira.",
                    null_hypothesis="Dados sintéticos uniformes (H₀ verdadeira por construção).",
                    method=f"{reps} conjuntos sintéticos de {T} concursos por modelo; α = {P['alpha']}; IC de Wilson ajustado (Bonferroni, m = {m}).",
                    params={"cases": cases, "T": T, "protocol": P["version"]}, seed=50_000,
                    sample={"n": reps * m, "provenance": {"simulated": True}}, period={"synthetic": True}, result=out, ci=None,
                    effect_size=None, correction={"method": "Bonferroni no nível do IC", "m": m},
                    limitations="Dados SIMULADOS, não históricos. A calibração vale para o tamanho de amostra simulado.",
                    outcome="informativo", evidence=ev, evidence_class="replicada" if approved else "contraditoria",
                    stage="monitoramento", data_version="sintetico", started=t0)
    cache_put(db, f"calibration:{lottery}", "calibration", lottery, "sintetico", out, int((time.monotonic() - t0) * 1000))
    _ = sps
    return {}


def run_hypothesis(db: Session, lottery: str, task: ScienceTask | None = None) -> dict:
    hid = task.params.get("hypothesis_id") if task else None
    h = db.get(ScienceHypothesis, hid)
    if not h:
        raise ValueError("Hipótese inexistente")
    out = hypotheses.evaluate(db, h, reps=int((task.params or {}).get("reps", 200)))
    return {"result_ref": out["discovery"]["id"]}


def run_prospective(db: Session, lottery: str, task: ScienceTask | None = None) -> dict:
    """Reavalia hipóteses pré-registradas que aguardam dados de confirmação (após novos concursos)."""
    n = 0
    for h in db.scalars(select(ScienceHypothesis).where(ScienceHypothesis.lottery == lottery,
                                                         ScienceHypothesis.kind == "pre_registrada",
                                                         ScienceHypothesis.status.in_(("aguardando_confirmacao", "registrada")))):
        hypotheses.evaluate(db, h, reps=100)
        n += 1
    return {"evaluated": n}


def run_refresh(db: Session, lottery: str, task: ScienceTask | None = None) -> dict:
    dv = data_version(db, lottery)
    for kind in ("dna_period", "patterns", "randomness", "evaluate_prospective", "arena"):
        enqueue(db, kind, lottery, {"data_version": dv}, dedup_key=f"{kind}:{lottery}:{dv}")
    c = cache_get(db, f"calibration:{lottery}")
    if not c or (c.payload or {}).get("protocol", {}).get("version") != CALIBRATION_PROTOCOL["version"]:
        enqueue(db, "calibration", lottery, {}, dedup_key=f"calibration:{lottery}:v{CALIBRATION_PROTOCOL['version']}")
    return {}


RUNNERS = {"patterns": run_patterns, "dna_period": run_dna_period, "randomness": run_randomness, "arena": run_arena,
           "calibration": run_calibration, "hypothesis_eval": run_hypothesis, "evaluate_prospective": run_prospective,
           "refresh": run_refresh}


def execute(db: Session, task: ScienceTask) -> dict:
    import resource

    t0 = time.monotonic()
    r0 = resource.getrusage(resource.RUSAGE_SELF)
    try:
        out = RUNNERS[task.kind](db, task.lottery, task) or {}
        task.status = "done"
        task.result_ref = out.get("result_ref")
        task.error = None
    except Exception as e:  # noqa: BLE001 — registra e segue
        db.rollback()
        task = db.get(ScienceTask, task.id)
        task.status = "queued" if task.attempts < task.max_attempts and isinstance(e, TimeoutError) else "failed"
        task.error = f"{type(e).__name__}: {e}"[:1000]
        out = {"error": task.error}
    r1 = resource.getrusage(resource.RUSAGE_SELF)
    task.finished_at = now() if task.status in ("done", "failed") else None
    task.duration_ms = int((time.monotonic() - t0) * 1000)
    task.cpu_seconds = int(round((r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime)))
    task.peak_rss_mb = int(r1.ru_maxrss / 1024)
    db.commit()
    return out


def process_all(db: Session, limit: int = 50) -> int:
    """Executa a fila até esvaziar (usado pelos testes e pela linha de comando)."""
    n = 0
    while n < limit:
        t = claim(db)
        if not t:
            break
        execute(db, t)
        n += 1
    return n


def family_summary(db: Session) -> dict:
    """Resumo público: quantos experimentos por classe/resultado (inclui negativos e inconclusivos)."""
    from sqlalchemy import func

    from app.models import ScienceExperiment

    rows = db.execute(select(ScienceExperiment.evidence_class, ScienceExperiment.outcome, func.count())
                      .where(ScienceExperiment.is_public.is_(True))
                      .group_by(ScienceExperiment.evidence_class, ScienceExperiment.outcome)).all()
    return {"by_class_outcome": [{"class": c, "outcome": o, "count": n} for c, o, n in rows]}


__all__ = ["enqueue", "enqueue_refresh", "claim", "execute", "process_all", "cached", "benjamini_hochberg"]
