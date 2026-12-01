"""Catálogo comercial inicial (parâmetros sujeitos à aprovação administrativa).

Só entram em planos funcionalidades implementadas e validadas (``available=True``).
Todos os preços e limites são editáveis pelo administrador e versionados.
"""
from __future__ import annotations

FEATURES = [
    # key, label, módulo, descrição
    ("history_full", "Histórico completo", "LOTO DATA", "Todos os concursos com busca, filtros e exportação CSV."),
    ("dashboard", "Dashboard estatístico", "LOTO DATA", "Indicadores e análises estatísticas por período."),
    ("probability_calculator", "Calculadora de probabilidades", "LOTO MATH", "Probabilidades exatas de apostas e carteiras."),
    ("historical_indicators", "Indicadores históricos", "LOTO DATA", "Frequências, intervalos, repetições e distribuições."),
    ("my_games", "Meus jogos", "LOTO DATA", "Organização de combinações e apostas informadas."),
    ("auto_check", "Conferência automática", "LOTO DATA", "Conferência dos registros a cada novo resultado."),
    ("notifications", "Notificações", "LOTO DATA", "Avisos de resultados, conferências e validações."),
    ("combinatorial", "Análises combinatórias", "LOTO MATH", "Gerador combinatório com filtros e otimização."),
    ("monte_carlo", "Simulador Monte Carlo", "LOTO MATH", "Simulações com intervalos de confiança."),
    ("backtest", "Backtesting", "LOTO SCIENCE", "Validação walk-forward contra carteiras aleatórias."),
    ("science_lab", "Science Lab", "LOTO SCIENCE", "DNA estatístico, padrões, monitor de aleatoriedade e hipóteses exploratórias."),
    ("reports_advanced", "Relatórios avançados", "LOTO SCIENCE", "Relatórios científicos em PDF e CSV."),
    ("ai_analyst", "LOTO AI ANALYST", "LOTO AI", "Assistente que consulta o motor matemático para responder."),
    ("hypotheses_advanced", "Laboratório de hipóteses avançado", "LOTO SCIENCE", "Hipóteses pré-registradas com confirmação prospectiva."),
    ("arena", "Arena científica", "LOTO SCIENCE", "Comparação de modelos fora da amostra."),
    ("reports_custom", "Relatórios personalizados", "LOTO SCIENCE", "Relatórios dos seus próprios experimentos."),
    ("processing_plus", "Maior capacidade de processamento", "LOTO SCIENCE", "Limites ampliados de simulações, backtests e cálculos."),
]

ESSENTIAL = ["history_full", "dashboard", "probability_calculator", "historical_indicators", "my_games", "auto_check", "notifications"]
PRO = ESSENTIAL + ["combinatorial", "monte_carlo", "backtest", "science_lab", "reports_advanced"]
ELITE = PRO + ["ai_analyst", "hypotheses_advanced", "arena", "reports_custom", "processing_plus"]

LIMITS = {
    "essential": {"exports_day": 20},
    "pro": {"exports_day": 50, "simulations_day": 50, "simulator_max_sims": 100_000, "backtests_day": 20,
            "reports_day": 30, "hypotheses_month": 30, "science_ondemand_day": 300},
    "elite_ai": {"exports_day": 200, "simulations_day": 200, "simulator_max_sims": 300_000, "backtests_day": 60,
                 "reports_day": 100, "hypotheses_month": 100, "science_ondemand_day": 1000,
                 "ai_requests_day": 40, "ai_requests_month": 600, "ai_tokens_month": 2_000_000, "ai_cost_month_usd": 15},
}

PLANS = [
    {"code": "essential", "name": "Essential", "tagline": "Dados, estatística e conferência no dia a dia.", "sort": 1,
     "highlighted": False, "month": 2990, "year": 29900, "features": ESSENTIAL},
    {"code": "pro", "name": "Pro", "tagline": "Simulação, backtesting e o Science Lab.", "sort": 2,
     "highlighted": True, "month": 5990, "year": 59900, "features": PRO},
    {"code": "elite_ai", "name": "Elite AI", "tagline": "Inteligência artificial e pesquisa avançada.", "sort": 3,
     "highlighted": False, "month": 9990, "year": 99900, "features": ELITE},
]

# Recursos públicos da demonstração (sem cadastro e sem cartão)
PUBLIC_DEMO = ["último resultado e busca de concurso", "visão geral estatística", "calculadora de probabilidade de uma aposta",
               "simulação educacional limitada", "metodologia e transparência"]
