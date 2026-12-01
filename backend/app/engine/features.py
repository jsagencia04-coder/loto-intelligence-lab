"""Características de combinações e suas distribuições teóricas exatas.

Modalidades enumeráveis (Lotofácil, Dia de Sorte): as distribuições teóricas são obtidas
enumerando todas as combinações. Demais modalidades: fórmulas combinatórias exatas
(hipergeométrica para contagens, programação dinâmica para soma e sequências e a
contagem de "runs" para pares consecutivos). Em ambos os casos, exatas sob sorteio uniforme.

As faixas (range_1..range_5) dividem o universo em 5 blocos iguais (Lotofácil: 01–05, ..., 21–25).
"""
from __future__ import annotations

from functools import lru_cache
from math import comb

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


def band(universe: int, b: int) -> tuple[int, int]:
    w = -(-universe // 5)
    return w * (b - 1) + 1, min(universe, w * b)


def feature_labels(universe: int) -> dict[str, str]:
    out = dict(FEATURES)
    for b in range(1, 6):
        lo, hi = band(universe, b)
        out[f"range_{b}"] = f"Dezenas na faixa {lo:02d}–{hi:02d}"
    return out


def draw_feature_values(draws: np.ndarray, feature: str, universe: int) -> np.ndarray:
    """Característica calculada diretamente de uma matriz (T, D) de dezenas (qualquer universo)."""
    d = np.sort(np.asarray(draws, dtype=np.int16), axis=1)
    if feature == "odd_count":
        return (d % 2 == 1).sum(axis=1).astype(np.int16)
    if feature == "prime_count":
        return np.isin(d, list(PRIMES)).sum(axis=1).astype(np.int16)
    if feature.startswith("range_"):
        lo, hi = band(universe, int(feature.split("_")[1]))
        return ((d >= lo) & (d <= hi)).sum(axis=1).astype(np.int16)
    if feature == "sum":
        return d.sum(axis=1).astype(np.int32)
    adj = np.diff(d, axis=1) == 1
    if feature == "consecutive_pairs":
        return adj.sum(axis=1).astype(np.int16)
    if feature == "max_consecutive":
        out = np.ones(d.shape[0], dtype=np.int16)
        run = np.ones(d.shape[0], dtype=np.int16)
        for j in range(adj.shape[1]):
            run = np.where(adj[:, j], run + 1, 1).astype(np.int16)
            out = np.maximum(out, run)
        return out
    raise KeyError(f"Característica desconhecida: {feature}")


def _count_dist(universe: int, drawn: int, k_set: int) -> dict[int, float]:
    tot = comb(universe, drawn)
    return {k: comb(k_set, k) * comb(universe - k_set, drawn - k) / tot
            for k in range(max(0, drawn - (universe - k_set)), min(drawn, k_set) + 1)}


def _sum_dist(universe: int, drawn: int) -> dict[int, float]:
    # f[j][s] = nº de subconjuntos de j dezenas com soma s (inteiros exatos)
    f = [dict() for _ in range(drawn + 1)]
    f[0][0] = 1
    for x in range(1, universe + 1):
        for j in range(min(drawn, x), 0, -1):
            src, dst = f[j - 1], f[j]
            for s, c in src.items():
                dst[s + x] = dst.get(s + x, 0) + c
    tot = comb(universe, drawn)
    return {s: c / tot for s, c in sorted(f[drawn].items())}


def _pairs_dist(universe: int, drawn: int) -> dict[int, float]:
    # subconjuntos com r blocos de consecutivos: C(drawn-1, r-1)·C(universe-drawn+1, r); pares = drawn - r
    tot = comb(universe, drawn)
    out = {}
    for r in range(1, drawn + 1):
        c = comb(drawn - 1, r - 1) * comb(universe - drawn + 1, r)
        if c:
            out[drawn - r] = c / tot
    return dict(sorted(out.items()))


def _maxrun_dist(universe: int, drawn: int) -> dict[int, float]:
    def at_most(m: int) -> int:
        # dp[(escolhidas, sequência atual)] percorrendo as dezenas em ordem
        dp = {(0, 0): 1}
        for _ in range(universe):
            nd: dict = {}
            for (j, r), c in dp.items():
                nd[(j, 0)] = nd.get((j, 0), 0) + c
                if j < drawn and r < m:
                    nd[(j + 1, r + 1)] = nd.get((j + 1, r + 1), 0) + c
            dp = nd
        return sum(c for (j, _), c in dp.items() if j == drawn)
    tot = comb(universe, drawn)
    prev, out = 0, {}
    for m in range(1, drawn + 1):
        cur = at_most(m)
        if cur - prev:
            out[m] = (cur - prev) / tot
        prev = cur
        if cur == tot:
            break
    return out


@lru_cache(maxsize=256)
def analytic_distribution(universe: int, drawn: int, feature: str) -> dict[int, float]:
    if feature == "odd_count":
        return _count_dist(universe, drawn, (universe + 1) // 2)
    if feature == "prime_count":
        return _count_dist(universe, drawn, sum(1 for p in PRIMES if p <= universe))
    if feature.startswith("range_"):
        lo, hi = band(universe, int(feature.split("_")[1]))
        return _count_dist(universe, drawn, hi - lo + 1)
    if feature == "sum":
        return _sum_dist(universe, drawn)
    if feature == "consecutive_pairs":
        return _pairs_dist(universe, drawn)
    if feature == "max_consecutive":
        return _maxrun_dist(universe, drawn)
    raise KeyError(f"Característica desconhecida: {feature}")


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
        lo, hi = band(universe, int(feature.split("_")[1]))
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
    if universe > 32 or comb(universe, drawn) > 5_000_000:
        return analytic_distribution(universe, drawn, feature)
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
