"""STATISTICAL DNA: perfil estatístico de cada concurso comparado às distribuições teóricas exatas.

Ser "típico" ou "raro" em uma característica NÃO altera a probabilidade futura de nenhuma
combinação: sob o modelo nulo, toda combinação tem probabilidade 1/3.268.760.
"""
from __future__ import annotations

import numpy as np

from app.engine.stats import _gof, benjamini_hochberg
from app.science import theory
from app.science.common import Dataset

DISCLAIMER = ("Percentis e raridade descrevem a combinação em relação a todas as C(25,15) combinações possíveis. "
              "Uma característica comum ou rara não aumenta nem diminui a probabilidade de qualquer concurso futuro: "
              "sob sorteio uniforme, toda combinação tem a mesma probabilidade (1 em 3.268.760).")


def _profile_numbers(nums: list[int], prev: list[int] | None, prior_counts: np.ndarray | None, prior_n: int) -> dict:
    a = np.array(sorted(nums), dtype=np.int64)
    gaps = np.diff(a)
    rows = [int(((a - 1) // 5 == r).sum()) for r in range(5)]
    cols = [int(((a - 1) % 5 == c).sum()) for c in range(5)]
    runs, cur = [], 1
    for g in gaps:
        if g == 1:
            cur += 1
        else:
            runs.append(cur)
            cur = 1
    runs.append(cur)
    out = {
        "numbers": a.tolist(),
        "descriptive": {
            "sum": int(a.sum()), "mean": float(a.mean()), "median": int(a[len(a) // 2]),
            "variance": float(a.var()), "std": float(a.std()),
            "odd": int((a % 2).sum()), "even": int((1 - a % 2).sum()),
            "primes": [int(x) for x in a if x in theory.PRIMES],
            "multiples": {"3": [int(x) for x in a if x % 3 == 0], "5": [int(x) for x in a if x % 5 == 0]},
            "min": int(a[0]), "max": int(a[-1]), "amplitude": int(a[-1] - a[0]),
            "gaps": gaps.tolist(), "max_gap": int(gaps.max()), "mean_gap": float(gaps.mean()),
            "consecutive_runs": runs, "max_consecutive": int(max(runs)), "consecutive_pairs": int((gaps == 1).sum()),
            "rows": rows, "cols": cols,
            "row_entropy_bits": theory.entropy_bits(rows), "col_entropy_bits": theory.entropy_bits(cols),
            "ranges": {f"{5 * i + 1:02d}-{5 * i + 5:02d}": rows[i] for i in range(5)},
        },
    }
    if prev is not None:
        rep = sorted(set(nums) & set(prev))
        rd = theory.repeats_distribution()
        out["repeats_previous"] = {"count": len(rep), "numbers": rep, "expected": 9.0,
                                   "tail": theory.cdf_tail(rd, len(rep)), "distribution": "hipergeométrica exata"}
    if prior_counts is not None and prior_n > 0:
        rel = prior_counts[a - 1] / prior_n
        out["historical_frequency_before"] = {
            "draws_before": prior_n, "per_number": {int(n): float(r) for n, r in zip(a, rel)},
            "mean_relative": float(rel.mean()), "expected": 0.6,
            "note": "Frequência de cada dezena nos concursos ANTERIORES a este (sem vazamento temporal). "
                    "Descritivo: não indica tendência futura.",
        }
    return out


FEATURE_FROM_DESC = {
    "sum": lambda d: d["sum"], "odd_count": lambda d: d["odd"], "even_count": lambda d: d["even"],
    "prime_count": lambda d: len(d["primes"]), "mult3_count": lambda d: len(d["multiples"]["3"]),
    "mult5_count": lambda d: len(d["multiples"]["5"]), "consecutive_pairs": lambda d: d["consecutive_pairs"],
    "max_consecutive": lambda d: d["max_consecutive"], "min": lambda d: d["min"], "max": lambda d: d["max"],
    "median": lambda d: d["median"], "amplitude": lambda d: d["amplitude"], "max_gap": lambda d: d["max_gap"],
    "variance_x100": lambda d: int(round(d["variance"] * 100)),
    "row_entropy_x1000": lambda d: int(round(d["row_entropy_bits"] * 1000)),
    "col_entropy_x1000": lambda d: int(round(d["col_entropy_bits"] * 1000)),
    **{f"row_{i}": (lambda i: lambda d: d["rows"][i - 1])(i) for i in range(1, 6)},
    **{f"col_{i}": (lambda i: lambda d: d["cols"][i - 1])(i) for i in range(1, 6)},
}


REDUNDANT = {"even_count": "complementar de odd_count (pares = 15 − ímpares)",
             "col_5": "mesmo conjunto que mult5_count (05, 10, 15, 20, 25)"}


def theoretical_position(desc: dict) -> dict:
    out = {}
    for f, get in FEATURE_FROM_DESC.items():
        dist = theory.distribution(f)
        x = get(desc)
        m, v = theory.moments(dist)
        t = theory.cdf_tail(dist, x)
        out[f] = {"label": theory.DNA_FEATURES[f], "value": x, "theoretical_mean": m, "theoretical_sd": v ** 0.5,
                  "z": (x - m) / v ** 0.5 if v else 0.0, "percentile": t["p_le"], "p_eq": t["p_eq"],
                  "two_sided_tail": t["two_sided"]}
    return out


def contest_dna(ds: Dataset, contest: int) -> dict:
    idx = np.nonzero(ds.contests == contest)[0]
    if not idx.size:
        raise KeyError(contest)
    i = int(idx[0])
    from app.science.common import indicator

    prior = indicator(ds.draws[:i], ds.rules.universe).sum(axis=0) if i else None
    prev = ds.draws[i - 1].tolist() if i and ds.contests[i - 1] == contest - 1 else None
    p = _profile_numbers(ds.draws[i].tolist(), prev, prior, i)
    p["theoretical"] = theoretical_position(p["descriptive"])
    tails = np.array([v["two_sided_tail"] for k, v in p["theoretical"].items() if k not in REDUNDANT])
    p["multiple_testing"] = {
        "features_tested": len(tails), "min_two_sided_tail": float(tails.min()),
        "min_tail_bh_adjusted": float(benjamini_hochberg(tails).min()),
        "note": "Com muitas características avaliadas, algumas parecerão 'raras' por acaso; os valores ajustados (BH) mostram isso.",
    }
    p.update(contest=contest, date=str(ds.dates[i]) if ds.dates[i] else None, draw_order=ds.orders[i],
             validation_status=ds.statuses[i], disclaimer=DISCLAIMER)
    return p


def compare_contests(ds: Dataset, a: int, b: int) -> dict:
    A, B = contest_dna(ds, a), contest_dna(ds, b)
    diff = {f: {"a": A["theoretical"][f]["value"], "b": B["theoretical"][f]["value"],
                "diff": A["theoretical"][f]["value"] - B["theoretical"][f]["value"],
                "percentile_a": A["theoretical"][f]["percentile"], "percentile_b": B["theoretical"][f]["percentile"]}
            for f in FEATURE_FROM_DESC}
    common = sorted(set(A["numbers"]) & set(B["numbers"]))
    return {"a": A, "b": B, "differences": diff, "common_numbers": common, "common_count": len(common),
            "common_expected": 9.0, "disclaimer": DISCLAIMER}


def period_vs_theory(ds: Dataset, features: list[str] | None = None) -> dict:
    """Distribuição observada de cada característica no período vs. distribuição exata (qui-quadrado, BH)."""
    # características idênticas ou complementares a outra não entram duas vezes na família de testes
    feats = features or [f for f in FEATURE_FROM_DESC if f not in REDUNDANT]
    rows = []
    for f in feats:
        vals = theory.values_for_draws(ds.draws, f)
        dist = theory.distribution(f)
        g = _gof(np.asarray(vals), dist)
        m, v = theory.moments(dist)
        se = (v / len(vals)) ** 0.5 if len(vals) else float("nan")
        mean_obs = float(np.mean(vals)) if len(vals) else None
        rows.append({"feature": f, "label": theory.DNA_FEATURES[f], "n": int(len(vals)), "mean_observed": mean_obs,
                     "mean_theoretical": m, "mean_ci95": [mean_obs - 1.96 * se, mean_obs + 1.96 * se] if mean_obs is not None else None,
                     "z_mean": (mean_obs - m) / se if mean_obs is not None and se else None,
                     "chi2": g.get("statistic"), "df": g.get("df"), "p_value": g.get("p_value"), "cohen_w": g.get("cohens_w"),
                     "observed": {int(k): int(c) for k, c in zip(*np.unique(vals, return_counts=True))},
                     "theoretical": {int(k): float(p) for k, p in dist.items()}})
    p = np.array([r["p_value"] if r["p_value"] is not None else 1.0 for r in rows])
    adj = benjamini_hochberg(p)
    for r, a in zip(rows, adj):
        r["p_bh"] = float(a)
        r["significant_after_correction"] = bool(a < 0.05)
    return {"features": rows, "period": ds.period(), "provenance": ds.provenance(), "correction": "Benjamini–Hochberg (FDR 5%)",
            "excluded_redundant": REDUNDANT,
            "disclaimer": DISCLAIMER}
