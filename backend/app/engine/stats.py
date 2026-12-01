"""Motor estatístico: descritiva, inferência e detecção de anomalias.

Entrada padrão: ``draws`` — array (T, D) de dezenas em ordem cronológica.
Todos os resultados seguem o envelope de ``_result`` (método, fórmula,
amostra, período, resultado, limitações, interpretação).
"""
from __future__ import annotations

import re
from math import comb, sqrt

import numpy as np
from scipy import stats as sps

from app.engine.features import FEATURES, draw_feature_values, feature_labels, rules_feature_dist
from app.lotteries.registry import LotteryRules

ALPHA = 0.05

DEFAULT_LIMITATIONS = (
    "Frequências passadas descrevem o histórico; em sorteios independentes e uniformes "
    "elas não alteram a probabilidade de nenhuma dezena no próximo concurso."
)


def _br(text: str) -> str:
    """Decimais no padrão brasileiro (0,05) em textos para o usuário."""
    return re.sub(r"(?<=\d)\.(?=\d)", ",", text)


def _result(method, formula, sample, period, result, limitations, interpretation):
    interpretation = _br(interpretation)
    return {
        "method": method,
        "formula": formula,
        "sample": sample,
        "period": period,
        "result": result,
        "limitations": limitations,
        "interpretation": interpretation,
    }


def _period(contests, dates) -> dict:
    if contests is None or len(contests) == 0:
        return {}
    out = {"first_contest": int(contests[0]), "last_contest": int(contests[-1])}
    if dates is not None and len(dates):
        out["first_date"] = str(dates[0])
        out["last_date"] = str(dates[-1])
    return out


# ---------------------------------------------------------------------------
# Utilidades estatísticas
# ---------------------------------------------------------------------------


def wilson_ci(k: int, n: int, alpha: float = ALPHA) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    z = sps.norm.ppf(1 - alpha / 2)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def benjamini_hochberg(p: np.ndarray) -> np.ndarray:
    """Valores-p ajustados (FDR, Benjamini–Hochberg)."""
    p = np.asarray(p, dtype=float)
    n = p.size
    order = np.argsort(p)
    ranked = p[order] * n / np.arange(1, n + 1)
    adj = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(adj, 1.0)
    return out


def bonferroni(p: np.ndarray) -> np.ndarray:
    return np.minimum(np.asarray(p, dtype=float) * np.asarray(p).size, 1.0)


def indicator(draws: np.ndarray, universe: int) -> np.ndarray:
    T = draws.shape[0]
    X = np.zeros((T, universe), dtype=bool)
    rows = np.repeat(np.arange(T), draws.shape[1])
    X[rows, draws.ravel() - 1] = True
    return X


def simulate_draws(rules: LotteryRules, T: int, rng: np.random.Generator) -> np.ndarray:
    """Sorteios uniformes simulados (sem reposição), usados apenas como referência."""
    keys = rng.random((T, rules.universe))
    return np.sort(np.argpartition(keys, rules.drawn, axis=1)[:, : rules.drawn] + 1, axis=1)


def validate_draws(rules: LotteryRules, draws: np.ndarray) -> np.ndarray:
    draws = np.asarray(draws, dtype=np.int16)
    if draws.ndim != 2 or draws.shape[1] != rules.drawn:
        raise ValueError(f"Esperado array (T, {rules.drawn})")
    if draws.min(initial=1) < 1 or draws.max(initial=1) > rules.universe:
        raise ValueError("Dezena fora do intervalo")
    return draws


# ---------------------------------------------------------------------------
# A. Estatística descritiva
# ---------------------------------------------------------------------------


def frequency(rules: LotteryRules, draws, contests=None, dates=None) -> dict:
    draws = validate_draws(rules, draws)
    T = draws.shape[0]
    p0 = rules.drawn / rules.universe
    counts = np.bincount(draws.ravel(), minlength=rules.universe + 1)[1:]
    pvals = np.array([sps.binomtest(int(c), T, p0).pvalue if T else 1.0 for c in counts])
    adj = benjamini_hochberg(pvals)
    rows = []
    for i, c in enumerate(counts):
        lo, hi = wilson_ci(int(c), T)
        z = (c - T * p0) / sqrt(T * p0 * (1 - p0)) if T else 0.0
        rows.append(
            {
                "number": i + 1,
                "absolute": int(c),
                "relative": c / T if T else 0.0,
                "expected_relative": p0,
                "ci95": [lo, hi],
                "z": float(z),
                "p_value": float(pvals[i]),
                "p_adj_bh": float(adj[i]),
                "significant_after_correction": bool(adj[i] < ALPHA),
            }
        )
    n_sig = sum(r["significant_after_correction"] for r in rows)
    return _result(
        "Frequência absoluta e relativa por dezena; teste binomial exato por dezena com correção de Benjamini–Hochberg.",
        f"f_i = contagem_i / T;  H0: contagem_i ~ Binomial(T, {rules.drawn}/{rules.universe});  IC de Wilson 95%",
        {"draws": T, "numbers": rules.universe},
        _period(contests, dates),
        {"numbers": rows, "significant_count": n_sig},
        DEFAULT_LIMITATIONS,
        (
            f"{n_sig} de {rules.universe} dezenas desviam do esperado após correção para {rules.universe} testes."
            if n_sig
            else "Nenhuma dezena desvia significativamente do esperado após correção para múltiplos testes."
        ),
    )


def gaps(rules: LotteryRules, draws, contests=None, dates=None) -> dict:
    """Intervalos entre aparições de cada dezena (em concursos)."""
    draws = validate_draws(rules, draws)
    X = indicator(draws, rules.universe)
    T = X.shape[0]
    p0 = rules.drawn / rules.universe
    rows = []
    for i in range(rules.universe):
        idx = np.flatnonzero(X[:, i])
        g = np.diff(idx)
        current = int(T - 1 - idx[-1]) if idx.size else T
        rows.append(
            {
                "number": i + 1,
                "mean_gap": float(g.mean()) if g.size else None,
                "max_gap": int(g.max()) if g.size else None,
                "current_delay": current,
                # P(atraso >= current) sob independência: (1-p)^current
                "p_delay": float((1 - p0) ** current),
            }
        )
    adj = benjamini_hochberg(np.array([r["p_delay"] for r in rows]))
    for r, a in zip(rows, adj):
        r["p_delay_adj_bh"] = float(a)
    return _result(
        "Intervalos entre aparições consecutivas; atraso atual comparado à distribuição geométrica.",
        f"E[intervalo] = 1/p = {rules.universe}/{rules.drawn} ≈ {rules.universe / rules.drawn:.3f};  P(atraso ≥ a) = (1 − {rules.drawn}/{rules.universe})^a".replace(".", ","),
        {"draws": T},
        _period(contests, dates),
        {"expected_mean_gap": 1 / p0, "numbers": rows},
        f"Um atraso longo não torna a dezena 'devida': a chance no próximo sorteio continua {rules.drawn}/{rules.universe}.",
        "Atrasos com p ajustado < 0,05 são incomuns no histórico, mas não informam o próximo resultado.",
    )


def repeats(rules: LotteryRules, draws, contests=None, dates=None) -> dict:
    """Repetição de dezenas entre concursos consecutivos vs. hipergeométrica exata."""
    draws = validate_draws(rules, draws)
    if draws.shape[0] < 2:
        raise ValueError("São necessários ao menos 2 concursos")
    X = indicator(draws, rules.universe)
    r = (X[1:] & X[:-1]).sum(axis=1).astype(int)
    N, D = rules.universe, rules.drawn
    support = range(max(0, 2 * D - N), D + 1)
    expected = {k: comb(D, k) * comb(N - D, D - k) / comb(N, D) for k in support}
    gof = _gof(r, expected)
    return _result(
        "Contagem de dezenas repetidas do concurso anterior; aderência à hipergeométrica (independência entre concursos).",
        f"P(R = k) = C({D},k)·C({N - D},{D}−k)/C({N},{D});  E[R] = {D}·{D}/{N} = {D * D / N:.2f}".replace(".", ","),
        {"pairs_of_draws": int(r.size)},
        _period(contests, dates),
        {
            "mean_observed": float(r.mean()),
            "mean_expected": D * D / N,
            "observed": {int(k): int(v) for k, v in zip(*np.unique(r, return_counts=True))},
            "expected_prob": expected,
            "gof": gof,
        },
        "O teste verifica apenas a dependência de primeira ordem entre concursos consecutivos.",
        _gof_text(gof, "a quantidade de repetições"),
    )


def _gof(values: np.ndarray, expected: dict[int, float], min_expected: float = 5.0) -> dict:
    """Qui-quadrado de aderência com agrupamento de caudas (E ≥ 5)."""
    n = values.size
    keys = sorted(expected)
    obs = {k: 0 for k in keys}
    u, c = np.unique(values, return_counts=True)
    for k, v in zip(u, c):
        k = int(k)
        if k not in obs:
            raise ValueError(f"Valor {k} fora do suporte teórico")
        obs[k] = int(v)
    # agrupa bins adjacentes até E >= min_expected
    bins, cur_o, cur_e, cur_k = [], 0, 0.0, []
    for k in keys:
        cur_o += obs[k]
        cur_e += expected[k] * n
        cur_k.append(k)
        if cur_e >= min_expected:
            bins.append((cur_k, cur_o, cur_e))
            cur_o, cur_e, cur_k = 0, 0.0, []
    if cur_k:
        if bins:
            k0, o0, e0 = bins.pop()
            bins.append((k0 + cur_k, o0 + cur_o, e0 + cur_e))
        else:
            bins.append((cur_k, cur_o, cur_e))
    if len(bins) < 2:
        return {"statistic": None, "df": 0, "p_value": None, "cohens_w": None, "bins": [], "note": "Amostra insuficiente"}
    O = np.array([b[1] for b in bins], float)
    E = np.array([b[2] for b in bins], float)
    stat = float(((O - E) ** 2 / E).sum())
    df = len(bins) - 1
    p = float(sps.chi2.sf(stat, df))
    return {
        "statistic": stat,
        "df": df,
        "p_value": p,
        "cohens_w": float(sqrt(stat / n)) if n else None,
        "bins": [{"values": [int(x) for x in b[0]], "observed": int(b[1]), "expected": float(b[2])} for b in bins],
    }


def _gof_text(gof: dict, what: str) -> str:
    if gof.get("p_value") is None:
        return "Amostra insuficiente para o teste."
    w = gof["cohens_w"]
    size = "desprezível" if w < 0.1 else "pequeno" if w < 0.3 else "médio" if w < 0.5 else "grande"
    if gof["p_value"] < ALPHA:
        return (
            f"A distribuição observada de {what} difere da teórica (p = {gof['p_value']:.4f}); "
            f"tamanho de efeito {size} (w = {w:.3f}). Exploratório: requer confirmação fora da amostra."
        )
    return f"Sem evidência de diferença entre a distribuição observada de {what} e a teórica (p = {gof['p_value']:.4f})."


def feature_distribution(rules: LotteryRules, draws, feature: str, contests=None, dates=None) -> dict:
    """Distribuição observada de uma característica vs. distribuição exata."""
    if feature not in FEATURES:
        raise KeyError(feature)
    draws = validate_draws(rules, draws)
    vals = draw_feature_values(draws, feature, rules.universe)
    theo = rules_feature_dist(rules, feature)
    gof = _gof(np.asarray(vals), theo)
    mean_theo = sum(k * p for k, p in theo.items())
    return _result(
        f"{feature_labels(rules.universe)[feature]}: frequências observadas vs. distribuição exata sob sorteio uniforme (C({rules.universe},{rules.drawn})); qui-quadrado de aderência.",
        "χ² = Σ (O − E)² / E, bins agrupados para E ≥ 5;  w de Cohen = √(χ²/n)",
        {"draws": int(vals.size)},
        _period(contests, dates),
        {
            "feature": feature,
            "label": feature_labels(rules.universe)[feature],
            "observed": {int(k): int(v) for k, v in zip(*np.unique(vals, return_counts=True))},
            "theoretical": theo,
            "mean_observed": float(np.mean(vals)) if vals.size else None,
            "mean_theoretical": mean_theo,
            "gof": gof,
        },
        "A distribuição teórica descreve o que é mais comum entre todas as combinações; "
        "filtrar por ela não altera a probabilidade de uma aposta específica.",
        _gof_text(gof, feature_labels(rules.universe)[feature].lower()),
    )


def pairs_trios(rules: LotteryRules, draws, top: int = 15, contests=None, dates=None) -> dict:
    draws = validate_draws(rules, draws)
    X = indicator(draws, rules.universe).astype(np.int32)
    T = X.shape[0]
    N, D = rules.universe, rules.drawn
    C2 = X.T @ X
    p_pair = D * (D - 1) / (N * (N - 1))
    p_trio = D * (D - 1) * (D - 2) / (N * (N - 1) * (N - 2))
    iu = np.triu_indices(N, 1)
    pair_counts = C2[iu]
    pair_p = np.array([sps.binomtest(int(c), T, p_pair).pvalue for c in pair_counts]) if T else np.ones(pair_counts.size)
    pair_adj = benjamini_hochberg(pair_p)
    order = np.argsort(-pair_counts)[:top]
    pairs = [
        {"pair": [int(iu[0][j] + 1), int(iu[1][j] + 1)], "count": int(pair_counts[j]), "expected": T * p_pair, "p_adj_bh": float(pair_adj[j])}
        for j in order
    ]
    trios = []
    for i in range(N):
        sub = X[X[:, i] == 1]
        M = sub.T @ sub
        for j in range(i + 1, N):
            for k in range(j + 1, N):
                trios.append((int(M[j, k]), i + 1, j + 1, k + 1))
    trios.sort(reverse=True)
    n_trios = len(trios)
    trio_rows = []
    for c, a, b, d in trios[:top]:
        p = sps.binomtest(c, T, p_trio, alternative="greater").pvalue if T else 1.0
        trio_rows.append({"trio": [a, b, d], "count": c, "expected": T * p_trio, "p_bonferroni": float(min(1.0, p * n_trios))})
    return _result(
        f"Coocorrência de pares e trincas; teste binomial com correção (BH para {int(pair_counts.size)} pares, Bonferroni para {n_trios} trincas).",
        f"P(par) = ({D}·{D - 1})/({N}·{N - 1}) = {p_pair:.4f};  P(trinca) = ({D}·{D - 1}·{D - 2})/({N}·{N - 1}·{N - 2}) ≈ {p_trio:.4f}".replace(".", ","),
        {"draws": T, "pairs_tested": int(pair_counts.size), "trios_tested": n_trios},
        _period(contests, dates),
        {"top_pairs": pairs, "top_trios": trio_rows, "p_pair": p_pair, "p_trio": p_trio},
        "Selecionar os maiores valores entre milhares de combinações sempre produz destaques; "
        "por isso os valores-p são corrigidos para o número de comparações.",
        "Pares e trincas no topo do ranking são esperados por puro acaso; só valores-p corrigidos < 0,05 indicam algo incomum.",
    )


# ---------------------------------------------------------------------------
# B. Inferência
# ---------------------------------------------------------------------------


def uniformity_test(rules: LotteryRules, draws, contests=None, dates=None) -> dict:
    """Qui-quadrado de uniformidade corrigido para amostragem sem reposição.

    Em cada sorteio as 25 indicadoras somam exatamente 15, então as contagens
    são negativamente correlacionadas: Cov(I_i, I_j) = −p(1−p)/(N−1).
    Sob H0, X² = Σ(O−E)²/E ~ c·χ²(N−1) com c = (1−p)·N/(N−1).
    Para a Lotofácil c = 0,4·25/24 ≈ 0,4167. Usamos X²/c.
    """
    draws = validate_draws(rules, draws)
    T = draws.shape[0]
    N, D = rules.universe, rules.drawn
    p0 = D / N
    counts = np.bincount(draws.ravel(), minlength=N + 1)[1:]
    E = T * p0
    x2 = float(((counts - E) ** 2 / E).sum())
    c = (1 - p0) * N / (N - 1)
    stat = x2 / c
    df = N - 1
    p = float(sps.chi2.sf(stat, df))
    # V de Cramér adaptado: efeito relativo ao máximo possível
    w = sqrt(stat / (T * D)) if T else 0.0
    return _result(
        f"Teste qui-quadrado de uniformidade das {rules.universe} dezenas, corrigido para sorteio sem reposição.",
        f"X² = Σ (O_i − E)²/E;  estatística = X² / c,  c = (1−p)·N/(N−1) = {c:.4f};  gl = {df}".replace(".", ","),
        {"draws": T, "numbers_drawn": int(T * D)},
        _period(contests, dates),
        {"raw_chi2": x2, "correction_factor": c, "statistic": stat, "df": df, "p_value": p, "effect_w": w},
        "Detecta desvios globais de frequência; não detecta padrões de ordem ou dependência temporal.",
        "Frequências compatíveis com sorteio uniforme." if p >= ALPHA else
        f"Frequências globais diferem do uniforme (p = {p:.4f}); verificar estabilidade em outros períodos.",
    )


def runs_test(rules: LotteryRules, draws, contests=None, dates=None) -> dict:
    """Teste de sequências (Wald–Wolfowitz) na série presença/ausência de cada dezena."""
    draws = validate_draws(rules, draws)
    X = indicator(draws, rules.universe)
    T = X.shape[0]
    rows, ps = [], []
    for i in range(rules.universe):
        s = X[:, i]
        n1 = int(s.sum())
        n2 = T - n1
        runs = int(1 + np.count_nonzero(s[1:] != s[:-1])) if T else 0
        if n1 == 0 or n2 == 0:
            rows.append({"number": i + 1, "runs": runs, "z": None, "p_value": 1.0})
            ps.append(1.0)
            continue
        mu = 2 * n1 * n2 / T + 1
        var = 2 * n1 * n2 * (2 * n1 * n2 - T) / (T * T * (T - 1))
        z = (runs - mu) / sqrt(var) if var > 0 else 0.0
        p = float(2 * sps.norm.sf(abs(z)))
        rows.append({"number": i + 1, "runs": runs, "expected_runs": mu, "z": float(z), "p_value": p})
        ps.append(p)
    adj = benjamini_hochberg(np.array(ps))
    for r, a in zip(rows, adj):
        r["p_adj_bh"] = float(a)
    n_sig = int((adj < ALPHA).sum())
    return _result(
        "Teste de sequências de Wald–Wolfowitz por dezena (aleatoriedade da ordem de aparições), com correção BH.",
        "R ~ N(μ, σ²),  μ = 2n₁n₂/T + 1,  σ² = 2n₁n₂(2n₁n₂ − T)/(T²(T−1))",
        {"draws": T},
        _period(contests, dates),
        {"numbers": rows, "significant_count": n_sig},
        "Aproximação normal; para séries curtas (T < 30) o teste é pouco confiável.",
        "Nenhum indício de agrupamento ou alternância anormal." if n_sig == 0 else
        f"{n_sig} dezena(s) com sequência incomum após correção; tratar como exploratório.",
    )


def mc_pvalue(rules: LotteryRules, T: int, stat_fn, observed: float, reps: int = 500, seed: int = 0) -> float:
    """Valor-p por simulação de sorteios uniformes (unicaudal superior)."""
    rng = np.random.default_rng(seed)
    hits = 0
    for _ in range(reps):
        if stat_fn(simulate_draws(rules, T, rng)) >= observed:
            hits += 1
    return (hits + 1) / (reps + 1)


def temporal_stability(rules: LotteryRules, draws, blocks: int = 4, reps: int = 300, seed: int = 0, contests=None, dates=None) -> dict:
    """Homogeneidade das frequências entre blocos temporais (valor-p calibrado por simulação)."""
    draws = validate_draws(rules, draws)
    T = draws.shape[0]
    if T < blocks * 10:
        raise ValueError("Amostra insuficiente para análise temporal")
    edges = np.linspace(0, T, blocks + 1).astype(int)

    def stat(d):
        tab = np.stack([np.bincount(d[a:b].ravel(), minlength=rules.universe + 1)[1:] for a, b in zip(edges[:-1], edges[1:])])
        return float(sps.chi2_contingency(tab, correction=False)[0])

    obs = stat(draws)
    p = mc_pvalue(rules, T, stat, obs, reps=reps, seed=seed)
    return _result(
        f"Homogeneidade das frequências entre {blocks} blocos temporais; estatística de contingência com valor-p por simulação Monte Carlo ({reps} réplicas).",
        f"χ² de contingência {rules.universe} × blocos; p = (#{{χ²_sim ≥ χ²_obs}} + 1)/(réplicas + 1)",
        {"draws": T, "blocks": blocks, "block_edges": edges.tolist()},
        _period(contests, dates),
        {"statistic": obs, "p_value": p, "replicates": reps, "seed": seed},
        "A calibração por simulação evita supor independência entre as dezenas de um mesmo sorteio.",
        "Frequências estáveis ao longo do tempo." if p >= ALPHA else
        f"Frequências variam entre períodos mais do que o acaso explicaria (p = {p:.4f}).",
    )


def window_comparison(rules: LotteryRules, draws, windows=(10, 50, 100, 500), contests=None, dates=None) -> dict:
    """Frequência de cada dezena em janelas recentes vs. histórico completo."""
    draws = validate_draws(rules, draws)
    T = draws.shape[0]
    full = np.bincount(draws.ravel(), minlength=rules.universe + 1)[1:] / max(T, 1)
    out = {"all": {"draws": T, "relative": full.tolist()}}
    for w in windows:
        if w > T:
            continue
        sub = draws[-w:]
        rel = np.bincount(sub.ravel(), minlength=rules.universe + 1)[1:] / w
        out[str(w)] = {"draws": w, "relative": rel.tolist(), "max_abs_diff_vs_all": float(np.abs(rel - full).max())}
    p0 = rules.drawn / rules.universe
    return _result(
        "Comparação de frequências relativas entre janelas recentes e histórico completo.",
        "f_i(janela) = contagem_i(janela) / tamanho;  desvio-padrão esperado ≈ √(p(1−p)/w)",
        {"draws": T, "windows": [w for w in windows if w <= T]},
        _period(contests, dates),
        {"windows": out, "expected_relative": p0, "expected_sd": {str(w): sqrt(p0 * (1 - p0) / w) for w in windows if w <= T}},
        "Janelas curtas oscilam muito: em 10 concursos o desvio-padrão esperado por dezena é ≈ 0,155.",
        "Diferenças da ordem do desvio-padrão esperado são flutuação normal.",
    )


def anomalies(rules: LotteryRules, draws, contests=None, dates=None) -> dict:
    """Consolida sinais incomuns que sobrevivem à correção para múltiplos testes."""
    f = frequency(rules, draws, contests, dates)["result"]["numbers"]
    g = gaps(rules, draws, contests, dates)["result"]["numbers"]
    r = runs_test(rules, draws, contests, dates)["result"]["numbers"]
    items = []
    items += [{"type": "frequency", "number": x["number"], "p_adj": x["p_adj_bh"], "z": x["z"]} for x in f if x["p_adj_bh"] < ALPHA]
    items += [{"type": "delay", "number": x["number"], "p_adj": x["p_delay_adj_bh"], "delay": x["current_delay"]} for x in g if x["p_delay_adj_bh"] < ALPHA]
    items += [{"type": "runs", "number": x["number"], "p_adj": x["p_adj_bh"]} for x in r if x.get("p_adj_bh", 1) < ALPHA]
    for feat in ("odd_count", "prime_count", "sum", "max_consecutive"):
        gof = feature_distribution(rules, draws, feat)["result"]["gof"]
        if gof.get("p_value") is not None and gof["p_value"] * 4 < ALPHA:
            items.append({"type": "feature", "feature": feat, "p_adj": min(1.0, gof["p_value"] * 4)})
    return _result(
        "Varredura de anomalias: frequência, atraso, sequências e características, todas com correção para múltiplos testes.",
        f"BH por família de {rules.universe} testes; Bonferroni ×4 para características",
        {"draws": int(np.asarray(draws).shape[0])},
        _period(contests, dates),
        {"anomalies": items, "count": len(items)},
        "Anomalias históricas não permitem prever sorteios futuros. Em processos aleatórios, "
        "alguns sinais aparecem por acaso mesmo com correção.",
        "Nenhum comportamento incomum detectado." if not items else
        f"{len(items)} sinal(is) incomum(ns) detectado(s); usar o Laboratório de Hipóteses para validar fora da amostra.",
    )
