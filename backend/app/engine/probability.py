"""Motor de probabilidade exata.

Todas as probabilidades aqui são calculadas por combinatória exata, com
frações racionais (``fractions.Fraction``) quando o resultado é exibido
ao usuário. Nenhum valor é estimado.

Notação (Lotofácil): N = 25 dezenas, D = 15 sorteadas, n = dezenas marcadas.

Distribuição hipergeométrica do número de acertos X de uma aposta com n
dezenas:

    P(X = k) = C(D, k) * C(N - D, n - k) / C(N, n)

Para uma aposta múltipla com n > D, se x dezenas marcadas forem sorteadas,
ela contém C(x, j) * C(n - x, D - j) combinações simples com exatamente j
acertos.
"""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from itertools import combinations
from math import comb
from pathlib import Path

import numpy as np

from app.lotteries.registry import LotteryRules

# ---------------------------------------------------------------------------
# Hipergeométrica
# ---------------------------------------------------------------------------


def hypergeom_pmf(N: int, D: int, n: int, k: int) -> Fraction:
    """P(X = k) com população N, D sucessos sorteados, n marcadas."""
    if k < 0 or k > n or k > D or n - k > N - D:
        return Fraction(0)
    return Fraction(comb(D, k) * comb(N - D, n - k), comb(N, n))


def hits_distribution(rules: LotteryRules, picked: int) -> dict[int, Fraction]:
    """Distribuição exata do número de acertos de uma aposta com ``picked`` dezenas."""
    N, D = rules.universe, rules.drawn
    return {k: hypergeom_pmf(N, D, picked, k) for k in range(0, min(picked, D) + 1)}


def multiple_bet_tier_counts(rules: LotteryRules, picked: int, matched: int) -> dict[int, int]:
    """Quantas combinações simples de uma aposta múltipla caem em cada faixa.

    ``matched`` = quantas das ``picked`` dezenas marcadas foram sorteadas.
    """
    D = rules.drawn
    out = {}
    if rules.bet_model == "fixed":  # aposta única: uma "combinação", acertos = dezenas coincidentes
        return {t.hits: 1 if t.hits == matched else 0 for t in rules.prize_tiers}
    for t in rules.prize_tiers:
        j = t.hits
        out[j] = comb(matched, j) * comb(picked - matched, D - j) if j <= matched else 0
    return out


def multiple_bet_report(rules: LotteryRules, picked: int) -> dict:
    """Relatório exato de uma aposta com ``picked`` dezenas."""
    dist = hits_distribution(rules, picked)
    n_comb = comb(picked, rules.drawn) if rules.bet_model == "combinatorial" else 1
    cost = rules.bet_cost(picked)
    tiers = []
    for t in rules.prize_tiers:
        # P(ao menos uma combinação simples com exatamente t.hits acertos)
        # = P(X >= t.hits) quando picked >= D, porque se x >= j existe
        # subconjunto com exatamente j acertos (se picked - x >= D - j).
        p = Fraction(0)
        for x, px in dist.items():
            if multiple_bet_tier_counts(rules, picked, x)[t.hits] > 0:
                p += px
        tiers.append(
            {
                "hits": t.hits,
                "label": t.label,
                "probability": _frac(p),
            }
        )
    p_jackpot = dist.get(rules.drawn, Fraction(0))
    p_any = sum(
        (px for x, px in dist.items() if any(v > 0 for v in multiple_bet_tier_counts(rules, picked, x).values())),
        Fraction(0),
    )
    return {
        "lottery": rules.slug,
        "picked": picked,
        "simple_combinations": n_comb,
        "cost": str(cost),
        "price_table": rules.current_price().version,
        "hits_distribution": {k: _frac(v) for k, v in dist.items()},
        "tiers": tiers,
        "jackpot": _frac(p_jackpot),
        "any_prize": _frac(p_any),
        "formula": f"P(X=k) = C({rules.drawn},k)·C({rules.universe - rules.drawn},n−k) / C({rules.universe},n)",
        "method": "Distribuição hipergeométrica exata (aritmética racional).",
        "fixed_prizes": fixed_prize_expectation(rules, picked),
    }


def fixed_prize_expectation(rules: LotteryRules, picked: int, on=None, contest_type: str = "regular") -> dict:
    """Valor esperado exato (R$) das faixas de prêmio FIXO para uma aposta de ``picked`` dezenas.

    E[R$] = Σ_x P(X=x) · Σ_j C(x,j)·C(n−x,15−j) · prêmio_fixo(j)
    Faixas variáveis (14 e 15) dependem do rateio e NÃO entram no cálculo.
    """

    from app.lotteries.registry import NoRuleInForce

    try:
        rule = rules.rule_for(on=on, contest_type=contest_type)
    except NoRuleInForce as e:
        return {"available": False, "reason": str(e)}
    dist = hits_distribution(rules, picked)
    ev = Fraction(0)
    for x, px in dist.items():
        counts = multiple_bet_tier_counts(rules, picked, x)
        ev += px * sum(Fraction(str(rule.fixed_prizes[j])) * counts[j] for j in rule.fixed_prizes)
    cost = rules.bet_cost(picked, on)
    if not rule.fixed_prizes:
        note = f"{rules.name}: todas as faixas de acertos são pagas por rateio; não há prêmio fixo para calcular."
    else:
        fx = ", ".join(str(k) for k in sorted(rule.fixed_prizes))
        var = ", ".join(str(t.hits) for t in rules.prize_tiers if t.hits not in rule.fixed_prizes)
        note = f"Inclui apenas prêmios fixos ({fx} acertos)." + (f" As faixas {var} são por rateio e não estão incluídas." if var else "")
    return {
        "available": True,
        "rule_version": rule.version,
        "contest_type": contest_type,
        "expected_fixed_prizes": float(ev),
        "cost": str(cost),
        "fixed_return_ratio": float(ev / Fraction(str(cost))),
        "note": note,
    }


def _frac(p: Fraction) -> dict:
    """Serializa uma probabilidade exata."""
    out = {"numerator": p.numerator, "denominator": p.denominator, "value": float(p)}
    out["one_in"] = round(1 / float(p), 2) if p > 0 else None
    return out


# ---------------------------------------------------------------------------
# Universo completo como bitmasks (exato para carteiras)
# ---------------------------------------------------------------------------

_CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache"


def to_mask(numbers) -> int:
    m = 0
    for x in numbers:
        m |= 1 << (int(x) - 1)
    return m


def from_mask(mask: int, universe: int) -> list[int]:
    return [i + 1 for i in range(universe) if mask >> i & 1]


@lru_cache(maxsize=4)
def universe_masks(universe: int, drawn: int) -> np.ndarray:
    """Todas as C(universe, drawn) combinações como uint32 (bit i = dezena i+1).

    Para a Lotofácil são 3.268.760 inteiros (~13 MB), gerados uma vez e
    armazenados em cache no disco.
    """
    if universe > 32:
        raise ValueError("Enumeração por bitmask limitada a universos de até 32 dezenas")
    _CACHE_DIR.mkdir(exist_ok=True)
    path = _CACHE_DIR / f"universe_{universe}_{drawn}.npy"
    if path.exists():
        arr = np.load(path)
        if arr.shape[0] == comb(universe, drawn):
            return arr
    bits = [1 << i for i in range(universe)]
    arr = np.fromiter(
        (sum(c) for c in combinations(bits, drawn)), dtype=np.uint32, count=comb(universe, drawn)
    )
    np.save(path, arr)
    return arr


def portfolio_exact(rules: LotteryRules, tickets: list[list[int]], max_tickets: int = 500) -> dict:
    """Probabilidades exatas de uma carteira de apostas simples (15 dezenas).

    Enumera todos os resultados possíveis do sorteio e calcula, para cada um,
    o melhor número de acertos da carteira e quantas apostas premiam em cada
    faixa. Complexidade: C(25,15) × nº de apostas.
    """
    if not tickets:
        raise ValueError("Carteira vazia")
    require_enumerable(rules, "o cálculo exato de carteiras")
    if len(tickets) > max_tickets:
        raise ValueError(f"Cálculo exato limitado a {max_tickets} apostas; use Monte Carlo acima disso")
    for t in tickets:
        validate_ticket(rules, t)
    draws = universe_masks(rules.universe, rules.drawn)
    total = draws.shape[0]
    uniq = sorted({to_mask(t) for t in tickets})
    best = np.zeros(total, dtype=np.uint8)
    tier_hits = {t.hits: 0 for t in rules.prize_tiers}  # soma de prêmios por faixa sobre todos os sorteios
    min_h = rules.min_prize_hits
    for m in uniq:
        h = np.bitwise_count(draws & np.uint32(m)).astype(np.uint8)
        np.maximum(best, h, out=best)
        counts = np.bincount(h, minlength=rules.drawn + 1)
        for k in tier_hits:
            tier_hits[k] += int(counts[k])
    best_counts = np.bincount(best, minlength=rules.drawn + 1)
    at_least = {}
    for k in sorted(tier_hits, reverse=True):
        at_least[k] = _frac(Fraction(int(best_counts[k:].sum()), total))
    n = len(uniq)
    from app.lotteries.registry import NoRuleInForce

    try:
        rule = rules.current_price()
        fixed_ev = sum(float(rule.fixed_prizes[k]) * tier_hits[k] / total for k in rule.fixed_prizes)
        fixed = {"available": True, "rule_version": rule.version, "expected_fixed_prizes": fixed_ev,
                 "fixed_return_ratio": fixed_ev / float(rule.price_per_combination * n),
                 "note": "Somente faixas fixas (11–13). 14 e 15 acertos dependem do rateio."}
    except NoRuleInForce as e:
        fixed = {"available": False, "reason": str(e)}
    return {
        "fixed_prizes": fixed,
        "tickets": len(tickets),
        "distinct_tickets": n,
        "duplicates_removed": len(tickets) - n,
        "total_outcomes": total,
        "best_hits_distribution": {k: _frac(Fraction(int(best_counts[k]), total)) for k in range(rules.drawn + 1) if best_counts[k]},
        "p_at_least": at_least,
        "p_any_prize": _frac(Fraction(int(best_counts[min_h:].sum()), total)),
        "expected_prizes_per_tier": {k: v / total for k, v in tier_hits.items()},
        "jackpot_coverage": _frac(Fraction(n, total)),
        "cost": str(rules.current_price().price_per_combination * n),
        "method": "Enumeração exata de todos os C(25,15) resultados possíveis.",
        "limitations": (
            "Cada aposta continua com probabilidade 1/3.268.760 de 15 acertos. "
            "A carteira altera a distribuição conjunta de acertos (ex.: menos sobreposição), "
            "não a chance individual de cada jogo. O valor esperado por faixa depende apenas do número de apostas."
        ),
    }


class ModalityLimited(Exception):
    """Recurso que depende da enumeração exata do universo, indisponível nesta modalidade."""


def require_enumerable(rules: LotteryRules, what: str) -> None:
    if not rules.enumerable:
        raise ModalityLimited(
            f"{rules.name}: {what} exige enumerar as {rules.total_combinations:,} combinações possíveis, o que não é viável "
            "neste servidor. Use a probabilidade exata por aposta, o simulador Monte Carlo e as estatísticas do histórico."
            .replace(",", "."))


def validate_ticket(rules: LotteryRules, nums) -> None:
    nums = list(nums)
    if len(nums) != rules.ticket_size:
        raise ValueError(f"Aposta deve ter {rules.ticket_size} dezenas")
    if len(set(nums)) != len(nums):
        raise ValueError("Dezenas repetidas na aposta")
    if any(not 1 <= int(x) <= rules.universe for x in nums):
        raise ValueError(f"Dezenas devem estar entre 1 e {rules.universe}")


def budget_coverage(rules: LotteryRules, budget) -> dict:
    """Relação orçamento × cobertura para apostas simples e múltiplas."""
    from decimal import Decimal

    budget = Decimal(str(budget))
    price = rules.current_price().price_per_combination
    options = []
    for picked in range(rules.min_pick, rules.max_pick + 1):
        cost = rules.bet_cost(picked)
        qty = int(budget // cost)
        if qty == 0:
            continue
        combos = qty * (comb(picked, rules.drawn) if rules.bet_model == "combinatorial" else 1)
        options.append(
            {
                "picked": picked,
                "bets": qty,
                "cost": str(cost * qty),
                "simple_combinations": combos,
                "jackpot_upper_bound": _frac(
                    Fraction(min(combos, rules.total_combinations), rules.total_combinations) if rules.bet_model == "combinatorial"
                    else min(Fraction(1), qty * hits_distribution(rules, picked)[rules.drawn])),
            }
        )
    return {
        "budget": str(budget),
        "price_per_combination": str(price),
        "max_simple_bets": int(budget // price),
        "options": options,
        "note": (
            "Para o prêmio máximo, o custo por combinação é o mesmo em qualquer formato: "
            "a chance cresce linearmente com o número de combinações distintas compradas."
        ),
    }
