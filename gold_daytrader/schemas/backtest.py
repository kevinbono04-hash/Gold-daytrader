"""Rapport de backtest des setups (Phase 5)."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, Field

from .common import SCHEMA_VERSION, StrictModel


class PeriodStat(StrictModel):
    n: int = Field(ge=0)
    mean_r: float | None = None


class GridPoint(StrictModel):
    params: dict[str, float]
    n: int = Field(ge=0)
    mean_r: float | None = None


class SetupResult(StrictModel):
    name: str
    params: dict[str, float]
    n: int = Field(ge=0)
    win_rate: float | None = None
    win_rate_ci: tuple[float, float] | None = None
    mean_r: float | None = None
    mean_r_ci: tuple[float, float] | None = None
    total_r: float = 0.0
    max_drawdown_r: float = 0.0
    profit_factor: float | None = None
    longs: int = Field(ge=0, default=0)
    shorts: int = Field(ge=0, default=0)
    monthly: dict[str, PeriodStat] = Field(default_factory=dict)
    in_sample: PeriodStat
    out_of_sample: PeriodStat
    grid: list[GridPoint] = Field(default_factory=list)
    share_grid_positive: float | None = None
    significant: bool
    fragile: bool
    verdict: Literal["non significatif", "significatif positif", "significatif négatif", "pas de résultat"]


class BacktestReport(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    generated_at: AwareDatetime
    data_source: str
    period_start: AwareDatetime
    period_end: AwareDatetime
    oos_start: AwareDatetime
    bars_5m: int
    assumptions: list[str]
    min_occurrences_significant: int
    setups: list[SetupResult]
