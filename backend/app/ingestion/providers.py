"""Camada de provedores de resultados, independente da origem.

Provedores:
- ``CaixaInternalApiProvider``: API interna do portal de loterias da CAIXA.
  Integração NÃO documentada e NÃO garantida; monitorada, com política de erros.
- ``CaixaOfficialFileProvider``: arquivo oficial (XLSX ou CSV) baixado do portal
  "Download de resultados" da CAIXA e enviado por um administrador.
- ``ExternalProvider``: fornecedor independente opcional, DESABILITADO por padrão.
  Nunca é apresentado como oficial e nunca grava resultados: só registra
  observações para comparação entre fontes.

Política de erros HTTP (API interna):
  200  -> resposta recebida; segue para validação (nunca é sucesso por si só)
  403  -> acesso negado: sem novas tentativas; a rotina suspende o provedor
  404  -> recurso inexistente: sem novas tentativas
  429  -> respeita Retry-After (com teto) e espera progressiva; tentativas limitadas
  5xx  -> backoff exponencial; tentativas limitadas
  timeout -> tentativas limitadas
  DNS / TLS / rede -> diagnóstico específico, sem novas tentativas

Nenhum mecanismo de evasão de controle de acesso é usado (sem proxies rotativos,
sem falsificação de identidade): o cliente se identifica sempre da mesma forma.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import socket
import ssl
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

import httpx

from app.config import get_settings

SAFE_HEADERS = ("server", "content-type", "date", "via", "x-cache", "retry-after", "cache-control",
                "x-request-id", "x-iinfo", "x-cdn", "age")


@dataclass
class DrawIn:
    contest: int
    draw_date: date | None
    numbers: list[int]
    draw_order: list[int] | None = None
    special: int | None = None  # indicadorConcursoEspecial, quando informado
    prizes: list[dict] | None = None  # [{hits, winners, prize}] quando a fonte informa
    location: str | None = None


class ValidationError(ValueError):
    pass


class ProviderError(Exception):
    """Falha classificada de um provedor."""

    def __init__(self, kind: str, message: str, http_status: int | None = None,
                 retry_after: float | None = None, diagnostics: dict | None = None):
        super().__init__(message)
        self.kind = kind  # forbidden | not_found | rate_limited | server_error | timeout | dns | tls | network | invalid_response
        self.http_status = http_status
        self.retry_after = retry_after
        self.diagnostics = diagnostics or {}


def parse_date(s) -> date | None:
    if s is None or s == "":
        return None
    if isinstance(s, datetime):
        return s.date()
    if isinstance(s, date):
        return s
    s = str(s).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValidationError(f"Data inválida: {s}")


def parse_caixa(payload: dict) -> DrawIn:
    """Converte a resposta JSON da API da CAIXA (campos numero, dataApuracao, listaDezenas)."""
    if not isinstance(payload, dict):
        raise ValidationError("Resposta da CAIXA não é um objeto JSON")
    try:
        contest = int(payload["numero"])
        nums = [int(x) for x in payload["listaDezenas"]]
    except (KeyError, TypeError, ValueError) as e:
        raise ValidationError(f"Resposta da CAIXA em formato inesperado: {e}") from e
    tipo = payload.get("tipoJogo")
    if tipo and str(tipo).upper() not in ("LOTOFACIL", "LOTOFÁCIL"):
        raise ValidationError(f"Modalidade inesperada na resposta: {tipo}")
    order = payload.get("dezenasSorteadasOrdemSorteio")
    special = payload.get("indicadorConcursoEspecial")
    return DrawIn(contest, parse_date(payload.get("dataApuracao")), nums,
                  [int(x) for x in order] if order else None, int(special) if special is not None else None)


def _sanitize(text: str, limit: int = 300) -> str:
    t = re.sub(r"\s+", " ", text[:limit * 2])
    t = re.sub(r"[A-Fa-f0-9]{24,}", "<id>", t)
    t = re.sub(r"(?i)(token|session|cookie|authorization)[=:]\s*\S+", r"\1=<omitido>", t)
    return t[:limit]


def response_diagnostics(r: httpx.Response, elapsed_s: float, origin: str) -> dict:
    title = None
    if "html" in r.headers.get("content-type", ""):
        m = re.search(r"<title>([^<]{0,120})", r.text, re.I)
        title = m.group(1).strip() if m else None
    return {
        "origin": origin,
        "at": datetime.now(timezone.utc).isoformat(),
        "url": str(r.request.url),
        "http_status": r.status_code,
        "elapsed_ms": round(elapsed_s * 1000, 1),
        "http_version": r.http_version,
        "server": r.headers.get("server"),
        "headers": {k: v for k, v in r.headers.items() if k.lower() in SAFE_HEADERS},
        "html_title": title,
        "body_excerpt": _sanitize(r.text),
    }


class LotteryDataProvider(ABC):
    name: str
    kind: str  # api | file | external
    official: bool
    description: str

    @abstractmethod
    def fetch_latest(self) -> DrawIn: ...

    @abstractmethod
    def fetch_contest(self, n: int) -> DrawIn: ...


class HttpPolicyMixin:
    """Política de erros HTTP comum a todos os provedores remotos (ver docstring do módulo)."""

    max_retries: int
    backoff_base: float
    retry_after_max: float
    sleep = staticmethod(time.sleep)
    origin: str = "backend"
    last_diagnostics: dict | None = None
    http: httpx.Client

    def _setup_http(self, client, sleep, origin, timeout, retries, backoff, retry_after_max):
        self.max_retries = retries
        self.backoff_base = backoff
        self.retry_after_max = retry_after_max
        self.sleep = sleep
        self.origin = origin
        self.last_diagnostics = None
        self.http = client or httpx.Client(timeout=timeout, headers={"Accept": "application/json",
                                                                     "User-Agent": "LotoIntelligenceLab/1.0"})

    def _get_json(self, url: str):
        attempt = 0
        while True:
            attempt += 1
            t0 = time.monotonic()
            try:
                r = self.http.get(url)
            except httpx.TimeoutException as e:
                self.last_diagnostics = {"origin": self.origin, "url": url, "error": "timeout", "attempt": attempt}
                if attempt <= self.max_retries:
                    self.sleep(self.backoff_base * 2 ** (attempt - 1))
                    continue
                raise ProviderError("timeout", f"Tempo esgotado após {attempt} tentativas: {e}", diagnostics=self.last_diagnostics) from e
            except httpx.ConnectError as e:
                kind, msg = _classify_connect_error(e)
                self.last_diagnostics = {"origin": self.origin, "url": url, "error": kind, "detail": msg}
                raise ProviderError(kind, msg, diagnostics=self.last_diagnostics) from e
            except httpx.HTTPError as e:
                self.last_diagnostics = {"origin": self.origin, "url": url, "error": "network", "detail": str(e)}
                raise ProviderError("network", f"Falha de rede: {type(e).__name__}: {e}", diagnostics=self.last_diagnostics) from e

            diag = response_diagnostics(r, time.monotonic() - t0, self.origin)
            diag["attempt"] = attempt
            self.last_diagnostics = diag
            code = r.status_code
            if code == 200:
                try:
                    return r.json()
                except ValueError as e:
                    raise ProviderError("invalid_response", "Resposta 200 sem JSON válido", 200, diagnostics=diag) from e
            if code == 403:
                who = f" ({diag['html_title']})" if diag.get("html_title") else ""
                raise ProviderError("forbidden", f"Acesso negado (HTTP 403) pela borda de {diag.get('server') or 'servidor'}{who}",
                                    403, diagnostics=diag)
            if code == 404:
                raise ProviderError("not_found", "Recurso não encontrado (HTTP 404)", 404, diagnostics=diag)
            if code == 429:
                ra = _retry_after_seconds(r.headers.get("retry-after"))
                wait = min(self.retry_after_max, ra if ra is not None else self.backoff_base * 2 ** (attempt - 1))
                if attempt <= self.max_retries:
                    self.sleep(wait)
                    continue
                raise ProviderError("rate_limited", f"Limite de requisições (HTTP 429) após {attempt} tentativas", 429,
                                    retry_after=ra, diagnostics=diag)
            if code in (500, 502, 503, 504):
                if attempt <= self.max_retries:
                    self.sleep(self.backoff_base * 2 ** (attempt - 1))
                    continue
                raise ProviderError("server_error", f"Erro do servidor (HTTP {code}) após {attempt} tentativas", code, diagnostics=diag)
            raise ProviderError("http_error", f"Resposta HTTP inesperada: {code}", code, diagnostics=diag)



class CaixaInternalApiProvider(HttpPolicyMixin, LotteryDataProvider):
    name = "caixa_api"
    kind = "api"
    official = True
    description = "API interna do portal de loterias da CAIXA (não documentada, sem garantia de disponibilidade)"

    def __init__(self, lottery: str, client: httpx.Client | None = None, sleep=time.sleep, origin: str = "backend"):
        s = get_settings()
        self.lottery = lottery
        self.base = f"{s.caixa_api_base}/{lottery}"
        self._setup_http(client, sleep, origin, s.caixa_timeout_s, s.caixa_max_retries, s.caixa_backoff_base_s,
                         s.caixa_retry_after_max_s)

    # compatibilidade: payload bruto
    def latest(self) -> dict:
        return self._get_json(self.base)

    def contest(self, n: int) -> dict:
        return self._get_json(f"{self.base}/{n}")

    def fetch_latest(self) -> DrawIn:
        return parse_caixa(self.latest())

    def fetch_contest(self, n: int) -> DrawIn:
        return parse_caixa(self.contest(n))


def _retry_after_seconds(v: str | None) -> float | None:
    if not v:
        return None
    try:
        return max(0.0, float(v))
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime

            return max(0.0, (parsedate_to_datetime(v) - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError):
            return None


def _classify_connect_error(e: Exception) -> tuple[str, str]:
    cause = e
    seen = set()
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        if isinstance(cause, socket.gaierror):
            return "dns", f"Falha de resolução DNS: {cause}"
        if isinstance(cause, ssl.SSLError):
            return "tls", f"Falha TLS/certificado: {cause}"
        cause = cause.__cause__ or cause.__context__
    text = str(e).lower()
    if "name or service not known" in text or "getaddrinfo" in text or "nodename nor servname" in text or "temporary failure in name resolution" in text:
        return "dns", f"Falha de resolução DNS: {e}"
    if "certificate" in text or "ssl" in text or "tls" in text:
        return "tls", f"Falha TLS/certificado: {e}"
    return "network", f"Falha de conexão: {e}"


# ---------------------------------------------------------------------------
# Arquivo oficial (portal CAIXA > Download de resultados)
# ---------------------------------------------------------------------------


@dataclass
class ParsedFile:
    sha256: str
    file_format: str
    rows: int
    items: list[DrawIn] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)


def _norm(h) -> str:
    return re.sub(r"[^a-z0-9]", "", str(h or "").lower().replace("ç", "c").replace("ã", "a").replace("á", "a"))


class CaixaOfficialFileProvider:
    """Lê o arquivo oficial de resultados (XLSX publicado pela CAIXA, ou CSV no mesmo leiaute).

    Colunas obrigatórias: Concurso, Data Sorteio, Bola1..Bola15. As demais
    colunas (rateio, arrecadação etc.) são ignoradas na importação de dezenas.
    """

    name = "caixa_arquivo_oficial"
    kind = "file"
    official = True
    description = "Arquivo oficial de resultados baixado do portal da CAIXA e enviado por um administrador"

    def parse(self, content: bytes, filename: str, drawn: int = 15) -> ParsedFile:
        sha = hashlib.sha256(content).hexdigest()
        if content[:4] == b"PK\x03\x04":
            fmt, rows = "xlsx", self._xlsx_rows(content)
        else:
            fmt, rows = "csv", self._csv_rows(content)
        pf = ParsedFile(sha256=sha, file_format=fmt, rows=max(0, len(rows) - 1))
        if not rows:
            pf.errors.append("Arquivo vazio")
            return pf
        header = [_norm(h) for h in rows[0]]
        pf.columns = [str(h) for h in rows[0]]
        idx = {h: i for i, h in enumerate(header)}
        need = ["concurso"] + [f"bola{i}" for i in range(1, drawn + 1)]
        missing = [c for c in need if c not in idx]
        date_col = next((idx[c] for c in ("datasorteio", "data", "dataapuracao") if c in idx), None)
        dezenas_col = idx.get("dezenas")
        if missing and dezenas_col is None:
            pf.errors.append(f"Colunas ausentes no arquivo: {', '.join(missing)}")
            return pf
        seen = set()
        for line, row in enumerate(rows[1:], start=2):
            if not any(str(c).strip() for c in row if c is not None):
                continue
            try:
                def cell(i):
                    return row[i] if i is not None and i < len(row) else None
                contest = _to_int(cell(idx["concurso"]), "concurso")
                if dezenas_col is not None and missing:
                    nums = [int(x) for x in re.split(r"[\s,;-]+", str(cell(dezenas_col)).strip()) if x]
                else:
                    nums = [_to_int(cell(idx[f"bola{i}"]), f"Bola{i}") for i in range(1, drawn + 1)]
                d = DrawIn(contest, parse_date(cell(date_col)) if date_col is not None else None, nums,
                           draw_order=list(nums) if not (dezenas_col is not None and missing) else None,
                           prizes=_file_prizes(cell, idx))
                if d.contest in seen:
                    raise ValidationError(f"concurso {d.contest} repetido no arquivo")
                seen.add(d.contest)
                pf.items.append(d)
            except (ValueError, KeyError, TypeError) as e:
                pf.errors.append(f"linha {line}: {e}")
        return pf

    @staticmethod
    def _xlsx_rows(content: bytes) -> list[list]:
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return [list(r) for r in ws.iter_rows(values_only=True)]

    @staticmethod
    def _csv_rows(content: bytes) -> list[list]:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
        sample = text[:2048]
        delim = ";" if sample.count(";") > sample.count(",") else ","
        return [r for r in csv.reader(io.StringIO(text), delimiter=delim)]


def _money(v) -> float | None:
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = re.sub(r"[^0-9,.-]", "", str(v))
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _file_prizes(cell, idx) -> list[dict] | None:
    out = []
    for k in (15, 14, 13, 12, 11):
        gi, ri = idx.get(f"ganhadores{k}acertos"), idx.get(f"rateio{k}acertos")
        if gi is None and ri is None:
            continue
        g = cell(gi)
        try:
            winners = int(float(str(g).strip())) if g is not None and str(g).strip() != "" else None
        except ValueError:
            winners = None
        out.append({"hits": k, "winners": winners, "prize": _money(cell(ri))})
    return out or None


def _to_int(v, what: str) -> int:
    if v is None or str(v).strip() == "":
        raise ValidationError(f"{what} vazio")
    if isinstance(v, float):
        if not v.is_integer():
            raise ValidationError(f"{what} não inteiro: {v}")
        return int(v)
    return int(str(v).strip())


# ---------------------------------------------------------------------------
# Fonte independente: loteriascaixa-api (github.com/guto-alves/loterias-api)
# ---------------------------------------------------------------------------


def parse_loteriascaixa(d: dict, lottery_slug: str = "lotofacil") -> DrawIn:
    """Leiaute de https://loteriascaixa-api.herokuapp.com/api/<loteria>[/<n>|/latest] (verificado em 01/12/2026)."""
    if not isinstance(d, dict):
        raise ValidationError("Resposta não é um objeto JSON")
    lot = str(d.get("loteria", "")).lower()
    if lot and lot != lottery_slug.split("-")[0]:
        raise ValidationError(f"Modalidade inesperada na resposta: {lot}")
    try:
        contest = int(d["concurso"])
        nums = [int(x) for x in d["dezenas"]]
    except (KeyError, TypeError, ValueError) as e:
        raise ValidationError(f"Campos obrigatórios ausentes ou inválidos: {e}") from e
    order = d.get("dezenasOrdemSorteio")
    try:
        order = [int(x) for x in order] if order else None
    except (TypeError, ValueError):
        order = None
    if order and sorted(order) != sorted(nums):
        raise ValidationError(f"Concurso {contest}: ordem do sorteio não contém as mesmas dezenas")
    prizes = []
    for p in d.get("premiacoes") or []:
        m = re.match(r"\s*(\d+)", str(p.get("descricao", "")))
        if not m:
            continue
        prizes.append({"hits": int(m.group(1)), "winners": p.get("ganhadores"),
                       "prize": float(p["valorPremio"]) if p.get("valorPremio") is not None else None})
    return DrawIn(contest, parse_date(d.get("data")), nums, draw_order=order, prizes=prizes or None,
                  location=(str(d.get("local"))[:160] if d.get("local") else None),
                  special=1 if d.get("concursoEspecial") else None)


class IndependentApiProvider(HttpPolicyMixin, LotteryDataProvider):
    """Fonte INDEPENDENTE (não oficial). Os dados dela permanecem classificados como
    independentes até conferência documental com a CAIXA.

    Origem declarada pelo próprio projeto: coleta do portal da CAIXA. Por isso NÃO
    conta como confirmação independente de outra fonte que também derive da CAIXA.
    """

    kind = "independent"
    official = False
    origin_of_data = "portal CAIXA (coleta do fornecedor)"

    def __init__(self, lottery: str, name: str = "loteriascaixa-api",
                 base: str | None = None, client: httpx.Client | None = None, sleep=time.sleep, origin: str = "backend"):
        s = get_settings()
        self.lottery = lottery
        self.name = f"independente:{name}"
        self.base = f"{(base or s.independent_api_base).rstrip('/')}/{lottery.split('-')[0]}"
        self.description = f"Fonte independente '{name}' (não oficial)"
        self._setup_http(client, sleep, origin, s.independent_timeout_s, s.independent_max_retries,
                         s.independent_backoff_base_s, s.caixa_retry_after_max_s)

    def fetch_latest(self) -> DrawIn:
        return parse_loteriascaixa(self._get_json(f"{self.base}/latest"), self.lottery)

    def fetch_contest(self, n: int) -> DrawIn:
        return parse_loteriascaixa(self._get_json(f"{self.base}/{n}"), self.lottery)

    def fetch_all(self) -> list[dict]:
        """Histórico completo numa só chamada (suportado pelo fornecedor). Retorna os itens brutos."""
        data = self._get_json(self.base)
        if not isinstance(data, list):
            raise ProviderError("invalid_response", "Histórico completo: resposta não é uma lista", 200,
                                diagnostics=self.last_diagnostics)
        return data


def independent_provider(lottery: str, **kw) -> IndependentApiProvider | None:
    s = get_settings()
    if not s.independent_enabled:
        return None
    return IndependentApiProvider(lottery, name=s.independent_name, **kw)


# ---------------------------------------------------------------------------
# Fornecedor independente (opcional, desabilitado por padrão)
# ---------------------------------------------------------------------------


class ExternalProvider(LotteryDataProvider):
    """Fornecedor independente configurável. NÃO é oficial.

    Espera um endpoint JSON ``{url}/{contest}`` com campos ``contest``, ``date`` e
    ``numbers`` (ou o mesmo leiaute da CAIXA). Os resultados obtidos são gravados
    apenas como observações para comparação — nunca substituem nem preenchem a
    base oficial.
    """

    kind = "external"
    official = False

    def __init__(self, name: str, url: str, client: httpx.Client | None = None):
        self.name = f"externo:{name}"
        self.url = url.rstrip("/")
        self.description = f"Fornecedor independente '{name}' (não oficial)"
        self.http = client or httpx.Client(timeout=20, headers={"Accept": "application/json", "User-Agent": "LotoIntelligenceLab/1.0"})

    def _get(self, url: str) -> DrawIn:
        r = self.http.get(url)
        if r.status_code != 200:
            raise ProviderError("http_error", f"Fornecedor externo respondeu {r.status_code}", r.status_code)
        d = r.json()
        if "listaDezenas" in d:
            return parse_caixa(d)
        return DrawIn(int(d["contest"]), parse_date(d.get("date")), [int(x) for x in d["numbers"]])

    def fetch_latest(self) -> DrawIn:
        return self._get(f"{self.url}/latest")

    def fetch_contest(self, n: int) -> DrawIn:
        return self._get(f"{self.url}/{n}")


def external_provider() -> ExternalProvider | None:
    s = get_settings()
    if not s.external_provider_enabled or not s.external_provider_url:
        return None
    return ExternalProvider(s.external_provider_name or "fornecedor", s.external_provider_url)
