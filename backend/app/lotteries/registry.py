"""Registro de modalidades e tabela versionada de regras.

Fonte canônica: este arquivo, versionado no Git (cada alteração fica no
histórico e passa por revisão). Na inicialização, ``app.lotteries.sync``
replica as versões na tabela ``rule_versions`` do banco e recusa qualquer
versão já gravada cujo conteúdo tenha mudado: versões são imutáveis;
mudanças de regra exigem uma NOVA versão com nova vigência.

Princípio de não retroatividade: uma regra só se aplica a concursos dentro
de sua vigência (por número de concurso e data). Concursos fora de qualquer
vigência documentada não recebem valores em R$; o cálculo combinatório
(probabilidades) independe de preço e continua disponível.

Apenas modalidades com regras documentadas ficam com ``validated=True``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from math import comb

CONTEST_TYPES = {
    "regular": "Concurso regular",
    "final_zero": "Concurso de final zero",
    "independencia": "Lotofácil da Independência",
}


@dataclass(frozen=True)
class RuleVersion:
    """Uma versão de regra para um tipo de concurso. Nunca editar: criar outra."""

    version: str
    lottery: str
    contest_type: str
    valid_from: date
    valid_to: date | None
    from_contest: int | None
    to_contest: int | None
    price_per_combination: Decimal
    fixed_prizes: dict[int, Decimal]  # acertos -> R$
    distribution: dict[str, str]  # descrição das faixas variáveis
    rollover: str
    source: str
    consulted_on: date
    confidence: str  # "fonte_oficial" | "imprensa_reproduzindo_caixa" | "informado_pelo_responsavel"
    notes: str = ""

    # compatibilidade com chamadas existentes (current_price().verified_on)
    @property
    def verified_on(self) -> date:
        return self.consulted_on

    def applies_to(self, contest: int | None, on: date | None) -> bool:
        if contest is not None:
            if self.from_contest is not None and contest < self.from_contest:
                return False
            if self.to_contest is not None and contest > self.to_contest:
                return False
        if on is not None:
            if on < self.valid_from:
                return False
            if self.valid_to is not None and on > self.valid_to:
                return False
        return True

    def as_dict(self) -> dict:
        return {
            "version": self.version, "lottery": self.lottery, "contest_type": self.contest_type,
            "contest_type_label": CONTEST_TYPES.get(self.contest_type, self.contest_type),
            "valid_from": str(self.valid_from), "valid_to": str(self.valid_to) if self.valid_to else None,
            "from_contest": self.from_contest, "to_contest": self.to_contest,
            "price_per_combination": str(self.price_per_combination),
            "fixed_prizes": {str(k): str(v) for k, v in sorted(self.fixed_prizes.items())},
            "distribution": self.distribution, "rollover": self.rollover, "source": self.source,
            "consulted_on": str(self.consulted_on), "confidence": self.confidence, "notes": self.notes,
        }


@dataclass(frozen=True)
class PrizeTier:
    hits: int
    label: str


class NoRuleInForce(LookupError):
    """Nenhuma regra documentada cobre o concurso/data pedido."""


@dataclass(frozen=True)
class LotteryRules:
    slug: str
    name: str
    universe: int  # dezenas disponíveis, numeradas de 1..universe
    drawn: int  # dezenas sorteadas por concurso
    min_pick: int
    max_pick: int
    prize_tiers: tuple[PrizeTier, ...]
    rule_versions: tuple[RuleVersion, ...] = field(default_factory=tuple)
    special_contests: dict[int, str] = field(default_factory=dict)  # concurso -> contest_type
    validated: bool = False
    rules_source: str = ""

    @property
    def total_combinations(self) -> int:
        return comb(self.universe, self.drawn)

    @property
    def min_prize_hits(self) -> int:
        return min(t.hits for t in self.prize_tiers)

    def contest_type(self, contest: int) -> str:
        if contest in self.special_contests:
            return self.special_contests[contest]
        return "final_zero" if contest % 10 == 0 else "regular"

    def rule_for(self, contest: int | None = None, on: date | None = None, contest_type: str | None = None) -> RuleVersion:
        """Regra vigente para um concurso/data. Sem retroatividade."""
        if contest is None and on is None:
            on = date.today()
        ctype = contest_type or (self.contest_type(contest) if contest is not None else "regular")
        cands = [r for r in self.rule_versions if r.contest_type == ctype and r.applies_to(contest, on)]
        if not cands and ctype == "final_zero":
            # final zero usa os mesmos preços/prêmios fixos do regular; só muda a distribuição
            raise NoRuleInForce(f"Sem regra documentada para concurso de final zero ({contest or on})")
        if not cands:
            raise NoRuleInForce(f"Sem regra documentada para {self.name} ({CONTEST_TYPES.get(ctype, ctype)}) em {contest or on}")
        return max(cands, key=lambda r: r.valid_from)

    def current_price(self, on: date | None = None) -> RuleVersion:
        return self.rule_for(on=on or date.today(), contest_type="regular")

    def bet_cost(self, picked: int, on: date | None = None) -> Decimal:
        """Custo de uma aposta com ``picked`` dezenas marcadas: C(picked, drawn) × preço."""
        if not self.min_pick <= picked <= self.max_pick:
            raise ValueError(f"{self.name}: marcar entre {self.min_pick} e {self.max_pick} dezenas")
        return self.current_price(on).price_per_combination * comb(picked, self.drawn)


_D = Decimal
_SRC_2025 = (
    "Reajuste anunciado pela CAIXA em 03/07/2025, reproduzido pela Agência Brasil e outros veículos: "
    "Lotofácil de R$ 3,00 para R$ 3,50 a partir do concurso 3439 (apostas a partir de 09/07/2025, "
    "sorteio em 10/07/2025). Prêmios fixos R$ 7/14/35 conferidos nos rateios divulgados de concursos "
    "posteriores (ex.: 3511, 3561, 3713, 3800, 3811) e informados pelo responsável do projeto. "
    "Portal loterias.caixa.gov.br inacessível do ambiente de desenvolvimento em 01/12/2026."
)
_SRC_IND_2026 = (
    "Comunicado CAIXA de 18/07/2026 sobre a Lotofácil da Independência 2026 (concurso 3780, "
    "sorteio em 15/09/2026), reproduzido por BNLData e outros veículos; valores informados pelo "
    "responsável do projeto. Rateio divulgado do concurso 3780 confirma R$ 17,50 / 7,00 / 3,50."
)

LOTOFACIL_RULES = (
    RuleVersion(
        version="lotofacil-regular-2025-07-09",
        lottery="lotofacil", contest_type="regular",
        valid_from=date(2025, 7, 9), valid_to=None, from_contest=3439, to_contest=None,
        price_per_combination=_D("3.50"),
        fixed_prizes={11: _D("7.00"), 12: _D("14.00"), 13: _D("35.00")},
        distribution={
            "15": "62% do valor variável (após dedução dos prêmios fixos)",
            "14": "13% do valor variável",
            "acumulo_final_zero": "10% acumulados para concursos de final zero",
            "acumulo_independencia": "15% acumulados para a Lotofácil da Independência",
        },
        rollover="Sem acertador de 15, o valor da faixa acumula para o concurso seguinte.",
        source=_SRC_2025, consulted_on=date(2026, 12, 1), confidence="imprensa_reproduzindo_caixa",
        notes="Percentuais de distribuição obtidos de fontes secundárias; confirmar no regulamento oficial.",
    ),
    RuleVersion(
        version="lotofacil-final-zero-2025-07-09",
        lottery="lotofacil", contest_type="final_zero",
        valid_from=date(2025, 7, 9), valid_to=None, from_contest=3439, to_contest=None,
        price_per_combination=_D("3.50"),
        fixed_prizes={11: _D("7.00"), 12: _D("14.00"), 13: _D("35.00")},
        distribution={
            "15": "72% do valor variável + acumulado de final zero",
            "14": "13% do valor variável",
            "acumulo_independencia": "15% acumulados para a Lotofácil da Independência",
        },
        rollover="Sem acertador de 15, o valor da faixa acumula para o concurso seguinte.",
        source=_SRC_2025, consulted_on=date(2026, 12, 1), confidence="imprensa_reproduzindo_caixa",
        notes="Percentuais 72/13/15 de fontes secundárias; confirmar no regulamento oficial.",
    ),
    RuleVersion(
        version="lotofacil-independencia-2026",
        lottery="lotofacil", contest_type="independencia",
        valid_from=date(2026, 7, 19), valid_to=date(2026, 9, 15), from_contest=3780, to_contest=3780,
        price_per_combination=_D("3.50"),
        fixed_prizes={11: _D("3.50"), 12: _D("7.00"), 13: _D("17.50")},
        distribution={
            "15": "87% do valor variável + acumulados destinados à Independência",
            "14": "13% do valor variável",
        },
        rollover="Não acumula: sem acertador de 15, o prêmio passa à faixa seguinte, sucessivamente.",
        source=_SRC_IND_2026, consulted_on=date(2026, 12, 1), confidence="imprensa_reproduzindo_caixa",
        notes="Vigência = período de comercialização (a partir de 19/07/2026) até o sorteio.",
    ),
)

LOTOFACIL = LotteryRules(
    slug="lotofacil",
    name="Lotofácil",
    universe=25,
    drawn=15,
    min_pick=15,
    max_pick=20,
    prize_tiers=(
        PrizeTier(15, "15 acertos"),
        PrizeTier(14, "14 acertos"),
        PrizeTier(13, "13 acertos"),
        PrizeTier(12, "12 acertos"),
        PrizeTier(11, "11 acertos"),
    ),
    rule_versions=LOTOFACIL_RULES,
    # Concursos especiais identificados documentalmente. A Independência de 2025
    # (anterior) não está cadastrada: seu número e regras ainda não foram validados.
    special_contests={3780: "independencia"},
    validated=True,
    rules_source="25 dezenas, 15 sorteadas, apostas de 15 a 20, prêmios de 11 a 15 acertos.",
)

# Modalidades previstas na arquitetura. Sem validação documental -> bloqueadas.
_PENDING = {
    "megasena": "Mega-Sena",
    "quina": "Quina",
    "lotomania": "Lotomania",
    "duplasena": "Dupla Sena",
    "timemania": "Timemania",
    "diadesorte": "Dia de Sorte",
    "supersete": "Super Sete",
}

REGISTRY: dict[str, LotteryRules] = {LOTOFACIL.slug: LOTOFACIL}


class LotteryNotValidated(Exception):
    pass


def get_rules(slug: str) -> LotteryRules:
    if slug in REGISTRY:
        return REGISTRY[slug]
    if slug in _PENDING:
        raise LotteryNotValidated(
            f"{_PENDING[slug]} está prevista, mas suas regras ainda não foram validadas documentalmente."
        )
    raise KeyError(f"Modalidade desconhecida: {slug}")


def list_lotteries() -> list[dict]:
    out = [{"slug": r.slug, "name": r.name, "validated": r.validated} for r in REGISTRY.values()]
    out += [{"slug": s, "name": n, "validated": False} for s, n in _PENDING.items()]
    return out
