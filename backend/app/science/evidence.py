"""EVIDENCE SCORE: índice transparente de QUALIDADE DA EVIDÊNCIA (0–100).

Não é probabilidade de acerto, não é chance de ganhar e não é percentual de sucesso futuro.
Os critérios e pesos abaixo são públicos (GET /api/science/evidence/criteria).
"""
from __future__ import annotations

from math import log10

CLASSES = {
    "insuficiente": "Evidência insuficiente",
    "exploratoria": "Evidência exploratória",
    "inconclusiva": "Evidência inconclusiva",
    "replicada": "Evidência replicada",
    "contraditoria": "Evidência contraditória",
}

CRITERIA = [
    {"key": "data_source", "weight": 10, "label": "Qualidade da fonte de dados",
     "rule": "Fração ponderada da amostra: oficial validado = 1; fonte independente = 0,6; aguardando validação = 0,3; divergência = 0."},
    {"key": "sample_size", "weight": 15, "label": "Tamanho da amostra",
     "rule": "min(1, log10(n)/log10(3000)); amostras abaixo de 100 concursos ou do mínimo do teste recebem 0."},
    {"key": "methodology", "weight": 15, "label": "Qualidade metodológica",
     "rule": "Pré-registrada com janelas disjuntas = 1; confirmação prospectiva = 1; exploratória = 0,4; monitoramento descritivo = 0,5. "
             "−0,2 se não houver correção para múltiplos testes quando houver mais de um teste."},
    {"key": "reproducibility", "weight": 10, "label": "Reprodutibilidade",
     "rule": "1 se seed, versão do algoritmo, parâmetros e versão dos dados estão registrados e a reexecução reproduz o hash do resultado."},
    {"key": "robustness", "weight": 10, "label": "Robustez",
     "rule": "Fração de subamostras (metades/blocos) em que o efeito tem o mesmo sinal do resultado principal."},
    {"key": "effect_size", "weight": 10, "label": "Tamanho de efeito",
     "rule": "min(1, |efeito padronizado| / 0,2). Efeitos minúsculos, mesmo significativos, pontuam pouco."},
    {"key": "independent_validation", "weight": 15, "label": "Validação independente",
     "rule": "1 se confirmada em dados disjuntos (posteriores) ao da descoberta; 0 se reprovada na confirmação ou sem confirmação."},
    {"key": "temporal_stability", "weight": 10, "label": "Estabilidade temporal",
     "rule": "1 − (dispersão do efeito entre blocos temporais / |efeito|), limitado a [0, 1]."},
    {"key": "false_positive_control", "weight": 5, "label": "Controle de falsos positivos",
     "rule": "1 se o valor-p ajustado (BH/Bonferroni) e a calibração em dados sintéticos uniformes estão disponíveis e coerentes."},
]
WEIGHTS = {c["key"]: c["weight"] for c in CRITERIA}
assert sum(WEIGHTS.values()) == 100

CLASS_RULES = [
    ("insuficiente", "Amostra abaixo do mínimo do teste, ou teste não executável."),
    ("contraditoria", "Descoberta e confirmação significativas em sentidos opostos; ou descoberta significativa e confirmação "
                      "significativa no sentido oposto; ou blocos temporais significativos com sinais opostos."),
    ("replicada", "Significativa após correção na descoberta E confirmada (significativa, mesmo sentido) em dados disjuntos "
                  "posteriores, com hipótese pré-registrada."),
    ("exploratoria", "Significativa após correção, mas sem confirmação independente (ou confirmação ainda não disponível)."),
    ("inconclusiva", "Nenhuma das anteriores: sem significância após correção, ou confirmação não significativa."),
]

DISCLAIMER = ("O índice mede a qualidade da evidência sobre uma hipótese estatística. Não é probabilidade de acerto, "
              "chance de ganhar nem previsão de resultados futuros.")


def _clip(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def score(*, n: int, min_n: int = 100, data_quality: float, stage: str, corrected: bool, n_tests: int,
          reproducible: bool, block_effects: list[float] | None, effect: float | None, effect_std: float | None,
          confirmed: bool | None, calibrated: bool, adjusted_p: float | None, alpha: float = 0.05) -> dict:
    comp = {}
    comp["data_source"] = _clip(data_quality)
    comp["sample_size"] = 0.0 if n < min_n else _clip(log10(max(n, 1)) / log10(3000))
    meth = {"pre_registrada": 1.0, "confirmacao": 1.0, "descoberta": 0.8, "exploratoria": 0.4,
            "monitoramento": 0.5, "arena": 0.6}.get(stage, 0.4)
    if n_tests > 1 and not corrected:
        meth -= 0.2
    comp["methodology"] = _clip(meth)
    comp["reproducibility"] = 1.0 if reproducible else 0.0
    if block_effects and effect not in (None, 0):
        same = [b for b in block_effects if b * effect > 0]
        comp["robustness"] = len(same) / len(block_effects)
        import statistics

        disp = statistics.pstdev(block_effects) if len(block_effects) > 1 else 0.0
        comp["temporal_stability"] = _clip(1 - disp / abs(effect))
    else:
        comp["robustness"] = 0.0
        comp["temporal_stability"] = 0.0
    comp["effect_size"] = _clip(abs(effect_std) / 0.2) if effect_std is not None else 0.0
    comp["independent_validation"] = 1.0 if confirmed else 0.0
    comp["false_positive_control"] = 1.0 if (corrected and calibrated and adjusted_p is not None) else (0.5 if corrected else 0.0)
    total = round(sum(WEIGHTS[k] * v for k, v in comp.items()))
    return {"score": int(total), "components": {k: round(v, 3) for k, v in comp.items()}, "weights": WEIGHTS,
            "disclaimer": DISCLAIMER}


def classify(*, n: int, min_n: int, significant: bool, direction: float | None, confirmation: dict | None,
             preregistered: bool, block_signif_signs: list[int] | None = None) -> str:
    if n < min_n:
        return "insuficiente"
    if block_signif_signs and len({s for s in block_signif_signs if s}) > 1:
        return "contraditoria"
    if confirmation is not None and confirmation.get("evaluated"):
        c_sig, c_dir = confirmation.get("significant"), confirmation.get("direction")
        if significant and c_sig and direction is not None and c_dir is not None and direction * c_dir < 0:
            return "contraditoria"
        if significant and c_sig and preregistered and (direction is None or c_dir is None or direction * c_dir > 0):
            return "replicada"
        return "inconclusiva" if not significant or not c_sig else "exploratoria"
    return "exploratoria" if significant else "inconclusiva"


def criteria() -> dict:
    return {"criteria": CRITERIA, "classes": CLASSES, "class_rules": CLASS_RULES, "disclaimer": DISCLAIMER,
            "total_weight": 100, "version": "evidence-1.0"}
