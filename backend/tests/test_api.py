"""Testes de integração da API. Sorteios aqui são SIMULADOS (fixtures de teste)."""
from datetime import date, timedelta

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.engine.stats import simulate_draws
from app.lotteries.registry import LOTOFACIL
from app.security import hash_password

pytestmark = pytest.mark.usefixtures("migrated")

N_FIXTURE = 320


def _fixture_csv(n=N_FIXTURE, start=1):
    d = simulate_draws(LOTOFACIL, n, np.random.default_rng(2024))
    base = date(2015, 1, 1)
    lines = ["concurso;data;dezenas"]
    for i, row in enumerate(d):
        lines.append(f"{start + i};{(base + timedelta(days=i)).strftime('%d/%m/%Y')};{' '.join(f'{x:02d}' for x in row)}")
    return "\n".join(lines), d


def _login_admin(client, db):
    from app.models import User

    if not db.query(User).filter_by(email="admin@test.dev").first():
        db.add(User(email="admin@test.dev", password_hash=hash_password("admin-password-123"), role="admin"))
        db.commit()
    c = TestClient(client.app)
    assert c.post("/api/auth/login", json={"email": "admin@test.dev", "password": "admin-password-123"}).status_code == 200
    return c


def _user(client, email):
    c = TestClient(client.app)
    r = c.post("/api/auth/register", json={"email": email, "password": "senha-forte-123"})
    assert r.status_code in (201, 409)
    if r.status_code == 409:
        c.post("/api/auth/login", json={"email": email, "password": "senha-forte-123"})
    return c


# ---------- ordem: base vazia primeiro ----------

def test_01_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ai_configured"] is False


def test_02_empty_database_never_invents(client):
    r = client.get("/api/stats/lotofacil/overview")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "insufficient_data"
    assert client.get("/api/integrity/lotofacil").json()["status"] == "empty"


def test_03_pending_lottery_blocked(client):
    assert client.get("/api/probability/supersete/bet?picked=7").status_code == 409
    assert client.get("/api/probability/megasena/bet?picked=6").status_code == 200


def test_04_auth_required(client):
    assert client.post("/api/hypotheses", json={"type": "number_frequency", "number": 1}).status_code == 401
    u = _user(client, "comum@test.dev")
    assert u.post("/api/ingestion/lotofacil/sync").status_code == 403


def test_05_source_unavailable_is_logged(client, db, monkeypatch):
    from app.ingestion import independent

    def boom(request):
        raise httpx.ConnectError("sem rota")

    monkeypatch.setattr(independent, "independent_provider", lambda lot, **kw: _mock_client(lot, boom))
    a = _login_admin(client, db)
    r = a.post("/api/ingestion/lotofacil/sync").json()
    assert r["import"]["status"] == "failed"
    assert r["import"]["message"]
    assert client.get("/api/integrity/lotofacil").json()["total_draws"] == 0


from app.ingestion.providers import IndependentApiProvider as _RealSource  # noqa: E402


def _mock_client(lot, handler):
    c = _RealSource(lot, client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda s: None)
    return c


def _ind(n, date, nums, lot="lotofacil"):
    return {"loteria": lot, "concurso": n, "data": date, "dezenas": [f"{x:02d}" for x in nums]}


def test_06_csv_strict_rejects_invalid(client, db):
    a = _login_admin(client, db)
    bad = "concurso;data;dezenas\n1;01/01/2015;01 02 03\n"
    r = a.post("/api/ingestion/lotofacil/csv", files={"file": ("x.csv", bad, "text/csv")}).json()
    assert r["import"]["status"] == "failed" and r["import"]["rejected"] == 1


def test_07_csv_import_and_duplicates(client, db):
    a = _login_admin(client, db)
    csv, _ = _fixture_csv()
    r = a.post("/api/ingestion/lotofacil/csv", files={"file": ("hist.csv", csv, "text/csv")}).json()
    assert r["import"]["inserted"] == N_FIXTURE
    r2 = a.post("/api/ingestion/lotofacil/csv", files={"file": ("hist.csv", csv, "text/csv")}).json()
    assert r2["import"]["inserted"] == 0 and r2["import"]["duplicates"] == N_FIXTURE
    integ = client.get("/api/integrity/lotofacil").json()
    assert integ["total_draws"] == N_FIXTURE and integ["missing_count"] == 0 and integ["status"] == "ok"


def test_08_source_sync_and_conflict(client, db, monkeypatch):
    from app.ingestion import independent

    nxt = N_FIXTURE + 1
    latest = _ind(nxt, "01/06/2016", range(1, 16))

    def ok(request):
        return httpx.Response(200, json=latest)

    monkeypatch.setattr(independent, "independent_provider", lambda lot, **kw: _mock_client(lot, ok))
    a = _login_admin(client, db)
    r = a.post("/api/ingestion/lotofacil/sync").json()
    assert r["import"]["status"] == "success" and r["import"]["inserted"] == 1

    # Fonte devolve dezenas diferentes para o mesmo concurso -> conflito, sem sobrescrever
    latest["dezenas"] = [f"{x:02d}" for x in range(11, 26)]
    r = a.post("/api/ingestion/lotofacil/sync").json()
    assert r["import"]["conflicts"] == 1
    d = client.get("/api/draws/lotofacil?limit=1").json()["items"][0]
    assert d["numbers"] == list(range(1, 16))
    revs = a.get("/api/ingestion/lotofacil/revisions").json()
    assert revs[0]["status"] == "pending"
    assert a.post(f"/api/ingestion/revisions/{revs[0]['id']}/reject").json()["status"] == "rejected"


def test_09_stats_endpoints(client):
    ov = client.get("/api/stats/lotofacil/overview").json()
    # CSV manual não é fonte oficial: a visão geral não pode rotular a base como "dados oficiais"
    assert ov["official_data"] is False and ov["draws"] == N_FIXTURE + 1
    assert ov["data_status"]["aguardando_validacao"]["count"] == N_FIXTURE and ov["data_status"]["independente"]["count"] == 1
    for a in ("frequency", "gaps", "repeats", "uniformity", "runs", "windows", "anomalies"):
        r = client.get(f"/api/stats/lotofacil/{a}?last=100")
        assert r.status_code == 200, a
        assert {"method", "formula", "sample", "period", "result", "limitations", "interpretation"} <= r.json().keys()
    assert client.get("/api/stats/lotofacil/frequency?last=7").status_code == 422
    assert client.get("/api/stats/lotofacil/feature/sum").status_code == 200


def test_10_probability_and_generator(client):
    t = client.get("/api/probability/lotofacil/table").json()
    assert t["total_combinations"] == 3268760 and t["bets"][0]["cost"] == "3.50"
    b = client.get("/api/probability/lotofacil/bet?picked=16").json()
    assert b["jackpot"]["numerator"] * 3268760 == 16 * b["jackpot"]["denominator"]
    g = client.post("/api/generator", json={"mode": "configurable", "games": 5, "seed": 1, "filters": {"odd": [7, 8]}}).json()
    assert len(g["games"]) == 5 and g["exact"]["tickets"] == 5
    assert client.post("/api/generator", json={"mode": "random", "games": 0}).status_code == 422
    s = client.post("/api/simulator", json={"games": g["games"], "simulations": 5000}).json()
    assert s["simulated"] is True


def test_11_hypothesis_and_backtest(client):
    u = _user(client, "pesquisador@test.dev")
    h = u.post("/api/hypotheses", json={"type": "feature_distribution", "feature": "odd_count", "null_reps": 20}).json()
    assert h["classification"] in ("no_evidence", "exploratory", "inconclusive", "confirmed")
    bt = u.post("/api/backtest", json={"strategy": "hot", "games": 3, "train_size": 280, "baseline_reps": 3, "max_steps": 20}).json()
    assert bt["test_period"]["steps"] == 20 and "baseline_random" in bt["metrics"]


def test_12_audit_immutable_and_segregated(client, db):
    a = _user(client, "a@test.dev")
    b = _user(client, "b@test.dev")
    games = [list(range(1, 16)), list(range(5, 20))]
    r = a.post("/api/audit/records", json={"algorithm": "teste", "games": games, "parameters": {"x": 1}})
    assert r.status_code == 201
    rec = r.json()
    assert rec["reference_contest"] == N_FIXTURE + 2
    # não pode registrar para concurso já sorteado
    assert a.post("/api/audit/records", json={"algorithm": "x", "games": games, "reference_contest": 5}).status_code == 422
    # segregação
    assert b.get(f"/api/audit/records/{rec['id']}").status_code == 404
    assert all(x["id"] != rec["id"] for x in b.get("/api/audit/records").json())
    # banco recusa alteração
    with pytest.raises(Exception):
        with db.bind.begin() as c:
            c.execute(text("UPDATE strategy_records SET games = '[]' WHERE id = :i"), {"i": rec["id"]})
    assert client.get("/api/audit/verify").json()["valid"] is True
    # público
    pub = a.post("/api/audit/records", json={"algorithm": "publico", "games": games, "is_public": True}).json()
    assert any(x["id"] == pub["id"] for x in client.get("/api/audit/public").json())


def test_13_outcome_recorded_after_draw(client, db, monkeypatch):
    from app.ingestion import independent

    latest = _ind(N_FIXTURE + 2, "03/06/2016", range(1, 16))
    monkeypatch.setattr(independent, "independent_provider", lambda lot, **kw: _mock_client(lot, lambda req: httpx.Response(200, json=latest)))
    adm = _login_admin(client, db)
    r = adm.post("/api/ingestion/lotofacil/sync").json()
    assert r["audit_outcomes_recorded"] >= 2
    pub = client.get("/api/audit/public").json()[0]
    assert pub["outcome"]["summary"]["best"] == 15
    assert client.get("/api/audit/verify").json()["valid"] is True


def test_14_tampering_detected(client, db):
    """Simula um invasor com acesso ao banco desativando os gatilhos."""
    with db.bind.begin() as c:
        c.execute(text("ALTER TABLE strategy_records DISABLE TRIGGER strategy_records_immutable"))
        c.execute(text("UPDATE strategy_records SET algorithm = 'adulterado' WHERE seq = (SELECT min(seq) FROM strategy_records)"))
        c.execute(text("ALTER TABLE strategy_records ENABLE TRIGGER strategy_records_immutable"))
    v = client.get("/api/audit/verify").json()
    assert v["valid"] is False and v["records"]["first_invalid"]


def test_15_leads_lgpd(client, db):
    assert client.post("/api/leads", json={"name": "Ana", "email": "ana@x.com", "lottery_interest": "lotofacil", "consent": False}).status_code == 422
    assert client.post("/api/leads", json={"name": "Ana", "email": "ana@x.com", "lottery_interest": "lotofacil", "consent": True, "website": "spam"}).status_code == 422
    assert client.post("/api/leads", json={"name": "<script>", "email": "ana@x.com", "lottery_interest": "lotofacil", "consent": True}).status_code == 422
    assert client.post("/api/leads", json={"name": "Ana Souza", "email": "Ana@X.com", "lottery_interest": "lotofacil", "consent": True}).status_code == 201
    adm = _login_admin(client, db)
    leads = adm.get("/api/leads").json()
    assert leads[0]["email"] == "ana@x.com"
    assert adm.delete(f"/api/leads/{leads[0]['id']}").json()["deleted"] is True


def test_16_ai_unavailable_without_key(client):
    u = _user(client, "ia@test.dev")
    r = u.post("/api/ai/chat", json={"message": "Analise os últimos 100 concursos"})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "ai_unavailable"


def test_17_ai_calls_real_tools(client, monkeypatch):
    """Provedor falso SÓ em teste, para verificar o laço de ferramentas."""
    from app import main
    from app.ai.provider import AIProvider, ProviderResponse

    class Fake(AIProvider):
        name = "fake"

        def __init__(self):
            self.calls = 0

        def complete(self, system, messages, tools):
            self.calls += 1
            if self.calls == 1:
                return ProviderResponse("", [{"id": "t1", "name": "bet_probability", "args": {"picked": 15}},
                                             {"id": "t2", "name": "statistical_analysis", "args": {"analysis": "uniformity", "last": 100}}])
            tool_msg = messages[-1]
            assert tool_msg["role"] == "tool" and "3268760" in tool_msg["results"][0]["content"]
            return ProviderResponse("Resposta fundamentada.", [], model="fake-1")

    monkeypatch.setattr(main, "get_provider", lambda: Fake())
    u = _user(client, "ia@test.dev")
    r = u.post("/api/ai/chat", json={"message": "Qual a chance de 15 acertos?"}).json()
    assert r["grounded"] is True and r["data_sources"] == ["bet_probability", "statistical_analysis"]


def test_18_delete_account(client):
    u = _user(client, "apagar@test.dev")
    assert u.delete("/api/auth/me").json()["deleted"] is True
    assert u.get("/api/auth/me").status_code == 401


def test_19_anthropic_payload_format():
    from app.ai.provider import AnthropicProvider

    seen = {}

    def handler(req):
        import json
        seen.update(json.loads(req.content))
        assert req.headers["x-api-key"] == "k" and req.headers["anthropic-version"] == "2023-06-01"
        return httpx.Response(200, json={"model": "m", "content": [{"type": "tool_use", "id": "x", "name": "bet_probability", "input": {"picked": 15}}]})

    p = AnthropicProvider("k", "m", "https://api.anthropic.com/v1/messages", client=httpx.Client(transport=httpx.MockTransport(handler)))
    out = p.complete("sys", [{"role": "user", "text": "oi"}, {"role": "assistant", "text": "", "tool_calls": [{"id": "a", "name": "n", "args": {}}]},
                             {"role": "tool", "results": [{"id": "a", "content": "{}"}]}], [{"name": "n", "description": "d", "parameters": {"type": "object"}}])
    assert out.tool_calls[0]["name"] == "bet_probability"
    assert seen["messages"][2]["content"][0]["type"] == "tool_result" and seen["tools"][0]["input_schema"]


def test_20_rules_table_synced_and_immutable(client, db):
    from app.lotteries.sync import RuleVersionConflict, sync_rules
    from app.models import RuleVersionRow

    first = sync_rules(db)
    again = sync_rules(db)
    assert again["inserted"] == 0 and again["unchanged"] == first["inserted"] + first["unchanged"]
    t = client.get("/api/rules/lotofacil").json()
    assert all(v["stored_in_db"] for v in t["versions"])
    assert {v["version"] for v in t["versions"]} >= {"lotofacil-regular-2025-07-09", "lotofacil-independencia-2026"}
    with pytest.raises(Exception):
        with db.bind.begin() as c:
            c.execute(text("UPDATE rule_versions SET price_per_combination = '1.00'"))
    # conteúdo divergente para uma versão já gravada deve ser recusado
    db.rollback()
    row = db.query(RuleVersionRow).first()
    with db.bind.begin() as c:
        c.execute(text("ALTER TABLE rule_versions DISABLE TRIGGER rule_versions_immutable"))
        c.execute(text("UPDATE rule_versions SET content_hash = 'x' WHERE id = :i"), {"i": row.id})
        c.execute(text("ALTER TABLE rule_versions ENABLE TRIGGER rule_versions_immutable"))
    db.expire_all()
    with pytest.raises(RuleVersionConflict):
        sync_rules(db)


def test_21_cache_invalidated_after_correction(client, db):
    """Aplicar uma correção de concurso deve refletir imediatamente nas análises."""
    from app.models import Draw, DrawRevision

    before = client.get("/api/stats/lotofacil/frequency").json()["result"]["numbers"]
    d = db.query(Draw).filter_by(lottery="lotofacil", contest=N_FIXTURE).one()
    new = list(range(11, 26)) if sorted(d.numbers) != list(range(11, 26)) else list(range(1, 16))
    rev = DrawRevision(draw_id=d.id, old_numbers=d.numbers, new_numbers=new, source="teste")
    db.add(rev)
    db.commit()
    adm = _login_admin(client, db)
    assert adm.post(f"/api/ingestion/revisions/{rev.id}/apply").json()["status"] == "applied"
    after = client.get("/api/stats/lotofacil/frequency").json()["result"]["numbers"]
    assert [x["absolute"] for x in after] != [x["absolute"] for x in before]


def test_22_api_docs_hidden_in_production(monkeypatch):
    from app.config import Settings

    s = Settings(env="production", secret_key="x" * 32)
    assert s.is_production and s.enable_api_docs is False


def test_23_short_secret_rejected_in_production(monkeypatch):
    from app import config

    config.get_settings.cache_clear()
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "curta-demais-123")
    try:
        with pytest.raises(RuntimeError):
            config.get_settings()
    finally:
        monkeypatch.setenv("ENV", "development")
        monkeypatch.setenv("SECRET_KEY", "test-secret-key-0123456789abcdef-xyz")
        config.get_settings.cache_clear()


@pytest.mark.parametrize("code,word", [(401, "chave"), (429, "limite"), (529, "sobrecarregado"), (500, "erro")])
def test_24_anthropic_errors_mapped(code, word):
    from app.ai.provider import AnthropicProvider, ProviderUnavailable

    p = AnthropicProvider("k", "m", "https://api.anthropic.com/v1/messages",
                          client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(code, text="segredo-interno"))))
    with pytest.raises(ProviderUnavailable) as e:
        p.complete("s", [{"role": "user", "text": "oi"}], [])
    assert word in str(e.value) and "segredo-interno" not in str(e.value)


def test_25_ai_usage_accounted(client, monkeypatch):
    from app import main
    from app.ai.provider import AIProvider, ProviderResponse

    class Fake(AIProvider):
        name = "fake"

        def complete(self, system, messages, tools):
            return ProviderResponse("ok", [], model="m", usage={"input_tokens": 120, "output_tokens": 30})

    monkeypatch.setattr(main, "get_provider", lambda: Fake())
    u = _user(client, "ia@test.dev")
    r = u.post("/api/ai/chat", json={"message": "oi"}).json()
    assert r["usage"] == {"input_tokens": 120, "output_tokens": 30, "requests": 1}
    assert r["grounded"] is False


def test_26_every_ai_tool_executes_on_db(client, db):
    """Cada ferramenta do LOTO AI ANALYST chama o motor real e devolve dados (sem IA)."""
    from app.ai.analyst import TOOLS, execute

    g = [list(range(1, 16)), list(range(11, 26))]
    args = {
        "database_status": {}, "latest_draws": {"limit": 3}, "statistical_analysis": {"analysis": "uniformity", "last": 100},
        "feature_distribution": {"feature": "odd_count"}, "bet_probability": {"picked": 16}, "portfolio_probability": {"games": g},
        "budget_coverage": {"budget": 100}, "generate_portfolio": {"mode": "configurable", "games": 3, "seed": 1, "filters": {"odd": [7, 8]}},
        "monte_carlo": {"games": g, "simulations": 2000}, "hypothesis_test": {"type": "number_frequency", "number": 5},
        "backtest": {"strategy": "hot", "games": 2, "train_size": 280, "max_steps": 10}, "audit_records": {"limit": 5},
        "science_contest_dna": {"contest": 5}, "science_compare_contests": {"a": 1, "b": 2},
        "science_compare_periods": {"a_from": 1, "a_to": 100, "b_from": 101, "b_to": 200}, "science_experiments": {"limit": 3},
        "science_experiment_detail": {"id": "inexistente"}, "science_evidence_criteria": {},
        "science_randomness_monitor": {}, "science_arena": {}, "science_report": {"id": "inexistente"},
    }
    assert set(args) == {t["name"] for t in TOOLS}
    for name, a in args.items():
        out = execute(db, name, a)
        assert isinstance(out, dict) and out, name
    with pytest.raises(ValueError):
        execute(db, "inexistente", {})
