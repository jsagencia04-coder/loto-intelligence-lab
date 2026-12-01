"""Fase 10: fonte independente, importação histórica, classificação, agendador,
Meus Jogos, conferência e notificações.

Sem internet: o fornecedor é simulado com httpx.MockTransport. Todos os sorteios
aqui são FIXTURES de teste gravadas numa modalidade de teste isolada.
"""
from dataclasses import replace
from datetime import datetime, timezone
from math import comb

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app.engine.probability import multiple_bet_tier_counts
from app.ingestion import independent, service
from app.ingestion import providers as P
from app.lotteries import registry
from app.models import (Draw, DrawObservation, DrawRevision, GameCheck, ImportJob, ImportLog, Notification,
                        NotificationPref, ProviderState, SystemState, User, UserGame)
from app.ops import pipeline, schedule, state, worker
from app.results import conference, notify
from app.security import hash_password

LOT = "lotofacil-f10"
pytestmark = pytest.mark.usefixtures("migrated")
IND = "independente:loteriascaixa-api"


@pytest.fixture(autouse=True)
def test_lottery(monkeypatch):
    monkeypatch.setitem(registry.REGISTRY, LOT, replace(registry.LOTOFACIL, slug=LOT))


@pytest.fixture
def clean(db):
    db.rollback()
    gids = db.scalars(select(UserGame.id).where(UserGame.lottery == LOT)).all()
    if gids:
        db.execute(delete(GameCheck).where(GameCheck.game_id.in_(gids)))
        db.execute(text("ALTER TABLE user_games DISABLE TRIGGER user_games_immutable"))
        db.execute(delete(UserGame).where(UserGame.lottery == LOT))
        db.execute(text("ALTER TABLE user_games ENABLE TRIGGER user_games_immutable"))
    ids = db.scalars(select(Draw.id).where(Draw.lottery == LOT)).all()
    if ids:
        db.execute(delete(DrawRevision).where(DrawRevision.draw_id.in_(ids)))
    db.execute(delete(DrawObservation).where(DrawObservation.lottery == LOT))
    db.execute(delete(Draw).where(Draw.lottery == LOT))
    db.execute(delete(Notification).where(Notification.lottery == LOT))
    db.execute(delete(ImportJob).where(ImportJob.lottery == LOT))
    db.execute(delete(ProviderState).where(ProviderState.lottery == LOT))
    db.execute(delete(SystemState).where(SystemState.key.in_(["sync_control", f"worker:{LOT}", f"runs:{LOT}"])))
    db.commit()
    return db


def fixture_draws(n, seed=7):
    rng = np.random.default_rng(seed)
    out = {}
    for c in range(1, n + 1):
        order = [int(x) for x in rng.choice(np.arange(1, 26), 15, replace=False)]
        out[c] = order
    return out


def item(c, order, dt=None, prizes=True):
    return {"loteria": "lotofacil", "concurso": c, "data": dt or f"{(c % 28) + 1:02d}/{(c % 12) + 1:02d}/2010",
            "local": "ESPAÇO DA SORTE em SÃO PAULO, SP", "concursoEspecial": False,
            "dezenasOrdemSorteio": [f"{x:02d}" for x in order], "dezenas": [f"{x:02d}" for x in sorted(order)],
            "premiacoes": [{"descricao": f"{k} acertos", "faixa": 16 - k, "ganhadores": 10 * (16 - k), "valorPremio": v}
                           for k, v in ((15, 1500000.0), (14, 1600.0), (13, 35.0), (12, 14.0), (11, 7.0))] if prizes else []}


class FakeSource:
    """Simula o fornecedor (rotas /latest, /<n> e histórico completo)."""

    def __init__(self, draws, bulk=True, missing=(), invalid=(), latest=None, status=200, headers=None):
        self.draws, self.bulk, self.missing, self.invalid = draws, bulk, set(missing), set(invalid)
        self.latest = latest or max(draws)
        self.status, self.headers, self.calls = status, headers or {}, []

    def payload(self, c):
        d = item(c, self.draws[c])
        if c in self.invalid:
            d["dezenas"] = d["dezenas"][:14] + [d["dezenas"][0]]
            d["dezenasOrdemSorteio"] = d["dezenas"]
        return d

    def __call__(self, req: httpx.Request):
        self.calls.append(req.url.path)
        if self.status != 200:
            return httpx.Response(self.status, headers=self.headers, json={"erro": "x"})
        tail = req.url.path.rstrip("/").split("/")[-1]
        if tail == "latest":
            return httpx.Response(200, json=self.payload(self.latest))
        if tail == "lotofacil":
            if not self.bulk:
                return httpx.Response(503, json={"erro": "indisponível"})
            return httpx.Response(200, json=[self.payload(c) for c in self.draws if c <= self.latest and c not in self.missing])
        c = int(tail)
        if c in self.missing or c not in self.draws:
            return httpx.Response(404, json={"erro": "não encontrado"})
        return httpx.Response(200, json=self.payload(c))


def prov(src, **kw):
    sleeps = []
    p = P.IndependentApiProvider(LOT, client=httpx.Client(transport=httpx.MockTransport(src)), sleep=sleeps.append)
    p.backoff_base = 1.0
    p.max_retries = kw.get("retries", 2)
    return p, sleeps


def mkuser(db, email, role="user"):
    u = db.scalar(select(User).where(User.email == email))
    if not u:
        u = User(email=email, password_hash=hash_password("senha-forte-123"), role=role)
        db.add(u)
        db.commit()
    return u


# ---------------- 1. fonte independente ----------------

def test_parse_independent_layout_with_order_and_prizes():
    d = P.parse_loteriascaixa(item(3842, [6, 8, 13, 18, 23, 9, 24, 10, 4, 21, 12, 14, 15, 3, 20], "30/11/2026"))
    assert d.contest == 3842 and d.numbers == sorted(d.numbers) and d.draw_order[:3] == [6, 8, 13]
    assert str(d.draw_date) == "2026-11-30" and {p["hits"] for p in d.prizes} == {11, 12, 13, 14, 15}
    assert next(p for p in d.prizes if p["hits"] == 14)["winners"] == 20


def test_parse_independent_rejects_inconsistent_payloads():
    bad = item(5, list(range(1, 16)))
    bad["dezenasOrdemSorteio"] = [f"{x:02d}" for x in range(2, 17)]
    with pytest.raises(P.ValidationError):
        P.parse_loteriascaixa(bad)
    other = item(5, list(range(1, 16)))
    other["loteria"] = "megasena"
    with pytest.raises(P.ValidationError):
        P.parse_loteriascaixa(other, LOT)
    with pytest.raises(P.ValidationError):
        P.parse_loteriascaixa({"concurso": 1})


def test_independent_429_honors_retry_after_and_5xx_backoff():
    seq = [httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(503), httpx.Response(200, json=item(9, list(range(1, 16))))]
    p, sleeps = prov(lambda r: seq.pop(0), retries=3)
    assert p.fetch_latest().contest == 9
    assert sleeps == [7.0, 2.0]


# ---------------- 2. importação histórica ----------------

def test_history_import_bulk_complete_report(clean):
    draws = fixture_draws(1200)
    p, _ = prov(FakeSource(draws))
    job = independent.run_history_import(clean, LOT, provider=p, batch_size=500)
    assert job.status == "completed" and job.mode == "bulk"
    assert job.inserted == 1200 and job.report["complete"] is True and job.report["missing_count"] == 0
    assert job.report["expected"] == 1200 and "sem lacunas" in job.report["statement"]
    d = clean.scalar(select(Draw).where(Draw.lottery == LOT, Draw.contest == 10))
    assert d.source == IND and d.validation_status == "independente" and d.numbers_draw_order == draws[10]
    assert d.prizes and d.prizes_source == IND
    # bulk: uma consulta de histórico, não 1200 consultas
    assert len([c for c in p.http._transport.handler.calls if c.rstrip("/").endswith("lotofacil")]) == 1


def test_history_import_checkpoint_and_resume(clean):
    draws = fixture_draws(1200, seed=3)
    p, _ = prov(FakeSource(draws))
    j1 = independent.run_history_import(clean, LOT, provider=p, batch_size=500, max_batches=1)
    assert j1.status == "interrupted" and j1.checkpoint_contest == 500 and j1.inserted == 500
    assert clean.scalar(select(text("count(*)")).select_from(Draw).where(Draw.lottery == LOT)) == 500
    j2 = independent.run_history_import(clean, LOT, provider=p, batch_size=500)
    assert j2.id == j1.id and j2.status == "completed" and j2.inserted == 1200 and j2.duplicates == 0
    # idempotente: nova execução só encontra duplicados
    j3 = independent.run_history_import(clean, LOT, provider=p, batch_size=500)
    assert j3.id != j1.id and j3.inserted == 0 and j3.duplicates == 1200


def test_recover_interrupted_marks_stale_running_jobs(clean):
    j = ImportJob(lottery=LOT, provider=IND, status="running", started_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
                  updated_at=datetime(2020, 1, 1, tzinfo=timezone.utc), rejections=[])
    clean.add(j)
    clean.commit()
    assert independent.recover_interrupted(clean) >= 1
    clean.refresh(j)
    assert j.status == "interrupted" and independent.active_job(clean, LOT).id == j.id


def test_history_gaps_and_rejections_are_reported_not_hidden(clean):
    draws = fixture_draws(60)
    p, _ = prov(FakeSource(draws, missing={7}, invalid={9}))
    job = independent.run_history_import(clean, LOT, provider=p, batch_size=25)
    assert job.status == "completed" and job.rejected == 1 and job.rejections[0]["contest"] == 9
    assert job.report["complete"] is False and job.report["missing"] == [7, 9]
    assert "INCOMPLETO" in job.report["statement"]


def test_history_falls_back_to_sequential_when_bulk_unavailable(clean):
    p, _ = prov(FakeSource(fixture_draws(30), bulk=False))
    job = independent.run_history_import(clean, LOT, provider=p, batch_size=10, delay_s=0)
    assert job.mode == "per_contest" and job.inserted == 30 and job.report["complete"]


def test_history_failure_keeps_checkpoint(clean):
    src = FakeSource(fixture_draws(40), bulk=False)
    p, _ = prov(src)
    orig = src.__call__
    calls = {"n": 0}

    def flaky(req):
        calls["n"] += 1
        if req.url.path.endswith("/25"):
            return httpx.Response(403, headers={"server": "edge"}, text="<title>bloqueado</title>")
        return orig(req)
    p.http = httpx.Client(transport=httpx.MockTransport(flaky))
    job = independent.run_history_import(clean, LOT, provider=p, batch_size=10, delay_s=0)
    assert job.status == "failed" and job.checkpoint_contest == 20 and job.inserted == 20
    assert clean.scalar(select(text("count(*)")).select_from(Draw).where(Draw.lottery == LOT)) == 20
    st = clean.scalar(select(ProviderState).where(ProviderState.lottery == LOT, ProviderState.name == IND))
    assert st.status == "blocked"


# ---------------- 3. classificação e validação oficial ----------------

def _official_xlsx(rows):
    from tests.test_providers import official_xlsx
    return official_xlsx(rows)


def test_official_file_validates_and_preserves_provenance(clean):
    draws = fixture_draws(3, seed=11)
    p, _ = prov(FakeSource(draws))
    independent.run_history_import(clean, LOT, provider=p)
    rows = {c: (clean.scalar(select(Draw.draw_date).where(Draw.lottery == LOT, Draw.contest == c)).strftime("%d/%m/%Y"),
                sorted(draws[c])) for c in draws}
    outside = min(set(range(1, 26)) - set(draws[3]))
    rows[3] = (rows[3][0], sorted(sorted(draws[3])[1:] + [outside]))  # divergente em uma dezena
    out = service.import_official_file(clean, LOT, _official_xlsx(rows), "oficial.xlsx", None, dry_run=False)
    assert out["preview"]["would_validate"] == 2 and out["preview"]["conflicts"] == 1
    assert sorted(out["_result"]["validated"]) == [1, 2] and out["_result"]["diverged"] == [3]
    d1 = clean.scalar(select(Draw).where(Draw.lottery == LOT, Draw.contest == 1))
    assert d1.validation_status == "oficial_validado" and d1.source == IND and d1.official_source == "caixa_arquivo_oficial"
    d3 = clean.scalar(select(Draw).where(Draw.lottery == LOT, Draw.contest == 3))
    assert d3.validation_status == "divergencia" and sorted(d3.numbers) == sorted(draws[3])  # não sobrescreveu
    assert clean.scalar(select(DrawRevision).where(DrawRevision.draw_id == d3.id)).status == "pending"


def test_two_independent_sources_never_validate_officially(clean):
    p, _ = prov(FakeSource(fixture_draws(2)))
    independent.run_history_import(clean, LOT, provider=p)
    p2 = P.IndependentApiProvider(LOT, name="outra-api", client=httpx.Client(transport=httpx.MockTransport(FakeSource(fixture_draws(2)))))
    independent.sync_independent(clean, LOT, provider=p2)
    assert set(clean.scalars(select(Draw.validation_status).where(Draw.lottery == LOT))) == {"independente"}


# ---------------- 4. agenda ----------------

def test_schedule_intervals_in_sao_paulo():
    cfg = state.DEFAULT_SCHEDULE
    utc = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
    assert schedule.interval_minutes(utc(2026, 12, 2, 0, 30), cfg)[0] == 10   # ter 21:30 SP
    assert schedule.interval_minutes(utc(2026, 12, 6, 14, 0), cfg)[0] == 10   # dom 11:00 SP
    assert schedule.interval_minutes(utc(2026, 12, 1, 18, 0), cfg)[0] == 60   # ter 15:00 SP
    assert schedule.interval_minutes(utc(2026, 12, 6, 20, 0), cfg)[0] == 60   # dom 17:00 SP
    assert schedule.interval_minutes(utc(2026, 12, 6, 0, 30), cfg)[0] == 60   # sáb 21:30 SP: sem sorteio (calendário de 19/07/2026)
    assert schedule.interval_minutes(utc(2026, 12, 5, 0, 30), cfg)[0] == 10   # sex 21:30 SP
    sp = {**cfg, "special": [{"date": "2026-12-24", "start": "12:00", "end": "18:00", "every_min": 15}]}
    assert schedule.interval_minutes(utc(2026, 12, 24, 16, 0), sp) == (15, "especial 2026-12-24")
    assert schedule.next_run(None, utc(2026, 12, 1, 18, 0), cfg) == utc(2026, 12, 1, 18, 0)  # roda na inicialização
    # 19:30 SP (intervalo de 1 h) -> antecipa para dentro da janela das 20h
    nxt = schedule.next_run(utc(2026, 12, 1, 22, 30), utc(2026, 12, 1, 22, 31), cfg)
    assert nxt <= utc(2026, 12, 1, 23, 10)
    with pytest.raises(ValueError):
        schedule.validate({**cfg, "windows": [{"days": [0], "start": "20:00", "end": "21:00", "every_min": 1}]})


# ---------------- 5. conferência ----------------

def test_conference_15_and_18_numbers_preliminary_then_official(clean):
    u = mkuser(clean, "conf10@test.dev")
    draws = fixture_draws(5, seed=21)
    p, _ = prov(FakeSource(draws))
    independent.run_history_import(clean, LOT, provider=p)
    drawn = sorted(draws[5])
    g15 = UserGame(owner_id=u.id, lottery=LOT, reference_contest=5, numbers=drawn[:12] + sorted(set(range(1, 26)) - set(drawn))[:3],
                   record_type="aposta_informada", method="manual", numbers_hash="a")
    g18 = UserGame(owner_id=u.id, lottery=LOT, reference_contest=5, numbers=drawn[:13] + sorted(set(range(1, 26)) - set(drawn))[:5],
                   record_type="simulacao", method="manual", numbers_hash="b")
    clean.add_all([g15, g18])
    clean.commit()
    r = conference.check_contests(clean, LOT, [5])
    assert r["created"] == 2 and r["per_user"][u.id][5]["preliminary"] is True
    c15 = clean.scalar(select(GameCheck).where(GameCheck.game_id == g15.id))
    assert c15.hits == 12 and len(c15.matched) == 12 and len(c15.unmatched) == 3 and c15.preliminary
    c18 = clean.scalar(select(GameCheck).where(GameCheck.game_id == g18.id))
    expect = multiple_bet_tier_counts(registry.get_rules(LOT), 18, 13)
    assert c18.hits == 13 and c18.combos_by_tier == {str(k): v for k, v in expect.items()}
    assert c18.combos_by_tier["13"] == comb(13, 13) * comb(5, 2)  # dezenas coincidentes ≠ combinações premiadas
    assert c18.estimate["kind"] == "ESTIMATIVA" and "Simulação" in c18.estimate["note"]
    # sem duplicar
    assert conference.check_contests(clean, LOT, [5])["created"] == 0
    # validação oficial -> nova conferência definitiva, a anterior fica substituída
    d = clean.scalar(select(Draw).where(Draw.lottery == LOT, Draw.contest == 5))
    out = service.import_official_file(clean, LOT, _official_xlsx({5: (d.draw_date.strftime("%d/%m/%Y"), drawn)}),
                                       "of.xlsx", None, dry_run=False)
    post = pipeline.after_ingest(clean, LOT, out["_result"])
    assert post["validated"] == 1 and post["checks_created"] == 2
    hist = clean.scalars(select(GameCheck).where(GameCheck.game_id == g15.id).order_by(GameCheck.id)).all()
    assert len(hist) == 2 and hist[0].superseded_at is not None and hist[1].preliminary is False
    assert hist[1].reason == "validação oficial"


def test_game_original_record_is_immutable_in_db(clean):
    u = mkuser(clean, "imut10@test.dev")
    g = UserGame(owner_id=u.id, lottery=LOT, reference_contest=99, numbers=list(range(1, 16)), record_type="simulacao",
                 method="manual", numbers_hash="z")
    clean.add(g)
    clean.commit()
    with pytest.raises(Exception):
        clean.execute(text("UPDATE user_games SET numbers='[1]' WHERE id=:i"), {"i": g.id})
        clean.commit()
    clean.rollback()


# ---------------- 6. notificações ----------------

def test_new_result_notifications_dedup_prefs_and_source_flag(clean):
    owner = mkuser(clean, "notif-dono@test.dev")
    other = mkuser(clean, "notif-outro@test.dev")
    for uid in (owner.id, other.id):
        clean.execute(delete(Notification).where(Notification.user_id == uid))
        clean.execute(delete(NotificationPref).where(NotificationPref.user_id == uid))
    clean.commit()
    draws = fixture_draws(11, seed=5)
    src = FakeSource(draws, latest=10)
    p, _ = prov(src)
    independent.run_history_import(clean, LOT, provider=p)  # carga histórica: não avisa usuários
    assert clean.scalar(select(text("count(*)")).select_from(Notification).where(Notification.user_id == other.id,
                                                                                 Notification.category == "novo_resultado")) == 0
    clean.add(UserGame(owner_id=owner.id, lottery=LOT, reference_contest=11, numbers=sorted(draws[11]),
                       record_type="aposta_informada", method="manual", numbers_hash="n11"))
    clean.commit()
    notify.set_prefs(clean, other.id, {"conferencia": False})
    src.latest = 11
    lg = independent.sync_independent(clean, LOT, provider=p)
    assert lg.result["inserted"] == [11]
    post = pipeline.after_ingest(clean, LOT, lg.result)
    assert post["checks_created"] == 1
    mine = clean.scalars(select(Notification).where(Notification.user_id == owner.id, Notification.lottery == LOT)).all()
    cats = sorted(n.category for n in mine)
    assert cats == ["conferencia", "novo_resultado"]
    novo = next(n for n in mine if n.category == "novo_resultado")
    assert novo.title == "Concurso 11 disponível" and "independente" in novo.body and novo.link.endswith("concurso=11")
    conf = next(n for n in mine if n.category == "conferencia")
    assert "preliminar" in conf.title and "15 acertos" in conf.body
    for word in ("aposte", "jogue", "não perca", "compre"):
        assert word not in (novo.body + conf.body).lower()
    # nada duplicado ao reprocessar
    pipeline.after_ingest(clean, LOT, lg.result)
    assert len(clean.scalars(select(Notification).where(Notification.user_id == owner.id, Notification.lottery == LOT)).all()) == 2
    assert clean.scalar(select(text("count(*)")).select_from(Notification).where(
        Notification.user_id == other.id, Notification.category == "conferencia")) == 0


def test_circuit_breaker_opens_after_repeated_failures(clean):
    p, _ = prov(FakeSource(fixture_draws(3), status=503), retries=0)
    for _ in range(5):
        independent.sync_independent(clean, LOT, provider=p)
    st = clean.scalar(select(ProviderState).where(ProviderState.lottery == LOT, ProviderState.name == IND))
    assert st.consecutive_failures == 5 and service.is_suspended(st)
    lg = independent.sync_independent(clean, LOT, provider=p)
    assert lg.status == "skipped" and lg.error_kind == "circuit_open"
    n = len(p.http._transport.handler.calls)
    independent.sync_independent(clean, LOT, provider=p)
    assert len(p.http._transport.handler.calls) == n  # nenhuma requisição com o circuito aberto


# ---------------- 7. worker ----------------

def _caixa_403():
    resp = httpx.Response(403, headers={"server": "azion webserver"}, text="<title>Azion - Default error page</title>")
    return P.CaixaInternalApiProvider(LOT, client=httpx.Client(transport=httpx.MockTransport(lambda r: resp)), sleep=lambda s: None)


def test_worker_run_once_loads_history_then_incremental(clean):
    src = FakeSource(fixture_draws(30, seed=9), latest=29)
    p, _ = prov(src)
    out = worker.run_once(LOT, trigger="inicialização", independent_provider=p, caixa_provider=_caixa_403())
    assert out["status"] == "ok" and out["total"] == 29 and out["missing_count"] == 0
    steps = {s["step"]: s for s in out["steps"]}
    assert steps["historico"]["status"] == "completed" and steps["caixa_api"]["http_status"] == 403
    src.latest = 30
    out2 = worker.run_once(LOT, trigger="agendada", independent_provider=p, caixa_provider=_caixa_403())
    assert out2["new_contests"] == [30] and "historico" not in {s["step"] for s in out2["steps"]}
    # a CAIXA bloqueada ficou suspensa: a 2ª rodada não insistiu
    assert {s["step"]: s for s in out2["steps"]}["caixa_api"]["status"] == "skipped"
    with worker.SessionLocal() as db:
        runs = state.get(db, f"runs:{LOT}")["items"]
    assert [r["status"] for r in runs[-2:]] == ["ok", "ok"]


def test_worker_lock_pause_and_resume(clean):
    p, _ = prov(FakeSource(fixture_draws(3)))
    with worker.run_lock():
        assert worker.run_once(LOT, trigger="manual", independent_provider=p, caixa_provider=_caixa_403())["status"] == "ocupado"
    state.merge(clean, "sync_control", paused=True)
    assert worker.run_once(LOT, trigger="agendada", independent_provider=p)["status"] == "pausada"
    state.merge(clean, "sync_control", paused=False)
    assert worker.run_once(LOT, trigger="agendada", independent_provider=p, caixa_provider=_caixa_403())["status"] == "ok"


# ---------------- 8. API: resultados, meus jogos, notificações, central ----------------

def test_results_api_filters_and_csv(client, clean):
    p, _ = prov(FakeSource(fixture_draws(12, seed=2)))
    independent.run_history_import(clean, LOT, provider=p)
    c = TestClient(client.app)
    lat = c.get(f"/api/results/{LOT}/latest").json()
    assert lat["contest"] == 12 and lat["validation_label"] == "FONTE INDEPENDENTE" and lat["draw_order"] and lat["prizes"]
    assert lat["source_label"].startswith("loteriascaixa-api")
    r = c.get(f"/api/results/{LOT}", params={"from_contest": 3, "to_contest": 5}).json()
    assert r["total"] == 3 and [i["contest"] for i in r["items"]] == [5, 4, 3]
    assert c.get(f"/api/results/{LOT}", params={"contest": 7}).json()["items"][0]["contest"] == 7
    assert c.get(f"/api/results/{LOT}/999").status_code == 404
    assert c.get(f"/api/results/{LOT}", params={"status": "xyz"}).status_code == 422
    csv_ = c.get(f"/api/results/{LOT}/export.csv", params={"to_contest": 2})
    lines = csv_.text.lstrip("﻿").strip().splitlines()
    assert csv_.headers["content-type"].startswith("text/csv") and len(lines) == 3
    assert lines[0].startswith("concurso;data;d1") and "FONTE INDEPENDENTE" in lines[1]


def test_my_games_isolation_and_preservation(client, clean):
    from tests.test_api import _user

    p, _ = prov(FakeSource(fixture_draws(4, seed=4)))
    independent.run_history_import(clean, LOT, provider=p)
    a, b = _user(client, "jogos-a10@test.dev"), _user(client, "jogos-b10@test.dev")
    bad = a.post("/api/my-games", json={"lottery": LOT, "numbers": [1, 2, 3], "record_type": "simulacao"})
    assert bad.status_code == 422
    fut = a.post("/api/my-games", json={"lottery": LOT, "numbers": list(range(1, 16)), "record_type": "simulacao"}).json()
    assert fut["reference_contest"] == 5 and fut["check_status"] == "aguardando resultado"
    past = a.post("/api/my-games", json={"lottery": LOT, "reference_contest": 3, "numbers": list(range(1, 19)),
                                         "record_type": "aposta_informada", "label": "teste"}).json()
    assert past["check"]["preliminary"] is True and past["check_status"] == "preliminar" and past["picked"] == 18
    dup = a.post("/api/my-games", json={"lottery": LOT, "reference_contest": 3, "numbers": list(range(1, 19)),
                                        "record_type": "aposta_informada"})
    assert dup.status_code == 409
    assert b.get(f"/api/my-games/{past['id']}").status_code == 404
    assert b.delete(f"/api/my-games/{fut['id']}").status_code == 404
    assert b.get("/api/my-games", params={"lottery": LOT}).json()["items"] == []
    assert a.delete(f"/api/my-games/{past['id']}").status_code == 409  # já sorteado: preservado
    assert a.delete(f"/api/my-games/{fut['id']}").json()["deleted"] is True
    assert TestClient(client.app).get("/api/my-games").status_code == 401


def test_notifications_api_isolation_read_and_prefs(client, clean, db):
    from tests.test_api import _user

    a = _user(client, "sino-a10@test.dev")
    uid = db.scalar(select(User.id).where(User.email == "sino-a10@test.dev"))
    other = mkuser(db, "sino-b10@test.dev")
    db.execute(delete(Notification).where(Notification.user_id == uid, Notification.dedup_key == f"t:{LOT}:1"))
    db.execute(delete(NotificationPref).where(NotificationPref.user_id == uid))
    db.commit()
    assert notify.notify(db, [uid], "novo_resultado", "Concurso 1 disponível", "x", f"t:{LOT}:1", lottery=LOT, contest=1) == 1
    assert notify.notify(db, [uid], "novo_resultado", "Concurso 1 disponível", "x", f"t:{LOT}:1", lottery=LOT, contest=1) == 0
    notify.notify(db, [other.id], "novo_resultado", "Concurso 2 disponível", "y", f"t:{LOT}:2", lottery=LOT, contest=2)
    r = a.get("/api/notifications").json()
    mine = [n for n in r["items"] if n["lottery"] == LOT]
    assert len(mine) == 1 and r["unread"] >= 1
    nid_other = db.scalar(select(Notification.id).where(Notification.user_id == other.id, Notification.lottery == LOT))
    assert a.post(f"/api/notifications/{nid_other}/read", json={}).status_code == 404
    assert a.post(f"/api/notifications/{mine[0]['id']}/read", json={}).json()["ok"]
    a.post("/api/notifications/read-all", json={})
    assert a.get("/api/notifications/unread-count").json()["unread"] == 0
    prefs = a.get("/api/notifications/preferences").json()["categories"]
    assert "sincronizacao_indisponivel" not in {p["key"] for p in prefs}  # categoria só de administradores
    assert a.post("/api/notifications/preferences", json={"categories": {"xyz": True}}).status_code == 422
    saved = a.post("/api/notifications/preferences", json={"categories": {"novo_resultado": False}}).json()["categories"]
    assert next(p for p in saved if p["key"] == "novo_resultado")["enabled"] is False


def test_ops_endpoints_admin_only(client, clean, db, monkeypatch):
    from tests.test_api import _login_admin, _user

    u = _user(client, "ops-comum10@test.dev")
    for path in (f"/api/ops/{LOT}/sync-now", f"/api/ops/{LOT}/import-history", "/api/ops/sync/pause",
                 f"/api/ops/{LOT}/reprocess-checks"):
        assert u.post(path, json={}).status_code == 403
    assert u.get(f"/api/ops/{LOT}/status").status_code == 403
    adm = _login_admin(client, db)
    src = FakeSource(fixture_draws(6, seed=8))
    monkeypatch.setattr(independent, "independent_provider", lambda lot, **kw: prov(src)[0])
    monkeypatch.setattr(service, "CaixaInternalApiProvider", lambda lot, origin="": _caixa_403())
    tc = adm.post(f"/api/ops/{LOT}/test-connection", json={"provider": "independente"}).json()
    assert tc["ok"] is True and tc["latest_contest"] == 6 and tc["has_draw_order"]
    run = adm.post(f"/api/ops/{LOT}/sync-now", json={}).json()
    assert run["status"] == "ok" and run["total"] == 6
    st = adm.get(f"/api/ops/{LOT}/status").json()
    assert st["total_draws"] == 6 and st["latest_available_contest"] == 6 and st["last_official_contest"] is None
    assert st["by_status"] == {"independente": 6} and st["services"]["postgres"]["ok"] and st["runs"]
    assert adm.post("/api/ops/sync/pause", json={}).json()["paused"] is True
    assert adm.get(f"/api/ops/{LOT}/status").json()["worker"]["paused"] is True
    assert adm.post("/api/ops/sync/resume", json={}).json()["paused"] is False
    assert adm.post("/api/ops/schedule", json={"timezone": "America/Sao_Paulo", "windows": [], "default_every_min": 0}).status_code == 422
    assert adm.post(f"/api/ops/{LOT}/reprocess-checks", json={}).status_code == 200
