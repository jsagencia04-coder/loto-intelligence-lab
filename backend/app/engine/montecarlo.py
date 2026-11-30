"""Simulador Monte Carlo.

Ferramenta complementar: quando a probabilidade exata está disponível
(``portfolio_exact``) ela é retornada lado a lado para validar a simulação.
Todos os resultados são marcados ``simulated=True``.
"""
from __future__ import annotations

from decimal import Decimal

import numpy as np

from app.engine.features import draws_to_masks
from app.engine.generator import Filters, generate
from app.engine.probability import portfolio_exact, to_mask
from app.engine.stats import simulate_draws, wilson_ci
from app.lotteries.registry import LotteryRules

MAX_SIMULATIONS = 2_000_000


def _evaluate(rules: LotteryRules, ticket_masks: np.ndarray, draw_masks: np.ndarray) -> np.ndarray:
    """Matriz (sorteios, jogos) de acertos."""
    return np.bitwise_count(draw_masks[:, None] & ticket_masks[None, :]).astype(np.uint8)


def simulate(rules: LotteryRules, tickets: list[list[int]], simulations: int, seed: int = 0,
             compare_random: int = 20, batch: int = 100_000) -> dict:
    if not 1 <= simulations <= MAX_SIMULATIONS:
        raise ValueError(f"Simulações entre 1 e {MAX_SIMULATIONS:,}")
    rng = np.random.default_rng(seed)
    tmask = np.array([to_mask(t) for t in tickets], dtype=np.uint32)
    tiers = sorted((t.hits for t in rules.prize_tiers), reverse=True)
    min_h = rules.min_prize_hits
    best_hist = np.zeros(rules.drawn + 1, dtype=np.int64)
    prizes_per_draw = []
    tier_totals = {k: 0 for k in tiers}
    done = 0
    while done < simulations:
        b = min(batch, simulations - done)
        dm = draws_to_masks(simulate_draws(rules, b, rng))
        H = _evaluate(rules, tmask, dm)
        best_hist += np.bincount(H.max(axis=1), minlength=rules.drawn + 1)
        for k in tiers:
            tier_totals[k] += int((H == k).sum())
        prizes_per_draw.append((H >= min_h).sum(axis=1))
        done += b
    ppd = np.concatenate(prizes_per_draw)
    k_any = int(best_hist[min_h:].sum())
    cost = rules.current_price().price_per_combination * len(tickets)
    out = {
        "simulated": True,
        "simulations": simulations,
        "seed": seed,
        "tickets": len(tickets),
        "cost_per_draw": str(cost),
        "best_hits_histogram": {int(k): int(v) for k, v in enumerate(best_hist) if v},
        "tier_frequency": {k: tier_totals[k] / simulations for k in tiers},
        "p_any_prize": {"estimate": k_any / simulations, "ci95": list(wilson_ci(k_any, simulations))},
        "prizes_per_draw": {"mean": float(ppd.mean()), "sd": float(ppd.std(ddof=1)) if ppd.size > 1 else 0.0,
                             "p95": float(np.quantile(ppd, 0.95)), "max": int(ppd.max())},
        "note": "Resultados simulados com sorteios uniformes; não são resultados oficiais.",
    }
    if len(tickets) <= 200:
        ex = portfolio_exact(rules, tickets)
        out["exact_reference"] = {"p_any_prize": ex["p_any_prize"], "expected_prizes_per_tier": ex["expected_prizes_per_tier"]}
    if compare_random:
        rr = np.random.default_rng(seed + 1)
        vals = []
        for _ in range(compare_random):
            g = generate(rules, "random", len(tickets), seed=int(rr.integers(2**31)))["games"]
            vals.append(portfolio_exact(rules, g)["p_any_prize"]["value"] if len(g) <= 200 else None)
        vals = [v for v in vals if v is not None]
        if vals:
            out["random_portfolios"] = {
                "count": len(vals), "p_any_prize_mean": float(np.mean(vals)),
                "p_any_prize_min": float(np.min(vals)), "p_any_prize_max": float(np.max(vals)),
                "method": "Probabilidade exata de carteiras aleatórias de mesmo tamanho (orçamento equivalente).",
            }
    return out


def simulate_strategy(rules: LotteryRules, mode: str, games: int, simulations: int, filters: Filters | None = None,
                      budget: Decimal | None = None, seed: int = 0) -> dict:
    gen = generate(rules, mode, games, filters=filters, budget=budget, seed=seed, time_limit_s=5)
    sim = simulate(rules, gen["games"], simulations, seed=seed)
    sim["strategy"] = {"mode": mode, "games": gen["games"], "seed": gen["seed"], "filters": gen["filters"]}
    return sim
