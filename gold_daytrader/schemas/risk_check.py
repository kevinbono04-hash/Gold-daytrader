"""risk_check.json écrit par le Risk Manager (déterministe)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from .common import SCHEMA_VERSION, StrictModel

Verdict = Literal["PASS", "WARN", "BLOCK"]
_RANK: dict[Verdict, int] = {"PASS": 0, "WARN": 1, "BLOCK": 2}


def worst(verdicts: list[Verdict]) -> Verdict:
    return max(verdicts, key=lambda v: _RANK[v], default="PASS")


class RuleResult(StrictModel):
    rule: str = Field(min_length=1, description="Ex. 'min_reward_risk', 'news_blackout', 'max_spread'")
    verdict: Verdict
    detail: str = Field(min_length=1)


class ScenarioRiskCheck(StrictModel):
    scenario_id: Annotated[str, Field(pattern=r"^S\d+$")]
    verdict: Verdict
    rules: list[RuleResult] = Field(min_length=1)
    stop_distance_points: float | None = Field(default=None, ge=0)
    reward_risk: float | None = Field(default=None, ge=0)
    position_size_lots: float | None = Field(default=None, ge=0)
    risk_amount: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _verdict_is_worst(self) -> ScenarioRiskCheck:
        expected = worst([r.verdict for r in self.rules])
        if self.verdict != expected:
            raise ValueError(f"{self.scenario_id}: verdict {self.verdict} ≠ pire règle {expected}")
        return self


class RiskCheckReport(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    run_id: AwareDatetime
    as_of: AwareDatetime
    account_currency: str
    scenarios: list[ScenarioRiskCheck] = Field(default_factory=list)
    daily_rules: list[RuleResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
