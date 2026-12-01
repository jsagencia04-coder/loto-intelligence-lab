"""HYPOTHESIS ENGINE: hipóteses exploratórias e pré-registradas, com descoberta e confirmação em dados disjuntos.

Regras:
- A especificação (modelo, parâmetros, janelas, alfa, alternativa) é congelada no registro (hash + gatilho).
- Descoberta e confirmação usam conjuntos de concursos disjuntos; a confirmação vem DEPOIS da descoberta.
- Confirmação prospectiva: usa somente concursos sorteados depois do registro.
- Toda execução é gravada (positiva, negativa ou inconclusiva). Reexecutar com os mesmos dados
  devolve o mesmo registro (determinístico; não há como "tentar de novo" até dar certo).
- Correção para múltiplos testes na família do autor (Bonferroni e BH sobre as hipóteses que ele testou).
- Comparação com dados sintéticos uniformes: valor-p empírico e taxa de falsos positivos do próprio teste.
"""
from __future__ import annotations

import time
from math import asin, sqrt

import numpy as np
from scipy import stats as sps
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.stats import benjamini_hochberg, wilson_ci
from app.models import ScienceExperiment, ScienceHypothesis
from app.science import evidence, registry, theory
from app.science.common import Dataset, data_version, indicator, load, sha, synthetic

ALPHA = 0.05


# ---------------------------------------------------------------------------
# modelos de hipótese testáveis
# ---------------------------------------------------------------------------

def _p_from_z(z: float, alt: str) -> float:
    if alt == "greater":
        return float(sps.norm.sf(z))
    if alt == "less":
        return float(sps.norm.cdf(z))
    return float(2 * sps.norm.sf(abs(z)))


def _binom_p(k: int, n: int, p0: float, alt: str) -> float:
    return float(sps.binomtest(k, n, p0, alternative={"two-sided": "two-sided", "greater": "greater", "less": "less"}[alt]).pvalue)


def t_number_frequency(ds: Dataset, prm: dict, alt: str) -> dict:
    x = int(prm["number"])
    if not 1 <= x <= ds.rules.universe:
        raise ValueError("dezena inválida")
    k = int((ds.draws == x).any(axis=1).sum())
    n = ds.T
    f = k / n if n else 0.0
    lo, hi = wilson_ci(k, n)
    h = 2 * asin(sqrt(f)) - 2 * asin(sqrt(0.6)) if n else 0.0
    return {"n": n, "statistic": k, "estimate": f, "null_value": 0.6, "effect": f - 0.6, "effect_std": h,
            "effect_label": "h de Cohen", "ci": {"level": 0.95, "low": lo, "high": hi, "of": "frequência relativa"},
            "p_value": _binom_p(k, n, 0.6, alt) if n else 1.0, "direction": np.sign(f - 0.6), "min_n": 100,
            "test": "binomial exato"}


def t_group_frequency(ds: Dataset, prm: dict, alt: str) -> dict:
    g = sorted({int(v) for v in prm["numbers"]})
    if not g or any(not 1 <= v <= ds.rules.universe for v in g) or len(g) >= ds.rules.universe:
        raise ValueError("grupo inválido")
    N, D, m = ds.rules.universe, ds.rules.drawn, len(g)
    cnt = np.isin(ds.draws, g).sum(axis=1)
    mu = D * m / N
    var1 = D * (m / N) * (1 - m / N) * (N - D) / (N - 1)  # hipergeométrica
    n = ds.T
    mean = float(cnt.mean()) if n else 0.0
    se = sqrt(var1 / n) if n else float("inf")
    z = (mean - mu) / se if n else 0.0
    return {"n": n, "statistic": z, "estimate": mean, "null_value": mu, "effect": mean - mu, "effect_std": (mean - mu) / sqrt(var1),
            "effect_label": "d (diferença / desvio teórico)", "ci": {"level": 0.95, "low": mean - 1.96 * se, "high": mean + 1.96 * se,
                                                                     "of": "média de dezenas do grupo por concurso"},
            "p_value": _p_from_z(z, alt), "direction": np.sign(mean - mu), "min_n": 100,
            "test": "z com variância hipergeométrica exata"}


def t_pair_cooccurrence(ds: Dataset, prm: dict, alt: str) -> dict:
    a, b = int(prm["a"]), int(prm["b"])
    if a == b:
        raise ValueError("par inválido")
    X = indicator(ds.draws, ds.rules.universe)
    k = int((X[:, a - 1] & X[:, b - 1]).sum())
    n = ds.T
    p0 = theory.pair_prob(ds.rules.universe, ds.rules.drawn)
    f = k / n if n else 0.0
    lo, hi = wilson_ci(k, n)
    return {"n": n, "statistic": k, "estimate": f, "null_value": p0, "effect": f - p0,
            "effect_std": 2 * asin(sqrt(f)) - 2 * asin(sqrt(p0)), "effect_label": "h de Cohen",
            "ci": {"level": 0.95, "low": lo, "high": hi, "of": "frequência do par"},
            "p_value": _binom_p(k, n, p0, alt) if n else 1.0, "direction": np.sign(f - p0), "min_n": 200,
            "test": "binomial exato (p₀ = 15·14/(25·24))"}


def t_feature_mean(ds: Dataset, prm: dict, alt: str) -> dict:
    f = prm["feature"]
    if f not in theory.DNA_FEATURES:
        raise ValueError("característica desconhecida")
    vals = theory.values_for_draws(ds.draws, f).astype(float)
    mu, var = theory.moments(theory.distribution(f))
    n = len(vals)
    mean = float(vals.mean()) if n else 0.0
    se = sqrt(var / n) if n else float("inf")
    z = (mean - mu) / se if n else 0.0
    return {"n": n, "statistic": z, "estimate": mean, "null_value": mu, "effect": mean - mu, "effect_std": (mean - mu) / sqrt(var),
            "effect_label": "d (diferença / desvio teórico)", "ci": {"level": 0.95, "low": mean - 1.96 * se, "high": mean + 1.96 * se,
                                                                     "of": f"média de {theory.DNA_FEATURES[f].lower()}"},
            "p_value": _p_from_z(z, alt), "direction": np.sign(mean - mu), "min_n": 100,
            "test": "z com média e variância teóricas exatas (enumeração de C(25,15))"}


def t_repeats_mean(ds: Dataset, prm: dict, alt: str) -> dict:
    from app.engine.features import draws_to_masks

    m = draws_to_masks(ds.draws)
    r = np.bitwise_count(m[1:] & m[:-1]).astype(float) if ds.T > 1 else np.zeros(0)
    mu, var = theory.moments(theory.repeats_distribution())
    n = len(r)
    mean = float(r.mean()) if n else 0.0
    se = sqrt(var / n) if n else float("inf")
    z = (mean - mu) / se if n else 0.0
    return {"n": n, "statistic": z, "estimate": mean, "null_value": mu, "effect": mean - mu, "effect_std": (mean - mu) / sqrt(var),
            "effect_label": "d", "ci": {"level": 0.95, "low": mean - 1.96 * se, "high": mean + 1.96 * se, "of": "média de repetições"},
            "p_value": _p_from_z(z, alt), "direction": np.sign(mean - mu), "min_n": 100,
            "test": "z com variância hipergeométrica (pares consecutivos são sobrepostos: aproximação)"}


def t_persistence(ds: Dataset, prm: dict, alt: str) -> dict:
    x = int(prm["number"])
    X = indicator(ds.draws, ds.rules.universe)[:, x - 1].astype(bool)
    a, b = X[:-1], X[1:]
    n = int(a.sum())
    k = int((a & b).sum())
    f = k / n if n else 0.0
    lo, hi = wilson_ci(k, n)
    return {"n": n, "statistic": k, "estimate": f, "null_value": 0.6, "effect": f - 0.6,
            "effect_std": 2 * asin(sqrt(f)) - 2 * asin(sqrt(0.6)) if n else 0.0, "effect_label": "h de Cohen",
            "ci": {"level": 0.95, "low": lo, "high": hi, "of": "P(repete | saiu no anterior)"},
            "p_value": _binom_p(k, n, 0.6, alt) if n else 1.0, "direction": np.sign(f - 0.6), "min_n": 100,
            "test": "binomial exato nas transições"}


def t_autocorrelation(ds: Dataset, prm: dict, alt: str) -> dict:
    f, lag = prm.get("feature", "sum"), int(prm.get("lag", 1))
    if f not in theory.DNA_FEATURES or not 1 <= lag <= 50:
        raise ValueError("parâmetros inválidos")
    x = theory.values_for_draws(ds.draws, f).astype(float)
    n = len(x)
    from app.science.patterns import acf

    r = float(acf(x, lag)[-1]) if n > lag + 2 else 0.0
    z = r * sqrt(n)
    return {"n": n, "statistic": z, "estimate": r, "null_value": 0.0, "effect": r, "effect_std": r, "effect_label": "r (autocorrelação)",
            "ci": {"level": 0.95, "low": r - 1.96 / sqrt(n) if n else None, "high": r + 1.96 / sqrt(n) if n else None, "of": "r"},
            "p_value": _p_from_z(z, alt), "direction": np.sign(r), "min_n": 200, "test": "z de Bartlett (r·√n ~ N(0,1) sob H₀)"}


TEMPLATES = {
    "number_frequency": {"fn": t_number_frequency, "label": "Frequência de uma dezena", "params": {"number": "1–25"},
                         "h0": "A dezena {number} é sorteada com probabilidade 0,6 em cada concurso."},
    "group_frequency": {"fn": t_group_frequency, "label": "Frequência de um grupo de dezenas", "params": {"numbers": "lista de dezenas"},
                        "h0": "O número médio de dezenas do grupo por concurso é 15·m/25 (hipergeométrica)."},
    "pair_cooccurrence": {"fn": t_pair_cooccurrence, "label": "Coocorrência de um par", "params": {"a": "1–25", "b": "1–25"},
                          "h0": "As dezenas {a} e {b} saem juntas com probabilidade 15·14/(25·24) = 0,35."},
    "feature_mean": {"fn": t_feature_mean, "label": "Média de uma característica", "params": {"feature": "ver DNA"},
                     "h0": "A média da característica é igual à média teórica exata sob sorteio uniforme."},
    "repeats_mean": {"fn": t_repeats_mean, "label": "Repetições entre concursos", "params": {},
                     "h0": "A média de dezenas repetidas do concurso anterior é 9 (independência entre concursos)."},
    "persistence": {"fn": t_persistence, "label": "Persistência de uma dezena", "params": {"number": "1–25"},
                    "h0": "P(dezena {number} sair | saiu no concurso anterior) = 0,6."},
    "autocorrelation": {"fn": t_autocorrelation, "label": "Autocorrelação de uma característica", "params": {"feature": "ver DNA", "lag": "1–50"},
                        "h0": "A autocorrelação da série com defasagem {lag} é zero."},
}


def run_test(template: str, ds: Dataset, params: dict, alternative: str = "two-sided") -> dict:
    if template not in TEMPLATES:
        raise ValueError("modelo de hipótese desconhecido")
    if alternative not in ("two-sided", "greater", "less"):
        raise ValueError("alternativa inválida")
    out = TEMPLATES[template]["fn"](ds, params, alternative)
    out["direction"] = float(out["direction"])
    return out


def h0_text(template: str, params: dict) -> str:
    try:
        return TEMPLATES[template]["h0"].format(**params)
    except (KeyError, IndexError):
        return TEMPLATES[template]["h0"]


# ---------------------------------------------------------------------------
# calibração com dados sintéticos e robustez
# ---------------------------------------------------------------------------

def synthetic_comparison(template: str, ds: Dataset, params: dict, alternative: str, observed: dict, reps: int, seed: int) -> dict:
    stat_key = "statistic"
    ps, stats_ = [], []
    for r in range(reps):
        s = synthetic(ds.rules, ds.T, seed + r)
        o = run_test(template, s, params, alternative)
        ps.append(o["p_value"])
        stats_.append(o["effect"])
    ps, stats_ = np.array(ps), np.array(stats_)
    fpr = float((ps < ALPHA).mean())
    lo, hi = wilson_ci(int((ps < ALPHA).sum()), reps)
    emp = float((1 + (np.abs(stats_) >= abs(observed["effect"])).sum()) / (reps + 1))
    return {"reps": reps, "seed": seed, "false_positive_rate": fpr, "fpr_ci95": [lo, hi], "nominal_alpha": ALPHA,
            "calibrated": bool(lo <= ALPHA), "conservative": bool(hi < ALPHA), "empirical_p_value": emp, "stat": stat_key,
            "note": "Mesmo teste aplicado a conjuntos SINTÉTICOS uniformes do mesmo tamanho; a taxa de rejeição deve ficar perto de α."}


def blocks(template: str, ds: Dataset, params: dict, alternative: str, k: int = 4) -> dict:
    if ds.T < 4 * 50:
        return {"blocks": [], "effects": [], "signif_signs": []}
    edges = np.linspace(0, ds.T, k + 1).astype(int)
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        sub = ds.slice_contests(int(ds.contests[a]), int(ds.contests[b - 1]))
        o = run_test(template, sub, params, alternative)
        out.append({"from": int(sub.contests[0]), "to": int(sub.contests[-1]), "n": o["n"], "effect": o["effect"],
                    "p_value": o["p_value"], "significant": o["p_value"] < ALPHA, "direction": o["direction"]})
    return {"blocks": out, "effects": [b["effect"] for b in out],
            "signif_signs": [int(b["direction"]) if b["significant"] else 0 for b in out]}


# ---------------------------------------------------------------------------
# registro e execução
# ---------------------------------------------------------------------------

def spec(h: ScienceHypothesis | dict) -> dict:
    g = (lambda k: h[k]) if isinstance(h, dict) else (lambda k: getattr(h, k))
    return {k: g(k) for k in ("lottery", "template", "params", "kind", "alternative", "alpha", "discovery_from", "discovery_to",
                              "confirmation_from", "confirmation_to", "confirmation_min_draws", "prospective",
                              "last_contest_at_registration")}


def create(db: Session, *, owner_id: int | None, lottery: str, title: str, statement: str, template: str, params: dict,
           kind: str, alternative: str = "two-sided", discovery_from: int = 1, discovery_to: int | None = None,
           confirmation_from: int | None = None, confirmation_to: int | None = None, confirmation_min_draws: int = 100,
           prospective: bool = False, is_public: bool = False) -> ScienceHypothesis:
    ds = load(db, lottery)
    if not ds.T:
        raise ValueError("Base vazia")
    last = int(ds.contests[-1])
    if template not in TEMPLATES:
        raise ValueError("Modelo de hipótese desconhecido")
    if kind not in ("exploratoria", "pre_registrada"):
        raise ValueError("kind deve ser exploratoria ou pre_registrada")
    run_test(template, ds.slice_contests(1, min(last, 300)), params, alternative)  # valida parâmetros
    discovery_to = discovery_to or last
    if not 1 <= discovery_from <= discovery_to <= last:
        raise ValueError("Janela de descoberta inválida")
    if kind == "pre_registrada":
        if prospective:
            confirmation_from, confirmation_to = last + 1, None
        if confirmation_from is None:
            raise ValueError("Hipótese pré-registrada exige janela de confirmação (retrospectiva disjunta ou prospectiva)")
        if confirmation_from <= discovery_to:
            raise ValueError("A confirmação deve usar concursos posteriores e disjuntos da descoberta")
        if confirmation_to is not None and confirmation_to < confirmation_from:
            raise ValueError("Janela de confirmação inválida")
        if not 30 <= confirmation_min_draws <= 5000:
            raise ValueError("confirmation_min_draws deve estar entre 30 e 5000")
    else:
        confirmation_from = confirmation_to = None
        prospective = False
    h = ScienceHypothesis(owner_id=owner_id, lottery=lottery, title=title[:160], statement=statement, template=template,
                          params=params, kind=kind, alternative=alternative, alpha=str(ALPHA), discovery_from=discovery_from,
                          discovery_to=discovery_to, confirmation_from=confirmation_from, confirmation_to=confirmation_to,
                          confirmation_min_draws=confirmation_min_draws, prospective=prospective,
                          last_contest_at_registration=last, is_public=is_public, status="registrada", spec_hash="")
    h.spec_hash = sha(spec(h))
    db.add(h)
    db.commit()
    return h


def _family(db: Session, owner_id: int | None, hyp_id: str, p_now: float) -> dict:
    """Família do autor: p de descoberta mais recente de cada hipótese que ele já testou (incluindo esta)."""
    rows = db.execute(select(ScienceExperiment.hypothesis_id, ScienceExperiment.result).where(
        ScienceExperiment.owner_id.is_(None) if owner_id is None else ScienceExperiment.owner_id == owner_id,
        ScienceExperiment.stage.in_(("exploratoria", "descoberta")), ScienceExperiment.hypothesis_id.is_not(None))
        .order_by(ScienceExperiment.seq)).all()
    latest = {hid: r.get("p_value", 1.0) for hid, r in rows}
    latest[hyp_id] = p_now
    ids = list(latest)
    p = np.array([latest[i] for i in ids], dtype=float)
    bh = benjamini_hochberg(p)
    i = ids.index(hyp_id)
    m = len(ids)
    return {"family": "hipóteses testadas pelo mesmo autor", "family_size": m, "p_raw": p_now,
            "p_bonferroni": float(min(1.0, p_now * m)), "p_bh": float(bh[i]), "method": "Bonferroni e Benjamini–Hochberg"}


def _evaluate_stage(db, h: ScienceHypothesis, ds_all: Dataset, stage: str, c_from: int, c_to: int, reps: int, seed: int,
                    dv: str, confirmation_of: dict | None = None) -> ScienceExperiment:
    t0 = time.monotonic()
    sub = ds_all.slice_contests(c_from, c_to)
    res = run_test(h.template, sub, h.params, h.alternative)
    syn = synthetic_comparison(h.template, sub, h.params, h.alternative, res, reps, seed) if res["n"] >= res["min_n"] else None
    blk = blocks(h.template, sub, h.params, h.alternative)
    if stage == "confirmacao":
        corr = {"family": "teste único de confirmação pré-especificado", "family_size": 1, "p_raw": res["p_value"],
                "p_bonferroni": res["p_value"], "p_bh": res["p_value"], "method": "nenhuma (um único teste pré-registrado)"}
    else:
        corr = _family(db, h.owner_id, h.id, res["p_value"])
    p_adj = corr["p_bh"] if stage != "confirmacao" else res["p_value"]
    significant = bool(res["n"] >= res["min_n"] and p_adj < ALPHA)
    confirmation = None
    if stage == "confirmacao":
        confirmation = {"evaluated": True, "significant": significant, "direction": res["direction"]}
        disc = confirmation_of or {}
        cls = evidence.classify(n=res["n"], min_n=res["min_n"], significant=bool(disc.get("significant")),
                                direction=disc.get("direction"), confirmation=confirmation, preregistered=h.kind == "pre_registrada",
                                block_signif_signs=None)
        confirmed = cls == "replicada"
    else:
        cls = evidence.classify(n=res["n"], min_n=res["min_n"], significant=significant, direction=res["direction"],
                                confirmation=None, preregistered=h.kind == "pre_registrada",
                                block_signif_signs=blk["signif_signs"])
        confirmed = None
    ev = evidence.score(n=res["n"], min_n=res["min_n"], data_quality=sub.provenance()["quality"],
                        stage="confirmacao" if stage == "confirmacao" and h.prospective else
                        ("descoberta" if h.kind == "pre_registrada" else "exploratoria"),
                        corrected=True, n_tests=corr["family_size"], reproducible=True, block_effects=blk["effects"] or None,
                        effect=res["effect"], effect_std=res["effect_std"], confirmed=confirmed,
                        calibrated=bool(syn and syn["calibrated"]), adjusted_p=p_adj)
    outcome = "inconclusivo" if res["n"] < res["min_n"] else ("rejeita_h0" if significant else "nao_rejeita_h0")
    lim = ("Associação histórica não implica capacidade de previsão. " +
           ("Descoberta em dados já observados: exige confirmação em dados posteriores. " if stage != "confirmacao" else "") +
           ("Confirmação retrospectiva: os dados já existiam no registro; confirmação prospectiva é mais forte. "
            if stage == "confirmacao" and not h.prospective else "") +
           f"Fonte dos dados: {sub.provenance()['note']}.")
    return registry.record(
        db, lottery=h.lottery, kind="hypothesis", title=f"{h.title} — {'confirmação' if stage == 'confirmacao' else 'descoberta' if h.kind == 'pre_registrada' else 'exploratória'}",
        hypothesis=h.statement, null_hypothesis=h0_text(h.template, h.params),
        method=f"{TEMPLATES[h.template]['label']}: {res['test']}; alternativa {h.alternative}; α = {ALPHA}.",
        params={"template": h.template, **h.params, "alternative": h.alternative, "window": [c_from, c_to],
                "synthetic_reps": reps, "spec_hash": h.spec_hash}, seed=seed,
        sample={"n": res["n"], "min_n": res["min_n"], "provenance": sub.provenance()}, period=sub.period(),
        result={**{k: v for k, v in res.items() if k not in ("ci",)}, "significant_after_correction": significant,
                "p_adjusted": p_adj, "synthetic": syn, "blocks": blk["blocks"],
                "classification_reason": next(r for k, r in evidence.CLASS_RULES if k == cls)},
        ci=res["ci"], effect_size={"value": res["effect"], "standardized": res["effect_std"], "label": res["effect_label"]},
        correction=corr, limitations=lim, outcome=outcome, evidence=ev, evidence_class=cls,
        stage="confirmacao" if stage == "confirmacao" else ("descoberta" if h.kind == "pre_registrada" else "exploratoria"),
        data_version=dv, hypothesis_id=h.id, owner_id=h.owner_id, is_public=h.is_public, started=t0)


def evaluate(db: Session, h: ScienceHypothesis, reps: int = 200, seed: int | None = None) -> dict:
    """Executa a descoberta e, quando houver dados suficientes, a confirmação. Idempotente por versão dos dados."""
    if h.spec_hash != sha(spec(h)):
        raise RuntimeError("Especificação da hipótese não confere com o hash registrado")
    ds = load(db, h.lottery)
    dv = data_version(db, h.lottery)
    seed = seed if seed is not None else int(h.spec_hash[:8], 16) % 2_000_000_000
    stage_d = "descoberta" if h.kind == "pre_registrada" else "exploratoria"
    disc = db.scalar(select(ScienceExperiment).where(ScienceExperiment.hypothesis_id == h.id, ScienceExperiment.stage == stage_d)
                     .order_by(ScienceExperiment.seq.desc()).limit(1))
    if disc is None:  # a descoberta usa janela fixa: uma única execução é registrada
        disc = _evaluate_stage(db, h, ds, "descoberta", h.discovery_from, h.discovery_to, reps, seed, dv)
    out = {"discovery": registry.as_dict(disc), "confirmation": None, "confirmation_status": None}
    if h.kind == "pre_registrada":
        last = int(ds.contests[-1]) if ds.T else 0
        c_to = h.confirmation_to or last
        avail = ds.slice_contests(h.confirmation_from, c_to).T
        if avail < h.confirmation_min_draws:
            out["confirmation_status"] = f"aguardando dados: {avail} de {h.confirmation_min_draws} concursos na janela de confirmação"
            h.status = "aguardando_confirmacao"
        else:
            conf = db.scalar(select(ScienceExperiment).where(ScienceExperiment.hypothesis_id == h.id,
                                                             ScienceExperiment.stage == "confirmacao")
                             .order_by(ScienceExperiment.seq.desc()).limit(1))
            if conf is None or (h.confirmation_to is None and conf.data_version != dv and h.prospective):
                d = disc.result
                conf = _evaluate_stage(db, h, ds, "confirmacao", h.confirmation_from, c_to, reps, seed + 1, dv,
                                       confirmation_of={"significant": d.get("significant_after_correction"),
                                                        "direction": d.get("direction")})
            out["confirmation"] = registry.as_dict(conf)
            h.status = conf.evidence_class
    else:
        h.status = disc.evidence_class
    db.commit()
    return out


def as_dict(h: ScienceHypothesis) -> dict:
    return {"id": h.id, "lottery": h.lottery, "title": h.title, "statement": h.statement, "template": h.template,
            "template_label": TEMPLATES[h.template]["label"], "params": h.params, "kind": h.kind, "alternative": h.alternative,
            "alpha": h.alpha, "null_hypothesis": h0_text(h.template, h.params), "discovery": [h.discovery_from, h.discovery_to],
            "confirmation": [h.confirmation_from, h.confirmation_to], "confirmation_min_draws": h.confirmation_min_draws,
            "prospective": h.prospective, "last_contest_at_registration": h.last_contest_at_registration,
            "spec_hash": h.spec_hash, "is_public": h.is_public, "status": h.status, "created_at": h.created_at.isoformat()}
