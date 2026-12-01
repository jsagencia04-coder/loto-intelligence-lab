"""Backtesting walk-forward.

Para cada concurso t do período de teste, a estratégia recebe apenas os
concursos anteriores a t (sem vazamento de informação), gera a carteira com
seed determinística (seed + t) e é avaliada no resultado de t. A cada passo
são geradas carteiras aleatórias de mesmo tamanho (orçamento equivalente)
como referência.
"""
from __future__ import annotations

import hashlib
import json
from typing import Callable

import numpy as np

from app.engine.features import draws_to_masks
from app.engine.generator import Filters, filter_mask
from app.engine.probability import universe_masks
from app.engine.stats import validate_draws
from app.lotteries.registry import LotteryRules, NoRuleInForce

STRATEGIES = {
    "random": "Aleatória uniforme",
    "hot": "Dezenas mais frequentes na janela recente",
    "cold": "Dezenas menos frequentes na janela recente",
    "filters": "Aleatória restrita a filtros configuráveis",
}


def _random_masks(U: np.ndarray, idx: np.ndarray | None, n: int, rng) -> np.ndarray:
    pool = idx if idx is not None else U.shape[0]
    pick = rng.choice(pool, size=n, replace=False)
    return U[pick]


def _pool_masks(rules: LotteryRules, pool: list[int], n: int, rng) -> np.ndarray:
    out = set()
    tries = 0
    while len(out) < n and tries < n * 50:
        s = rng.choice(pool, size=rules.drawn, replace=False)
        out.add(int(sum(1 << (int(v) - 1) for v in s)))
        tries += 1
    return np.array(sorted(out), dtype=np.uint32)


def make_strategy(rules: LotteryRules, name: str, params: dict) -> Callable:
    from app.engine.probability import require_enumerable

    require_enumerable(rules, "o backtesting de estratégias")
    U = universe_masks(rules.universe, rules.drawn)
    window = int(params.get("window", 50))
    pool_size = int(params.get("pool_size", 18))
    if not rules.drawn <= pool_size <= rules.universe:
        raise ValueError("pool_size inválido")
    if name == "random":
        return lambda hist, n, rng: _random_masks(U, None, n, rng)
    if name in ("hot", "cold"):
        def f(hist, n, rng):
            w = hist[-window:]
            freq = np.bincount(w.ravel(), minlength=rules.universe + 1)[1:].astype(float)
            freq += rng.random(rules.universe) * 1e-6  # desempate determinístico pela seed
            order = np.argsort(-freq if name == "hot" else freq)
            pool = (order[:pool_size] + 1).tolist()
            return _pool_masks(rules, pool, n, rng)
        return f
    if name == "filters":
        flt = Filters(**{k: (tuple(v) if isinstance(v, list) and k in ("odd", "primes", "sum") else v)
                         for k, v in params.get("filters", {}).items()})
        idx = np.flatnonzero(filter_mask(rules, flt))
        return lambda hist, n, rng: _random_masks(U, idx, n, rng)
    raise ValueError("Estratégia desconhecida")


def walk_forward(rules: LotteryRules, draws, contests, strategy: str, params: dict, games: int,
                 train_size: int, seed: int = 0, baseline_reps: int = 20, max_steps: int = 1000, null_reps: int = 2000, family_size: int = 1) -> dict:
    from app.engine.probability import require_enumerable

    require_enumerable(rules, "o backtesting de estratégias")
    draws = validate_draws(rules, draws)
    contests = np.asarray(contests)
    T = draws.shape[0]
    if train_size < 1 or train_size >= T:
        raise ValueError("train_size deve deixar ao menos 1 concurso para teste")
    if not 1 <= games <= 200:
        raise ValueError("games entre 1 e 200")
    fn = make_strategy(rules, strategy, params)
    U = universe_masks(rules.universe, rules.drawn)
    dm = draws_to_masks(draws)
    min_h = rules.min_prize_hits
    steps = range(train_size, min(T, train_size + max_steps))
    strat_prizes, base_prizes, strat_best, base_best = [], [], [], []
    tiers = {t.hits: 0 for t in rules.prize_tiers}
    base_tiers = {t.hits: 0.0 for t in rules.prize_tiers}
    per_step = []
    fixed_paid, fixed_missing = 0.0, 0
    n_tickets = []
    ticket_sets = []
    for t in steps:
        rng = np.random.default_rng([seed, int(contests[t])])
        tm = fn(draws[:t], games, rng)
        n_tickets.append(len(tm))
        ticket_sets.append(tm)
        h = np.bitwise_count(tm & dm[t]).astype(int)
        for k in tiers:
            tiers[k] += int((h == k).sum())
        sp = int((h >= min_h).sum())
        strat_prizes.append(sp)
        strat_best.append(int(h.max()))
        brng = np.random.default_rng([seed, int(contests[t]), 1])
        bp, bb = [], []
        for _ in range(baseline_reps):
            bm = _random_masks(U, None, len(tm), brng)
            bh = np.bitwise_count(bm & dm[t]).astype(int)
            bp.append(int((bh >= min_h).sum()))
            bb.append(int(bh.max()))
            for k in base_tiers:
                base_tiers[k] += int((bh == k).sum()) / baseline_reps
        base_prizes.append(float(np.mean(bp)))
        base_best.append(float(np.mean(bb)))
        # Prêmios fixos em R$ conforme a regra vigente NAQUELE concurso (sem retroatividade)
        try:
            rule = rules.rule_for(contest=int(contests[t]))
            paid = float(sum(rule.fixed_prizes[k] * int((h == k).sum()) for k in rule.fixed_prizes))
            fixed_paid += paid
        except NoRuleInForce:
            paid = None
            fixed_missing += 1
        per_step.append({"contest": int(contests[t]), "best_hits": int(h.max()), "prizes": sp,
                         "baseline_mean_prizes": base_prizes[-1], "fixed_prizes_brl": paid})
    sp, bp = np.array(strat_prizes, float), np.array(base_prizes, float)
    # Teste de aleatorização condicional: mantém as carteiras realmente geradas
    # pela estratégia e, sob H0, cada concurso é um sorteio uniforme independente.
    # Reamostra B históricos nulos e compara o total de prêmios observado.
    # Válido sem supor normalidade ou simetria (prêmios de carteiras
    # correlacionadas têm caudas muito pesadas; t e Wilcoxon dão falsos positivos).
    from app.engine.probability import hits_distribution
    p_prize = float(sum(v for k, v in hits_distribution(rules, rules.drawn).items() if k >= min_h))
    expected = np.array(n_tickets, float) * p_prize
    diff = sp - expected
    B = null_reps
    nrng = np.random.default_rng([seed, 99])
    null_tot = np.zeros(B)
    for j, tm in enumerate(ticket_sets):
        dr = U[nrng.integers(0, U.shape[0], B)]
        null_tot += (np.bitwise_count(dr[:, None] & tm[None, :]) >= min_h).sum(axis=1)
    obs = float(sp.sum())
    centre = float(expected.sum())
    p_val = float(((np.abs(null_tot - centre) >= abs(obs - centre) - 1e-9).sum() + 1) / (B + 1))
    if family_size < 1:
        raise ValueError("family_size deve ser >= 1")
    test = {"name": f"Aleatorização condicional ({B} históricos nulos)", "p_value": p_val,
            "family_size": family_size, "p_adj_bonferroni": min(1.0, p_val * family_size), "observed_total": obs,
            "expected_total_exact": centre, "null_p2_5": float(np.quantile(null_tot, 0.025)),
            "null_p97_5": float(np.quantile(null_tot, 0.975))}
    n_steps = len(per_step)
    # custo por concurso conforme a regra vigente em cada concurso; sem regra -> não contabilizado
    cost_total, cost_missing = 0.0, 0
    for st, nt in zip(per_step, n_tickets):
        try:
            cost_total += float(rules.rule_for(contest=st["contest"]).price_per_combination) * nt
        except NoRuleInForce:
            cost_missing += 1
    se = float(diff.std(ddof=1) / np.sqrt(diff.size)) if diff.size > 1 else None
    params_record = {"strategy": strategy, "params": params, "games": games, "train_size": train_size,
                     "seed": seed, "baseline_reps": baseline_reps, "max_steps": max_steps, "null_reps": null_reps,
                     "family_size": family_size}
    return {
        "strategy": strategy,
        "strategy_label": STRATEGIES[strategy],
        "parameters": params_record,
        "parameters_hash": hashlib.sha256(json.dumps(params_record, sort_keys=True).encode()).hexdigest(),
        "test_period": {"first_contest": per_step[0]["contest"], "last_contest": per_step[-1]["contest"], "steps": n_steps},
        "cost_total": f"{cost_total:.2f}",
        "financial": {
            "cost_brl": round(cost_total, 2),
            "fixed_prizes_brl": round(fixed_paid, 2),
            "contests_without_documented_rule": max(fixed_missing, cost_missing),
            "note": ("Valores em R$ só para concursos cobertos por regra documentada; 14 e 15 acertos (rateio) "
                     "não são contabilizados."),
        },
        "metrics": {
            "strategy": {"mean_prizes_per_contest": float(sp.mean()), "mean_best_hits": float(np.mean(strat_best)), "tier_counts": tiers},
            "baseline_random": {"mean_prizes_per_contest": float(bp.mean()), "mean_best_hits": float(np.mean(base_best)),
                                "tier_counts_expected": base_tiers, "replicates_per_step": baseline_reps},
            "difference_mean": float(diff.mean()),
            "difference_vs": "valor esperado exato",
            "expected_exact_per_contest": float(expected.mean()),
            "difference_ci95": [float(diff.mean() - 1.96 * se), float(diff.mean() + 1.96 * se)] if se else None,
        },
        "test": test,
        "per_step": per_step,
        "interpretation": (
            "Diferença compatível com zero: a estratégia não se distingue de carteiras aleatórias de mesmo custo."
            if test.get("p_adj_bonferroni") is None or test["p_adj_bonferroni"] >= 0.05 else
            "Diferença estatisticamente significativa neste período; requer confirmação em período independente "
            "e não implica retorno financeiro positivo."
        ),
        "limitations": "Resultado histórico; prêmios variáveis (14 e 15 acertos) dependem do rateio e não são avaliados em R$.",
    }
