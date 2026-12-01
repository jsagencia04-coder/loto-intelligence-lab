"""LOTO AI ANALYST — assistente que só responde com base em ferramentas reais.

A IA não calcula probabilidades: ela chama as funções do backend
(motor exato, estatística, gerador, simulador, backtesting) e interpreta os
resultados retornados.
"""
from __future__ import annotations

import json
import logging

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.provider import AIProvider
from app.config import get_settings
from app.data import load_draws, rules_or_404
from app.engine import backtest, generator, hypothesis, montecarlo, probability, stats
from app.engine.features import FEATURES
from app.ingestion.service import integrity
from app.models import Draw, StrategyRecord
from app.schemas import clean

log = logging.getLogger("loto.ai")

SYSTEM = """Você é o LOTO AI ANALYST, analista estatístico do LOTO INTELLIGENCE LAB.

Regras inegociáveis:
1. Todo número que você citar deve vir de uma ferramenta chamada nesta conversa. Nunca estime probabilidades nem invente dados.
2. Se a base de dados estiver vazia ou insuficiente, diga isso claramente e sugira importar os resultados oficiais.
3. Sorteios são aleatórios e independentes. Frequência passada não altera a probabilidade futura. Nunca apresente previsões, "dezenas quentes que vão sair" ou garantias.
4. Ao falar de filtros ou carteiras otimizadas, deixe claro que cada aposta simples mantém 1 em 3.268.760 de acertar 15 dezenas.
5. Significância estatística não é vantagem financeira. Mencione limitações e correções para múltiplos testes.
6. Distinga sempre resultados simulados de resultados oficiais. Cada concurso tem um status de validação
   (OFICIAL VALIDADO, FONTE INDEPENDENTE, AGUARDANDO VALIDAÇÃO, DIVERGÊNCIA IDENTIFICADA): informe quando a
   análise usar resultados de fonte independente ainda não conferidos com a CAIXA.
7. Responda em português do Brasil, de forma objetiva, citando método, amostra e limitações.
8. Ao usar o Science Engine: o Evidence Score mede qualidade da evidência, nunca chance de ganhar. Sinais do monitor de
   aleatoriedade exigem investigação adicional e não indicam fraude. Resultados exploratórios não são recomendação de aposta.
   Para explicar uma rejeição ou não rejeição, consulte o detalhe do experimento (p ajustado, efeito, IC, regra de classificação).
"""

TOOLS = [
    {"name": "database_status", "description": "Estado e integridade da base de resultados (total, período, lacunas, contagem por status de validação, fontes, última importação).",
     "parameters": {"type": "object", "properties": {"lottery": {"type": "string", "default": "lotofacil"}}}},
    {"name": "latest_draws", "description": "Últimos concursos armazenados, com fonte e status de validação.",
     "parameters": {"type": "object", "properties": {"lottery": {"type": "string", "default": "lotofacil"}, "limit": {"type": "integer", "minimum": 1, "maximum": 50}}}},
    {"name": "statistical_analysis", "description": "Executa uma análise estatística sobre os resultados armazenados. analysis: frequency, gaps, repeats, pairs, uniformity, runs, windows, anomalies, stability. last: 10, 50, 100, 500 ou omitido (histórico completo).",
     "parameters": {"type": "object", "required": ["analysis"], "properties": {
         "lottery": {"type": "string", "default": "lotofacil"},
         "analysis": {"type": "string", "enum": ["frequency", "gaps", "repeats", "pairs", "uniformity", "runs", "windows", "anomalies", "stability"]},
         "last": {"type": "integer", "enum": [10, 50, 100, 500]}}}},
    {"name": "feature_distribution", "description": f"Distribuição observada vs. teórica exata de uma característica: {', '.join(FEATURES)}.",
     "parameters": {"type": "object", "required": ["feature"], "properties": {
         "lottery": {"type": "string", "default": "lotofacil"}, "feature": {"type": "string", "enum": list(FEATURES)},
         "last": {"type": "integer", "enum": [10, 50, 100, 500]}}}},
    {"name": "bet_probability", "description": "Probabilidades exatas e custo de uma aposta com N dezenas marcadas.",
     "parameters": {"type": "object", "required": ["picked"], "properties": {"lottery": {"type": "string", "default": "lotofacil"}, "picked": {"type": "integer"}}}},
    {"name": "portfolio_probability", "description": "Probabilidades exatas de uma carteira de apostas simples (enumeração completa).",
     "parameters": {"type": "object", "required": ["games"], "properties": {"lottery": {"type": "string", "default": "lotofacil"},
                                                                        "games": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}}}}},
    {"name": "budget_coverage", "description": "Relação entre orçamento em R$ e cobertura combinatória.",
     "parameters": {"type": "object", "required": ["budget"], "properties": {"lottery": {"type": "string", "default": "lotofacil"}, "budget": {"type": "number"}}}},
    {"name": "generate_portfolio", "description": "Gera carteira (mode: random, configurable, optimized) com filtros opcionais e orçamento.",
     "parameters": {"type": "object", "required": ["mode", "games"], "properties": {
         "lottery": {"type": "string", "default": "lotofacil"}, "mode": {"type": "string", "enum": ["random", "configurable", "optimized"]},
         "games": {"type": "integer", "minimum": 1, "maximum": 50}, "budget": {"type": "number"}, "seed": {"type": "integer"},
         "filters": {"type": "object", "description": "odd [min,max], primes [min,max], sum [min,max], max_consecutive int, include [..], exclude [..]"}}}},
    {"name": "monte_carlo", "description": "Simulação Monte Carlo (resultados SIMULADOS) de uma carteira.",
     "parameters": {"type": "object", "required": ["games"], "properties": {
         "lottery": {"type": "string", "default": "lotofacil"}, "games": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
         "simulations": {"type": "integer", "minimum": 1000, "maximum": 300000}, "seed": {"type": "integer"}}}},
    {"name": "hypothesis_test", "description": "Laboratório de hipóteses com validação temporal. type: feature_distribution | feature_value_rate | number_frequency.",
     "parameters": {"type": "object", "required": ["type"], "properties": {
         "lottery": {"type": "string", "default": "lotofacil"},
         "type": {"type": "string", "enum": list(hypothesis.HYPOTHESIS_TYPES)}, "feature": {"type": "string", "enum": list(FEATURES)},
         "value": {"type": "integer"}, "number": {"type": "integer"}, "family_size": {"type": "integer"}, "statement": {"type": "string"}}}},
    {"name": "backtest", "description": "Backtesting walk-forward de uma estratégia contra carteiras aleatórias de mesmo custo. strategy: random, hot, cold, filters.",
     "parameters": {"type": "object", "required": ["strategy", "games", "train_size"], "properties": {
         "lottery": {"type": "string", "default": "lotofacil"}, "strategy": {"type": "string", "enum": list(backtest.STRATEGIES)},
         "games": {"type": "integer", "minimum": 1, "maximum": 50}, "train_size": {"type": "integer"},
         "params": {"type": "object"}, "max_steps": {"type": "integer", "maximum": 500}, "seed": {"type": "integer"}}}},
    {"name": "audit_records", "description": "Lista registros públicos de estratégias pré-registradas e seus resultados posteriores.",
     "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "maximum": 50}}}},
    # ---- LOTO SCIENCE ENGINE ----
    {"name": "science_contest_dna", "description": "DNA estatístico de um concurso: soma, média, mediana, variância, pares/ímpares, primos, múltiplos, sequências, amplitude, linhas/colunas, repetições, distâncias, entropia e posição em relação às distribuições teóricas exatas.",
     "parameters": {"type": "object", "required": ["contest"], "properties": {"lottery": {"type": "string", "default": "lotofacil"}, "contest": {"type": "integer"}}}},
    {"name": "science_compare_contests", "description": "Compara o DNA estatístico de dois concursos.",
     "parameters": {"type": "object", "required": ["a", "b"], "properties": {"lottery": {"type": "string", "default": "lotofacil"}, "a": {"type": "integer"}, "b": {"type": "integer"}}}},
    {"name": "science_compare_periods", "description": "Compara dois períodos (intervalos de concursos): cada característica vs. distribuição teórica, com BH, e a diferença entre os períodos.",
     "parameters": {"type": "object", "required": ["a_from", "a_to", "b_from", "b_to"], "properties": {"lottery": {"type": "string", "default": "lotofacil"},
         "a_from": {"type": "integer"}, "a_to": {"type": "integer"}, "b_from": {"type": "integer"}, "b_to": {"type": "integer"}}}},
    {"name": "science_experiments", "description": "Lista experimentos registrados (inclui negativos e inconclusivos). Filtros: kind (hypothesis, pattern, randomness, arena, calibration), evidence_class (insuficiente, exploratoria, inconclusiva, replicada, contraditoria).",
     "parameters": {"type": "object", "properties": {"lottery": {"type": "string", "default": "lotofacil"}, "kind": {"type": "string"},
         "evidence_class": {"type": "string"}, "limit": {"type": "integer", "maximum": 30}}}},
    {"name": "science_experiment_detail", "description": "Detalhe completo de um experimento (hipótese, H0, método, amostra, período, parâmetros, seed, versão, resultado, IC, efeito, correção, limitações, classificação e componentes do índice de evidência). Use para explicar por que uma hipótese foi rejeitada ou não.",
     "parameters": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}}},
    {"name": "science_evidence_criteria", "description": "Critérios, pesos e regras de classificação públicos do Evidence Score (qualidade da evidência; não é chance de ganhar).",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "science_randomness_monitor", "description": "Último resultado do monitor de aleatoriedade (testes, valores-p, BH, calibração de falsos positivos, sinais que exigem investigação).",
     "parameters": {"type": "object", "properties": {"lottery": {"type": "string", "default": "lotofacil"}}}},
    {"name": "science_arena", "description": "Último resultado da arena científica (walk-forward, teste independente, Holm).",
     "parameters": {"type": "object", "properties": {"lottery": {"type": "string", "default": "lotofacil"}}}},
    {"name": "science_report", "description": "Monta o conteúdo de um relatório científico de um experimento (objetivo, metodologia, fontes, resultados, limitações, conclusões).",
     "parameters": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}}}},
]


def _filters(f: dict | None):
    if not f:
        return None
    f = dict(f)
    for k in ("odd", "primes", "sum"):
        if k in f and f[k] is not None:
            f[k] = tuple(f[k])
    allowed = set(generator.Filters.__dataclass_fields__)
    return generator.Filters(**{k: v for k, v in f.items() if k in allowed})


def execute(db: Session, name: str, a: dict) -> dict:
    lot = a.get("lottery", "lotofacil")
    if name == "audit_records":
        rows = db.scalars(select(StrategyRecord).where(StrategyRecord.is_public.is_(True)).order_by(StrategyRecord.seq.desc()).limit(min(int(a.get("limit", 20)), 50))).all()
        return {"records": [{"id": r.id, "algorithm": r.algorithm, "reference_contest": r.reference_contest, "games": len(r.games), "hash": r.hash} for r in rows]}
    rules = rules_or_404(lot)
    if name == "database_status":
        return integrity(db, lot)
    if name == "latest_draws":
        rows = db.scalars(select(Draw).where(Draw.lottery == lot).order_by(Draw.contest.desc()).limit(min(int(a.get("limit", 10)), 50))).all()
        return {"draws": [{"contest": d.contest, "date": str(d.draw_date), "numbers": sorted(d.numbers), "source": d.source,
                           "validation_status": d.validation_status} for d in rows]}
    if name == "statistical_analysis":
        from app.api.analysis import ANALYSES
        draws, c, d = load_draws(db, lot, a.get("last"), min_draws=2)
        return ANALYSES[a["analysis"]](rules, draws, contests=c, dates=d)
    if name == "feature_distribution":
        draws, c, d = load_draws(db, lot, a.get("last"), min_draws=2)
        return stats.feature_distribution(rules, draws, a["feature"], c, d)
    if name == "bet_probability":
        return probability.multiple_bet_report(rules, int(a["picked"]))
    if name == "portfolio_probability":
        return probability.portfolio_exact(rules, a["games"])
    if name == "budget_coverage":
        return probability.budget_coverage(rules, a["budget"])
    if name == "generate_portfolio":
        return generator.generate(rules, a["mode"], int(a["games"]), _filters(a.get("filters")), a.get("budget"), a.get("seed"), time_limit_s=8)
    if name == "monte_carlo":
        return montecarlo.simulate(rules, a["games"], int(a.get("simulations", 50_000)), seed=int(a.get("seed", 0)), compare_random=5)
    if name == "hypothesis_test":
        draws, c, _ = load_draws(db, lot, min_draws=60)
        spec = hypothesis.HypothesisSpec(type=a["type"], feature=a.get("feature"), value=a.get("value"), number=a.get("number"),
                                         family_size=int(a.get("family_size", 1)), statement=a.get("statement", ""), null_reps=100)
        return hypothesis.run_hypothesis(rules, draws, spec, c)
    if name == "backtest":
        draws, c, _ = load_draws(db, lot, min_draws=int(a["train_size"]) + 1)
        r = backtest.walk_forward(rules, draws, c, a["strategy"], a.get("params", {}), int(a["games"]), int(a["train_size"]),
                                  int(a.get("seed", 0)), baseline_reps=10, max_steps=min(int(a.get("max_steps", 200)), 500))
        r.pop("per_step", None)
        return r
    if name.startswith("science_"):
        return _science(db, name, a, lot)
    raise ValueError(f"Ferramenta desconhecida: {name}")


def _science(db: Session, name: str, a: dict, lot: str) -> dict:
    """Ferramentas do Science Engine: só dados reais do backend; experimentos privados não são expostos."""
    from app.models import ScienceExperiment
    from app.science import dna as sdna
    from app.science import evidence as sev
    from app.science import registry as sreg
    from app.science import reports as srep
    from app.science import service as ssvc
    from app.science.common import load as sload

    if name == "science_contest_dna":
        return sdna.contest_dna(sload(db, lot), int(a["contest"]))
    if name == "science_compare_contests":
        return sdna.compare_contests(sload(db, lot), int(a["a"]), int(a["b"]))
    if name == "science_compare_periods":
        ds = sload(db, lot)
        A = sdna.period_vs_theory(ds.slice_contests(int(a["a_from"]), int(a["a_to"])))
        B = sdna.period_vs_theory(ds.slice_contests(int(a["b_from"]), int(a["b_to"])))
        diff = [{"feature": x["feature"], "label": x["label"], "mean_a": x["mean_observed"], "mean_b": y["mean_observed"],
                 "theoretical": x["mean_theoretical"], "p_bh_a": x["p_bh"], "p_bh_b": y["p_bh"]}
                for x, y in zip(A["features"], B["features"])]
        return {"period_a": A["period"], "period_b": B["period"], "provenance_a": A["provenance"], "provenance_b": B["provenance"],
                "features": diff, "note": "Diferenças descritivas entre períodos não indicam tendência futura."}
    if name == "science_experiments":
        q = select(ScienceExperiment).where(ScienceExperiment.lottery == lot, ScienceExperiment.is_public.is_(True))
        if a.get("kind"):
            q = q.where(ScienceExperiment.kind == a["kind"])
        if a.get("evidence_class"):
            q = q.where(ScienceExperiment.evidence_class == a["evidence_class"])
        rows = db.scalars(q.order_by(ScienceExperiment.seq.desc()).limit(min(int(a.get("limit", 15)), 30))).all()
        return {"experiments": [sreg.as_dict(e, full=False) for e in rows]}
    if name in ("science_experiment_detail", "science_report"):
        e = db.scalar(select(ScienceExperiment).where(ScienceExperiment.id == str(a["id"]), ScienceExperiment.is_public.is_(True)))
        if not e:
            return {"error": "Experimento não encontrado ou não público"}
        d = sreg.as_dict(e)
        return srep.from_experiment(d) if name == "science_report" else d
    if name == "science_evidence_criteria":
        return sev.criteria()
    if name == "science_randomness_monitor":
        c = ssvc.cached(db, "randomness", lot)
        p = c["payload"] or {}
        return {"status": c["status"], "tests": p.get("tests"), "signals": p.get("signals"),
                "battery_false_positive_rate": p.get("battery_false_positive_rate"), "provenance": p.get("provenance"),
                "interpretation": p.get("interpretation")}
    if name == "science_arena":
        c = ssvc.cached(db, "arena", lot)
        p = c["payload"] or {}
        return {"status": c["status"], "protocol": p.get("protocol"), "conclusion": p.get("conclusion"),
                "models": [{k: m[k] for k in ("model", "label", "chosen_params", "test", "verdict")} for m in p.get("models", [])],
                "disclaimer": p.get("disclaimer")}
    raise ValueError(f"Ferramenta desconhecida: {name}")


def _serialize(result, limit: int = 14_000) -> str:
    s = json.dumps(clean(result), ensure_ascii=False, default=str)
    return s if len(s) <= limit else s[:limit] + '…"[resultado truncado]"'


def chat(db: Session, provider: AIProvider, message: str, history: list[dict]) -> dict:
    s = get_settings()
    msgs = [{"role": m["role"], "text": str(m.get("text", ""))[:4000]} for m in history if m.get("role") in ("user", "assistant")]
    msgs.append({"role": "user", "text": message})
    trace = []
    usage = {"input_tokens": 0, "output_tokens": 0, "requests": 0}
    for _ in range(s.ai_max_tool_rounds):
        resp = provider.complete(SYSTEM, msgs, TOOLS)
        usage["requests"] += 1
        usage["input_tokens"] += int(resp.usage.get("input_tokens", 0) or 0)
        usage["output_tokens"] += int(resp.usage.get("output_tokens", 0) or 0)
        if not resp.tool_calls:
            log.info("ai chat", extra={"provider": provider.name, "model": resp.model, **usage, "tools": [t["name"] for t in trace]})
            return {
                "usage": usage,
                "answer": resp.text,
                "tool_calls": trace,
                "data_sources": sorted({t["name"] for t in trace}),
                "grounded": bool(trace),
                "model": resp.model,
                "provider": provider.name,
                "disclaimer": "Respostas baseadas em funções matemáticas do backend. Sorteios são aleatórios; nenhuma análise garante resultados.",
            }
        msgs.append({"role": "assistant", "text": resp.text, "tool_calls": resp.tool_calls})
        results = []
        for call in resp.tool_calls:
            try:
                out = execute(db, call["name"], call.get("args") or {})
                results.append({"id": call["id"], "content": _serialize(out)})
                trace.append({"name": call["name"], "args": call.get("args"), "ok": True})
            except HTTPException as e:
                results.append({"id": call["id"], "content": json.dumps({"error": e.detail}, ensure_ascii=False, default=str), "error": True})
                trace.append({"name": call["name"], "args": call.get("args"), "ok": False, "error": str(e.detail)})
            except Exception as e:  # noqa: BLE001
                log.warning("tool error", extra={"tool": call["name"], "error": str(e)})
                results.append({"id": call["id"], "content": json.dumps({"error": str(e)}, ensure_ascii=False), "error": True})
                trace.append({"name": call["name"], "args": call.get("args"), "ok": False, "error": str(e)})
        msgs.append({"role": "tool", "results": results})
    log.info("ai chat round limit", extra={"provider": provider.name, **usage})
    return {"usage": usage, "answer": "Limite de etapas de análise atingido. Reformule a pergunta de forma mais específica.",
            "tool_calls": trace, "data_sources": sorted({t["name"] for t in trace}), "grounded": bool(trace),
            "provider": provider.name, "model": "", "disclaimer": ""}
