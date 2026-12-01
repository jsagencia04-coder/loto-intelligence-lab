from __future__ import annotations

from decimal import Decimal
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Lottery = Literal["lotofacil", "megasena", "quina", "lotomania", "duplasena", "timemania", "diadesorte", "supersete", "maismilionaria"]


def clean(o):
    """Converte tipos NumPy/Decimal em tipos JSON nativos."""
    if isinstance(o, dict):
        return {str(k) if not isinstance(k, (str, int)) else (int(k) if isinstance(k, np.integer) else k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, Decimal):
        return str(o)
    return o


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterIn(Strict):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    name: str = Field(default="", max_length=120)


class LoginIn(Strict):
    email: EmailStr
    password: str = Field(max_length=128)


class LeadIn(Strict):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    lottery_interest: Lottery
    consent: bool
    website: str | None = Field(default=None, max_length=0, description="honeypot anti-spam; deve ficar vazio")

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if any(c in v for c in "<>{}"):
            raise ValueError("Caracteres inválidos no nome")
        return v

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("É necessário consentir com o tratamento de dados (LGPD)")
        return v


Range = tuple[int, int]


class FiltersIn(Strict):
    odd: Range | None = None
    primes: Range | None = None
    sum: Range | None = None
    max_consecutive: int | None = Field(default=None, ge=1, le=50)
    ranges: list[Range] | None = None
    include: list[int] = Field(default_factory=list, max_length=15)
    exclude: list[int] = Field(default_factory=list, max_length=10)


class GenerateIn(Strict):
    lottery: Lottery = "lotofacil"
    mode: Literal["random", "configurable", "optimized"] = "random"
    games: int = Field(ge=1, le=200)
    filters: FiltersIn | None = None
    budget: Decimal | None = Field(default=None, gt=0, le=1_000_000)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    time_limit_s: float = Field(default=10, ge=1, le=30)
    balance: bool = True


class PortfolioIn(Strict):
    lottery: Lottery = "lotofacil"
    games: list[list[int]] = Field(min_length=1, max_length=500)


class SimulateIn(Strict):
    lottery: Lottery = "lotofacil"
    simulations: int = Field(ge=100, le=1_000_000)
    games: list[list[int]] | None = Field(default=None, max_length=200)
    strategy: Literal["random", "configurable", "optimized"] | None = None
    n_games: int | None = Field(default=None, ge=1, le=200)
    filters: FiltersIn | None = None
    budget: Decimal | None = Field(default=None, gt=0, le=1_000_000)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)


class HypothesisIn(Strict):
    lottery: Lottery = "lotofacil"
    type: Literal["feature_distribution", "feature_value_rate", "number_frequency"]
    feature: str | None = None
    value: int | None = None
    number: int | None = Field(default=None, ge=1, le=100)
    statement: str = Field(default="", max_length=500)
    train_fraction: float = Field(default=0.7, ge=0.3, le=0.9)
    alpha: float = Field(default=0.05, gt=0, le=0.1)
    family_size: int = Field(default=1, ge=1, le=10_000)
    null_reps: int = Field(default=200, ge=20, le=1000)
    seed: int = Field(default=0, ge=0)


class BacktestIn(Strict):
    lottery: Lottery = "lotofacil"
    strategy: Literal["random", "hot", "cold", "filters"]
    params: dict = Field(default_factory=dict)
    games: int = Field(ge=1, le=100)
    train_size: int = Field(ge=1)
    seed: int = Field(default=0, ge=0)
    baseline_reps: int = Field(default=20, ge=1, le=100)
    max_steps: int = Field(default=300, ge=1, le=2000)
    family_size: int = Field(default=1, ge=1, le=1000, description="Nº de estratégias comparadas na mesma investigação (Bonferroni)")


class RecordIn(Strict):
    lottery: Lottery = "lotofacil"
    algorithm: str = Field(min_length=1, max_length=60)
    parameters: dict = Field(default_factory=dict)
    games: list[list[int]] = Field(min_length=1, max_length=500)
    is_public: bool = False
    parent_id: str | None = None
    reference_contest: int | None = Field(default=None, ge=1)


class ChatIn(Strict):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list, max_length=20)


class EventIn(Strict):
    experiment: str = Field(pattern=r"^[a-z0-9_\-]{1,60}$")
    variant: str = Field(pattern=r"^[a-zA-Z0-9_\-]{1,30}$")
    event: Literal["exposure", "conversion"]
