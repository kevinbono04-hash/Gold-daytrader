"""Modèles et chargement de config/*.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import Field, field_validator, model_validator

from .common import HHMM, AgentName, StrictModel

Timeframe = Literal["1D", "4H", "1H", "15m", "5m"]


def _tz(v: str) -> str:
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise ValueError(f"fuseau inconnu : {v}") from e
    return v


class SessionDef(StrictModel):
    timezone: str
    start: HHMM
    end: HHMM

    _check_tz = field_validator("timezone")(_tz)


class FixingDef(StrictModel):
    timezone: str
    time: HHMM

    _check_tz = field_validator("timezone")(_tz)


class Symbols(StrictModel):
    primary: str
    futures: list[str] = Field(default_factory=list)
    dxy: str | None = None


class ReportConfig(StrictModel):
    schedule_paris: HHMM
    formats: list[Literal["md", "html"]] = Field(min_length=1)


class QuantConfig(StrictModel):
    min_occurrences_significant: int = Field(ge=1)


class AgentEntry(StrictModel):
    name: AgentName
    stage: Literal["analysis", "contrarian"]
    enabled: bool = True


class Settings(StrictModel):
    display_timezone: str
    storage_timezone: Literal["UTC"]
    symbols: Symbols
    timeframes: list[Timeframe] = Field(min_length=1)
    sessions: dict[str, SessionDef]
    lbma_fixings: dict[str, FixingDef]
    report: ReportConfig
    quant: QuantConfig
    agents: list[AgentEntry]

    _check_tz = field_validator("display_timezone")(_tz)

    @model_validator(mode="after")
    def _unique_agents(self) -> Settings:
        names = [a.name for a in self.agents]
        if len(names) != len(set(names)):
            raise ValueError("noms d'agents dupliqués")
        return self


class BlackoutWindow(StrictModel):
    before_min: int = Field(ge=0)
    after_min: int = Field(ge=0)


class NewsBlackout(StrictModel):
    tier1: BlackoutWindow
    tier2: BlackoutWindow


class ContractSpec(StrictModel):
    symbol: str
    contract_size: float = Field(gt=0)
    tick_size: float = Field(gt=0)


class RiskConfig(StrictModel):
    account_currency: str = Field(pattern=r"^[A-Z]{3}$")
    risk_per_trade_pct: float = Field(gt=0, le=100)
    max_daily_loss_pct: float = Field(gt=0, le=100)
    max_trades_per_day: int = Field(ge=1)
    min_reward_risk: float = Field(gt=0)
    news_blackout: NewsBlackout
    max_spread_points: float = Field(gt=0)
    slippage_assumption_points: float = Field(ge=0)
    contract: ContractSpec

    @model_validator(mode="after")
    def _daily_vs_trade(self) -> RiskConfig:
        if self.max_daily_loss_pct < self.risk_per_trade_pct:
            raise ValueError("max_daily_loss_pct doit être >= risk_per_trade_pct")
        return self


class SourceEntry(StrictModel):
    adapter: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    provider: str
    priority: int = Field(ge=1)
    api_key_env: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_]*$")
    proxy_volume: bool = False
    series: list[str] = Field(default_factory=list)


class SourcesConfig(StrictModel):
    feeds: dict[str, list[SourceEntry]]

    @model_validator(mode="after")
    def _priorities(self) -> SourcesConfig:
        for feed, entries in self.feeds.items():
            if not entries:
                raise ValueError(f"flux '{feed}' sans source")
            prios = [e.priority for e in entries]
            if len(prios) != len(set(prios)):
                raise ValueError(f"flux '{feed}' : priorités dupliquées")
        return self


class ProjectConfig(StrictModel):
    settings: Settings
    risk: RiskConfig
    sources: SourcesConfig


def _read_yaml(path: Path) -> object:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_config(config_dir: Path | str = "config") -> ProjectConfig:
    d = Path(config_dir)
    return ProjectConfig(
        settings=Settings.model_validate(_read_yaml(d / "settings.yaml")),
        risk=RiskConfig.model_validate(_read_yaml(d / "risk.yaml")),
        sources=SourcesConfig.model_validate(_read_yaml(d / "sources.yaml")),
    )
