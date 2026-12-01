"""Relatórios científicos exportáveis (PDF e CSV).

Cada relatório traz: objetivo, metodologia, fonte dos dados (separando oficiais, independentes e
simulados), amostra, hipóteses, resultados, gráficos, intervalos de confiança, limitações,
conclusões, versão do algoritmo e data de execução.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone

from app.science import ALGORITHM_VERSION
from app.science.common import SOURCE_NOTE

DISCLAIMER = ("Este relatório descreve análises estatísticas de resultados passados. Não contém previsões, "
              "não indica apostas e não promete ganhos. Associação histórica não implica capacidade de previsão.")


def _prov_lines(prov: dict | None) -> list[str]:
    if not prov:
        return ["Fonte: não informada."]
    if prov.get("simulated"):
        return ["Dados SIMULADOS (sintéticos uniformes) — não são resultados históricos."]
    out = []
    for k, v in (prov.get("by_status") or {}).items():
        out.append(f"{v} concursos — {SOURCE_NOTE.get(k, k)}")
    return out or ["Fonte: não informada."]


def from_experiment(e: dict) -> dict:
    res = e.get("result") or {}
    conclusions = {
        "rejeita_h0": "A hipótese nula foi rejeitada no nível adotado após correção. Isso é um sinal estatístico, "
                      "não uma previsão; sem confirmação independente permanece exploratório.",
        "nao_rejeita_h0": "Não houve evidência suficiente para rejeitar a hipótese nula após correção (resultado negativo).",
        "inconclusivo": "A amostra é insuficiente para conclusão.",
        "informativo": "Resultado descritivo/metodológico.",
    }.get(e.get("outcome"), "")
    table = []
    for k in ("estimate", "null_value", "effect", "effect_std", "p_value", "p_adjusted", "statistic", "n"):
        if k in res and not isinstance(res[k], (dict, list)):
            table.append((k, res[k]))
    chart = None
    if isinstance(res.get("blocks"), list) and res["blocks"]:
        chart = {"title": "Efeito por bloco temporal", "labels": [f"{b['from']}–{b['to']}" for b in res["blocks"]],
                 "values": [b["effect"] for b in res["blocks"]]}
    return {
        "title": e["title"], "id": e["id"], "objective": e.get("hypothesis"), "methodology": e.get("method"),
        "null_hypothesis": e.get("null_hypothesis"), "sources": _prov_lines((e.get("sample") or {}).get("provenance")),
        "sample": e.get("sample"), "period": e.get("period"), "params": e.get("params"), "seed": e.get("seed"),
        "results_table": table, "ci": e.get("ci"), "effect_size": e.get("effect_size"), "correction": e.get("correction"),
        "evidence": {"class": e.get("evidence_class_label"), "score": e.get("evidence_score"),
                     "components": (e.get("evidence_breakdown") or {}).get("components")},
        "limitations": e.get("limitations"), "conclusions": conclusions, "chart": chart,
        "algorithm_version": e.get("algorithm_version"), "executed_at": e.get("created_at"), "hash": e.get("hash"),
        "generated_at": datetime.now(timezone.utc).isoformat(), "disclaimer": DISCLAIMER,
    }


def from_randomness(p: dict) -> dict:
    return {
        "title": "Monitor de aleatoriedade", "id": "randomness",
        "objective": "Verificar se os resultados armazenados são compatíveis com o modelo nulo de sorteio uniforme.",
        "methodology": f"Bateria de {len(p['tests'])} testes; valores-p analíticos ou por {p['reps']} simulações de referência "
                       f"(seed {p['seed']}); {p['correction']}. Taxa de falsos positivos da bateria em dados uniformes: "
                       f"{p['battery_false_positive_rate']:.3f}.",
        "null_hypothesis": "Sorteio uniforme de 15 entre 25 dezenas, sem reposição, independente entre concursos.",
        "sources": _prov_lines(p.get("provenance")), "sample": {"n": p["draws"]}, "period": p.get("period"),
        "params": {"reps": p["reps"]}, "seed": p["seed"],
        "results_table": [(t["label"], f"p={_f(t['p_value'])} | p_BH={_f(t['p_bh'])} | FPR={_f(t['false_positive_rate'])} | {t['status']}")
                          for t in p["tests"]],
        "ci": {"frequencias": [(f["number"], f["relative"], f["ci95"]) for f in p["frequency"]]},
        "limitations": p["interpretation"],
        "conclusions": ("Sinais encontrados (exigem investigação adicional, não indicam fraude): " + ", ".join(p["signals"]))
        if p["signals"] else "Nenhum teste rejeitou o modelo nulo após correção.",
        "chart": {"title": "Frequência relativa por dezena (esperado 0,6)", "labels": [str(f["number"]) for f in p["frequency"]],
                  "values": [f["relative"] for f in p["frequency"]], "reference": 0.6},
        "algorithm_version": p.get("algorithm_version", ALGORITHM_VERSION), "executed_at": None,
        "generated_at": datetime.now(timezone.utc).isoformat(), "disclaimer": DISCLAIMER,
    }


def from_arena(p: dict) -> dict:
    pr = p["protocol"]
    return {
        "title": "Arena científica — comparação de métodos", "id": "arena",
        "objective": "Comparar modelos estatísticos com o modelo uniforme fora da amostra, sem vazamento temporal.",
        "methodology": f"Walk-forward; validação {pr['validation_contests']} para escolha de hiperparâmetros; teste independente "
                       f"{pr['test_contests']}; {pr['correction']}; {pr['permutation_reps']} permutações (seed {pr['seed']}).",
        "null_hypothesis": "Nenhum modelo tem log-loss menor que o uniforme.",
        "sources": _prov_lines(p.get("provenance")), "sample": {"test_draws": pr["test_draws"]}, "period": pr, "params": {},
        "seed": pr["seed"],
        "results_table": [(m["label"], f"Δlog-loss={_f(m['test']['delta_vs_uniform'], 6)} IC95%={[_f(x, 6) for x in m['test']['delta_ci95']]} "
                                       f"p_Holm={_f(m['test']['p_holm'])} | {m['verdict']}") for m in p["models"]],
        "ci": None, "limitations": p["disclaimer"], "conclusions": p["conclusion"],
        "chart": {"title": "Acertos médios (top-15) no teste; esperado 9", "labels": [m["model"] for m in p["models"]],
                  "values": [m["test"]["mean_hits_top15"] for m in p["models"]], "reference": 9.0},
        "algorithm_version": p.get("algorithm_version", ALGORITHM_VERSION), "executed_at": None,
        "generated_at": datetime.now(timezone.utc).isoformat(), "disclaimer": DISCLAIMER,
    }


def _f(x, d: int = 4) -> str:
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{d}f}"
    return str(x)


def to_csv(rep: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["secao", "campo", "valor"])
    for k in ("title", "id", "objective", "methodology", "null_hypothesis", "algorithm_version", "executed_at", "generated_at", "seed"):
        w.writerow(["identificacao", k, rep.get(k)])
    for s in rep["sources"]:
        w.writerow(["fonte", "dados", s])
    for k, v in (rep.get("sample") or {}).items():
        w.writerow(["amostra", k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v])
    for k, v in (rep.get("period") or {}).items():
        w.writerow(["periodo", k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v])
    for k, v in rep.get("results_table") or []:
        w.writerow(["resultado", k, v])
    for sect in ("ci", "effect_size", "correction", "evidence"):
        if rep.get(sect):
            w.writerow([sect, "json", json.dumps(rep[sect], ensure_ascii=False, default=str)])
    if rep.get("chart"):
        for lab, val in zip(rep["chart"]["labels"], rep["chart"]["values"]):
            w.writerow(["grafico", lab, val])
    w.writerow(["limitacoes", "", rep.get("limitations")])
    w.writerow(["conclusoes", "", rep.get("conclusions")])
    w.writerow(["aviso", "", rep["disclaimer"]])
    return "﻿" + buf.getvalue()


def to_pdf(rep: dict) -> bytes:
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing, Line, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                            title=rep["title"], author="LOTO INTELLIGENCE LAB — Science Engine")
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=10, leading=13.5)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11, textColor=colors.HexColor("#444444"))
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12.5, spaceBefore=10, spaceAfter=4)

    def esc(t):
        return (str(t) if t is not None else "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    el = [Paragraph(esc(rep["title"]), ss["Title"]),
          Paragraph(f"LOTO SCIENCE ENGINE · versão do algoritmo {esc(rep.get('algorithm_version'))} · "
                    f"executado em {esc(rep.get('executed_at') or '—')} · gerado em {esc(rep['generated_at'])}", small),
          Spacer(1, 8)]
    for title, key in (("Objetivo", "objective"), ("Metodologia", "methodology"), ("Hipótese nula", "null_hypothesis")):
        el += [Paragraph(title, h2), Paragraph(esc(rep.get(key)), body)]
    el += [Paragraph("Fonte dos dados", h2)] + [Paragraph("• " + esc(s), body) for s in rep["sources"]]
    if rep.get("period"):
        el += [Paragraph("Amostra e período", h2), Paragraph(esc(json.dumps({"amostra": rep.get("sample"), "periodo": rep.get("period")},
                                                                            ensure_ascii=False, default=str))[:1500], small)]
    el.append(Paragraph("Resultados", h2))
    if rep.get("results_table"):
        data = [["Medida", "Valor"]] + [[Paragraph(esc(k), small), Paragraph(esc(v), small)] for k, v in rep["results_table"]]
        t = Table(data, colWidths=[6 * cm, 11 * cm], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d1c33")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#bbbbbb")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("FONTSIZE", (0, 0), (-1, 0), 9)]))
        el.append(t)
    ch = rep.get("chart")
    if ch and ch.get("values"):
        el.append(Paragraph(esc(ch["title"]), h2))
        d = Drawing(460, 190)
        bc = VerticalBarChart()
        bc.x, bc.y, bc.width, bc.height = 40, 30, 400, 140
        bc.data = [[float(v) for v in ch["values"]]]
        bc.categoryAxis.categoryNames = [str(x)[:10] for x in ch["labels"]]
        bc.categoryAxis.labels.fontSize = 6
        bc.valueAxis.labels.fontSize = 7
        lo, hi = min(bc.data[0]), max(bc.data[0])
        ref = ch.get("reference")
        if ref is not None:
            lo, hi = min(lo, ref), max(hi, ref)
        pad = (hi - lo) * 0.25 or abs(hi) * 0.1 or 1
        bc.valueAxis.valueMin, bc.valueAxis.valueMax = lo - pad, hi + pad
        bc.bars[0].fillColor = colors.HexColor("#10b981")
        d.add(bc)
        if ref is not None:
            yref = bc.y + (ref - bc.valueAxis.valueMin) / (bc.valueAxis.valueMax - bc.valueAxis.valueMin) * bc.height
            d.add(Line(bc.x, yref, bc.x + bc.width, yref, strokeColor=colors.HexColor("#d4a017"), strokeDashArray=[3, 2]))
            d.add(String(bc.x + bc.width - 60, yref + 3, f"referência {ref}", fontSize=7, fillColor=colors.HexColor("#8a6d00")))
        el.append(d)
    for title, key in (("Intervalos de confiança", "ci"), ("Tamanho de efeito", "effect_size"), ("Correção para múltiplos testes", "correction"),
                       ("Índice de evidência (qualidade da evidência, não chance de ganhar)", "evidence")):
        if rep.get(key):
            el += [Paragraph(title, h2), Paragraph(esc(json.dumps(rep[key], ensure_ascii=False, default=str))[:2500], small)]
    el += [Paragraph("Limitações", h2), Paragraph(esc(rep.get("limitations")), body),
           Paragraph("Conclusões", h2), Paragraph(esc(rep.get("conclusions")), body), Spacer(1, 10),
           Paragraph(esc(rep["disclaimer"]), small)]
    if rep.get("hash"):
        el.append(Paragraph(f"Hash do registro (cadeia imutável): {esc(rep['hash'])}", small))
    doc.build(el)
    return buf.getvalue()
