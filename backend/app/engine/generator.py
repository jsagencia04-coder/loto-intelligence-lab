"""Motor de geração de combinações.

MODO 1 — aleatório: amostragem uniforme sem reposição sobre todas as
combinações válidas.
MODO 2 — configurável: amostragem uniforme restrita ao subconjunto que
satisfaz os filtros do usuário (exata: o subconjunto é enumerado).
MODO 3 — otimizado: Google OR-Tools CP-SAT busca uma carteira que
minimize a maior sobreposição entre pares de jogos (diversidade), sob os
mesmos filtros, com equilíbrio opcional de uso das dezenas.

Nenhum modo altera a probabilidade de uma aposta simples acertar o prêmio
máximo (Lotofácil: sempre 1/C(25,15)).

Modalidades não enumeráveis (Mega-Sena, Quina, Lotomania...): o modo configurável
usa amostragem por rejeição (uniforme no subconjunto filtrado; a fração filtrada é
estimada pela amostra) e a carteira não recebe cálculo exato por enumeração.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal
from itertools import combinations

import numpy as np

from app.engine.features import PRIMES, band, draw_feature_values, feature_values
from app.engine.probability import from_mask, portfolio_exact, universe_masks
from app.lotteries.registry import LotteryRules


@dataclass
class Filters:
    odd: tuple[int, int] | None = None
    primes: tuple[int, int] | None = None
    sum: tuple[int, int] | None = None
    max_consecutive: int | None = None
    ranges: list[tuple[int, int]] | None = None  # 5 faixas de 5 dezenas
    include: list[int] = field(default_factory=list)
    exclude: list[int] = field(default_factory=list)

    def validate(self, rules: LotteryRules) -> None:
        for n in self.include + self.exclude:
            if not 1 <= n <= rules.universe:
                raise ValueError("Dezena fixa/excluída fora do intervalo")
        if set(self.include) & set(self.exclude):
            raise ValueError("Uma dezena não pode estar fixada e excluída")
        if len(self.include) > rules.ticket_size:
            raise ValueError("Dezenas fixas excedem o tamanho da aposta")
        if rules.universe - len(self.exclude) < rules.ticket_size:
            raise ValueError("Exclusões deixam menos dezenas do que o necessário")
        if self.ranges is not None and len(self.ranges) != 5:
            raise ValueError("Informe as 5 faixas")


def filter_mask(rules: LotteryRules, f: Filters) -> np.ndarray:
    """Vetor booleano sobre o universo de combinações que satisfazem os filtros."""
    f.validate(rules)
    U = universe_masks(rules.universe, rules.drawn)
    ok = np.ones(U.shape[0], dtype=bool)

    def rng_(feat, lo, hi):
        v = feature_values(U, feat, rules.universe)
        return (v >= lo) & (v <= hi)

    if f.odd:
        ok &= rng_("odd_count", *f.odd)
    if f.primes:
        ok &= rng_("prime_count", *f.primes)
    if f.sum:
        ok &= rng_("sum", *f.sum)
    if f.max_consecutive is not None:
        ok &= feature_values(U, "max_consecutive", rules.universe) <= f.max_consecutive
    if f.ranges:
        for b, (lo, hi) in enumerate(f.ranges, start=1):
            ok &= rng_(f"range_{b}", lo, hi)
    if f.include:
        inc = np.uint32(sum(1 << (n - 1) for n in f.include))
        ok &= (U & inc) == inc
    if f.exclude:
        exc = np.uint32(sum(1 << (n - 1) for n in f.exclude))
        ok &= (U & exc) == 0
    return ok


def _games_from_budget(rules: LotteryRules, games: int, budget) -> int:
    if budget is None:
        return games
    price = rules.current_price().price_per_combination
    affordable = int(Decimal(str(budget)) // price)
    return min(games, affordable)


def generate(rules: LotteryRules, mode: str, games: int, filters: Filters | None = None, budget=None,
             seed: int | None = None, time_limit_s: float = 10.0, balance: bool = True) -> dict:
    if games < 1 or games > 500:
        raise ValueError("Quantidade de jogos entre 1 e 500")
    filters = filters or Filters()
    n = _games_from_budget(rules, games, budget)
    if n < 1:
        raise ValueError("Orçamento insuficiente para uma aposta")
    seed = int(seed if seed is not None else np.random.SeedSequence().entropy % (2**31))
    if not rules.enumerable or rules.ticket_size != rules.drawn:
        return _generate_sampled(rules, mode, games, n, filters, seed, time_limit_s, balance)
    U = universe_masks(rules.universe, rules.drawn)

    if mode == "random":
        valid = np.ones(U.shape[0], dtype=bool)
    elif mode in ("configurable", "optimized"):
        valid = filter_mask(rules, filters)
    else:
        raise ValueError("Modo inválido")
    idx = np.flatnonzero(valid)
    if idx.size < n:
        raise ValueError(f"Apenas {idx.size} combinações satisfazem os filtros")

    solver_info = None
    if mode == "optimized":
        tickets, solver_info = _optimize(rules, filters, n, seed, time_limit_s, balance)
    else:
        rng = np.random.default_rng(seed)
        chosen = rng.choice(idx, size=n, replace=False)
        tickets = [from_mask(int(U[i]), rules.universe) for i in chosen]

    coverage_frac = idx.size / U.shape[0]
    exact = portfolio_exact(rules, tickets) if n <= 500 else None
    return {
        "mode": mode,
        "seed": seed,
        "requested_games": games,
        "games": tickets,
        "filters": asdict(filters),
        "filtered_universe": int(idx.size),
        "filtered_fraction": coverage_frac,
        "solver": solver_info,
        "diversity": diversity(tickets),
        "exact": exact,
        "warning": (
            f"Os filtros restringem a escolha a {coverage_frac * 100:.2f}% das combinações possíveis. ".replace(".", ",")
            + "Isso não aumenta a chance de cada jogo: cada aposta simples continua com 1 em "
            + f"{rules.total_combinations:,} de acertar {rules.drawn} dezenas.".replace(",", ".")
        ),
    }


def _passes(rules: LotteryRules, f: Filters, T: np.ndarray) -> np.ndarray:
    ok = np.ones(T.shape[0], dtype=bool)
    U = rules.universe

    def rng_(feat, lo, hi):
        v = draw_feature_values(T, feat, U)
        return (v >= lo) & (v <= hi)
    if f.odd:
        ok &= rng_("odd_count", *f.odd)
    if f.primes:
        ok &= rng_("prime_count", *f.primes)
    if f.sum:
        ok &= rng_("sum", *f.sum)
    if f.max_consecutive is not None:
        ok &= draw_feature_values(T, "max_consecutive", U) <= f.max_consecutive
    if f.ranges:
        for b, (lo, hi) in enumerate(f.ranges, start=1):
            ok &= rng_(f"range_{b}", lo, hi)
    if f.include:
        ok &= np.isin(T, f.include).sum(axis=1) == len(f.include)
    if f.exclude:
        ok &= ~np.isin(T, f.exclude).any(axis=1)
    return ok


def _random_tickets(rules: LotteryRules, rng: np.random.Generator, b: int) -> np.ndarray:
    keys = rng.random((b, rules.universe))
    return np.sort(np.argpartition(keys, rules.ticket_size - 1, axis=1)[:, :rules.ticket_size] + 1, axis=1)


def _generate_sampled(rules: LotteryRules, mode: str, games: int, n: int, filters: Filters, seed: int,
                      time_limit_s: float, balance: bool) -> dict:
    if mode not in ("random", "configurable", "optimized"):
        raise ValueError("Modo inválido")
    rng = np.random.default_rng(seed)
    solver_info, frac, sampled = None, 1.0, 0
    if mode == "optimized":
        filters.validate(rules)
        tickets, solver_info = _optimize(rules, filters, n, seed, time_limit_s, balance)
    else:
        if mode == "configurable":
            filters.validate(rules)
        seen: dict[tuple, None] = {}
        accepted = 0
        while len(seen) < n and sampled < 2_000_000:
            T = _random_tickets(rules, rng, 20_000)
            sampled += T.shape[0]
            ok = _passes(rules, filters, T) if mode == "configurable" else np.ones(T.shape[0], dtype=bool)
            accepted += int(ok.sum())
            for row in T[ok]:
                seen.setdefault(tuple(int(v) for v in row), None)
                if len(seen) >= n:
                    break
        if len(seen) < n:
            raise ValueError("Os filtros são restritivos demais: poucas combinações encontradas na amostra")
        tickets = [list(t) for t in seen][:n]
        frac = accepted / sampled if mode == "configurable" else 1.0
    return {
        "mode": mode, "seed": seed, "requested_games": games, "games": tickets, "filters": asdict(filters),
        "filtered_universe": None, "filtered_fraction": frac, "filtered_fraction_estimated": mode == "configurable",
        "sample_size": sampled or None, "solver": solver_info, "diversity": diversity(tickets), "exact": None,
        "exact_unavailable": f"{rules.name}: o cálculo exato da carteira por enumeração não está disponível nesta modalidade; "
                             "use o simulador Monte Carlo.",
        "warning": (
            (f"Os filtros restringem a escolha a cerca de {frac * 100:.2f}% das combinações possíveis (estimativa por amostragem). "
             .replace(".", ",") if mode == "configurable" else "")
            + "Isso não aumenta a chance de cada jogo: cada aposta continua com a mesma probabilidade de qualquer outra."
        ),
    }


def diversity(tickets: list[list[int]]) -> dict:
    sets = [set(t) for t in tickets]
    if len(sets) < 2:
        return {"max_overlap": None, "mean_overlap": None, "pairs": 0}
    ov = [len(a & b) for a, b in combinations(sets, 2)]
    usage = {}
    for s in sets:
        for x in s:
            usage[x] = usage.get(x, 0) + 1
    return {"max_overlap": max(ov), "min_overlap": min(ov), "mean_overlap": float(np.mean(ov)), "pairs": len(ov),
            "number_usage": dict(sorted(usage.items()))}


def _optimize(rules: LotteryRules, f: Filters, n: int, seed: int, time_limit_s: float, balance: bool):
    from ortools.sat.python import cp_model

    N, D = rules.universe, rules.ticket_size
    m = cp_model.CpModel()
    x = [[m.new_bool_var(f"x{g}_{i}") for i in range(N)] for g in range(n)]
    odd = [i for i in range(N) if (i + 1) % 2 == 1]
    prm = [i for i in range(N) if (i + 1) in PRIMES]
    for g in range(n):
        m.add(sum(x[g]) == D)
        if f.odd:
            m.add_linear_constraint(sum(x[g][i] for i in odd), *f.odd)
        if f.primes:
            m.add_linear_constraint(sum(x[g][i] for i in prm), *f.primes)
        if f.sum:
            m.add_linear_constraint(sum((i + 1) * x[g][i] for i in range(N)), *f.sum)
        if f.ranges:
            for b, (lo, hi) in enumerate(f.ranges, start=1):
                a, z = band(N, b)
                m.add_linear_constraint(sum(x[g][i] for i in range(a - 1, z)), lo, hi)
        for v in f.include:
            m.add(x[g][v - 1] == 1)
        for v in f.exclude:
            m.add(x[g][v - 1] == 0)
        if f.max_consecutive is not None:
            L = f.max_consecutive + 1
            for s in range(N - L + 1):
                m.add(sum(x[g][s : s + L]) <= L - 1)
    # Diversidade: minimizar a maior sobreposição entre pares de jogos
    M = m.new_int_var(0, D, "max_overlap")
    for g in range(n):
        for h in range(g + 1, n):
            y = []
            for i in range(N):
                b = m.new_bool_var("")
                m.add_multiplication_equality(b, [x[g][i], x[h][i]])
                y.append(b)
            m.add(sum(y) <= M)
    # Simetria: ordem lexicográfica aproximada via peso binário do jogo
    if N <= 30:
        for g in range(n - 1):
            m.add(sum((1 << i) * x[g][i] for i in range(N)) < sum((1 << i) * x[g + 1][i] for i in range(N)))
    spread = None
    if balance and n > 1:
        uses = [sum(x[g][i] for g in range(n)) for i in range(N)]
        hi = m.new_int_var(0, n, "hi")
        lo = m.new_int_var(0, n, "lo")
        for u in uses:
            m.add(u <= hi)
            m.add(u >= lo)
        spread = hi - lo
        m.minimize(M * (n + 1) + spread)
    else:
        m.minimize(M)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.random_seed = seed
    solver.parameters.num_workers = 1  # reprodutível
    st = solver.solve(m)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise ValueError("O otimizador não encontrou carteira que satisfaça os filtros no tempo limite")
    tickets = [[i + 1 for i in range(N) if solver.value(x[g][i])] for g in range(n)]
    info = {
        "engine": "Google OR-Tools CP-SAT",
        "status": solver.status_name(st),
        "objective": "minimizar a maior sobreposição entre pares de jogos" + (" + equilíbrio de dezenas" if spread is not None else ""),
        "max_overlap": int(solver.value(M)),
        "lower_bound": solver.best_objective_bound,
        "wall_time_s": solver.wall_time,
        "time_limit_s": time_limit_s,
    }
    return tickets, info
