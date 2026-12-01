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


def _hits(rules: LotteryRules, tickets: list[list[int]], draws: np.ndarray, tmask=None, tind=None) -> np.ndarray:
    """Matriz (sorteios, jogos) de acertos, para qualquer universo."""
    if tmask is not None:
        return _evaluate(rules, tmask, draws_to_masks(draws))
    X = np.zeros((draws.shape[0], rules.universe), dtype=np.float32)
    np.put_along_axis(X, draws.astype(np.int64) - 1, 1.0, axis=1)
    return (X @ tind).astype(np.uint8)


def simulate(rules: LotteryRules, tickets: list[list[int]], simulations: int, seed: int = 0,
             compare_random: int = 20, batch: int = 100_000) -> dict:
    if not 1 <= simulations <= MAX_SIMULATIONS:
        raise ValueError(f"Simulações entre 1 e {MAX_SIMULATIONS:,}")
    for t in tickets:
        if len(set(t)) != rules.ticket_size or any(not 1 <= int(v) <= rules.universe for v in t):
            raise ValueError(f"Cada jogo deve ter {rules.ticket_size} dezenas distintas entre 1 e {rules.universe}")
    rng = np.random.default_rng(seed)
    use_masks = rules.universe <= 32
    tmask = np.array([to_mask(t) for t in tickets], dtype=np.uint32) if use_masks else None
    tind = None
    if not use_masks:
        tind = np.zeros((rules.universe, len(tickets)), dtype=np.float32)
        for j, t in enumerate(tickets):
            tind[np.asarray(t, dtype=np.int64) - 1, j] = 1.0
        batch = min(batch, 20_000)
    tiers = sorted((t.hits for t in rules.prize_tiers), reverse=True)
    prize_hits = np.array(sorted(rules.prize_hits))
    best_hist = np.zeros(rules.drawn + 1, dtype=np.int64)
    prizes_per_draw = []
    tier_totals = {k: 0 for k in tiers}
    done = any_prize = 0
    while done < simulations:
        b = min(batch, simulations - done)
        H = _hits(rules, tickets, simulate_draws(rules, b, rng), tmask, tind)
        best_hist += np.bincount(H.max(axis=1), minlength=rules.drawn + 1)
        for k in tiers:
            tier_totals[k] += int((H == k).sum())
        won = np.isin(H, prize_hits)
        prizes_per_draw.append(won.sum(axis=1))
        any_prize += int(won.any(axis=1).sum())
        done += b
    ppd = np.concatenate(prizes_per_draw)
    k_any = any_prize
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
    if len(tickets) <= 200 and rules.enumerable and rules.ticket_size == rules.drawn:
        ex = portfolio_exact(rules, tickets)
        out["exact_reference"] = {"p_any_prize": ex["p_any_prize"], "expected_prizes_per_tier": ex["expected_prizes_per_tier"]}
    if compare_random and rules.enumerable and rules.ticket_size == rules.drawn:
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
