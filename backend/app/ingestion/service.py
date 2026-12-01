"""Coleta, validação e gravação de resultados — multifonte e rastreável.

Regras invariáveis:
- Nunca inventar resultados. Falha de fonte = ImportLog com status "failed".
- Uma falha HTTP nunca é tratada como sincronização bem-sucedida.
- Concurso existente com as mesmas dezenas = duplicado (ignorado; importação idempotente).
- Concurso existente com dezenas/data divergentes = conflito em ``draw_revisions``
  (pendente de revisão), sem sobrescrever o dado atual.
- Toda informação recebida de qualquer fonte vira uma ``DrawObservation``
  (proveniência e comparação entre fontes).
- Após HTTP 403, a API interna da CAIXA é suspensa por ``caixa_403_cooldown_hours``:
  a rotina automática não insiste; um administrador pode testar a conexão.
"""
from __future__ import annotations

import csv
import io
import logging
import time
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ingestion.providers import (
    CaixaInternalApiProvider,
    CaixaOfficialFileProvider,
    DrawIn,
    ProviderError,
    ValidationError,
    external_provider,
    parse_caixa,
    parse_date,
)
from app.lotteries.registry import LotteryRules, get_rules
from app.models import Draw, DrawObservation, DrawRevision, ImportLog, ProviderState

log = logging.getLogger("loto.ingestion")

# compatibilidade com o nome usado anteriormente
CaixaClient = CaixaInternalApiProvider
__all__ = ["DrawIn", "ValidationError", "parse_caixa", "parse_date", "CaixaClient"]

PROVIDERS = {
    "caixa_api": {"kind": "api", "official": True, "label": "API interna do portal CAIXA",
                  "note": "Integração não documentada e sem garantia de disponibilidade."},
    "caixa_arquivo_oficial": {"kind": "file", "official": True, "label": "Arquivo oficial de resultados (portal CAIXA)",
                              "note": "XLSX/CSV baixado em 'Download de resultados' e enviado por um administrador."},
    "independente:loteriascaixa-api": {
        "kind": "independent", "official": False, "label": "loteriascaixa-api (fonte independente)",
        "note": "API pública e gratuita mantida por terceiros (github.com/guto-alves/loterias-api). Não oficial e sem "
                "garantia de funcionamento. Coleta os dados do portal da CAIXA, portanto não é confirmação independente da CAIXA.",
        "origin": "portal CAIXA"},
    "csv_manual": {"kind": "file", "official": False, "label": "Importação manual por CSV",
                   "note": "Origem declarada pelo administrador; não identificada como arquivo oficial."},
}


def now() -> datetime:
    return datetime.now(timezone.utc)


def validate_draw(rules: LotteryRules, d: DrawIn) -> DrawIn:
    if not isinstance(d.contest, int) or d.contest < 1:
        raise ValidationError(f"Concurso inválido: {d.contest}")
    if len(d.numbers) != rules.drawn:
        raise ValidationError(f"Concurso {d.contest}: esperado {rules.drawn} dezenas, recebido {len(d.numbers)}")
    if len(set(d.numbers)) != len(d.numbers):
        raise ValidationError(f"Concurso {d.contest}: dezenas repetidas")
    if any(not 1 <= n <= rules.universe for n in d.numbers):
        raise ValidationError(f"Concurso {d.contest}: dezena fora do intervalo 1–{rules.universe}")
    if d.draw_date and d.draw_date > date.today() + timedelta(days=1):
        raise ValidationError(f"Concurso {d.contest}: data no futuro")
    d.numbers = sorted(d.numbers)
    return d


# ---------------------------------------------------------------------------
# Estado dos provedores
# ---------------------------------------------------------------------------


def provider_state(db: Session, lottery: str, name: str) -> ProviderState:
    st = db.scalar(select(ProviderState).where(ProviderState.lottery == lottery, ProviderState.name == name))
    if not st:
        meta = PROVIDERS.get(name, {"kind": "independent" if name.startswith("independente:") else "external", "official": False})
        st = ProviderState(lottery=lottery, name=name, kind=meta["kind"], official=meta["official"], enabled=True,
                           status="unknown", consecutive_failures=0, records_last_run=0)
        db.add(st)
        db.commit()
    return st


def _record_failure(db: Session, st: ProviderState, err: ProviderError) -> None:
    st.last_attempt_at = now()
    st.last_http_status = err.http_status
    st.last_error_kind = err.kind
    st.last_error = str(err)[:1000]
    st.consecutive_failures = (st.consecutive_failures or 0) + 1
    st.records_last_run = 0
    if err.kind == "forbidden":
        hours = get_settings().caixa_403_cooldown_hours
        st.status = "blocked"
        st.suspended_until = now() + timedelta(hours=hours)
        log.warning("ALERTA fonte bloqueada", extra={"provider": st.name, "http_status": 403, "suspended_hours": hours})
    elif err.kind == "rate_limited":
        st.status = "degraded"
        if err.retry_after:
            st.suspended_until = now() + timedelta(seconds=min(err.retry_after, 3600))
    else:
        st.status = "unavailable"
        cfg = get_settings()
        if st.consecutive_failures >= cfg.circuit_failure_threshold:
            # circuit breaker: abre após N falhas seguidas; após o intervalo, uma tentativa (meio-aberto)
            st.suspended_until = now() + timedelta(minutes=cfg.circuit_open_minutes)
            log.warning("circuit breaker aberto", extra={"provider": st.name, "failures": st.consecutive_failures,
                                                         "minutes": cfg.circuit_open_minutes})
    db.commit()


def _record_success(db: Session, st: ProviderState, records: int, http_status: int = 200, latest: int | None = None) -> None:
    t = now()
    st.last_attempt_at = t
    st.last_success_at = t
    st.last_http_status = http_status
    st.last_error_kind = None
    st.last_error = None
    st.consecutive_failures = 0
    st.suspended_until = None
    st.status = "ok"
    st.records_last_run = records
    if latest:
        st.latest_contest_seen = max(latest, st.latest_contest_seen or 0)
    db.commit()


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def is_suspended(st: ProviderState) -> bool:
    su = _aware(st.suspended_until)
    return bool(su and su > now())


# ---------------------------------------------------------------------------
# Gravação (comum a todas as fontes)
# ---------------------------------------------------------------------------


def _finish(db: Session, lg: ImportLog, message: str | None = None) -> ImportLog:
    lg.finished_at = now()
    if lg.status == "running":
        if lg.errors and lg.inserted:
            lg.status = "partial"
        elif lg.errors and not lg.inserted and not lg.duplicates:
            lg.status = "failed"
        else:
            lg.status = "success"
    lg.message = message
    if lg.started_at:
        lg.duration_ms = int((lg.finished_at - _aware(lg.started_at)).total_seconds() * 1000)
    db.commit()
    log.info("import finished", extra={"import_id": lg.id, "provider": lg.provider, "status": lg.status, "inserted": lg.inserted,
                                       "duplicates": lg.duplicates, "conflicts": lg.conflicts})
    return lg


STATUS_OFFICIAL = "oficial_validado"
STATUS_INDEPENDENT = "independente"
STATUS_PENDING = "aguardando_validacao"
STATUS_DIVERGENT = "divergencia"
STATUS_REJECTED = "rejeitado"
STATUS_LABELS = {STATUS_OFFICIAL: "OFICIAL VALIDADO", STATUS_INDEPENDENT: "FONTE INDEPENDENTE",
                 STATUS_PENDING: "AGUARDANDO VALIDAÇÃO", STATUS_DIVERGENT: "DIVERGÊNCIA IDENTIFICADA",
                 STATUS_REJECTED: "REJEITADO"}


def source_is_official(source: str) -> bool:
    return PROVIDERS.get(source, {}).get("official", False)


def classify_source(source: str) -> str:
    if source_is_official(source):
        return STATUS_OFFICIAL
    if source.startswith("independente:") or source.startswith("externo:"):
        return STATUS_INDEPENDENT
    return STATUS_PENDING


def _observe(db: Session, lottery: str, d: DrawIn, provider: str, official: bool, lg: ImportLog) -> None:
    obs = db.scalar(select(DrawObservation).where(DrawObservation.lottery == lottery, DrawObservation.contest == d.contest,
                                                  DrawObservation.provider == provider))
    if obs:
        if sorted(obs.numbers) != d.numbers or (d.draw_date and obs.draw_date != d.draw_date):
            # a própria fonte mudou o que informava: guarda a nova versão sem apagar a anterior
            lg.validation = {**(lg.validation or {}), "source_changed": [*(lg.validation or {}).get("source_changed", []), d.contest]}
        elif d.prizes and not obs.prizes:
            obs.prizes = d.prizes
        return
    db.add(DrawObservation(lottery=lottery, contest=d.contest, provider=provider, official=official,
                           numbers=d.numbers, draw_date=d.draw_date, import_log_id=lg.id,
                           draw_order=d.draw_order, prizes=d.prizes))


def _note(lg: ImportLog, key: str, value, cap: int = 200) -> None:
    v = dict(lg.validation or {})
    lst = list(v.get(key, []))
    if len(lst) < cap:
        lst.append(value)
    v[key] = lst
    v[f"{key}_count"] = v.get(f"{key}_count", 0) + 1
    lg.validation = v


def _prizes_differ(a: list | None, b: list | None) -> list[int]:
    if not a or not b:
        return []
    ma = {p["hits"]: p for p in a}
    out = []
    for p in b:
        q = ma.get(p["hits"])
        if not q:
            continue
        if (p.get("winners") is not None and q.get("winners") is not None and int(p["winners"]) != int(q["winners"])) or \
           (p.get("prize") is not None and q.get("prize") is not None and abs(float(p["prize"]) - float(q["prize"])) > 0.01):
            out.append(p["hits"])
    return out


def store(db: Session, rules: LotteryRules, items: list[DrawIn], lg: ImportLog, source: str, detail: str | None = None,
          official: bool | None = None, write_draws: bool = True, commit: bool = True) -> dict:
    """Grava resultados validados. Retorna os concursos inseridos, validados oficialmente e divergentes."""
    official = PROVIDERS.get(source, {}).get("official", False) if official is None else official
    status_new = STATUS_OFFICIAL if official else classify_source(source)
    out = {"inserted": [], "validated": [], "diverged": []}
    for d in items:
        _observe(db, rules.slug, d, source, official, lg)
        existing = db.scalar(select(Draw).where(Draw.lottery == rules.slug, Draw.contest == d.contest))
        if existing:
            same = sorted(existing.numbers) == d.numbers and (d.draw_date is None or existing.draw_date == d.draw_date)
            if same:
                lg.duplicates += 1
                if official and existing.validation_status != STATUS_OFFICIAL:
                    # conferência documental: concurso, data e dezenas conferem; a proveniência original é mantida
                    existing.validation_status = STATUS_OFFICIAL
                    existing.official_source = source
                    existing.official_detail = (detail or "")[:255] or None
                    existing.official_validated_at = now()
                    out["validated"].append(d.contest)
                    if d.draw_order and existing.numbers_draw_order and list(d.draw_order) != list(existing.numbers_draw_order) \
                            and list(d.draw_order) != sorted(d.draw_order):
                        _note(lg, "order_differs", d.contest)
                    diff = _prizes_differ(existing.prizes, d.prizes)
                    if diff:
                        _note(lg, "prizes_differ", {"contest": d.contest, "tiers": diff})
                    if d.prizes:
                        existing.prizes, existing.prizes_source = d.prizes, source
                elif official and d.prizes and existing.prizes_source != source and not source_is_official(existing.prizes_source or ""):
                    existing.prizes, existing.prizes_source = d.prizes, source
                elif not official and d.prizes and not existing.prizes:
                    existing.prizes, existing.prizes_source = d.prizes, source
            else:
                pending = db.scalars(select(DrawRevision.new_numbers).where(DrawRevision.draw_id == existing.id,
                                                                            DrawRevision.status == "pending")).all()
                if d.numbers not in [sorted(p) for p in pending]:
                    db.add(DrawRevision(draw_id=existing.id, old_numbers=existing.numbers, new_numbers=d.numbers,
                                        old_date=existing.draw_date, new_date=d.draw_date, source=source))
                if official or existing.validation_status != STATUS_OFFICIAL:
                    existing.validation_status = STATUS_DIVERGENT
                lg.conflicts += 1
                out["diverged"].append(d.contest)
            continue
        if not write_draws:
            lg.ignored = (lg.ignored or 0) + 1
            continue
        db.add(Draw(lottery=rules.slug, contest=d.contest, draw_date=d.draw_date, numbers=d.numbers,
                    numbers_draw_order=d.draw_order, source=source, source_detail=detail, import_log_id=lg.id,
                    validation_status=status_new, prizes=d.prizes, prizes_source=source if d.prizes else None,
                    location=d.location,
                    official_source=source if official else None, official_detail=(detail or "")[:255] if official else None,
                    official_validated_at=now() if official else None))
        lg.inserted += 1
        out["inserted"].append(d.contest)
    if commit:
        db.commit()
    else:
        db.flush()
    return out


def _preview(db: Session, rules: LotteryRules, items: list[DrawIn]) -> dict:
    existing = {c: (sorted(n), dt, vs) for c, n, dt, vs in db.execute(
        select(Draw.contest, Draw.numbers, Draw.draw_date, Draw.validation_status).where(Draw.lottery == rules.slug)).all()}
    new, dup, conf, to_validate = 0, 0, [], 0
    for d in items:
        e = existing.get(d.contest)
        if not e:
            new += 1
        elif e[0] == d.numbers and (d.draw_date is None or e[1] == d.draw_date):
            dup += 1
            if e[2] != STATUS_OFFICIAL:
                to_validate += 1
        else:
            conf.append({"contest": d.contest, "current": e[0], "file": d.numbers,
                         "current_date": str(e[1]) if e[1] else None, "file_date": str(d.draw_date) if d.draw_date else None})
    contests = sorted(d.contest for d in items)
    gaps = [n for n in range(contests[0], contests[-1] + 1) if n not in set(contests)] if contests else []
    return {"rows_valid": len(items), "new": new, "duplicates": dup, "conflicts": len(conf), "conflict_samples": conf[:20],
            "would_validate": to_validate,
            "first_contest": contests[0] if contests else None, "last_contest": contests[-1] if contests else None,
            "gaps_in_file": gaps[:100], "gaps_in_file_count": len(gaps)}


# ---------------------------------------------------------------------------
# Fonte 1 — API interna da CAIXA
# ---------------------------------------------------------------------------


def sync_caixa(db: Session, lottery: str, client: CaixaInternalApiProvider | None = None, max_fetch: int = 100,
               delay_s: float | None = None, force: bool = False, user_id: int | None = None) -> ImportLog:
    rules = get_rules(lottery)
    st = provider_state(db, lottery, "caixa_api")
    lg = ImportLog(lottery=lottery, source="caixa_api", provider="caixa_api", errors=[], user_id=user_id, started_at=now())
    db.add(lg)
    db.commit()
    if is_suspended(st) and not force:
        lg.status = "skipped"
        lg.error_kind = "suspended"
        lg.http_status = st.last_http_status
        return _finish(db, lg, f"API da CAIXA suspensa até {_aware(st.suspended_until).isoformat()} após {st.last_error_kind} "
                               f"(HTTP {st.last_http_status}). Use 'Testar conexão' ou importe o arquivo oficial.")
    provider = client or CaixaInternalApiProvider(lottery)
    delay_s = get_settings().caixa_fetch_delay_s if delay_s is None else delay_s
    try:
        latest = validate_draw(rules, provider.fetch_latest())
    except ProviderError as e:
        return _fail(db, lg, st, e)
    except ValidationError as e:
        lg.status = "failed"
        lg.error_kind = "invalid_response"
        lg.http_status = 200
        lg.errors = [f"Resposta recebida, mas reprovada na validação: {e}"]
        lg.diagnostics = getattr(provider, "last_diagnostics", None)
        _record_failure(db, st, ProviderError("invalid_response", str(e), 200))
        return _finish(db, lg, "A fonte respondeu com dados inválidos; nada foi gravado.")
    lg.http_status = 200
    have = set(db.scalars(select(Draw.contest).where(Draw.lottery == lottery)))
    all_missing = [n for n in range(1, latest.contest) if n not in have]
    missing = all_missing[-max_fetch:]
    items = [latest]
    stopped = None
    for n in missing:
        try:
            items.append(validate_draw(rules, provider.fetch_contest(n)))
        except ProviderError as e:
            lg.errors = [*lg.errors, f"concurso {n}: {e.kind}: {e}"]
            if e.kind in ("forbidden", "rate_limited", "dns", "tls", "network"):
                stopped = e
                break
        except ValidationError as e:
            lg.errors = [*lg.errors, f"concurso {n}: {e}"]
        if delay_s:
            time.sleep(delay_s)
    lg.result = store(db, rules, items, lg, "caixa_api", provider.base)
    if stopped:
        _record_failure(db, st, stopped)
        lg.error_kind = stopped.kind
    else:
        _record_success(db, st, records=len(items), latest=latest.contest)
    lg.diagnostics = getattr(provider, "last_diagnostics", None)
    remaining = len(all_missing) - (len(items) - 1)
    return _finish(db, lg, f"{remaining} concursos ainda pendentes; execute novamente." if remaining > 0 else None)


def _fail(db: Session, lg: ImportLog, st: ProviderState, e: ProviderError) -> ImportLog:
    lg.status = "failed"
    lg.error_kind = e.kind
    lg.http_status = e.http_status
    lg.diagnostics = e.diagnostics
    lg.errors = [f"Fonte oficial indisponível: {e.kind}: {e}"]
    _record_failure(db, st, e)
    hint = {
        "forbidden": f"A CAIXA recusou o acesso deste servidor (HTTP 403). Novas tentativas automáticas suspensas por "
                     f"{get_settings().caixa_403_cooldown_hours:g} h. Importe o arquivo oficial de resultados.",
        "rate_limited": "Limite de requisições atingido; nova tentativa após o intervalo indicado pela fonte.",
        "dns": "Falha de DNS ao resolver o servidor da CAIXA.",
        "tls": "Falha TLS/certificado ao conectar à CAIXA.",
    }.get(e.kind, "Fonte oficial indisponível. Utilize a importação do arquivo oficial ou manual por CSV.")
    return _finish(db, lg, hint)


def test_connection(db: Session, lottery: str, client: CaixaInternalApiProvider | None = None, user_id: int | None = None) -> dict:
    """Uma requisição à API interna (ignora a suspensão), sem gravar resultados."""
    get_rules(lottery)
    st = provider_state(db, lottery, "caixa_api")
    provider = client or CaixaInternalApiProvider(lottery, origin="backend (teste de conexão)")
    provider.max_retries = 0
    lg = ImportLog(lottery=lottery, source="caixa_api", provider="caixa_api", errors=[], user_id=user_id,
                   started_at=now(), dry_run=True)
    db.add(lg)
    db.commit()
    result: dict
    try:
        d = provider.fetch_latest()
        validate_draw(get_rules(lottery), d)
        _record_success(db, st, records=0, latest=d.contest)
        lg.status, lg.http_status = "success", 200
        result = {"ok": True, "latest_contest": d.contest, "latest_date": str(d.draw_date) if d.draw_date else None}
    except ProviderError as e:
        _record_failure(db, st, e)
        lg.status, lg.http_status, lg.error_kind, lg.errors = "failed", e.http_status, e.kind, [str(e)]
        result = {"ok": False, "error_kind": e.kind, "http_status": e.http_status, "message": str(e)}
    except ValidationError as e:
        lg.status, lg.http_status, lg.error_kind, lg.errors = "failed", 200, "invalid_response", [str(e)]
        result = {"ok": False, "error_kind": "invalid_response", "http_status": 200, "message": str(e)}
    lg.diagnostics = provider.last_diagnostics
    _finish(db, lg, "Teste de conexão (nenhum resultado gravado)")
    return {**result, "diagnostics": provider.last_diagnostics, "provider": provider_status_dict(st), "import_id": lg.id}


# ---------------------------------------------------------------------------
# Fonte 2 — arquivo oficial (XLSX/CSV) e importação manual por CSV
# ---------------------------------------------------------------------------


def import_official_file(db: Session, lottery: str, content: bytes, filename: str, user_id: int | None,
                         dry_run: bool = True, source: str = "caixa_arquivo_oficial") -> dict:
    """Valida e (opcionalmente) consolida um arquivo de resultados.

    ``dry_run=True`` apenas valida e mostra o que aconteceria (novos, duplicados,
    conflitos); nada é gravado em ``draws``. A consolidação exige zero linhas inválidas.
    """
    rules = get_rules(lottery)
    pf = CaixaOfficialFileProvider().parse(content, filename, rules.drawn)
    valid, invalid = [], list(pf.errors)
    for d in pf.items:
        try:
            valid.append(validate_draw(rules, d))
        except ValidationError as e:
            invalid.append(str(e))
    preview = _preview(db, rules, valid)
    lg = ImportLog(lottery=lottery, source=source, provider=source, errors=invalid[:200], rejected=len(invalid),
                   file_name=filename[:255], file_sha256=pf.sha256, user_id=user_id, dry_run=dry_run, started_at=now(),
                   validation={"format": pf.file_format, "rows": pf.rows, "columns": pf.columns[:40], **preview})
    db.add(lg)
    db.commit()
    already = db.scalar(select(ImportLog.id).where(ImportLog.file_sha256 == pf.sha256, ImportLog.dry_run.is_(False),
                                                   ImportLog.status.in_(("success", "partial")), ImportLog.id != lg.id).limit(1))
    if dry_run:
        lg.status = "validated" if not invalid else "invalid"
        _finish(db, lg, "Validação prévia: nenhum dado foi gravado.")
    elif invalid:
        lg.status = "failed"
        _finish(db, lg, "Arquivo rejeitado: há linhas inválidas. Nada foi gravado.")
    else:
        lg.result = store(db, rules, valid, lg, source, f"{filename} sha256:{pf.sha256}", official=PROVIDERS[source]["official"])
        st = provider_state(db, lottery, source)
        _record_success(db, st, records=lg.inserted, latest=preview["last_contest"])
        _finish(db, lg)
    return {"import": _log_dict(lg), "sha256": pf.sha256, "format": pf.file_format, "rows": pf.rows,
            "invalid_rows": len(invalid), "invalid_samples": invalid[:20], "preview": preview,
            "previously_imported_import_id": already, "dry_run": dry_run, "_result": getattr(lg, "result", None)}


def import_csv(db: Session, lottery: str, content: str, filename: str = "upload.csv", strict: bool = True,
               user_id: int | None = None) -> ImportLog:
    """Importação manual por CSV (fonte 'csv_manual', não identificada como oficial).

    Formatos: ``concurso,data,dezenas`` ou ``concurso,data,d1..d15`` / ``bola1..bola15``.
    """
    import hashlib

    rules = get_rules(lottery)
    raw = content.encode("utf-8")
    lg = ImportLog(lottery=lottery, source="csv_manual", provider="csv_manual", errors=[], file_name=filename[:255],
                   file_sha256=hashlib.sha256(raw).hexdigest(), user_id=user_id, started_at=now())
    db.add(lg)
    db.commit()
    sample = content[:2048]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(content), delimiter=delim)
    fields = [f.strip().lower() for f in (reader.fieldnames or [])]
    reader.fieldnames = fields
    if "concurso" not in fields:
        lg.status = "failed"
        lg.errors = ["Cabeçalho sem coluna 'concurso'"]
        return _finish(db, lg, "Arquivo rejeitado")
    ball_cols = [c for c in fields if c.startswith(("bola", "d")) and c[-1].isdigit() and c not in ("data",)]
    items, errors, seen = [], [], set()
    for line, row in enumerate(reader, start=2):
        try:
            if "dezenas" in row and row["dezenas"]:
                nums = [int(x) for x in row["dezenas"].replace("-", " ").replace(",", " ").split()]
            else:
                nums = [int(row[c]) for c in ball_cols if row.get(c)]
            d = validate_draw(rules, DrawIn(int(row["concurso"]), parse_date(row.get("data")), nums))
            if d.contest in seen:
                raise ValidationError(f"Concurso {d.contest} repetido no arquivo")
            seen.add(d.contest)
            items.append(d)
        except (ValueError, KeyError) as e:
            errors.append(f"linha {line}: {e}")
    lg.errors = errors[:200]
    lg.rejected = len(errors)
    if strict and errors:
        lg.status = "failed"
        return _finish(db, lg, "Arquivo rejeitado por erros de validação (modo estrito)")
    lg.result = store(db, rules, items, lg, "csv_manual", filename)
    return _finish(db, lg)


# ---------------------------------------------------------------------------
# Fonte 3 — fornecedor independente (opcional): somente observações
# ---------------------------------------------------------------------------


def observe_external(db: Session, lottery: str, contests: list[int], provider=None) -> ImportLog | None:
    provider = provider or external_provider()
    if provider is None:
        return None
    rules = get_rules(lottery)
    st = provider_state(db, lottery, provider.name)
    lg = ImportLog(lottery=lottery, source=provider.name, provider=provider.name, errors=[], started_at=now())
    db.add(lg)
    db.commit()
    items = []
    for n in contests:
        try:
            items.append(validate_draw(rules, provider.fetch_contest(n)))
        except (ProviderError, ValidationError, ValueError, KeyError) as e:
            lg.errors = [*lg.errors, f"concurso {n}: {e}"]
    # write_draws=False: nunca preenche nem substitui a base oficial
    store(db, rules, items, lg, provider.name, provider.url, official=False, write_draws=False)
    _record_success(db, st, records=len(items))
    return _finish(db, lg, "Fonte independente: resultados registrados apenas como observação.")


# ---------------------------------------------------------------------------
# Integridade, validação do histórico e painel de fontes
# ---------------------------------------------------------------------------


def divergences(db: Session, lottery: str, limit: int = 100) -> list[dict]:
    rows = db.execute(select(DrawObservation, Draw).join(Draw, (Draw.lottery == DrawObservation.lottery) &
                                                         (Draw.contest == DrawObservation.contest))
                      .where(DrawObservation.lottery == lottery)).all()
    out = []
    for obs, d in rows:
        if sorted(obs.numbers) != sorted(d.numbers) or (obs.draw_date and d.draw_date and obs.draw_date != d.draw_date):
            out.append({"contest": d.contest, "base_source": d.source, "base_numbers": sorted(d.numbers),
                        "observed_by": obs.provider, "observed_official": obs.official, "observed_numbers": sorted(obs.numbers),
                        "base_date": str(d.draw_date) if d.draw_date else None,
                        "observed_date": str(obs.draw_date) if obs.draw_date else None})
            if len(out) >= limit:
                break
    return out


def provider_status_dict(st: ProviderState) -> dict:
    meta = PROVIDERS.get(st.name, {"label": st.name, "note": "Fonte independente (não oficial)."})
    meta = {**meta, "origin": meta.get("origin")}
    return {
        "name": st.name, "label": meta.get("label", st.name), "note": meta.get("note"), "kind": st.kind,
        "official": st.official, "enabled": st.enabled, "status": "suspended" if is_suspended(st) and st.status != "blocked" else st.status,
        "last_attempt_at": _iso(st.last_attempt_at), "last_success_at": _iso(st.last_success_at),
        "last_http_status": st.last_http_status, "last_error_kind": st.last_error_kind, "last_error": st.last_error,
        "consecutive_failures": st.consecutive_failures, "suspended_until": _iso(st.suspended_until) if is_suspended(st) else None,
        "records_last_run": st.records_last_run, "latest_contest_seen": st.latest_contest_seen,
        "data_origin": meta.get("origin"), "circuit_open": bool(is_suspended(st) and st.last_error_kind != "forbidden"
                                                                and st.status == "unavailable"),
    }


def _iso(dt: datetime | None) -> str | None:
    return _aware(dt).isoformat() if dt else None


def providers_overview(db: Session, lottery: str) -> list[dict]:
    names = ["caixa_api", "caixa_arquivo_oficial"]
    if get_settings().independent_enabled:
        names.append(f"independente:{get_settings().independent_name}")
    for name in names:
        provider_state(db, lottery, name)
    states = db.scalars(select(ProviderState).where(ProviderState.lottery == lottery).order_by(ProviderState.id)).all()
    out = [provider_status_dict(s) for s in states]
    s = get_settings()
    if not any(x["kind"] == "external" for x in out):
        out.append({"name": "externo", "label": "Fornecedor independente", "kind": "external", "official": False,
                    "enabled": bool(s.external_provider_enabled and s.external_provider_url), "status": "disabled",
                    "note": "Opcional e desabilitado por padrão. Quando ativo, só registra observações para comparação."})
    return out


def validate_history(db: Session, lottery: str) -> dict:
    """Revalida todo o histórico gravado, sem alterar nada."""
    rules = get_rules(lottery)
    draws = db.scalars(select(Draw).where(Draw.lottery == lottery).order_by(Draw.contest)).all()
    invalid, future, contests = [], [], []
    for d in draws:
        contests.append(d.contest)
        try:
            validate_draw(rules, DrawIn(d.contest, d.draw_date, list(d.numbers)))
        except ValidationError as e:
            invalid.append(str(e))
        if d.draw_date and d.draw_date > date.today():
            future.append(d.contest)
    gaps = [n for n in range(1, (contests[-1] if contests else 0) + 1) if n not in set(contests)]
    order = [d.draw_date for d in draws if d.draw_date]
    non_monotonic = sum(1 for a, b in zip(order, order[1:]) if b < a)
    div = divergences(db, lottery)
    by_source = dict(db.execute(select(Draw.source, func.count()).where(Draw.lottery == lottery).group_by(Draw.source)).all())
    obs_by = dict(db.execute(select(DrawObservation.provider, func.count()).where(DrawObservation.lottery == lottery)
                             .group_by(DrawObservation.provider)).all())
    pending = db.scalar(select(func.count()).select_from(DrawRevision).join(Draw, Draw.id == DrawRevision.draw_id)
                        .where(Draw.lottery == lottery, DrawRevision.status == "pending"))
    ok = not invalid and not gaps and not div and not pending and not non_monotonic
    return {
        "lottery": lottery, "checked_at": now().isoformat(), "total_draws": len(draws),
        "valid": ok, "invalid_draws": len(invalid), "invalid_samples": invalid[:20],
        "missing_contests_count": len(gaps), "missing_contests": gaps[:200],
        "dates_out_of_order": non_monotonic, "future_dates": future[:20],
        "cross_source_divergences": len(div), "divergence_samples": div[:20],
        "pending_conflicts": pending, "draws_by_source": by_source, "observations_by_source": obs_by,
        "rules": "15 dezenas distintas entre 1 e 25, concurso inteiro positivo e único, data válida",
    }


def integrity(db: Session, lottery: str) -> dict:
    rules = get_rules(lottery)
    contests = sorted(db.scalars(select(Draw.contest).where(Draw.lottery == lottery)))
    gaps = []
    if contests:
        s = set(contests)
        gaps = [n for n in range(contests[0], contests[-1] + 1) if n not in s]
    invalid = 0
    for nums in db.scalars(select(Draw.numbers).where(Draw.lottery == lottery)):
        if len(nums) != rules.drawn or len(set(nums)) != rules.drawn or any(not 1 <= n <= rules.universe for n in nums):
            invalid += 1
    by_source = dict(db.execute(select(Draw.source, func.count()).where(Draw.lottery == lottery).group_by(Draw.source)).all())
    by_status = dict(db.execute(select(Draw.validation_status, func.count()).where(Draw.lottery == lottery)
                                .group_by(Draw.validation_status)).all())
    last = db.scalar(select(ImportLog).where(ImportLog.lottery == lottery, ImportLog.dry_run.is_not(True))
                     .order_by(ImportLog.id.desc()).limit(1))
    last_ok = db.scalar(select(ImportLog).where(ImportLog.lottery == lottery, ImportLog.status.in_(("success", "partial")),
                                                ImportLog.dry_run.is_not(True)).order_by(ImportLog.id.desc()).limit(1))
    pending = db.scalar(select(func.count()).select_from(DrawRevision).join(Draw, Draw.id == DrawRevision.draw_id)
                        .where(Draw.lottery == lottery, DrawRevision.status == "pending"))
    dates = db.execute(select(func.min(Draw.draw_date), func.max(Draw.draw_date)).where(Draw.lottery == lottery)).one()
    providers = providers_overview(db, lottery)
    latest_known = max([p.get("latest_contest_seen") or 0 for p in providers] + [contests[-1] if contests else 0])
    history = db.scalars(select(ImportLog).where(ImportLog.lottery == lottery).order_by(ImportLog.id.desc()).limit(15)).all()
    return {
        "lottery": lottery,
        "total_draws": len(contests),
        "first_contest": contests[0] if contests else None,
        "last_contest": contests[-1] if contests else None,
        "first_date": str(dates[0]) if dates[0] else None,
        "last_date": str(dates[1]) if dates[1] else None,
        "missing_contests": gaps[:500],
        "missing_count": len(gaps),
        "missing_before_first": contests[0] - 1 if contests else None,
        "latest_contest_known": latest_known or None,
        "pending_contests": max(0, (latest_known or 0) - len(contests)) if latest_known else None,
        "invalid_draws": invalid,
        "pending_conflicts": pending,
        "divergences": len(divergences(db, lottery)),
        "by_source": by_source,
        "by_status": by_status,
        "last_official_contest": db.scalar(select(func.max(Draw.contest)).where(Draw.lottery == lottery,
                                                                               Draw.validation_status == STATUS_OFFICIAL)),
        "providers": providers,
        "import_history": [_log_dict(x) for x in history],
        "last_import": _log_dict(last),
        "last_successful_import": _log_dict(last_ok),
        "status": "empty" if not contests else ("ok" if not gaps and not invalid and not pending and contests[0] == 1 else "attention"),
    }


def _log_dict(lg: ImportLog | None) -> dict | None:
    if not lg:
        return None
    return {"id": lg.id, "source": lg.source, "provider": lg.provider, "status": lg.status,
            "started_at": _iso(lg.started_at), "finished_at": _iso(lg.finished_at), "duration_ms": lg.duration_ms,
            "inserted": lg.inserted, "duplicates": lg.duplicates, "conflicts": lg.conflicts, "rejected": lg.rejected,
            "ignored": lg.ignored or 0, "http_status": lg.http_status, "error_kind": lg.error_kind,
            "file_name": lg.file_name, "file_sha256": lg.file_sha256, "user_id": lg.user_id, "dry_run": bool(lg.dry_run),
            "errors": (lg.errors or [])[:20], "message": lg.message, "validation": lg.validation, "diagnostics": lg.diagnostics}


def apply_revision(db: Session, revision_id: int, user_id: int, accept: bool) -> DrawRevision:
    """Resolve um conflito. A alteração fica auditada: valores antigo/novo, fonte, usuário e horário."""
    rev = db.get(DrawRevision, revision_id)
    if not rev or rev.status != "pending":
        raise ValueError("Revisão inexistente ou já resolvida")
    if accept:
        d = db.get(Draw, rev.draw_id)
        d.numbers = rev.new_numbers
        if rev.new_date:
            d.draw_date = rev.new_date
        d.source_detail = f"{d.source_detail or ''} | revisão #{rev.id} aplicada (fonte {rev.source})"[:255]
    d = db.get(Draw, rev.draw_id)
    if accept:
        if source_is_official(rev.source):
            d.validation_status, d.official_source, d.official_validated_at = STATUS_OFFICIAL, rev.source, now()
        else:
            d.validation_status = classify_source(rev.source)
    else:
        still = db.scalar(select(func.count()).select_from(DrawRevision).where(
            DrawRevision.draw_id == d.id, DrawRevision.status == "pending", DrawRevision.id != rev.id))
        if not still:
            d.validation_status = STATUS_OFFICIAL if d.official_source else classify_source(d.source)
    rev.status = "applied" if accept else "rejected"
    rev.resolved_at = now()
    rev.resolved_by = user_id
    db.commit()
    return rev


if __name__ == "__main__":  # rotina de atualização (cron / agendador)
    import argparse

    from app.db import SessionLocal
    from app.engine.audit import evaluate_pending
    from app.logging_setup import setup_logging

    setup_logging()
    ap = argparse.ArgumentParser(description="Sincroniza resultados da API interna da CAIXA (respeita suspensões)")
    ap.add_argument("--lottery", default="lotofacil")
    ap.add_argument("--max-fetch", type=int, default=100)
    a = ap.parse_args()
    with SessionLocal() as db:
        lg = sync_caixa(db, a.lottery, max_fetch=a.max_fetch)
        evaluated = evaluate_pending(db, a.lottery)
        print({"status": lg.status, "inserted": lg.inserted, "http_status": lg.http_status, "error_kind": lg.error_kind,
               "message": lg.message, "evaluated": evaluated})
