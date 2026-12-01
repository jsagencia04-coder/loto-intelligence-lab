"""RANDOMNESS MONITOR: bateria de testes do sorteio contra o modelo nulo, com simulações de referência
e calibração de falsos positivos.

Um resultado incomum é classificado como "sinal que exige investigação adicional". Ele NUNCA é
apresentado como manipulação ou fraude: com muitos testes, sinais aparecem por acaso; a origem
dos dados (oficial ou independente) e mudanças de procedimento também precisam ser consideradas.
"""
from __future__ import annotations

import time

import numpy as np
from scipy import stats as sps

from app.engine import stats as S
from app.engine.features import draws_to_masks
from app.engine.stats import benjamini_hochberg
from app.science import patterns, theory
from app.science.common import Dataset, indicator, synthetic

ALPHA = 0.05
TESTS = {
    "uniformity": "Uniformidade das 25 dezenas (χ² corrigido para sorteio sem reposição)",
    "repeats": "Repetições entre concursos consecutivos vs. hipergeométrica",
    "ljung_box_sum": "Independência temporal da soma (Ljung–Box, 20 defasagens)",
    "odd_count": "Distribuição de ímpares vs. exata",
    "sum": "Distribuição da soma vs. exata",
    "max_consecutive": "Maior sequência consecutiva vs. exata",
    "pairs_adjusted": "Pares além das marginais (menor p ajustado entre 300 pares)",
    "persistence": "Persistência entre concursos (menor p entre 25 dezenas, Fisher)",
    "change_point": "Mudança de distribuição (estatística máxima de homogeneidade)",
}


def _battery(ds: Dataset) -> dict[str, dict]:
    r = ds.rules
    out = {}
    u = S.uniformity_test(r, ds.draws)["result"]
    out["uniformity"] = {"statistic": u["statistic"], "p_value": u["p_value"]}
    rp = S.repeats(r, ds.draws)["result"]["gof"]
    out["repeats"] = {"statistic": rp["statistic"], "p_value": rp["p_value"]}
    lb = patterns.autocorrelation(ds)["series"]["sum"]
    out["ljung_box_sum"] = {"statistic": lb["ljung_box_q"], "p_value": lb["p_value"]}
    for f in ("odd_count", "sum", "max_consecutive"):
        vals = theory.values_for_draws(ds.draws, f)
        g = S._gof(np.asarray(vals), theory.distribution(f))
        out[f] = {"statistic": g["statistic"], "p_value": g["p_value"]}
    co = patterns.cooccurrence(ds)
    mp = min(p["p_marginal_adjusted"] for p in co["pairs"])
    out["pairs_adjusted"] = {"statistic": -np.log10(max(mp, 1e-300)), "p_value": min(1.0, mp * len(co["pairs"]))}
    pe = patterns.persistence(ds)
    mp2 = min(x["fisher_p"] for x in pe["numbers"])
    out["persistence"] = {"statistic": -np.log10(max(mp2, 1e-300)), "p_value": min(1.0, mp2 * 25)}
    cp = patterns.change_point(ds, reps=0) if ds.T >= 400 else {"statistic": None}
    out["change_point"] = {"statistic": cp.get("statistic"), "p_value": None}  # calibrado pelas simulações
    return out


def monitor(ds: Dataset, reps: int = 200, seed: int = 4242, max_seconds: float = 900.0, on_progress=None,
            checkpoint: dict | None = None) -> dict:
    t0 = time.monotonic()
    obs = _battery(ds)
    ck = checkpoint or {}
    sims: list[dict] = ck.get("sims", [])
    for i in range(len(sims), reps):
        b = _battery(synthetic(ds.rules, ds.T, seed + i))
        sims.append({k: v["statistic"] for k, v in b.items()} | {f"p_{k}": v["p_value"] for k, v in b.items()})
        if on_progress and (i + 1) % 10 == 0:
            on_progress({"sims": sims}, i + 1, reps)
        if time.monotonic() - t0 > max_seconds:
            raise TimeoutError("Tempo máximo do monitor excedido; retomável pelo checkpoint")
    rows = []
    for k, label in TESTS.items():
        s_obs = obs[k]["statistic"]
        null = np.array([s[k] for s in sims if s.get(k) is not None], dtype=float)
        emp = float((1 + (null >= s_obs).sum()) / (null.size + 1)) if s_obs is not None and null.size else None
        p_analytic = obs[k]["p_value"]
        p_use = p_analytic if p_analytic is not None else emp
        ps_null = np.array([s.get(f"p_{k}") for s in sims if s.get(f"p_{k}") is not None], dtype=float)
        if k == "change_point" and null.size:
            # valor-p empírico de cada simulação contra as demais (calibração do próprio procedimento)
            ps_null = np.array([(1 + (null >= x).sum() - 1) / null.size for x in null])
        fpr = float((ps_null < ALPHA).mean()) if ps_null.size else None
        lo, hi = S.wilson_ci(int((ps_null < ALPHA).sum()), int(ps_null.size)) if ps_null.size else (None, None)
        rows.append({"test": k, "label": label, "statistic": s_obs, "p_value": p_use, "p_analytic": p_analytic,
                     "p_empirical": emp, "reference_quantiles": {q: float(np.quantile(null, q)) for q in (0.5, 0.95, 0.99)} if null.size else None,
                     "false_positive_rate": fpr, "fpr_ci95": [lo, hi], "calibrated": bool(fpr is not None and lo <= ALPHA),
                     "conservative": bool(fpr is not None and hi < ALPHA)})
    p = np.array([r["p_value"] if r["p_value"] is not None else 1.0 for r in rows])
    adj = benjamini_hochberg(p)
    for r, a in zip(rows, adj):
        r["p_bh"] = float(a)
        r["signal"] = bool(a < ALPHA)
        r["status"] = "sinal que exige investigação adicional" if r["signal"] else "compatível com o modelo nulo"
    # taxa de falsos positivos da BATERIA inteira (família) nas simulações uniformes
    fam = []
    for s in sims:
        ps = np.array([s.get(f"p_{k}") if s.get(f"p_{k}") is not None else 1.0 for k in TESTS])
        fam.append(bool((benjamini_hochberg(ps) < ALPHA).any()))
    fam_rate = float(np.mean(fam)) if fam else None
    # observado vs esperado (distribuições combinatórias) para os gráficos
    charts = {}
    for f in ("odd_count", "sum", "max_consecutive", "prime_count"):
        vals = theory.values_for_draws(ds.draws, f)
        d = theory.distribution(f)
        u, c = np.unique(vals, return_counts=True)
        charts[f] = {"label": theory.DNA_FEATURES[f], "observed": {int(a): int(b) for a, b in zip(u, c)},
                     "expected": {int(a): float(pp * ds.T) for a, pp in d.items()}}
    X = indicator(ds.draws, ds.rules.universe)
    freq = X.mean(axis=0)
    ci = [S.wilson_ci(int(X[:, i].sum()), ds.T) for i in range(ds.rules.universe)]
    rolling = []
    w = 300
    for end in range(w, ds.T + 1, 50):
        sub = X[end - w:end]
        k = sub.sum(axis=0)
        chi = float((((k - 0.6 * w) ** 2) / (w * 0.24)).sum() * (24 / 25) / 1.0)
        rolling.append({"until_contest": int(ds.contests[end - 1]), "chi2_approx": chi})
    return {
        "draws": ds.T, "period": ds.period(), "provenance": ds.provenance(), "reps": len(sims), "seed": seed,
        "tests": rows, "signals": [r["test"] for r in rows if r["signal"]],
        "battery_false_positive_rate": fam_rate,
        "frequency": [{"number": i + 1, "relative": float(freq[i]), "ci95": list(ci[i]), "expected": 0.6} for i in range(25)],
        "combinatorial": charts, "rolling_uniformity_w300": rolling,
        "correction": "Benjamini–Hochberg sobre os %d testes da bateria" % len(TESTS),
        "interpretation": ("Sinais estatísticos indicam apenas que o resultado é incomum sob o modelo nulo. Eles não "
                           "demonstram manipulação ou fraude: exigem investigação adicional, incluindo a validação "
                           "oficial dos dados e possíveis mudanças de procedimento ao longo do tempo."),
        "duration_s": round(time.monotonic() - t0, 1),
    }
