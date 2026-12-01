"""PATTERN INTELLIGENCE: padrões comparados ao modelo nulo correto.

Modelo nulo: em cada concurso, 15 dezenas distintas entre 25 (sem reposição; por isso as
dezenas de um mesmo sorteio NÃO são independentes) e concursos independentes entre si.

- P(dezena i sorteada) = 15/25 = 0,6
- P(i e j no mesmo concurso) = (15·14)/(25·24) = 0,35        (não 0,6² = 0,36)
- P(i, j e k no mesmo concurso) = (15·14·13)/(25·24·23) ≈ 0,1978
Todos os padrões são exibidos, significativos ou não, com correção para múltiplos testes.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np
from scipy import stats as sps

from app.engine.stats import benjamini_hochberg, bonferroni
from app.science import theory
from app.science.common import Dataset, indicator

ALPHA = 0.05


def _binom_two_sided(k: np.ndarray, n: int, p: float) -> np.ndarray:
    """Valor-p binomial exato bilateral (método de mínima probabilidade, como em scipy.binomtest)."""
    out = np.empty(k.shape, dtype=float)
    pmf = sps.binom.pmf(np.arange(n + 1), n, p)
    for idx, kk in np.ndenumerate(k):
        out[idx] = min(1.0, pmf[pmf <= pmf[int(kk)] * (1 + 1e-7)].sum())
    return out


def cooccurrence(ds: Dataset) -> dict:
    X = indicator(ds.draws, ds.rules.universe).astype(np.int32)
    T, N = X.shape
    C = X.T @ X
    p2 = theory.pair_prob(N, ds.rules.drawn)
    exp = T * p2
    sd = np.sqrt(T * p2 * (1 - p2))
    iu = np.triu_indices(N, 1)
    k = C[iu]
    pv = _binom_two_sided(k, T, p2)
    bh, bf = benjamini_hochberg(pv), bonferroni(pv)
    z = (C - exp) / sd
    np.fill_diagonal(z, 0.0)
    pairs = [{"a": int(a + 1), "b": int(b + 1), "count": int(c), "expected": exp, "z": float((c - exp) / sd),
              "ratio": float(c / exp), "p_value": float(p), "p_bh": float(q), "p_bonferroni": float(r),
              "significant_bh": bool(q < ALPHA)}
             for a, b, c, p, q, r in zip(iu[0], iu[1], k, pv, bh, bf)]
    # nulo ajustado pelas marginais: E_ij ≈ T·f_i·f_j·(p₂/0,6²) — separa a frequência de cada dezena da associação do par
    f = X.mean(axis=0)
    adj_factor = p2 / (ds.rules.drawn / N) ** 2
    for item in pairs:
        a_, b_ = item["a"] - 1, item["b"] - 1
        pe = f[a_] * f[b_] * adj_factor
        e2 = T * pe
        item["expected_marginal_adjusted"] = float(e2)
        item["z_marginal_adjusted"] = float((item["count"] - e2) / np.sqrt(T * pe * (1 - pe)))
    za = np.array([it["z_marginal_adjusted"] for it in pairs])
    pa = 2 * sps.norm.sf(np.abs(za))
    pa_bh = benjamini_hochberg(pa)
    for it, q, r in zip(pairs, pa, pa_bh):
        it["p_marginal_adjusted"] = float(q)
        it["p_marginal_adjusted_bh"] = float(r)
        it["significant_marginal_adjusted_bh"] = bool(r < ALPHA)
    pairs.sort(key=lambda x: x["p_value"])
    return {
        "method": "Contagem de coocorrência de cada par em T concursos vs. Binomial(T, p₂), p₂ = 15·14/(25·24); "
                  "teste binomial exato bilateral; correções BH e Bonferroni sobre os 300 pares.",
        "null_model": "Sorteio uniforme sem reposição (dezenas do mesmo concurso dependentes), concursos independentes.",
        "draws": T, "pair_probability": p2, "expected_per_pair": exp, "sd_per_pair": sd,
        "matrix_counts": C.tolist(), "matrix_z": z.round(3).tolist(),
        "pairs": pairs, "tests": len(pairs), "significant_bh": sum(p["significant_bh"] for p in pairs),
        "significant_marginal_adjusted_bh": sum(p["significant_marginal_adjusted_bh"] for p in pairs),
        "marginal_note": "Desvios de pares podem vir só da frequência desigual das dezenas. O nulo ajustado pelas marginais "
                         "(aproximação normal) indica se há associação além disso.",
        "expected_false_positives_at_5pct_uncorrected": 0.05 * len(pairs),
        "limitations": "Os 300 testes são dependentes entre si (cada concurso contribui com 105 pares); BH é válido sob "
                       "dependência positiva, Bonferroni é conservador. Coocorrência passada não altera a probabilidade futura.",
    }


def triplets(ds: Dataset, top: int = 30) -> dict:
    X = indicator(ds.draws, ds.rules.universe).astype(np.int32)
    T, N = X.shape
    p3 = theory.triple_prob(N, ds.rules.drawn)
    trips, counts = [], []
    for a, b in combinations(range(N), 2):
        ab = X[:, a] & X[:, b]
        for c in range(b + 1, N):
            trips.append((a + 1, b + 1, c + 1))
            counts.append(int((ab & X[:, c]).sum()))
    counts = np.array(counts)
    pv = _binom_two_sided(counts, T, p3)
    bh = benjamini_hochberg(pv)
    order = np.argsort(pv)
    exp = T * p3
    sd = np.sqrt(T * p3 * (1 - p3))
    rows = [{"numbers": list(trips[i]), "count": int(counts[i]), "expected": exp, "z": float((counts[i] - exp) / sd),
             "p_value": float(pv[i]), "p_bh": float(bh[i]), "significant_bh": bool(bh[i] < ALPHA)} for i in order]
    return {"method": "Coocorrência de trincas vs. Binomial(T, p₃), p₃ = 15·14·13/(25·24·23); BH sobre 2.300 trincas.",
            "draws": T, "triple_probability": p3, "expected_per_triple": exp, "tests": len(rows),
            "significant_bh": int(sum(r["significant_bh"] for r in rows)),
            "most_extreme": rows[:top], "least_extreme": rows[-5:],
            "z_distribution": np.histogram([r["z"] for r in rows], bins=np.arange(-5, 5.5, 0.5))[0].tolist(),
            "limitations": "Com 2.300 testes, dezenas de valores-p < 0,05 são esperadas por acaso (≈115)."}


def intervals(ds: Dataset) -> dict:
    """Intervalos entre aparições de cada dezena vs. Geométrica(0,6) (consequência da independência)."""
    X = indicator(ds.draws, ds.rules.universe)
    p = ds.rules.drawn / ds.rules.universe
    all_gaps = []
    per = []
    for i in range(X.shape[1]):
        pos = np.nonzero(X[:, i])[0]
        g = np.diff(pos)
        all_gaps.extend(g.tolist())
        per.append({"number": i + 1, "mean_gap": float(g.mean()) if g.size else None, "max_gap": int(g.max()) if g.size else None,
                    "current_gap": int(X.shape[0] - 1 - pos[-1]) if pos.size else None})
    g = np.array(all_gaps)
    kmax = 8
    obs = np.array([(g == k).sum() for k in range(1, kmax)] + [(g >= kmax).sum()])
    probs = np.array([(1 - p) ** (k - 1) * p for k in range(1, kmax)] + [(1 - p) ** (kmax - 1)])
    exp = probs * g.size
    chi2 = float(((obs - exp) ** 2 / exp).sum())
    pval = float(sps.chi2.sf(chi2, len(obs) - 1))
    return {"method": "Distribuição dos intervalos (em concursos) entre aparições consecutivas, agregada nas 25 dezenas, "
                      "vs. Geométrica(p = 0,6); qui-quadrado de aderência.",
            "gaps": int(g.size), "observed": obs.tolist(), "expected": exp.tolist(), "labels": [str(k) for k in range(1, kmax)] + [f"≥{kmax}"],
            "chi2": chi2, "df": len(obs) - 1, "p_value": pval, "mean_gap_observed": float(g.mean()), "mean_gap_expected": 1 / p,
            "per_number": per,
            "limitations": "Intervalos de uma mesma dezena e entre dezenas não são totalmente independentes; o teste é aproximado. "
                           "O 'atraso' atual de uma dezena não altera sua probabilidade (falácia do apostador)."}


def acf(x: np.ndarray, lags: int) -> np.ndarray:
    x = np.asarray(x, float) - np.mean(x)
    d = (x * x).sum()
    return np.array([(x[:-k] * x[k:]).sum() / d for k in range(1, lags + 1)])


def autocorrelation(ds: Dataset, lags: int = 20) -> dict:
    T = ds.T
    series = {
        "sum": theory.values_for_draws(ds.draws, "sum").astype(float),
        "odd_count": theory.values_for_draws(ds.draws, "odd_count").astype(float),
        "max_consecutive": theory.values_for_draws(ds.draws, "max_consecutive").astype(float),
    }
    from app.engine.features import draws_to_masks

    m = draws_to_masks(ds.draws)
    series["repeats_previous"] = np.bitwise_count(m[1:] & m[:-1]).astype(float)
    out, pvals = {}, []
    for name, x in series.items():
        r = acf(x, lags)
        n = len(x)
        q = n * (n + 2) * np.sum(r ** 2 / (n - np.arange(1, lags + 1)))
        p = float(sps.chi2.sf(q, lags))
        pvals.append(p)
        out[name] = {"acf": r.round(4).tolist(), "bound95": 1.96 / np.sqrt(n), "ljung_box_q": float(q), "df": lags, "p_value": p,
                     "lags_outside_bound": [k + 1 for k, v in enumerate(r) if abs(v) > 1.96 / np.sqrt(n)]}
    adj = benjamini_hochberg(np.array(pvals))
    for (name, v), a in zip(out.items(), adj):
        v["p_bh"] = float(a)
        v["significant_bh"] = bool(a < ALPHA)
    note = ("A série de repetições usa pares de concursos consecutivos sobrepostos; sob o modelo nulo ela tem "
            "autocorrelação teórica nula para defasagens ≥ 2, mas não exatamente nula na defasagem 1.")
    return {"method": "Autocorrelação amostral (defasagens 1..%d), bandas ±1,96/√n e Ljung–Box Q ~ χ²(%d); BH entre séries." % (lags, lags),
            "draws": T, "series": out, "limitations": note}


def persistence(ds: Dataset) -> dict:
    """P(dezena no concurso t+1 | estava no t) vs. 0,6 (independência entre concursos)."""
    X = indicator(ds.draws, ds.rules.universe).astype(bool)
    p = ds.rules.drawn / ds.rules.universe
    rows, pv = [], []
    for i in range(X.shape[1]):
        a, b = X[:-1, i], X[1:, i]
        n1, k1 = int(a.sum()), int((a & b).sum())
        n0, k0 = int((~a).sum()), int((~a & b).sum())
        t = sps.fisher_exact([[k1, n1 - k1], [k0, n0 - k0]])
        rows.append({"number": i + 1, "p_stay": k1 / n1 if n1 else None, "p_enter": k0 / n0 if n0 else None,
                     "expected": p, "n_after_present": n1, "n_after_absent": n0, "fisher_p": float(t.pvalue),
                     "odds_ratio": float(t.statistic) if np.isfinite(t.statistic) else None})
        pv.append(float(t.pvalue))
    adj = benjamini_hochberg(np.array(pv))
    for r, a in zip(rows, adj):
        r["p_bh"] = float(a)
        r["significant_bh"] = bool(a < ALPHA)
    return {"method": "Tabela 2×2 por dezena (presente em t × presente em t+1), teste exato de Fisher; BH sobre 25 dezenas.",
            "draws": ds.T, "numbers": rows, "significant_bh": sum(r["significant_bh"] for r in rows),
            "limitations": "Mede só dependência de 1ª ordem. Sob independência, P(fica) = P(entra) = 0,6."}


def change_point(ds: Dataset, reps: int = 200, seed: int = 11, min_seg: int = 200, step: int = 25) -> dict:
    """Mudança de distribuição: maior qui-quadrado de homogeneidade (antes × depois) sobre pontos candidatos,
    calibrado por permutação da ordem dos concursos (controla a busca pelo melhor ponto)."""
    X = indicator(ds.draws, ds.rules.universe).astype(float)
    T = X.shape[0]
    min_seg = min(min_seg, max(50, T // 4))
    cands = np.arange(min_seg, T - min_seg + 1, step)
    lim = "Detecta mudança nas frequências marginais; mudanças em outras propriedades exigem outros testes."
    if not cands.size:
        return {"draws": T, "method": "Estatística máxima de homogeneidade (antes/depois)", "statistic": None,
                "best_split_index": None, "best_split_contest": None, "p_value": None, "reps": 0, "seed": seed,
                "signal": False, "note": "Amostra insuficiente para detecção de mudança", "limitations": lim}

    def stat(M):
        cs = np.cumsum(M, axis=0)
        tot = cs[-1]
        best, arg = -1.0, 0
        for c in cands:
            a = cs[c - 1]
            b = tot - a
            ea, eb = c * 0.6, (T - c) * 0.6
            # qui-quadrado por dezena (presença), somado nas 25 dezenas, com variância binomial
            chi = (((a - ea) ** 2) / (c * 0.24) + ((b - eb) ** 2) / ((T - c) * 0.24)
                   - ((tot - T * 0.6) ** 2) / (T * 0.24)).sum()
            if chi > best:
                best, arg = float(chi), int(c)
        return best, arg

    obs, at = stat(X)
    if reps <= 0:  # só a estatística (o chamador calibra por simulação)
        return {"draws": T, "method": "Estatística máxima de homogeneidade (antes/depois)", "statistic": obs,
                "best_split_index": at, "best_split_contest": int(ds.contests[at]), "p_value": None, "reps": 0, "seed": seed,
                "limitations": lim}
    rng = np.random.default_rng(seed)
    null = np.array([stat(X[rng.permutation(T)])[0] for _ in range(reps)])
    p = float((1 + (null >= obs).sum()) / (reps + 1))
    return {"method": "Estatística máxima de homogeneidade (antes/depois) sobre %d pontos candidatos; valor-p por %d permutações "
                      "da ordem temporal (seed %d)." % (cands.size, reps, seed),
            "draws": T, "statistic": obs, "best_split_index": at,
            "best_split_contest": int(ds.contests[at]) if at < T else None, "p_value": p, "reps": reps, "seed": seed,
            "null_quantiles": {q: float(np.quantile(null, q)) for q in (0.5, 0.9, 0.95, 0.99)},
            "signal": bool(p < ALPHA), "limitations": lim}


def windows(ds: Dataset, sizes=(50, 100, 500)) -> dict:
    """Frequências em janelas recentes vs. resto do histórico, com teste exato e BH por janela."""
    X = indicator(ds.draws, ds.rules.universe)
    T = X.shape[0]
    out = []
    for w in sizes:
        if w >= T:
            continue
        k = X[-w:].sum(axis=0)
        pv = _binom_two_sided(k, w, 0.6)
        adj = benjamini_hochberg(pv)
        out.append({"window": w, "first_contest": int(ds.contests[-w]),
                    "numbers": [{"number": i + 1, "count": int(k[i]), "expected": 0.6 * w, "relative": float(k[i] / w),
                                 "p_value": float(pv[i]), "p_bh": float(adj[i]), "significant_bh": bool(adj[i] < ALPHA)}
                                for i in range(25)],
                    "significant_bh": int((adj < ALPHA).sum())})
    return {"method": "Contagem em cada janela recente vs. Binomial(w, 0,6); BH por janela.", "draws": T, "windows": out,
            "limitations": "Janelas curtas têm pouco poder; variações grandes em janelas curtas são esperadas por acaso."}
