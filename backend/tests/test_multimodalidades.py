"""Multimodalidades: Mega-Sena, Quina, Dupla Sena, Lotomania, Timemania e Dia de Sorte.

Sorteios usados aqui são SIMULADOS (fixtures) e gravados apenas no banco de testes.
"""
from math import comb

import httpx
import numpy as np
import pytest
from sqlalchemy import delete, select

from app.engine import features as F
from app.engine import generator, montecarlo, probability
from app.ingestion import independent
from app.ingestion import providers as P
from app.lotteries.registry import REGISTRY, get_rules
from app.models import Draw, UserGame
from app.ops import worker
from app.results import conference

pytestmark = pytest.mark.usefixtures("migrated")

NEW = ["megasena", "quina", "duplasena", "lotomania", "timemania", "diadesorte"]


def _draws(slug: str, T: int, seed: int = 0) -> np.ndarray:
    r = get_rules(slug)
    rng = np.random.default_rng(seed)
    return np.array([np.sort(rng.choice(np.arange(1, r.universe + 1), r.drawn, replace=False)) for _ in range(T)])


@pytest.fixture
def seeded(db):
    """Grava 120 concursos simulados de cada nova modalidade (somente no banco de testes)."""
    for slug in NEW:
        db.execute(delete(Draw).where(Draw.lottery == slug))
        for i, nums in enumerate(_draws(slug, 120, seed=len(slug)), start=1):
            db.add(Draw(lottery=slug, contest=i, numbers=[int(x) for x in nums], source="independente:loteriascaixa-api",
                        validation_status="independente"))
    db.commit()
    yield db
    for slug in NEW:
        db.execute(delete(Draw).where(Draw.lottery == slug))
    db.commit()


# ---------------- regras ----------------

def test_registry_prices_and_costs():
    assert {*NEW, "lotofacil"} <= set(REGISTRY)
    assert get_rules("megasena").bet_cost(6) == 6 and get_rules("megasena").bet_cost(20) == 6 * comb(20, 6)
    assert get_rules("quina").bet_cost(15) == 3 * comb(15, 5)
    assert get_rules("lotomania").bet_cost(50) == 3 and get_rules("timemania").bet_cost(10) == 3.5
    with pytest.raises(ValueError):
        get_rules("lotomania").bet_cost(20)
    assert get_rules("lotofacil").contest_type(3850) == "final_zero"
    assert get_rules("megasena").contest_type(2900) == "regular"
    assert get_rules("lotofacil").enumerable and get_rules("diadesorte").enumerable
    assert not get_rules("megasena").enumerable


def test_probability_reports_every_modality():
    for slug in NEW:
        r = get_rules(slug)
        for n in {r.min_pick, r.max_pick}:
            rep = probability.multiple_bet_report(r, n)
            assert abs(sum(v["value"] for v in rep["hits_distribution"].values()) - 1) < 1e-12
    mega = probability.multiple_bet_report(get_rules("megasena"), 6)
    assert mega["jackpot"]["denominator"] == 50_063_860
    lm = probability.multiple_bet_report(get_rules("lotomania"), 50)
    p20 = comb(50, 20) / comb(100, 20)
    assert abs(lm["jackpot"]["value"] - p20) < 1e-15
    zero = next(t for t in lm["tiers"] if t["hits"] == 0)  # Lotomania premia 0 acertos
    assert abs(zero["probability"]["value"] - comb(50, 20) / comb(100, 20)) < 1e-15
    tm = probability.fixed_prize_expectation(get_rules("timemania"), 10)
    assert tm["available"] and tm["expected_fixed_prizes"] > 0


def test_analytic_distributions_match_enumeration():
    for f in F.FEATURES:
        a = F.theoretical_distribution(25, 15, f)
        b = F.analytic_distribution(25, 15, f)
        assert max(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)) < 1e-12, f
    for slug in ("megasena", "lotomania", "quina"):
        r = get_rules(slug)
        for f in F.FEATURES:
            assert abs(sum(F.theoretical_distribution(r.universe, r.drawn, f).values()) - 1) < 1e-9


def test_draw_features_equal_mask_features():
    d = _draws("lotofacil", 300, seed=3)
    m = F.draws_to_masks(d)
    for f in F.FEATURES:
        assert np.array_equal(F.feature_values(m, f, 25).astype(int), F.draw_feature_values(d, f, 25).astype(int)), f


# ---------------- ingestão ----------------

def test_parse_special_layouts():
    dupla = {"loteria": "duplasena", "concurso": 2900, "data": "01/12/2026",
             "dezenas": ["03", "13", "22", "25", "42", "47", "01", "06", "18", "30", "33", "49"],
             "premiacoes": [{"descricao": "6 acertos", "ganhadores": 0, "valorPremio": 0}] * 4 +
                           [{"descricao": "6 acertos", "ganhadores": 1, "valorPremio": 1e5}] * 4}
    d = P.parse_loteriascaixa(dupla, "duplasena")
    assert d.numbers == [3, 13, 22, 25, 42, 47] and d.extra["second_draw"] == [1, 6, 18, 30, 33, 49]
    assert d.prizes[0]["draw"] == 1 and d.prizes[-1]["draw"] == 2
    lm = P.parse_loteriascaixa({"loteria": "lotomania", "concurso": 2800, "data": "01/12/2026",
                                "dezenas": ["00", *[f"{x:02d}" for x in range(5, 100, 5)]]}, "lotomania")
    assert 100 in lm.numbers and 0 not in lm.numbers and len(lm.numbers) == 20
    tm = P.parse_loteriascaixa({"loteria": "timemania", "concurso": 2440, "data": "01/12/2026",
                                "dezenas": ["10", "21", "26", "30", "33", "51", "66"], "timeCoracao": "JUVENTUDE /RS",
                                "premiacoes": [{"descricao": "Time do Coração", "ganhadores": 9, "valorPremio": 8.5}]}, "timemania")
    assert tm.extra["team"] == "JUVENTUDE /RS" and tm.prizes[0]["special"] is True and tm.prizes[0]["hits"] is None
    ds = P.parse_loteriascaixa({"loteria": "diadesorte", "concurso": 1150, "data": "01/12/2026",
                                "dezenas": ["06", "08", "09", "11", "13", "15", "30"], "mesSorte": "Junho"}, "diadesorte")
    assert ds.extra["month"] == "Junho"
    with pytest.raises(P.ValidationError):
        P.parse_loteriascaixa({"loteria": "megasena", "concurso": 1, "dezenas": ["01"]}, "quina")


def test_history_import_megasena_bulk(db):
    rng = np.random.default_rng(1)
    items = [{"loteria": "megasena", "concurso": n, "data": "01/12/2026",
              "dezenas": [f"{x:02d}" for x in sorted(rng.choice(np.arange(1, 61), 6, replace=False))]} for n in range(1, 41)]

    def h(req):
        path = str(req.url).rstrip("/")
        if path.endswith("/latest"):
            return httpx.Response(200, json=items[-1])
        if path.endswith("/megasena"):
            return httpx.Response(200, json=items)
        n = int(path.split("/")[-1])
        return httpx.Response(200, json=items[n - 1])

    db.execute(delete(Draw).where(Draw.lottery == "megasena"))
    db.commit()
    p = P.IndependentApiProvider("megasena", client=httpx.Client(transport=httpx.MockTransport(h)), sleep=lambda s: None)
    job = independent.run_history_import(db, "megasena", provider=p)
    assert job.status == "completed" and job.report["complete"] and job.inserted == 40
    assert db.scalar(select(Draw).where(Draw.lottery == "megasena", Draw.contest == 40)).numbers == \
        [int(x) for x in items[-1]["dezenas"]]
    db.execute(delete(Draw).where(Draw.lottery == "megasena"))
    db.commit()


def test_worker_covers_all_modalities(monkeypatch):
    monkeypatch.delenv("WORKER_LOTTERIES", raising=False)
    assert set(worker.lotteries()) == {*NEW, "lotofacil"}
    monkeypatch.setenv("WORKER_LOTTERIES", "megasena,inexistente")
    assert worker.lotteries() == ["megasena"]


# ---------------- motores ----------------

def test_generator_and_simulator_non_enumerable():
    for slug in ("megasena", "lotomania", "timemania", "quina"):
        r = get_rules(slug)
        g = generator.generate(r, "random", 5, seed=1)
        assert len(g["games"]) == 5 and all(len(set(t)) == r.ticket_size for t in g["games"]) and g["exact"] is None
        c = generator.generate(r, "configurable", 3, filters=generator.Filters(odd=(r.ticket_size // 2 - 1, r.ticket_size // 2 + 1)), seed=2)
        assert c["filtered_fraction_estimated"] and 0 < c["filtered_fraction"] < 1
        s = montecarlo.simulate(r, g["games"], 3000, seed=0)
        assert s["simulated"] and 0 <= s["p_any_prize"]["estimate"] <= 1
    o = generator.generate(get_rules("megasena"), "optimized", 4, seed=3, time_limit_s=3)
    assert len(o["games"]) == 4 and o["diversity"]["max_overlap"] < 6
    with pytest.raises(probability.ModalityLimited):
        probability.portfolio_exact(get_rules("megasena"), [[1, 2, 3, 4, 5, 6]])


def test_conference_duplasena_second_draw_and_lotomania(seeded):
    db = seeded
    d = db.scalar(select(Draw).where(Draw.lottery == "duplasena", Draw.contest == 1))
    d.extra = {"second_draw": [1, 2, 3, 4, 5, 6]}
    lm = db.scalar(select(Draw).where(Draw.lottery == "lotomania", Draw.contest == 1))
    from tests.test_phase10 import mkuser

    u = mkuser(db, "multi@test.dev")
    g1 = UserGame(owner_id=u.id, lottery="duplasena", reference_contest=1, numbers=[1, 2, 3, 4, 5, 6],
                  record_type="aposta_informada", method="manual", numbers_hash="dupla1")
    outside = [n for n in range(1, 101) if n not in lm.numbers][:50]
    g2 = UserGame(owner_id=u.id, lottery="lotomania", reference_contest=1, numbers=outside,
                  record_type="aposta_informada", method="manual", numbers_hash="lm1")
    db.add_all([g1, g2])
    db.commit()
    c1 = conference.check_game(db, g1, d)
    assert c1.estimate["second_draw"]["hits"] == 6
    c2 = conference.check_game(db, g2, lm)
    assert c2.hits == 0 and c2.combos_by_tier["0"] == 1  # Lotomania: 0 acertos é faixa premiada
    db.commit()


# ---------------- API ----------------

def test_api_all_modalities(client, seeded):
    lots = {x["slug"]: x for x in client.get("/api/lotteries").json()}
    assert lots["megasena"]["validated"] and lots["megasena"]["universe"] == 60 and lots["lotomania"]["ticket_size"] == 50
    for slug in NEW:
        ov = client.get(f"/api/stats/{slug}/overview")
        assert ov.status_code == 200, (slug, ov.text)
        for a in ("frequency", "gaps", "repeats", "pairs", "uniformity", "runs", "windows", "anomalies"):
            r = client.get(f"/api/stats/{slug}/{a}?last=100")
            assert r.status_code == 200, (slug, a, r.text)
        assert client.get(f"/api/stats/{slug}/feature/sum").status_code == 200
        t = client.get(f"/api/probability/{slug}/table").json()
        assert t["bets"][0]["cost"] == str(get_rules(slug).current_price().price_per_combination)
        assert client.get(f"/api/results/{slug}/latest").json()["contest"] == 120
        g = client.post("/api/generator", json={"lottery": slug, "mode": "random", "games": 3, "seed": 1})
        assert g.status_code == 200, (slug, g.text)
        s = client.post("/api/simulator", json={"lottery": slug, "games": g.json()["games"], "simulations": 1000})
        assert s.status_code == 200, (slug, s.text)
    lim = client.post("/api/probability/portfolio", json={"lottery": "megasena", "games": [[1, 2, 3, 4, 5, 6]]})
    assert lim.status_code == 409 and lim.json()["detail"]["code"] == "modality_limited"
    assert client.get("/api/science/megasena/overview").status_code == 409
