"""Calibração estatística (Fase 9).

Estima, por simulação sob H0 (sorteios uniformes e independentes), a taxa de
falsos positivos dos testes do laboratório e verifica reprodutibilidade,
ausência de vazamento temporal e correção para múltiplas comparações.

Cada experimento usa um histórico simulado NOVO e independente (seed
distinta), de modo que os conjuntos de teste são independentes entre si.

Uso:  python -m scripts.calibrate --out ../docs/evidence/calibracao-fase9.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import time
from multiprocessing import Pool

import numpy as np
from scipy import stats as sps

from app.engine import backtest, hypothesis, stats
from app.lotteries.registry import LOTOFACIL as R

ALPHA = 0.05
T_DRAWS, TRAIN, STEPS, GAMES, NULL_REPS = 300, 100, 200, 10, 1000


def _bt(args):
    strategy, i = args
    rng = np.random.default_rng([2026, {"hot": 1, "cold": 2, "random": 3, "filters": 4}[strategy], i])
    d = stats.simulate_draws(R, T_DRAWS, rng)
    params = {"window": 50} if strategy in ("hot", "cold") else {"filters": {"odd": [7, 8]}} if strategy == "filters" else {}
    r = backtest.walk_forward(R, d, np.arange(T_DRAWS), strategy, params, GAMES, TRAIN, seed=i,
                              baseline_reps=1, max_steps=STEPS, null_reps=NULL_REPS)
    return r["test"]["p_value"]


def _family(i):
    """4 estratégias testadas no MESMO histórico (família de 4 comparações)."""
    rng = np.random.default_rng([77, i])
    d = stats.simulate_draws(R, T_DRAWS, rng)
    ps = []
    for s, prm in (("hot", {"window": 50}), ("cold", {"window": 50}), ("random", {}), ("filters", {"filters": {"odd": [7, 8]}})):
        r = backtest.walk_forward(R, d, np.arange(T_DRAWS), s, prm, GAMES, TRAIN, seed=i, baseline_reps=1,
                                  max_steps=STEPS, null_reps=NULL_REPS, family_size=4)
        ps.append((r["test"]["p_value"], r["test"]["p_adj_bonferroni"]))
    return ps


def _unif(i):
    d = stats.simulate_draws(R, 200, np.random.default_rng([5, i]))
    return stats.uniformity_test(R, d)["result"]["p_value"]


def _hyp(i):
    d = stats.simulate_draws(R, 400, np.random.default_rng([9, i]))
    spec = hypothesis.HypothesisSpec(type="feature_value_rate", feature="odd_count", value=8, null_reps=20, seed=i)
    return hypothesis.run_hypothesis(R, d, spec)["classification"]


def _rate(k, n):
    ci = sps.binomtest(k, n).proportion_ci(0.95, method="exact")
    return {"rejections": k, "experiments": n, "rate": k / n, "ci95_exact": [ci.low, ci.high],
            "nominal": ALPHA, "nominal_inside_ci": bool(ci.low <= ALPHA <= ci.high)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10_000, help="experimentos do backtest principal (estratégia hot)")
    ap.add_argument("--n-other", type=int, default=2_000)
    ap.add_argument("--n-family", type=int, default=2_000)
    ap.add_argument("--n-unif", type=int, default=10_000)
    ap.add_argument("--n-hyp", type=int, default=2_000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = time.time()
    out = {"config": {"draws_per_history": T_DRAWS, "train_size": TRAIN, "test_steps": STEPS, "games": GAMES,
                      "null_reps_per_test": NULL_REPS, "alpha": ALPHA},
           "environment": {"python": platform.python_version(), "numpy": np.__version__, "cpus": os.cpu_count()}}
    with Pool() as pool:
        # 1. backtest: estratégia principal (dezenas quentes), >= 10.000 experimentos independentes
        p = np.array(pool.map(_bt, [("hot", i) for i in range(a.n)], chunksize=50))
        out["backtest_hot"] = _rate(int((p < ALPHA).sum()), a.n)
        out["backtest_hot"]["p_value_uniformity_ks"] = float(sps.kstest(p, "uniform").pvalue)
        out["backtest_hot"]["p_quantiles"] = {q: float(np.quantile(p, q)) for q in (0.01, 0.05, 0.25, 0.5, 0.75)}
        # 2. outras estratégias
        for s in ("cold", "random", "filters"):
            p = np.array(pool.map(_bt, [(s, i) for i in range(a.n_other)], chunksize=50))
            out[f"backtest_{s}"] = _rate(int((p < ALPHA).sum()), a.n_other)
        # 3. família de 4 comparações no mesmo histórico: FWER sem e com Bonferroni
        fam = pool.map(_family, range(a.n_family), chunksize=20)
        raw_any = sum(any(pv < ALPHA for pv, _ in f) for f in fam)
        adj_any = sum(any(pa < ALPHA for _, pa in f) for f in fam)
        out["backtest_family_of_4"] = {"fwer_uncorrected": _rate(raw_any, a.n_family), "fwer_bonferroni": _rate(adj_any, a.n_family)}
        # 4. uniformidade
        p = np.array(pool.map(_unif, range(a.n_unif), chunksize=200))
        out["uniformity_test"] = _rate(int((p < ALPHA).sum()), a.n_unif)
        # 5. laboratório de hipóteses sob H0
        cls = pool.map(_hyp, range(a.n_hyp), chunksize=20)
        counts = {c: cls.count(c) for c in set(cls)}
        out["hypothesis_lab_under_h0"] = {"experiments": a.n_hyp, "classifications": counts,
                                          "confirmed_rate": counts.get("confirmed", 0) / a.n_hyp,
                                          "note": "Sob H0, 'confirmado' exige dois testes independentes significativos: taxa esperada ≈ α²/2."}
    # 6. reprodutibilidade: mesma seed -> resultado idêntico (hash)
    d = stats.simulate_draws(R, T_DRAWS, np.random.default_rng(123))
    h = []
    for _ in range(3):
        r = backtest.walk_forward(R, d, np.arange(T_DRAWS), "hot", {"window": 50}, GAMES, TRAIN, seed=7, baseline_reps=3,
                                  max_steps=STEPS, null_reps=NULL_REPS)
        h.append(hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest())
    out["reproducibility"] = {"runs": 3, "identical": len(set(h)) == 1, "hash": h[0]}
    # 7. vazamento temporal: a estratégia nunca recebe concursos >= t
    seen = []
    orig = backtest.make_strategy
    U = backtest.universe_masks(25, 15)

    def spy_factory(*_a, **_k):
        def f(hist, n, rng):
            seen.append(hist.shape[0])
            return backtest._random_masks(U, None, n, rng)
        return f

    backtest.make_strategy = spy_factory
    try:
        backtest.walk_forward(R, d, np.arange(T_DRAWS), "random", {}, 2, TRAIN, baseline_reps=1, max_steps=STEPS, null_reps=10)
    finally:
        backtest.make_strategy = orig
    out["temporal_leakage"] = {"checked_steps": len(seen), "history_length_equals_t": seen == list(range(TRAIN, TRAIN + STEPS))}
    out["elapsed_s"] = round(time.time() - t0, 1)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
