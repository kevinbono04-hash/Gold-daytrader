"""Journal du soir (plan vs réalité) et évaluation agrégée (Phase 5)."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, Field

from .common import SCHEMA_VERSION, StrictModel

ScenarioOutcome = Literal[
    "objectif atteint", "invalidé", "ouvert", "non déclenché", "déjà caduc", "sortie temps", "abstention", "refusé"
]


class ScenarioReview(StrictModel):
    id: str
    name: str
    outcome: ScenarioOutcome
    touched_at: AwareDatetime | None = None
    resolved_at: AwareDatetime | None = None
    hypothetical_r: float | None = Field(default=None, description="+R:R1 si objectif, −1 si invalidé, None sinon")
    risk_verdict: str | None = None
    # v1.1 : trade évalué par le code (catalogue)
    setup_id: str | None = None
    status_detail: str | None = None
    conditions: list[tuple[str, str]] = Field(default_factory=list)
    entry: float | None = None
    stop: float | None = None
    target: float | None = None
    exit_price: float | None = None


class JournalEntry(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    as_of: AwareDatetime
    evaluated_until: AwareDatetime
    bias: str
    confidence_pct: int
    abstention: bool
    reference_price: float | None
    close_at_end: float | None
    move: float | None = Field(default=None, description="Clôture de fin − prix de référence ($)")
    move_atr_1d: float | None = None
    range_after: float | None = None
    range_after_atr_1d: float | None = None
    bias_outcome: Literal["juste", "faux", "non évalué"]
    brier: float | None = None
    p_up: float | None = Field(default=None, description="v1.1 : probabilité de hausse implicite (None si undecided)")
    decision: str | None = None
    scenarios: list[ScenarioReview] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class CalibrationBucket(StrictModel):
    bucket: str
    n: int
    mean_confidence: float | None
    hit_rate: float | None


class Evaluation(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    days: int
    period: tuple[str, str]
    bias_counts: dict[str, int]
    directional_days: int
    brier_mean: float | None
    brier_reference_50: float | None = Field(description="Brier d'une prévision constante à 50 % sur les mêmes jours")
    calibration: list[CalibrationBucket]
    scenario_outcomes: dict[str, int]
    invalidation_rate: float | None = Field(description="Invalidés / scénarios déclenchés et résolus")
    target_rate: float | None
    hypothetical_r_total: float
    hypothetical_r_mean: float | None
    abstention_days: int
    range_atr_abstention: float | None
    range_atr_other: float | None
    risk_verdict_outcomes: dict[str, dict[str, int]]
    notes: list[str]
