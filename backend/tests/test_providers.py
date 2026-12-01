"""Fase 9.1 — provedores, classificação de erros HTTP e importação do arquivo oficial.

Nenhum teste acessa a internet: respostas HTTP vêm de httpx.MockTransport e o
XLSX é gerado no próprio teste com o leiaute do arquivo oficial da CAIXA.
Os resultados usados são fixtures de teste, gravados numa modalidade de teste isolada.
"""
import hashlib
import io
import socket
import ssl
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from openpyxl import Workbook

from app.ingestion import independent
from app.ingestion import providers as P
from app.ingestion import service
from app.lotteries import registry
from app.models import Draw, DrawObservation, DrawRevision, ProviderState

LOT = "lotofacil-teste"
pytestmark = pytest.mark.usefixtures("migrated")

# Leiaute real do arquivo oficial (verificado em 01/12/2026)
OFFICIAL_HEADER = ["Concurso", "Data Sorteio"] + [f"Bola{i}" for i in range(1, 16)] + [
    "Ganhadores 15 acertos", "Cidade / UF", "Rateio 15 acertos", "Ganhadores 14 acertos", "Rateio 14 acertos",
    "Ganhadores 13 acertos", "Rateio 13 acertos", "Ganhadores 12 acertos", "Rateio 12 acertos", "Ganhadores 11 acertos",
    "Rateio 11 acertos", "Acumulado 15 acertos", "Arrecadacao Total", "Estimativa Prêmio",
    "Acumulado sorteio especial Lotofácil da Independência", "Observação"]

# Fixtures de teste (não são resultados oficiais)
ROWS = {
    1: ("29/09/2003", [2, 3, 5, 6, 9, 10, 11, 13, 14, 16, 18, 20, 23, 24, 25]),
    2: ("06/10/2003", [1, 4, 5, 6, 7, 9, 11, 12, 13, 15, 16, 19, 20, 23, 24]),
    3: ("13/10/2003", [1, 4, 6, 7, 8, 9, 10, 11, 12, 14, 16, 17, 20, 23, 24]),
}


@pytest.fixture(autouse=True)
def test_lottery(monkeypatch):
    monkeypatch.setitem(registry.REGISTRY, LOT, replace(registry.LOTOFACIL, slug=LOT))


@pytest.fixture
def clean(db):
    """Isola cada teste na modalidade de teste."""
    from sqlalchemy import delete, select

    ids = db.scalars(select(Draw.id).where(Draw.lottery == LOT)).all()
    if ids:
        db.execute(delete(DrawRevision).where(DrawRevision.draw_id.in_(ids)))
    db.execute(delete(DrawObservation).where(DrawObservation.lottery == LOT))
    db.execute(delete(Draw).where(Draw.lottery == LOT))
    db.execute(delete(ProviderState).where(ProviderState.lottery == LOT))
    db.commit()
    return db


IND = "independente:loteriascaixa-api"


def payload(n, nums, dt="30/11/2026"):
    return {"loteria": "lotofacil", "concurso": n, "data": dt, "dezenas": [f"{x:02d}" for x in nums],
            "concursoEspecial": True}


def provider(handler, **kw):
    sleeps = []
    p = P.IndependentApiProvider(LOT, client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=sleeps.append)
    p.backoff_base = kw.get("backoff", 1.0)
    p.max_retries = kw.get("retries", 3)
    return p, sleeps


AZION_403 = httpx.Response(403, headers={"server": "azion webserver", "content-type": "text/html; charset=utf-8"},
                           text="<!DOCTYPE html><html><head><title>Azion - Default error page</title></head><body>Forbidden</body></html>")


# ---------------- classificação HTTP ----------------

def test_200_parsed_and_validated():
    p, _ = provider(lambda r: httpx.Response(200, json=payload(3, ROWS[3][1])))
    d = p.fetch_latest()
    assert d.contest == 3 and d.numbers == ROWS[3][1] and d.special == 1


def test_403_no_retry_and_diagnostics():
    calls = []

    def h(r):
        calls.append(1)
        return AZION_403

    p, sleeps = provider(h)
    with pytest.raises(P.ProviderError) as e:
        p.fetch_latest()
    assert e.value.kind == "forbidden" and e.value.http_status == 403
    assert len(calls) == 1 and sleeps == []
    d = e.value.diagnostics
    assert d["server"] == "azion webserver" and d["html_title"] == "Azion - Default error page"
    assert "cookie" not in str(d).lower()


def test_429_respects_retry_after_then_recovers():
    seq = [httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(200, json=payload(3, ROWS[3][1]))]
    p, sleeps = provider(lambda r: seq.pop(0))
    assert p.fetch_latest().contest == 3
    assert sleeps == [7.0]


def test_429_retry_after_capped_and_progressive():
    p, sleeps = provider(lambda r: httpx.Response(429), retries=2, backoff=1.5)
    with pytest.raises(P.ProviderError) as e:
        p.fetch_latest()
    assert e.value.kind == "rate_limited" and sleeps == [1.5, 3.0]
    p2, sleeps2 = provider(lambda r: httpx.Response(429, headers={"retry-after": "99999"}), retries=1)
    p2.retry_after_max = 300
    with pytest.raises(P.ProviderError):
        p2.fetch_latest()
    assert sleeps2 == [300]


@pytest.mark.parametrize("code", [500, 502, 503, 504])
def test_5xx_exponential_backoff_then_success(code):
    seq = [httpx.Response(code), httpx.Response(code), httpx.Response(200, json=payload(3, ROWS[3][1]))]
    p, sleeps = provider(lambda r: seq.pop(0), backoff=2.0)
    assert p.fetch_latest().contest == 3
    assert sleeps == [2.0, 4.0]


def test_5xx_limited_attempts():
    calls = []
    p, sleeps = provider(lambda r: calls.append(1) or httpx.Response(503), retries=3)
    with pytest.raises(P.ProviderError) as e:
        p.fetch_latest()
    assert e.value.kind == "server_error" and len(calls) == 4 and len(sleeps) == 3


def test_timeout_limited_attempts():
    def h(r):
        raise httpx.ReadTimeout("lento", request=r)

    p, sleeps = provider(h, retries=2)
    with pytest.raises(P.ProviderError) as e:
        p.fetch_latest()
    assert e.value.kind == "timeout" and len(sleeps) == 2


def test_dns_error_classified():
    def h(r):
        try:
            raise socket.gaierror(-2, "Name or service not known")
        except socket.gaierror as g:
            raise httpx.ConnectError("falha", request=r) from g

    p, sleeps = provider(h)
    with pytest.raises(P.ProviderError) as e:
        p.fetch_latest()
    assert e.value.kind == "dns" and sleeps == []


def test_tls_error_classified():
    def h(r):
        try:
            raise ssl.SSLCertVerificationError("certificate verify failed")
        except ssl.SSLError as s:
            raise httpx.ConnectError("falha", request=r) from s

    p, _ = provider(h)
    with pytest.raises(P.ProviderError) as e:
        p.fetch_latest()
    assert e.value.kind == "tls"


def test_invalid_response_200_html():
    p, _ = provider(lambda r: httpx.Response(200, text="<html>manutenção</html>"))
    with pytest.raises(P.ProviderError) as e:
        p.fetch_latest()
    assert e.value.kind == "invalid_response"


def test_invalid_payload_wrong_modality():
    bad = payload(3, ROWS[3][1])
    bad["loteria"] = "megasena"
    p, _ = provider(lambda r: httpx.Response(200, json=bad))
    with pytest.raises(P.ValidationError):
        p.fetch_latest()


# ---------------- sincronização e suspensão ----------------

def test_sync_403_suspends_and_never_counts_as_success(clean):
    db = clean
    calls = []
    p, _ = provider(lambda r: calls.append(1) or AZION_403)
    lg = independent.sync_independent(db, LOT, provider=p, delay_s=0)
    assert lg.status == "failed" and lg.http_status == 403 and lg.error_kind == "forbidden" and lg.inserted == 0
    st = service.provider_state(db, LOT, IND)
    assert st.status == "blocked" and service.is_suspended(st)
    # rotina automática não insiste enquanto suspensa
    lg2 = independent.sync_independent(db, LOT, provider=p, delay_s=0)
    assert lg2.status == "skipped" and len(calls) == 1
    # administrador pode forçar
    independent.sync_independent(db, LOT, provider=p, delay_s=0, force=True)
    assert len(calls) == 2


def test_recovery_after_unavailability(clean):
    db = clean
    p403, _ = provider(lambda r: AZION_403)
    independent.sync_independent(db, LOT, provider=p403, delay_s=0)
    st = service.provider_state(db, LOT, IND)
    st.suspended_until = datetime.now(timezone.utc) - timedelta(minutes=1)  # janela de suspensão expirou
    db.commit()

    def ok(r):
        n = int(str(r.url).rstrip("/").split("/")[-1]) if str(r.url).rstrip("/").split("/")[-1].isdigit() else 3
        return httpx.Response(200, json=payload(n, ROWS[n][1], ROWS[n][0]))

    pok, _ = provider(ok)
    lg = independent.sync_independent(db, LOT, provider=pok, delay_s=0)
    assert lg.status == "success" and lg.inserted == 3
    st = service.provider_state(db, LOT, IND)
    assert st.status == "ok" and st.consecutive_failures == 0 and not service.is_suspended(st)


def test_test_connection_records_diagnostics_without_writing(clean):
    db = clean
    p, _ = provider(lambda r: AZION_403)
    out = independent.test_connection(db, LOT, provider=p)
    assert out["ok"] is False and out["http_status"] == 403 and out["diagnostics"]["server"] == "azion webserver"
    assert db.query(Draw).filter_by(lottery=LOT).count() == 0
    p2, _ = provider(lambda r: httpx.Response(200, json=payload(3, ROWS[3][1])))
    assert independent.test_connection(db, LOT, provider=p2)["ok"] is True
    assert db.query(Draw).filter_by(lottery=LOT).count() == 0


# ---------------- arquivo oficial ----------------

def official_xlsx(rows: dict, as_text_numbers=False, extra=None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(OFFICIAL_HEADER)
    for n, (dt, nums) in rows.items():
        balls = [f"{x:02d}" for x in nums] if as_text_numbers else nums
        ws.append([n, dt, *balls, 0, "", 0, 10, 1000.0, 100, 35, 1000, 14, 5000, 7, 0, 1e6, 2e6, 0, ""])
    for r in extra or []:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


@pytest.mark.parametrize("as_text", [False, True])
def test_xlsx_official_dry_run_then_commit_and_hash(clean, as_text):
    db = clean
    content = official_xlsx(ROWS, as_text_numbers=as_text)
    pre = service.import_official_file(db, LOT, content, "Lotofácil.xlsx", user_id=None, dry_run=True)
    assert pre["format"] == "xlsx" and pre["invalid_rows"] == 0 and pre["preview"]["new"] == 3
    assert db.query(Draw).filter_by(lottery=LOT).count() == 0  # validação prévia não grava
    out = service.import_official_file(db, LOT, content, "Lotofácil.xlsx", user_id=None, dry_run=False)
    assert out["import"]["inserted"] == 3 and out["sha256"] == hashlib.sha256(content).hexdigest()
    d = db.query(Draw).filter_by(lottery=LOT, contest=1).one()
    assert d.source == "caixa_arquivo_oficial" and out["sha256"] in d.source_detail
    assert d.numbers == ROWS[1][1] and str(d.draw_date) == "2003-09-29"


def test_import_idempotent_same_file(clean):
    db = clean
    content = official_xlsx(ROWS)
    service.import_official_file(db, LOT, content, "a.xlsx", None, dry_run=False)
    again = service.import_official_file(db, LOT, content, "a.xlsx", None, dry_run=False)
    assert again["import"]["inserted"] == 0 and again["import"]["duplicates"] == 3
    assert again["previously_imported_import_id"] is not None
    assert db.query(Draw).filter_by(lottery=LOT).count() == 3


def test_official_csv_valid(clean):
    db = clean
    lines = [";".join(OFFICIAL_HEADER[:17])] + [f"{n};{dt};" + ";".join(f"{x:02d}" for x in nums) for n, (dt, nums) in ROWS.items()]
    out = service.import_official_file(db, LOT, "\n".join(lines).encode(), "res.csv", None, dry_run=False)
    assert out["format"] == "csv" and out["import"]["inserted"] == 3


@pytest.mark.parametrize("bad,why", [
    ([4, "20/10/2003", *range(1, 15)], "14 dezenas"),
    ([4, "20/10/2003", 1, 1, *range(3, 16)], "repetidas"),
    ([4, "20/10/2003", *range(12, 27)], "fora do intervalo"),
    ([0, "20/10/2003", *range(1, 16)], "concurso inválido"),
    ([4, "31/02/2003", *range(1, 16)], "data inválida"),
    ([2, "06/10/2003", *range(1, 16)], "concurso repetido no arquivo"),
])
def test_invalid_file_rejected_and_nothing_written(clean, bad, why):
    db = clean
    content = official_xlsx(ROWS, extra=[bad])
    out = service.import_official_file(db, LOT, content, "x.xlsx", None, dry_run=False)
    assert out["invalid_rows"] >= 1, why
    assert out["import"]["status"] == "failed"
    assert db.query(Draw).filter_by(lottery=LOT).count() == 0


def test_missing_columns_rejected(clean):
    out = service.import_official_file(clean, LOT, b"Concurso;Data\n1;29/09/2003\n", "x.csv", None, dry_run=True)
    assert out["invalid_rows"] >= 1 and "Colunas ausentes" in out["invalid_samples"][0]


# ---------------- divergência, proteção contra sobrescrita, comparação entre fontes ----------------

def test_divergent_source_creates_conflict_and_never_overwrites(clean):
    db = clean
    service.import_official_file(db, LOT, official_xlsx(ROWS), "a.xlsx", None, dry_run=False)
    other = list(range(11, 26))
    p, _ = provider(lambda r: httpx.Response(200, json=payload(3, other, ROWS[3][0])))
    lg = independent.sync_independent(db, LOT, provider=p, delay_s=0)
    assert lg.conflicts == 1 and lg.inserted == 0
    d = db.query(Draw).filter_by(lottery=LOT, contest=3).one()
    assert d.numbers == ROWS[3][1] and d.source == "caixa_arquivo_oficial"  # não sobrescrito
    rev = db.query(DrawRevision).filter_by(draw_id=d.id, status="pending").one()
    assert rev.new_numbers == other and rev.source == IND
    div = service.divergences(db, LOT)
    assert div and div[0]["contest"] == 3 and div[0]["observed_by"] == IND
    h = service.validate_history(db, LOT)
    assert h["valid"] is False and h["cross_source_divergences"] == 1 and h["pending_conflicts"] == 1


def test_external_provider_only_observes(clean):
    db = clean

    class Fake:
        name = "externo:teste"
        url = "https://exemplo.invalid"

        def fetch_contest(self, n):
            return P.DrawIn(n, None, ROWS[n][1])

    lg = service.observe_external(db, LOT, [1, 2], provider=Fake())
    assert lg.inserted == 0 and lg.ignored == 2
    assert db.query(Draw).filter_by(lottery=LOT).count() == 0
    obs = db.query(DrawObservation).filter_by(lottery=LOT, provider="externo:teste").all()
    assert len(obs) == 2 and all(o.official is False for o in obs)


def test_external_provider_disabled_by_default():
    assert P.external_provider() is None


def test_validate_history_clean(clean):
    db = clean
    service.import_official_file(db, LOT, official_xlsx(ROWS), "a.xlsx", None, dry_run=False)
    h = service.validate_history(db, LOT)
    assert h["valid"] is True and h["total_draws"] == 3 and h["missing_contests_count"] == 0


# ---------------- API ----------------

def test_api_endpoints_admin_only_and_flow(client, db, clean, monkeypatch):
    from fastapi.testclient import TestClient

    from tests.test_api import _login_admin, _user

    u = _user(client, "fontes-comum@test.dev")
    assert u.post(f"/api/ingestion/{LOT}/test-connection").status_code == 403
    assert u.post(f"/api/ingestion/{LOT}/official-file", files={"file": ("a.xlsx", b"x")}).status_code == 403
    a = _login_admin(client, db)
    monkeypatch.setattr(independent, "independent_provider", lambda lot, **kw: provider(lambda r: AZION_403)[0])
    tc = a.post(f"/api/ingestion/{LOT}/test-connection").json()
    assert tc["ok"] is False and tc["http_status"] == 403
    content = official_xlsx(ROWS)
    pre = a.post(f"/api/ingestion/{LOT}/official-file?dry_run=true", files={"file": ("Lotofácil.xlsx", content)}).json()
    assert pre["dry_run"] is True and pre["preview"]["new"] == 3
    done = a.post(f"/api/ingestion/{LOT}/official-file?dry_run=false", files={"file": ("Lotofácil.xlsx", content)}).json()
    assert done["import"]["inserted"] == 3 and done["import"]["file_sha256"] == hashlib.sha256(content).hexdigest()
    assert done["import"]["user_id"] is not None
    provs = TestClient(client.app).get(f"/api/ingestion/{LOT}/providers").json()
    names = {p["name"]: p for p in provs}
    assert names[IND]["status"] == "blocked" and names["caixa_arquivo_oficial"]["status"] == "ok"
    assert any(p["kind"] == "external" and p["official"] is False for p in provs)
    integ = TestClient(client.app).get(f"/api/integrity/{LOT}").json()
    assert integ["total_draws"] == 3 and integ["by_source"] == {"caixa_arquivo_oficial": 3} and integ["import_history"]
    hist = a.get(f"/api/ingestion/{LOT}/validate-history").json()
    assert hist["valid"] is True
