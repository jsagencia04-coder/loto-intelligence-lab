"""Características de combinações e suas distribuições teóricas exatas.

As distribuições teóricas são obtidas enumerando todas as C(25,15)
combinações — portanto são exatas sob a hipótese de sorteio uniforme.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from app.engine.probability import universe_masks
from app.lotteries.registry import LotteryRules

PRIMES = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97}

FEATURES = {
    "odd_count": "Quantidade de dezenas ímpares",
    "prime_count": "Quantidade de dezenas primas",
    "sum": "Soma das dezenas",
    "max_consecutive": "Maior sequência de dezenas consecutivas",
    "consecutive_pairs": "Quantidade de pares consecutivos (n, n+1)",
    "range_1": "Dezenas na faixa 01–05",
    "range_2": "Dezenas na faixa 06–10",
    "range_3": "Dezenas na faixa 11–15",
    "range_4": "Dezenas na faixa 16–20",
    "range_5": "Dezenas na faixa 21–25",
}


def _mask_of(pred, universe: int) -> np.uint32:
    m = 0
    for i in range(1, universe + 1):
        if pred(i):
            m |= 1 << (i - 1)
    return np.uint32(m)


def feature_values(masks: np.ndarray, feature: str, universe: int) -> np.ndarray:
    """Calcula uma característica para um vetor de bitmasks (uint32)."""
    masks = masks.astype(np.uint32, copy=False)
    if feature == "odd_count":
        return np.bitwise_count(masks & _mask_of(lambda i: i % 2 == 1, universe)).astype(np.int16)
    if feature == "prime_count":
        return np.bitwise_count(masks & _mask_of(lambda i: i in PRIMES, universe)).astype(np.int16)
    if feature.startswith("range_"):
        b = int(feature.split("_")[1])
        lo, hi = 5 * (b - 1) + 1, 5 * b
        return np.bitwise_count(masks & _mask_of(lambda i: lo <= i <= hi, universe)).astype(np.int16)
    if feature == "sum":
        s = np.zeros(masks.shape, dtype=np.int16)
        for i in range(universe):
            s += ((masks >> np.uint32(i)) & np.uint32(1)).astype(np.int16) * (i + 1)
        return s
    if feature == "consecutive_pairs":
        return np.bitwise_count(masks & (masks >> np.uint32(1))).astype(np.int16)
    if feature == "max_consecutive":
        run = masks.copy()
        k = np.zeros(masks.shape, dtype=np.int16)
        while True:
            nz = run != 0
            if not nz.any():
                return k
            k += nz
            run = run & (run >> np.uint32(1))
    raise KeyError(f"Característica desconhecida: {feature}")


@lru_cache(maxsize=64)
def theoretical_distribution(universe: int, drawn: int, feature: str) -> dict[int, float]:
    """Distribuição exata P(feature = v) sob sorteio uniforme."""
    masks = universe_masks(universe, drawn)
    vals = feature_values(masks, feature, universe)
    lo = int(vals.min())
    counts = np.bincount(vals - lo)
    total = masks.shape[0]
    return {lo + i: c / total for i, c in enumerate(counts) if c}


def draws_to_masks(draws: np.ndarray) -> np.ndarray:
    """(T, D) dezenas -> (T,) bitmasks."""
    shifts = (draws.astype(np.uint32) - np.uint32(1))
    return np.bitwise_or.reduce(np.uint32(1) << shifts, axis=1).astype(np.uint32)


def rules_feature_dist(rules: LotteryRules, feature: str) -> dict[int, float]:
    return theoretical_distribution(rules.universe, rules.drawn, feature)
