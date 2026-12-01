"""Cálculo da agenda de sincronização (puro, testável)."""
from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo


def _t(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def validate(cfg: dict) -> dict:
    ZoneInfo(cfg.get("timezone", "America/Sao_Paulo"))
    if not 1 <= int(cfg.get("default_every_min", 60)) <= 1440:
        raise ValueError("default_every_min deve estar entre 1 e 1440")
    for w in [*cfg.get("windows", []), *cfg.get("special", [])]:
        _t(w["start"]), _t(w["end"])
        if not 5 <= int(w["every_min"]) <= 1440:
            raise ValueError("every_min deve estar entre 5 e 1440 (sem consultas excessivas à fonte)")
        if "days" in w and any(int(d) not in range(7) for d in w["days"]):
            raise ValueError("dias devem ser 0 (segunda) a 6 (domingo)")
        if "date" in w:
            datetime.strptime(w["date"], "%Y-%m-%d")
    return cfg


def interval_minutes(at: datetime, cfg: dict) -> tuple[int, str]:
    """Intervalo vigente no instante ``at`` (qualquer fuso; convertido para o fuso da agenda)."""
    local = at.astimezone(ZoneInfo(cfg.get("timezone", "America/Sao_Paulo")))
    t = local.time()
    for w in cfg.get("special", []):
        if w["date"] == local.date().isoformat() and _t(w["start"]) <= t <= _t(w["end"]):
            return int(w["every_min"]), f"especial {w['date']}"
    for w in cfg.get("windows", []):
        if local.weekday() in w.get("days", []) and _t(w["start"]) <= t <= _t(w["end"]):
            return int(w["every_min"]), w.get("name", "janela")
    return int(cfg.get("default_every_min", 60)), "padrão"


def next_run(last_run: datetime | None, now: datetime, cfg: dict) -> datetime:
    """Próxima execução. Sem execução anterior: agora (sincroniza na inicialização)."""
    if last_run is None:
        return now
    every, _ = interval_minutes(now, cfg)
    nxt = last_run + timedelta(minutes=every)
    # ao entrar numa janela mais frequente, não espera o intervalo longo anterior terminar
    probe = last_run
    while probe < nxt:
        probe += timedelta(minutes=5)
        e, _ = interval_minutes(probe, cfg)
        if e < every and probe >= last_run + timedelta(minutes=e):
            return min(nxt, probe)
    return nxt
