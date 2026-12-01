"""Testes do motor matemático. Sorteios usados aqui são SIMULADOS (fixtures)."""
from decimal import Decimal
from fractions import Fraction
from math import comb

import numpy as np
import pytest

from app.engine import backtest, features, generator, hypothesis, montecarlo, probability, stats
from app.lotteries.registry import LOTOFACIL as R, LotteryNotValidated, get_rules


@pytest.fixture(scope="module")
def sim_draws():
    return stats.simulate_draws(R, 600, np.random.default_rng(42))


# ---------------- probabilidade ----------------

def test_total_combinations():
    assert R.total_combinations == 3_268_760


def test_jackpot_simple():
    d = probability.hits_distribution(R, 15)
    assert d[15] == Fraction(1, 3_268_760)
    assert sum(d.values()) == 1


@pytest.mark.parametrize("n", range(15, 21))
def test_distribution_sums_to_one(n):
    assert sum(probability.hits_distribution(R, n).values()) == 1


def test_multiple_bet_jackpot_equals_combinations():
    for n in range(15, 21):
        d = probability.hits_distribution(R, n)
        assert d[15] == Fraction(comb(n, 15), comb(25, 15))


@pytest.mark.parametrize("n,cost", [(15, "3.50"), (16, "56.00"), (17, "476.00"), (18, "2856.00"), (19, "13566.00"), (20, "54264.00")])
def test_bet_costs(n, cost):
    assert R.bet_cost(n) == Decimal(cost)


def test_known_tier_probabilities():
    d = probability.hits_distribution(R, 15)
    # C(15,k)·C(10,15−k) / C(25,15), verificado à mão
    assert d[14] == Fraction(15 * 10, 3_268_760)          # 1 em 21.791,73
    assert d[13] == Fraction(105 * 45, 3_268_760)         # 1 em 691,80
    assert d[12] == Fraction(455 * 120, 3_268_760)        # 1 em 59,87
    assert d[11] == Fraction(1365 * 210, 3_268_760)       # 1 em 11,40
    assert round(1 / float(d[14]), 2) == 21791.73


def test_multiple_bet_tier_counts():
    # aposta de 16 com 15 acertos: 1 combinação com 15 e 15 com 14
    c = probability.multiple_bet_tier_counts(R, 16, 15)
    assert c[15] == 1 and c[14] == 15


def test_portfolio_exact_single_matches_hypergeom():
    ex = probability.portfolio_exact(R, [list(range(1, 16))])
    d = probability.hits_distribution(R, 15)
    for k in (11, 12, 13, 14, 15):
        assert ex["best_hits_distribution"][k]["numerator"] / ex["best_hits_distribution"][k]["denominator"] == pytest.approx(float(d[k]))
    assert ex["p_any_prize"]["value"] == pytest.approx(float(sum(d[k] for k in range(11, 16))))


def test_portfolio_duplicates_removed():
    ex = probability.portfolio_exact(R, [list(range(1, 16))] * 3)
    assert ex["distinct_tickets"] == 1 and ex["duplicates_removed"] == 2


def test_invalid_ticket():
    with pytest.raises(ValueError):
        probability.portfolio_exact(R, [[1] * 15])
    with pytest.raises(ValueError):
        probability.portfolio_exact(R, [list(range(12, 27))])


def test_pending_lottery_blocked():
    with pytest.raises(LotteryNotValidated):
        get_rules("supersete")


# ---------------- características ----------------

def test_odd_distribution_is_hypergeometric():
    th = features.theoretical_distribution(25, 15, "odd_count")
    for k, p in th.items():
        assert p == pytest.approx(comb(13, k) * comb(12, 15 - k) / comb(25, 15))


def test_sum_mean():
    th = features.theoretical_distribution(25, 15, "sum")
    assert sum(k * p for k, p in th.items()) == pytest.approx(15 * 13)
    assert min(th) == sum(range(1, 16)) and max(th) == sum(range(11, 26))


def test_max_consecutive_known():
    m = features.draws_to_masks(np.array([list(range(1, 16)), [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 2, 4]]))
    assert features.feature_values(m, "max_consecutive", 25).tolist() == [15, 5]


# ---------------- estatística ----------------

def test_uniformity_test_calibrated():
    """Sob H0 o teste corrigido deve rejeitar ≈ 5% das vezes."""
    rng = np.random.default_rng(7)
    rej = sum(stats.uniformity_test(R, stats.simulate_draws(R, 200, rng))["result"]["p_value"] < 0.05 for _ in range(400))
    assert 0.025 <= rej / 400 <= 0.085


def test_uniformity_detects_bias():
    rng = np.random.default_rng(1)
    # dezena 1 presente em todos os sorteios
    d = np.array([sorted([1, *rng.choice(np.arange(2, 26), 14, replace=False)]) for _ in range(400)])
    assert stats.uniformity_test(R, d)["result"]["p_value"] < 1e-6


def test_frequency_envelope(sim_draws):
    r = stats.frequency(R, sim_draws, contests=np.arange(1, 601))
    for k in ("method", "formula", "sample", "period", "result", "limitations", "interpretation"):
        assert k in r
    assert sum(x["absolute"] for x in r["result"]["numbers"]) == 600 * 15


def test_repeats_mean_close_to_9(sim_draws):
    r = stats.repeats(R, sim_draws)["result"]
    assert r["mean_expected"] == 9
    assert abs(r["mean_observed"] - 9) < 0.3


def test_bh_monotone():
    p = np.array([0.01, 0.04, 0.03, 0.2])
    adj = stats.benjamini_hochberg(p)
    assert np.all(adj >= p) and adj.max() <= 1


def test_other_analyses_run(sim_draws):
    stats.gaps(R, sim_draws)
    stats.runs_test(R, sim_draws)
    stats.pairs_trios(R, sim_draws, top=5)
    stats.window_comparison(R, sim_draws)
    stats.temporal_stability(R, sim_draws, reps=50)
    stats.anomalies(R, sim_draws)
    for f in features.FEATURES:
        stats.feature_distribution(R, sim_draws, f)


# ---------------- gerador ----------------

def test_random_reproducible():
    a = generator.generate(R, "random", 5, seed=123)
    b = generator.generate(R, "random", 5, seed=123)
    assert a["games"] == b["games"]
    assert len({tuple(g) for g in a["games"]}) == 5


def test_configurable_respects_filters():
    f = generator.Filters(odd=(7, 8), sum=(180, 210), max_consecutive=4, include=[13], exclude=[25])
    r = generator.generate(R, "configurable", 30, filters=f, seed=1)
    for g in r["games"]:
        assert 7 <= sum(x % 2 for x in g) <= 8
        assert 180 <= sum(g) <= 210
        assert 13 in g and 25 not in g
    assert 0 < r["filtered_fraction"] < 1


def test_budget_limits_games():
    r = generator.generate(R, "random", 50, budget="35.00", seed=1)
    assert len(r["games"]) == 10


def test_optimized_diversity_and_filters():
    f = generator.Filters(odd=(7, 9))
    r = generator.generate(R, "optimized", 6, filters=f, seed=3, time_limit_s=5)
    assert len({tuple(g) for g in r["games"]}) == 6
    for g in r["games"]:
        assert 7 <= sum(x % 2 for x in g) <= 9
    rnd = generator.generate(R, "random", 6, seed=3)
    assert r["diversity"]["max_overlap"] <= rnd["diversity"]["max_overlap"]


# ---------------- Monte Carlo ----------------

def test_montecarlo_matches_exact():
    games = generator.generate(R, "random", 3, seed=5)["games"]
    s = montecarlo.simulate(R, games, 200_000, seed=9, compare_random=3)
    lo, hi = s["p_any_prize"]["ci95"]
    exact = s["exact_reference"]["p_any_prize"]["value"]
    assert lo - 0.002 <= exact <= hi + 0.002
    assert s["simulated"] is True


# ---------------- hipóteses ----------------

def test_hypothesis_uniform_not_confirmed(sim_draws):
    spec = hypothesis.HypothesisSpec(type="feature_distribution", feature="odd_count", null_reps=30, family_size=1)
    r = hypothesis.run_hypothesis(R, sim_draws, spec)
    assert r["classification"] in ("no_evidence", "exploratory", "inconclusive")


def test_hypothesis_detects_real_bias():
    rng = np.random.default_rng(3)
    rows = []
    for _ in range(400):
        others = rng.choice(np.arange(2, 26), size=14, replace=False)
        rows.append(sorted([1, *others]))
    spec = hypothesis.HypothesisSpec(type="number_frequency", number=1, null_reps=30, family_size=25)
    r = hypothesis.run_hypothesis(R, np.array(rows), spec)
    assert r["classification"] == "confirmed"


def test_hypothesis_small_sample_inconclusive():
    d = stats.simulate_draws(R, 40, np.random.default_rng(0))
    r = hypothesis.run_hypothesis(R, d, hypothesis.HypothesisSpec(type="number_frequency", number=5, null_reps=5))
    assert r["classification"] == "inconclusive"


# ---------------- backtest ----------------

def test_backtest_reproducible(sim_draws):
    c = np.arange(1, 601)
    a = backtest.walk_forward(R, sim_draws, c, "hot", {"window": 30}, games=5, train_size=500, seed=1, baseline_reps=5, max_steps=50)
    b = backtest.walk_forward(R, sim_draws, c, "hot", {"window": 30}, games=5, train_size=500, seed=1, baseline_reps=5, max_steps=50)
    assert a["per_step"] == b["per_step"]
    assert a["test_period"]["steps"] == 50
    # concursos 501–550 são anteriores a qualquer regra documentada -> sem valores em R$ (não retroativo)
    assert a["financial"]["contests_without_documented_rule"] == 50 and a["cost_total"] == "0.00"


def test_backtest_no_leakage(sim_draws):
    """A estratégia só pode ver concursos anteriores a t."""
    seen = []

    def spy(hist, n, rng):
        seen.append(hist.shape[0])
        return backtest._random_masks(probability.universe_masks(25, 15), None, n, rng)

    orig = backtest.make_strategy
    backtest.make_strategy = lambda *a, **k: spy
    try:
        backtest.walk_forward(R, sim_draws, np.arange(600), "random", {}, 2, 590, baseline_reps=1)
    finally:
        backtest.make_strategy = orig
    assert seen == list(range(590, 600))


def test_backtest_false_positive_rate_controlled():
    """Regressão: em sorteios uniformes, 'dezenas quentes' não pode parecer melhor que o acaso.
    Wilcoxon rejeitava ~2x mais; t de uma amostra ~10%; aleatorização condicional ≈ 6,5% (200 execuções)."""
    rej = 0
    runs = 40
    for s in range(runs):
        d = stats.simulate_draws(R, 260, np.random.default_rng(1000 + s))
        r = backtest.walk_forward(R, d, np.arange(260), "hot", {"window": 50}, games=10, train_size=60, seed=s,
                                  baseline_reps=1, max_steps=200, null_reps=500)
        rej += r["test"]["p_value"] is not None and r["test"]["p_value"] < 0.05
    assert rej / runs <= 0.15


# ---------------- regras versionadas (Fase 9) ----------------

from app.lotteries.registry import NoRuleInForce  # noqa: E402
from datetime import date  # noqa: E402


def test_rules_not_retroactive():
    with pytest.raises(NoRuleInForce):
        R.rule_for(contest=3438)
    with pytest.raises(NoRuleInForce):
        R.rule_for(on=date(2025, 7, 8), contest_type="regular")
    r = R.rule_for(contest=3439)
    assert r.price_per_combination == Decimal("3.50") and r.fixed_prizes[11] == Decimal("7.00")


def test_rules_contest_types():
    ind = R.rule_for(contest=3780)
    assert ind.contest_type == "independencia"
    assert (ind.fixed_prizes[11], ind.fixed_prizes[12], ind.fixed_prizes[13]) == (Decimal("3.50"), Decimal("7.00"), Decimal("17.50"))
    assert R.rule_for(contest=3790).contest_type == "final_zero"
    assert R.rule_for(contest=3791).contest_type == "regular"
    assert R.rule_for(contest=3791).fixed_prizes[13] == Decimal("35.00")


@pytest.mark.parametrize("n,cost", [(15, "3.50"), (16, "56.00"), (17, "476.00"), (18, "2856.00"), (19, "13566.00"), (20, "54264.00")])
def test_official_price_table(n, cost):
    assert R.bet_cost(n, on=date(2026, 12, 1)) == Decimal(cost)


def test_fixed_prize_expectation_exact():
    ev = probability.fixed_prize_expectation(R, 15, on=date(2026, 12, 1))
    d = probability.hits_distribution(R, 15)
    exact = 7 * d[11] + 14 * d[12] + 35 * d[13]
    assert ev["expected_fixed_prizes"] == pytest.approx(float(exact))
    assert ev["fixed_return_ratio"] == pytest.approx(float(exact) / 3.5)


def test_backtest_financial_uses_rule_of_each_contest():
    d = stats.simulate_draws(R, 120, np.random.default_rng(3))
    c = np.arange(3400, 3520)  # cruza o início da vigência (3439)
    r = backtest.walk_forward(R, d, c, "random", {}, games=2, train_size=20, baseline_reps=1, null_reps=50)
    assert r["financial"]["contests_without_documented_rule"] == 3439 - 3420
    assert r["financial"]["cost_brl"] == pytest.approx(3.5 * 2 * (3520 - 3439))
    assert all(s["fixed_prizes_brl"] is None for s in r["per_step"] if s["contest"] < 3439)


def test_backtest_family_correction():
    d = stats.simulate_draws(R, 200, np.random.default_rng(4))
    r = backtest.walk_forward(R, d, np.arange(200), "hot", {}, 5, 100, null_reps=100, family_size=4)
    assert r["test"]["p_adj_bonferroni"] == pytest.approx(min(1.0, r["test"]["p_value"] * 4))
