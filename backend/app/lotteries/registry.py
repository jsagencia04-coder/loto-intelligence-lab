"""Registro de modalidades.

Apenas modalidades com regras validadas documentalmente ficam com
``validated=True``. As demais estão declaradas para que a arquitetura
suporte a expansão, mas qualquer cálculo sobre elas é recusado até que
as regras e a tabela de preços sejam conferidas em fonte oficial.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from math import comb


@dataclass(frozen=True)
class PriceTable:
    """Tabela de preço versionada. Nunca editar uma versão: criar outra."""

    version: str
    price_per_combination: Decimal
    valid_from: date
    source: str
    verified_on: date
    notes: str = ""


@dataclass(frozen=True)
class PrizeTier:
    hits: int
    label: str
    # Valor fixo em R$, quando a regra estabelece prêmio fixo e ele foi
    # validado. ``None`` = rateio variável ou valor ainda não validado.
    fixed_prize: Decimal | None = None


@dataclass(frozen=True)
class LotteryRules:
    slug: str
    name: str
    universe: int  # dezenas disponíveis, numeradas de 1..universe
    drawn: int  # dezenas sorteadas por concurso
    min_pick: int
    max_pick: int
    prize_tiers: tuple[PrizeTier, ...]
    price_tables: tuple[PriceTable, ...] = field(default_factory=tuple)
    validated: bool = False
    rules_source: str = ""

    @property
    def total_combinations(self) -> int:
        return comb(self.universe, self.drawn)

    @property
    def min_prize_hits(self) -> int:
        return min(t.hits for t in self.prize_tiers)

    def current_price(self, on: date | None = None) -> PriceTable:
        on = on or date.today()
        valid = [p for p in self.price_tables if p.valid_from <= on]
        if not valid:
            raise LookupError(f"Sem tabela de preço vigente para {self.slug} em {on}")
        return max(valid, key=lambda p: p.valid_from)

    def bet_cost(self, picked: int, on: date | None = None) -> Decimal:
        """Custo de uma aposta com ``picked`` dezenas marcadas.

        Uma aposta múltipla equivale a C(picked, drawn) apostas simples.
        """
        if not self.min_pick <= picked <= self.max_pick:
            raise ValueError(f"{self.name}: marcar entre {self.min_pick} e {self.max_pick} dezenas")
        return self.current_price(on).price_per_combination * comb(picked, self.drawn)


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
        # Valores fixos das faixas 11-13 não foram validados em fonte
        # oficial durante a construção; ficam None até verificação.
        PrizeTier(13, "13 acertos"),
        PrizeTier(12, "12 acertos"),
        PrizeTier(11, "11 acertos"),
    ),
    price_tables=(
        PriceTable(
            version="lotofacil-2025-07",
            price_per_combination=Decimal("3.50"),
            valid_from=date(2025, 7, 1),
            source=(
                "Tabela da CAIXA reproduzida por veículos de imprensa (InfoMoney, "
                "Diário do Nordeste, out/2026): 15=R$3,50 ... 20=R$54.264,00. "
                "Portal loterias.caixa.gov.br inacessível no momento da verificação."
            ),
            verified_on=date(2026, 11, 30),
            notes="Data de início da vigência a confirmar no portal oficial.",
        ),
    ),
    validated=True,
    rules_source="Regras da modalidade: 25 dezenas, 15 sorteadas, apostas de 15 a 20, prêmios de 11 a 15 acertos.",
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
