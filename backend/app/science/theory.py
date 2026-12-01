"""Distribuições teóricas EXATAS sob o modelo nulo (sorteio uniforme de D dezenas entre N, sem reposição).

- Características combinatórias: enumeração completa das C(25,15) = 3.268.760 combinações (bitmasks).
- Estatísticas de ordem (mínimo, máximo, mediana, amplitude): fórmulas fechadas.
"""
from __future__ import annotations

import json
from math import comb, log2
from pathlib import Path

import numpy as np

from app.engine.features import FEATURES as BASE_FEATURES
from app.engine.features import feature_values as base_feature_values
from app.engine.probability import universe_masks

PRIMES = {2, 3, 5, 7, 11, 13, 17, 19, 23}

DNA_FEATURES = {
    "sum": "Soma das dezenas",
    "odd_count": "Dezenas ímpares",
    "even_count": "Dezenas pares",
    "prime_count": "Dezenas primas",
    "mult3_count": "Múltiplos de 3",
    "mult5_count": "Múltiplos de 5",
    "consecutive_pairs": "Pares consecutivos (n, n+1)",
    "max_consecutive": "Maior sequência consecutiva",
    "min": "Menor dezena",
    "max": "Maior dezena",
    "median": "Mediana (8ª dezena)",
    "amplitude": "Amplitude (maior − menor)",
    "max_gap": "Maior distância entre dezenas ordenadas",
    "variance_x100": "Variância das dezenas (×100, arredondada)",
    "row_entropy_x1000": "Entropia da distribuição por linhas (bits ×1000)",
    "col_entropy_x1000": "Entropia da distribuição por colunas (bits ×1000)",
    **{f"row_{i}": f"Linha {i} do volante ({5 * i - 4:02d}–{5 * i:02d})" for i in range(1, 6)},
    **{f"col_{i}": f"Coluna {i} do volante (≡ {i % 5} mod 5)" for i in range(1, 6)},
}


def _bits(masks: np.ndarray, universe: int) -> np.ndarray:
    """(M,) uint32 -> (M, universe) bool, em blocos para limitar memória."""
    return ((masks[:, None] >> np.arange(universe, dtype=np.uint32)) & 1).astype(bool)


def _mask(pred, universe: int) -> np.uint32:
    m = 0
    for i in range(1, universe + 1):
        if pred(i):
            m |= 1 << (i - 1)
    return np.uint32(m)


def _entropy_counts(counts: np.ndarray, total: int) -> np.ndarray:
    p = counts / total
    with np.errstate(divide="ignore", invalid="ignore"):
        h = -np.where(p > 0, p * np.log2(p), 0.0).sum(axis=1)
    return h


def feature_values(masks: np.ndarray, feature: str, universe: int = 25, drawn: int = 15) -> np.ndarray:
    masks = masks.astype(np.uint32, copy=False)
    if feature in BASE_FEATURES and not feature.startswith("range_"):
        return base_feature_values(masks, feature, universe).astype(np.int32)
    if feature == "even_count":
        return np.bitwise_count(masks & _mask(lambda i: i % 2 == 0, universe)).astype(np.int32)
    if feature == "prime_count":
        return np.bitwise_count(masks & _mask(lambda i: i in PRIMES, universe)).astype(np.int32)
    if feature == "mult3_count":
        return np.bitwise_count(masks & _mask(lambda i: i % 3 == 0, universe)).astype(np.int32)
    if feature == "mult5_count":
        return np.bitwise_count(masks & _mask(lambda i: i % 5 == 0, universe)).astype(np.int32)
    if feature.startswith("row_") and not feature.startswith("row_entropy"):
        r = int(feature.split("_")[1])
        return np.bitwise_count(masks & _mask(lambda i: 5 * (r - 1) < i <= 5 * r, universe)).astype(np.int32)
    if feature.startswith("col_") and not feature.startswith("col_entropy"):
        c = int(feature.split("_")[1])
        return np.bitwise_count(masks & _mask(lambda i: (i - 1) % 5 == c - 1, universe)).astype(np.int32)
    out = np.empty(masks.shape[0], dtype=np.int32)
    step = 400_000
    for s in range(0, masks.shape[0], step):
        b = _bits(masks[s : s + step], universe)
        nums = np.arange(1, universe + 1)
        if feature in ("min", "max", "median", "amplitude", "max_gap"):
            # posições das dezenas marcadas em ordem crescente
            sel = np.where(b, nums, 0)
            srt = np.sort(sel, axis=1)[:, universe - drawn:]
            if feature == "min":
                v = srt[:, 0]
            elif feature == "max":
                v = srt[:, -1]
            elif feature == "median":
                v = srt[:, drawn // 2]
            elif feature == "amplitude":
                v = srt[:, -1] - srt[:, 0]
            else:
                v = np.diff(srt, axis=1).max(axis=1)
        elif feature == "variance_x100":
            x = b * nums
            mean = x.sum(axis=1) / drawn
            v = np.rint(((b * (nums - mean[:, None]) ** 2).sum(axis=1) / drawn) * 100)
        elif feature in ("row_entropy_x1000", "col_entropy_x1000"):
            if feature.startswith("row"):
                counts = b.reshape(-1, 5, 5).sum(axis=2)
            else:
                counts = b.reshape(-1, 5, 5).sum(axis=1)
            v = np.rint(_entropy_counts(counts, drawn) * 1000)
        else:
            raise KeyError(f"Característica desconhecida: {feature}")
        out[s : s + step] = v
    return out


def values_for_draws(draws: np.ndarray, feature: str, universe: int = 25, drawn: int = 15) -> np.ndarray:
    from app.engine.features import draws_to_masks

    return feature_values(draws_to_masks(draws), feature, universe, drawn)


_DISK = Path(__file__).resolve().parents[2] / ".cache" / "theory_dist_v1.json"
_MEM: dict[str, dict[int, float]] = {}


def _load_disk() -> None:
    if _MEM or not _DISK.exists():
        return
    try:
        raw = json.loads(_DISK.read_text())
        _MEM.update({k: {int(a): float(b) for a, b in v.items()} for k, v in raw.items()})
    except (OSError, ValueError):
        pass


def _save_disk() -> None:
    try:
        _DISK.parent.mkdir(exist_ok=True)
        _DISK.write_text(json.dumps({k: {str(a): b for a, b in v.items()} for k, v in _MEM.items()}))
    except OSError:
        pass  # sistema de arquivos somente leitura: continua só em memória


def distribution(feature: str, universe: int = 25, drawn: int = 15) -> dict[int, float]:
    """P(feature = v) exata sob o modelo nulo (memória → disco → enumeração completa)."""
    key = f"{feature}|{universe}|{drawn}"
    _load_disk()
    if key in _MEM:
        return _MEM[key]
    if feature in ("min", "max", "median", "amplitude"):
        d = closed_form(feature, universe, drawn)
    else:
        masks = universe_masks(universe, drawn)
        vals = feature_values(masks, feature, universe, drawn)
        lo = int(vals.min())
        counts = np.bincount(vals - lo)
        d = {lo + i: c / masks.shape[0] for i, c in enumerate(counts) if c}
    _MEM[key] = d
    _save_disk()
    return d


def warm(universe: int = 25, drawn: int = 15) -> int:
    """Pré-calcula todas as distribuições (executado no build da imagem)."""
    for f in DNA_FEATURES:
        distribution(f, universe, drawn)
    return len(_MEM)


def closed_form(feature: str, N: int = 25, D: int = 15) -> dict[int, float]:
    tot = comb(N, D)
    if feature == "min":
        return {m: comb(N - m, D - 1) / tot for m in range(1, N - D + 2)}
    if feature == "max":
        return {m: comb(m - 1, D - 1) / tot for m in range(D, N + 1)}
    if feature == "median":  # k-ésima estatística de ordem, k = 8
        k = D // 2 + 1
        return {m: comb(m - 1, k - 1) * comb(N - m, D - k) / tot for m in range(k, N - (D - k) + 1)}
    if feature == "amplitude":
        return {r: (N - r) * comb(r - 1, D - 2) / tot for r in range(D - 1, N)}
    raise KeyError(feature)


def moments(dist: dict[int, float]) -> tuple[float, float]:
    m = sum(k * p for k, p in dist.items())
    v = sum((k - m) ** 2 * p for k, p in dist.items())
    return m, v


def cdf_tail(dist: dict[int, float], x: int) -> dict:
    le = sum(p for k, p in dist.items() if k <= x)
    ge = sum(p for k, p in dist.items() if k >= x)
    return {"p_le": le, "p_ge": ge, "p_eq": dist.get(x, 0.0), "two_sided": min(1.0, 2 * min(le, ge))}


def repeats_distribution(N: int = 25, D: int = 15) -> dict[int, float]:
    return {k: comb(D, k) * comb(N - D, D - k) / comb(N, D) for k in range(max(0, 2 * D - N), D + 1)}


def pair_prob(N: int = 25, D: int = 15) -> float:
    return D * (D - 1) / (N * (N - 1))


def triple_prob(N: int = 25, D: int = 15) -> float:
    return D * (D - 1) * (D - 2) / (N * (N - 1) * (N - 2))


def entropy_bits(counts) -> float:
    t = sum(counts)
    return -sum(c / t * log2(c / t) for c in counts if c)
