"""Laboratório de hipóteses.

Fluxo: definir hipótese → variáveis → amostra (treino/teste temporal) →
teste adequado → correção para múltiplos testes → validação fora da
amostra → comparação com modelos aleatórios → efeito e IC → classificação.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt

import numpy as np
from scipy import stats as sps

from app.engine.features import FEATURES, draws_to_masks, feature_values, rules_feature_dist
from app.engine.stats import ALPHA, _gof, simulate_draws, validate_draws, wilson_ci
from app.lotteries.registry import LotteryRules

CLASSIFICATIONS = {
    "no_evidence": "Sem evidência estatística suficiente",
    "inconclusive": "Resultado inconclusivo",
    "exploratory": "Evidência exploratória",
    "confirmed": "Resultado confirmado em amostra independente",
}

HYPOTHESIS_TYPES = {
    "feature_distribution": "A distribuição de uma característica difere da distribuição teórica exata.",
    "feature_value_rate": "A taxa de concursos com uma característica igual a um valor difere do esperado.",
    "number_frequency": "A frequência de uma dezena difere de 15/25.",
}


@dataclass
class HypothesisSpec:
    type: str
    feature: str | None = None
    value: int | None = None
    number: int | None = None
    train_fraction: float = 0.7
    alpha: float = ALPHA
    family_size: int = 1  # nº de hipóteses testadas na mesma família (correção)
    null_reps: int = 200
    seed: int = 0
    statement: str = ""
    extra: dict = field(default_factory=dict)


def _variable(rules: LotteryRules, spec: HypothesisSpec, draws: np.ndarray) -> np.ndarray:
    if spec.type in ("feature_distribution", "feature_value_rate"):
        if spec.feature not in FEATURES:
            raise ValueError("Característica inválida")
        return np.asarray(feature_values(draws_to_masks(draws), spec.feature, rules.universe))
    if spec.type == "number_frequency":
        if not spec.number or not 1 <= spec.number <= rules.universe:
            raise ValueError("Dezena inválida")
        return (draws == spec.number).any(axis=1).astype(int)
    raise ValueError("Tipo de hipótese desconhecido")


def _test(rules: LotteryRules, spec: HypothesisSpec, v: np.ndarray) -> dict:
    n = int(v.size)
    if spec.type == "feature_distribution":
        theo = rules_feature_dist(rules, spec.feature)
        g = _gof(v, theo)
        return {"test": "Qui-quadrado de aderência", "n": n, "p_value": g["p_value"], "effect": g["cohens_w"],
                "effect_name": "w de Cohen", "statistic": g["statistic"], "df": g["df"], "direction": None, "ci95": None}
    if spec.type == "feature_value_rate":
        p0 = rules_feature_dist(rules, spec.feature).get(spec.value, 0.0)
        k = int((v == spec.value).sum())
        res = sps.binomtest(k, n, p0) if n else None
        phat = k / n if n else 0.0
        h = 2 * np.arcsin(sqrt(phat)) - 2 * np.arcsin(sqrt(p0)) if n else 0.0
        return {"test": "Binomial exato", "n": n, "observed_rate": phat, "expected_rate": p0,
                "p_value": float(res.pvalue) if res else None, "effect": float(h), "effect_name": "h de Cohen",
                "ci95": list(wilson_ci(k, n)), "direction": int(np.sign(phat - p0))}
    if spec.type == "number_frequency":
        p0 = rules.drawn / rules.universe
        k = int(v.sum())
        res = sps.binomtest(k, n, p0) if n else None
        phat = k / n if n else 0.0
        h = 2 * np.arcsin(sqrt(phat)) - 2 * np.arcsin(sqrt(p0)) if n else 0.0
        return {"test": "Binomial exato", "n": n, "observed_rate": phat, "expected_rate": p0,
                "p_value": float(res.pvalue) if res else None, "effect": float(h), "effect_name": "h de Cohen",
                "ci95": list(wilson_ci(k, n)), "direction": int(np.sign(phat - p0))}
    raise ValueError(spec.type)


def run_hypothesis(rules: LotteryRules, draws, spec: HypothesisSpec, contests=None) -> dict:
    if spec.type not in HYPOTHESIS_TYPES:
        raise ValueError("Tipo de hipótese desconhecido")
    draws = validate_draws(rules, draws)
    T = draws.shape[0]
    cut = int(T * spec.train_fraction)
    train, test = draws[:cut], draws[cut:]
    steps = []
    steps.append({"step": "Hipótese", "detail": spec.statement or HYPOTHESIS_TYPES[spec.type]})
    steps.append({"step": "Variáveis", "detail": {"type": spec.type, "feature": spec.feature, "value": spec.value, "number": spec.number}})
    sample = {"total": T, "train": int(train.shape[0]), "test": int(test.shape[0])}
    if contests is not None and len(contests):
        sample["train_contests"] = [int(contests[0]), int(contests[cut - 1])] if cut else None
        sample["test_contests"] = [int(contests[cut]), int(contests[-1])] if cut < T else None
    steps.append({"step": "Amostra", "detail": sample})

    if train.shape[0] < 30 or test.shape[0] < 30:
        return _final(spec, steps, "inconclusive", None, None, None,
                      "Amostra insuficiente: são necessários ao menos 30 concursos em treino e em teste.")

    tr = _test(rules, spec, _variable(rules, spec, train))
    steps.append({"step": "Teste estatístico (treino)", "detail": tr})
    p_adj = min(1.0, tr["p_value"] * max(1, spec.family_size)) if tr["p_value"] is not None else None
    steps.append({"step": "Correção para múltiplos testes", "detail": {"method": "Bonferroni", "family_size": spec.family_size, "p_adj": p_adj}})

    te = _test(rules, spec, _variable(rules, spec, test))
    steps.append({"step": "Validação temporal (teste)", "detail": te})

    # Calibração com modelos aleatórios: com que frequência um sorteio uniforme
    # do mesmo tamanho produz p < alpha no treino?
    rng = np.random.default_rng(spec.seed)
    null_sig = 0
    null_effects = []
    for _ in range(spec.null_reps):
        sim = simulate_draws(rules, train.shape[0], rng)
        r = _test(rules, spec, _variable(rules, spec, sim))
        null_effects.append(abs(r["effect"] or 0.0))
        if r["p_value"] is not None and r["p_value"] < spec.alpha:
            null_sig += 1
    null_effects = np.array(null_effects)
    emp_p = float(((null_effects >= abs(tr["effect"] or 0.0)).sum() + 1) / (spec.null_reps + 1))
    steps.append({"step": "Comparação com modelos aleatórios", "detail": {
        "replicates": spec.null_reps, "false_positive_rate": null_sig / spec.null_reps,
        "empirical_p_effect": emp_p, "null_effect_p95": float(np.quantile(null_effects, 0.95))}})
    steps.append({"step": "Tamanho de efeito", "detail": {"train": tr["effect"], "test": te["effect"], "name": tr["effect_name"]}})
    steps.append({"step": "Intervalo de confiança", "detail": {"train": tr.get("ci95"), "test": te.get("ci95")}})

    if p_adj is None:
        cls, why = "inconclusive", "Não foi possível calcular o teste."
    elif p_adj >= spec.alpha:
        cls, why = "no_evidence", "O efeito não foi significativo na amostra de treino após correção."
    else:
        same_dir = tr["direction"] is None or te["direction"] == tr["direction"]
        if te["p_value"] is not None and te["p_value"] < spec.alpha and same_dir:
            cls, why = "confirmed", "Significativo no treino (corrigido) e reproduzido na amostra independente posterior."
        elif te["p_value"] is not None and te["p_value"] < 0.2 and same_dir:
            cls, why = "inconclusive", "Significativo no treino; tendência na mesma direção no teste, sem significância."
        else:
            cls, why = "exploratory", "Significativo apenas no treino; não se reproduziu fora da amostra."
    return _final(spec, steps, cls, tr, te, p_adj, why)


def _final(spec, steps, cls, tr, te, p_adj, why) -> dict:
    steps.append({"step": "Classificação", "detail": CLASSIFICATIONS[cls]})
    return {
        "classification": cls,
        "classification_label": CLASSIFICATIONS[cls],
        "reason": why,
        "train": tr,
        "test": te,
        "p_adj": p_adj,
        "steps": steps,
        "disclaimer": (
            "Significância estatística não é vantagem financeira. Mesmo um desvio confirmado "
            "precisaria ser grande o bastante para compensar o custo das apostas e o rateio de prêmios."
        ),
        "spec": spec.__dict__,
    }
