"""Fase 11 — LOTO SCIENCE ENGINE.

Todos os concursos usados aqui são SINTÉTICOS (fixtures de teste) e ficam numa modalidade
de teste isolada; nada é gravado na modalidade de produção.
"""
import subprocess
import sys
from dataclasses import replace
from math import comb

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app.engine.probability import universe_masks
from app.engine.stats import benjamini_hochberg, bonferroni
from app.lotteries import registry as lreg
from app.models import Draw, ScienceCache, ScienceExperiment, ScienceHypothesis, ScienceTask
from app.science import arena, dna, evidence, hypotheses, patterns, randomness, registry, reports, service, theory
from app.science.common import Dataset, data_version, indicator, load, synthetic

LOT = "lotofacil-sci"
pytestmark = pytest.mark.usefixtures("migrated")
RULES = replace(lreg.LOTOFACIL, slug=LOT)


@pytest.fixture(autouse=True)
def test_lottery(monkeypatch):
    monkeypatch.setitem(lreg.REGISTRY, LOT, RULES)


def _wipe(db):
    db.rollback()
    db.execute(text("ALTER TABLE science_experiments DISABLE TRIGGER science_experiments_immutable"))
    db.execute(text("ALTER TABLE science_hypotheses DISABLE TRIGGER science_hypotheses_nodelete"))
    db.execute(delete(ScienceExperiment).where(ScienceExperiment.lottery == LOT))
    db.execute(delete(ScienceHypothesis).where(ScienceHypothesis.lottery == LOT))
    db.execute(text("ALTER TABLE science_experiments ENABLE TRIGGER science_experiments_immutable"))
    db.execute(text("ALTER TABLE science_hypotheses ENABLE TRIGGER science_hypotheses_nodelete"))
    db.execute(delete(ScienceTask))  # a fila é global: tarefas de outros testes não podem furar a prioridade
    db.execute(delete(ScienceCache).where(ScienceCache.lottery == LOT))
    db.execute(delete(Draw).where(Draw.lottery == LOT))
    db.commit()


@pytest.fixture
def clean(db):
    _wipe(db)
    yield db
    _wipe(db)


def seed(db, draws: np.ndarray, status="independente"):
    for i, row in enumerate(draws, start=1):
        db.add(Draw(lottery=LOT, contest=i, draw_date=None, numbers=sorted(int(x) for x in row), source="independente:teste",
                    validation_status=status))
    db.commit()


def syn(T, s=1):
    return synthetic(RULES, T, s)


# ---------------- distribuições teóricas ----------------

def test_closed_forms_match_full_enumeration():
    ms = universe_masks(25, 15)
    for f in ("min", "max", "median", "amplitude"):
        v = theory.feature_values(ms, f)
        emp = np.bincount(v - v.min()) / len(ms)
        cf = theory.closed_form(f)
        assert max(abs(emp[k - v.min()] - p) for k, p in cf.items()) < 1e-12
    m, var = theory.moments(theory.distribution("sum"))
    assert abs(m - 195) < 1e-9 and abs(var - 325) < 1e-9  # Var = D(N−D)(N+1)/12
    for f in theory.DNA_FEATURES:
        assert abs(sum(theory.distribution(f).values()) - 1) < 1e-9


def test_pair_and_triple_probabilities_without_replacement():
    ms = universe_masks(25, 15)
    both = np.bitwise_count(ms & np.uint32(0b11)) == 2
    assert abs(both.mean() - theory.pair_prob()) < 1e-12 and abs(theory.pair_prob() - 0.35) < 1e-12
    trio = np.bitwise_count(ms & np.uint32(0b111)) == 3
    assert abs(trio.mean() - theory.triple_prob()) < 1e-12
    assert abs(sum(k * p for k, p in theory.repeats_distribution().items()) - 9) < 1e-12


# ---------------- DNA ----------------

def test_dna_profile_of_known_combination_and_no_leakage():
    d = np.array([list(range(1, 16)), [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 2, 4], list(range(11, 26))])
    ds = Dataset(RULES, np.sort(d, axis=1).astype(np.int16), np.array([1, 2, 3]), [None] * 3, [None] * 3, ["simulado"] * 3)
    p = dna.contest_dna(ds, 1)
    D = p["descriptive"]
    assert D["sum"] == 120 and D["odd"] == 8 and D["max_consecutive"] == 15 and D["amplitude"] == 14 and D["rows"] == [5, 5, 5, 0, 0]
    assert abs(p["theoretical"]["sum"]["percentile"] - 1 / comb(25, 15)) < 1e-15  # soma mínima: uma única combinação
    assert "1 em 3.268.760" in p["disclaimer"]
    p3 = dna.contest_dna(ds, 3)
    assert p3["repeats_previous"]["count"] == len(set(range(11, 26)) & set(d[1]))
    before = p3["historical_frequency_before"]["per_number"]
    d2 = d.copy()
    d2[2] = list(range(1, 16))  # altera o próprio concurso: a frequência ANTERIOR não pode mudar para as dezenas comuns
    ds2 = Dataset(RULES, np.sort(d2, axis=1).astype(np.int16), np.array([1, 2, 3]), [None] * 3, [None] * 3, ["simulado"] * 3)
    after = dna.contest_dna(ds2, 3)["historical_frequency_before"]["per_number"]
    assert all(before[k] == after[k] for k in set(before) & set(after))


def test_dna_period_has_no_redundant_tests_and_bh():
    r = dna.period_vs_theory(syn(400))
    feats = {x["feature"] for x in r["features"]}
    assert "col_5" not in feats and "even_count" not in feats and "mult5_count" in feats
    assert all(x["p_bh"] >= x["p_value"] - 1e-12 for x in r["features"])


# ---------------- coocorrência e padrões ----------------

def test_cooccurrence_matrix_properties_and_planted_pair():
    ds = syn(1500, 3)
    r = patterns.cooccurrence(ds)
    C = np.array(r["matrix_counts"])
    X = indicator(ds.draws, 25)
    assert (C == C.T).all() and (np.diag(C) == X.sum(0)).all()
    assert ((C.sum(1) - np.diag(C)) == 14 * X.sum(0)).all()  # cada aparição coocorre com 14 outras dezenas
    assert abs(r["expected_per_pair"] - 1500 * 0.35) < 1e-9
    planted = ds.draws.copy()
    for row in planted:  # força 1 e 2 juntos em todos os concursos
        s = set(row.tolist()) | {1, 2}
        while len(s) > 15:
            s.discard(max(s - {1, 2}))
        row[:] = sorted(s)
    r2 = patterns.cooccurrence(Dataset(RULES, planted, ds.contests, ds.dates, ds.orders, ds.statuses))
    top = r2["pairs"][0]
    assert (top["a"], top["b"]) == (1, 2) and top["significant_bh"]


def test_independence_tests_detect_planted_dependence_but_not_noise():
    rng = np.random.default_rng(5)
    T = 1500
    rows, prev = [], set(rng.choice(np.arange(1, 26), 15, replace=False).tolist())
    for _ in range(T):  # dezena 1 "persiste" com probabilidade 0,95
        s = set(rng.choice(np.arange(2, 26), 14, replace=False).tolist())
        if 1 in prev and rng.random() < 0.95 or 1 not in prev and rng.random() < 0.3:
            s.add(1)
        else:
            s.add(int(rng.choice(sorted(set(range(2, 26)) - s))))
        rows.append(sorted(s))
        prev = set(s)
    ds = Dataset(RULES, np.array(rows, dtype=np.int16), np.arange(1, T + 1), [None] * T, [None] * T, ["simulado"] * T)
    pe = patterns.persistence(ds)
    assert next(x for x in pe["numbers"] if x["number"] == 1)["significant_bh"]
    assert patterns.persistence(syn(1500, 9))["significant_bh"] == 0
    ac = patterns.autocorrelation(syn(1500, 10))
    assert not any(v["significant_bh"] for v in ac["series"].values())


def test_multiple_testing_corrections_known_values():
    p = np.array([0.01, 0.04, 0.03, 0.005])
    assert np.allclose(benjamini_hochberg(p), [0.02, 0.04, 0.04, 0.02])
    assert np.allclose(bonferroni(p), [0.04, 0.16, 0.12, 0.02])
    assert np.allclose(arena._holm([0.01, 0.04, 0.03, 0.005]), [0.03, 0.06, 0.06, 0.02])


# ---------------- Evidence Score ----------------

def test_evidence_weights_public_and_classes():
    c = evidence.criteria()
    assert sum(x["weight"] for x in c["criteria"]) == 100 and len(c["criteria"]) == 9
    assert "não é probabilidade" in c["disclaimer"].lower() or "não é probabilidade de acerto" in c["disclaimer"]
    base = dict(n=1000, min_n=100, preregistered=True)
    assert evidence.classify(**{**base, "n": 50}, significant=True, direction=1, confirmation=None) == "insuficiente"
    assert evidence.classify(**base, significant=True, direction=1, confirmation=None) == "exploratoria"
    assert evidence.classify(**base, significant=False, direction=1, confirmation=None) == "inconclusiva"
    assert evidence.classify(**base, significant=True, direction=1,
                             confirmation={"evaluated": True, "significant": True, "direction": 1}) == "replicada"
    assert evidence.classify(**base, significant=True, direction=1,
                             confirmation={"evaluated": True, "significant": True, "direction": -1}) == "contraditoria"
    assert evidence.classify(**{**base, "preregistered": False}, significant=True, direction=1,
                             confirmation={"evaluated": True, "significant": True, "direction": 1}) == "exploratoria"
    s = evidence.score(n=3000, data_quality=1, stage="pre_registrada", corrected=True, n_tests=3, reproducible=True,
                       block_effects=[0.1, 0.1, 0.1, 0.1], effect=0.1, effect_std=0.5, confirmed=True, calibrated=True, adjusted_p=0.001)
    assert s["score"] == 100 and "%" not in s["disclaimer"]
    weak = evidence.score(n=150, data_quality=0.6, stage="exploratoria", corrected=False, n_tests=5, reproducible=True,
                          block_effects=None, effect=None, effect_std=0.01, confirmed=None, calibrated=False, adjusted_p=None)
    assert weak["score"] < 40


# ---------------- calibração (falsos positivos) ----------------

def test_hypothesis_tests_are_calibrated_on_uniform_data(clean):
    service.run_calibration(clean, LOT, reps=150, T=300)
    c = service.cached(clean, "calibration", LOT)["payload"]
    assert c["protocol"]["version"] == 2 and c["approved"] is True, c["rows"]
    nf = next(r for r in c["rows"] if r["template"] == "number_frequency")
    assert abs(nf["exact_theoretical_rate"] - 0.05) < 0.01


def test_randomness_battery_false_positive_rate_and_no_fraud_language():
    r = randomness.monitor(syn(600, 21), reps=40, seed=7)
    assert r["battery_false_positive_rate"] <= 0.15
    assert "não demonstram manipulação ou fraude" in r["interpretation"]
    assert all(t["status"] in ("compatível com o modelo nulo", "sinal que exige investigação adicional") for t in r["tests"])


# ---------------- vazamento temporal e reprodutibilidade ----------------

def test_arena_has_no_temporal_leakage():
    Y = indicator(syn(400, 4).draws, 25).astype(np.int8)
    Y2 = Y.copy()
    Y2[300:] = 1 - Y2[300:]  # altera todo o futuro
    for fn in (arena.m_frequency, arena.m_window, arena.m_markov):
        assert np.allclose(fn(Y[:300]), fn(Y2[:300]))
    m1 = arena.LogisticModel(iters=50).fit(Y[:300], stride=5)
    m2 = arena.LogisticModel(iters=50).fit(Y2[:300], stride=5)
    assert np.allclose(m1.predict(Y[:300]), m2.predict(Y2[:300]))
    p = arena.m_frequency(Y[:300])
    assert abs(p.sum() - 15) < 1e-6 and (p > 0).all() and (p < 1).all()


def test_arena_reproducible_and_no_false_superiority():
    ds = syn(700, 31)
    a = arena.walk_forward(ds, start=300, reps=300, models=["uniforme", "teorico", "frequencia", "markov"])
    b = arena.walk_forward(ds, start=300, reps=300, models=["uniforme", "teorico", "frequencia", "markov"])
    from app.science.common import sha

    assert sha(a) == sha(b)
    assert a["sanity_check"]["teorico_equals_uniforme"] is True
    assert all("sem evidência" in m["verdict"] or m["model"] == "uniforme" for m in a["models"])
    assert a["protocol"]["test_contests"][0] > a["protocol"]["validation_contests"][1]


def test_experiment_registry_is_append_only_and_verifiable(clean):
    seed(clean, syn(300, 2).draws)
    service.run_patterns(clean, LOT)
    v = registry.verify(clean)
    assert v["valid"] and v["count"] >= 4
    eid = clean.scalar(select(ScienceExperiment.id).where(ScienceExperiment.lottery == LOT).limit(1))
    with pytest.raises(Exception):
        clean.execute(text("UPDATE science_experiments SET outcome='rejeita_h0' WHERE id=:i"), {"i": eid})
        clean.commit()
    clean.rollback()
    with pytest.raises(Exception):
        clean.execute(text("DELETE FROM science_experiments WHERE id=:i"), {"i": eid})
        clean.commit()
    clean.rollback()


# ---------------- hipóteses ----------------

def test_hypothesis_rules_disjoint_prospective_and_frozen(clean):
    seed(clean, syn(600, 6).draws)
    with pytest.raises(ValueError):
        hypotheses.create(clean, owner_id=None, lottery=LOT, title="x" * 5, statement="y" * 12, template="number_frequency",
                          params={"number": 3}, kind="pre_registrada", discovery_to=400, confirmation_from=300)
    h = hypotheses.create(clean, owner_id=None, lottery=LOT, title="Dezena 3", statement="A dezena 3 difere de 0,6.",
                          template="number_frequency", params={"number": 3}, kind="pre_registrada", discovery_to=600,
                          prospective=True, confirmation_min_draws=50)
    assert h.confirmation_from == 601
    out = hypotheses.evaluate(clean, h, reps=30)
    assert out["confirmation"] is None and "aguardando dados" in out["confirmation_status"]
    assert out["discovery"]["result"]["synthetic"]["reps"] == 30
    with pytest.raises(Exception):
        clean.execute(text("UPDATE science_hypotheses SET params='{\"number\": 4}' WHERE id=:i"), {"i": h.id})
        clean.commit()
    clean.rollback()
    # chegam concursos posteriores ao registro -> confirmação prospectiva
    extra = syn(60, 77).draws
    for i, row in enumerate(extra, start=601):
        clean.add(Draw(lottery=LOT, contest=i, numbers=sorted(int(x) for x in row), source="independente:teste",
                       validation_status="independente"))
    clean.commit()
    h = clean.get(ScienceHypothesis, h.id)
    out2 = hypotheses.evaluate(clean, h, reps=30)
    assert out2["confirmation"]["stage"] == "confirmacao" and out2["confirmation"]["sample"]["n"] == 60
    assert out2["discovery"]["id"] == out["discovery"]["id"]  # descoberta não é reexecutada
    n_exp = clean.scalar(select(text("count(*)")).select_from(ScienceExperiment).where(ScienceExperiment.hypothesis_id == h.id))
    hypotheses.evaluate(clean, clean.get(ScienceHypothesis, h.id), reps=30)
    assert clean.scalar(select(text("count(*)")).select_from(ScienceExperiment).where(ScienceExperiment.hypothesis_id == h.id)) == n_exp


def test_negative_results_are_recorded_and_family_correction_grows(clean):
    seed(clean, syn(500, 8).draws)
    ids = []
    for num in (2, 9, 14):
        h = hypotheses.create(clean, owner_id=None, lottery=LOT, title=f"Dezena {num}", statement=f"Dezena {num} difere de 0,6.",
                              template="number_frequency", params={"number": num}, kind="exploratoria")
        ids.append(hypotheses.evaluate(clean, h, reps=20)["discovery"])
    assert [d["correction"]["family_size"] for d in ids] == [1, 2, 3]
    assert any(d["outcome"] == "nao_rejeita_h0" for d in ids)  # negativos ficam no registro


# ---------------- worker científico e recursos ----------------

def test_queue_dedup_priority_execution_and_recovery(clean):
    seed(clean, syn(500, 12).draws)
    t1 = service.enqueue(clean, "arena", LOT, {}, dedup_key=f"a:{LOT}")
    assert service.enqueue(clean, "arena", LOT, {}, dedup_key=f"a:{LOT}") is None  # deduplicação de tarefa ativa
    t2 = service.enqueue(clean, "dna_period", LOT, {}, dedup_key=f"d:{LOT}")
    got = service.claim(clean)
    assert got.id == t2.id  # prioridade menor primeiro
    service.execute(clean, got)
    assert got.status == "done" and got.duration_ms is not None and got.peak_rss_mb > 0
    clean.execute(text("UPDATE science_tasks SET status='running', heartbeat_at=now() - interval '1 hour', attempts=1 WHERE id=:i"),
                  {"i": t1.id})
    clean.commit()
    assert service.recover_stale(clean, minutes=10) >= 1
    clean.refresh(t1)
    assert t1.status == "queued"
    bad = service.enqueue(clean, "hypothesis_eval", LOT, {"hypothesis_id": "inexistente"}, dedup_key=f"h:{LOT}")
    service.execute(clean, service.claim(clean) if False else clean.get(ScienceTask, bad.id))
    clean.refresh(bad)
    assert bad.status == "failed" and "inexistente" in bad.error


def test_randomness_task_resumes_from_checkpoint(clean, monkeypatch):
    seed(clean, syn(400, 14).draws)
    monkeypatch.setitem(service.TASK_LIMITS, "randomness", {"max_seconds": 0.0001, "reps": 20})
    t = service.enqueue(clean, "randomness", LOT, {}, dedup_key=f"r:{LOT}")
    t = service.claim(clean)
    service.execute(clean, t)
    clean.refresh(t)
    assert t.status == "queued" and "TimeoutError" in t.error  # interrompida, volta para a fila
    monkeypatch.setitem(service.TASK_LIMITS, "randomness", {"max_seconds": 600, "reps": 20})
    t = service.claim(clean)
    service.execute(clean, t)
    assert t.status == "done" and service.cached(clean, "randomness", LOT)["payload"]["reps"] == 20


def test_worker_process_limits_applied_in_subprocess():
    code = ("import resource; from app.science.worker import apply_limits; o=apply_limits(); "
            "s,h=resource.getrlimit(resource.RLIMIT_AS); print(s, o['max_memory_mb'])")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                         env={**__import__("os").environ, "SCIENCE_MAX_MEMORY_MB": "900"}).stdout.split()
    assert int(out[0]) == 900 * 1024 * 1024 and out[1] == "900"


def test_api_light_computation_is_concurrency_limited(client, clean, monkeypatch):
    from app.api import science_routes as R

    seed(clean, syn(200, 15).draws)
    import threading

    monkeypatch.setattr(R, "_sem", threading.BoundedSemaphore(1))
    R._sem.acquire()
    try:
        assert TestClient(client.app).get(f"/api/science/{LOT}/dna/5").status_code == 429
    finally:
        R._sem.release()
    assert TestClient(client.app).get(f"/api/science/{LOT}/dna/5").status_code == 200


def test_new_draws_enqueue_science_refresh(clean):
    from app.ops import pipeline

    seed(clean, syn(50, 16).draws)
    pipeline.after_ingest(clean, LOT, {"inserted": [50]}, notify_users=False)
    assert clean.scalar(select(ScienceTask).where(ScienceTask.lottery == LOT, ScienceTask.kind == "refresh")) is not None


# ---------------- relatórios ----------------

def test_reports_pdf_csv_and_source_separation(client, clean):
    seed(clean, syn(300, 17).draws)
    h = hypotheses.create(clean, owner_id=None, lottery=LOT, title="Soma média", statement="A soma média difere de 195.",
                          template="feature_mean", params={"feature": "sum"}, kind="exploratoria", is_public=True)
    e = hypotheses.evaluate(clean, h, reps=20)["discovery"]
    rep = reports.from_experiment(e)
    for k in ("objective", "methodology", "sources", "results_table", "limitations", "conclusions", "algorithm_version", "executed_at"):
        assert rep.get(k) not in (None, "", []), k
    assert any("fonte independente" in s for s in rep["sources"])
    sim = reports.from_experiment({**e, "sample": {"provenance": {"simulated": True}}})
    assert "SIMULADOS" in sim["sources"][0]
    c = TestClient(client.app)
    pdf = c.get(f"/api/science/reports/experiment/{e['id']}.pdf")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
    csv_ = c.get(f"/api/science/reports/experiment/{e['id']}.csv")
    assert csv_.status_code == 200 and "metodologia" not in csv_.text[:3] and "limitacoes" in csv_.text
    assert c.get(f"/api/science/reports/experiment/{e['id']}.docx").status_code == 404


# ---------------- isolamento de usuários e API ----------------

def test_user_isolation_for_hypotheses_and_experiments(client, clean, monkeypatch):
    from tests.test_api import _user

    seed(clean, syn(400, 18).draws)
    a, b = _user(client, "sci-a@test.dev"), _user(client, "sci-b@test.dev")
    body = {"lottery": LOT, "title": "Dezena 5 privada", "statement": "A dezena 5 difere de 0,6.", "template": "number_frequency",
            "params": {"number": 5}, "kind": "exploratoria"}
    r = a.post("/api/science/hypotheses", json=body)
    assert r.status_code == 201, r.text
    hid = r.json()["hypothesis"]["id"]
    service.process_all(clean)
    assert a.get(f"/api/science/hypotheses/{hid}").json()["experiments"]
    assert b.get(f"/api/science/hypotheses/{hid}").status_code == 404
    assert b.post(f"/api/science/hypotheses/{hid}/evaluate", json={}).status_code == 404
    eid = a.get(f"/api/science/hypotheses/{hid}").json()["experiments"][0]["id"]
    assert b.get(f"/api/science/experiments/{eid}").status_code == 404
    assert b.get(f"/api/science/reports/experiment/{eid}.pdf").status_code == 404
    assert eid not in [x["id"] for x in b.get("/api/science/experiments/list", params={"lottery": LOT}).json()["items"]]
    assert eid in [x["id"] for x in a.get("/api/science/experiments/list", params={"lottery": LOT}).json()["items"]]
    assert TestClient(client.app).post("/api/science/hypotheses", json=body).status_code == 401
    bad = {**body, "kind": "pre_registrada", "discovery_to": 300, "confirmation_from": 200}
    assert a.post("/api/science/hypotheses", json=bad).status_code == 422
    assert b.post(f"/api/science/admin/{LOT}/run/arena", json={}).status_code == 403


def test_api_overview_cache_flow_and_methodology(client, clean, db):
    from tests.test_api import _login_admin

    seed(clean, syn(400, 19).draws)
    c = TestClient(client.app)
    assert c.get(f"/api/science/{LOT}/randomness").json()["status"] == "pendente"
    adm = _login_admin(client, db)
    assert adm.post(f"/api/science/admin/{LOT}/run/dna_period", json={}).json()["queued"] is True
    service.process_all(clean)
    dp = c.get(f"/api/science/{LOT}/dna-period").json()
    assert dp["status"] == "atual" and dp["payload"]["full"]["features"]
    sub = c.get(f"/api/science/{LOT}/patterns/cooccurrence", params={"from_contest": 1, "to_contest": 200}).json()
    assert sub["status"] == "sob demanda" and len(sub["payload"]["matrix_z"]) == 25
    ov = c.get(f"/api/science/{LOT}/overview").json()
    assert ov["draws"] == 400 and ov["provenance"]["by_status"] == {"independente": 400} and ov["caches"]["dna_period"]["status"] == "atual"
    m = c.get("/api/science/methodology").json()
    assert m["formulas"]["P(par)"].startswith("15·14") and "fraude" in " ".join(m["principles"])
    assert c.get(f"/api/science/{LOT}/dna/compare", params={"a": 1, "b": 2}).json()["common_expected"] == 9.0
    assert c.get("/api/science/experiments/verify").json()["valid"] is True
