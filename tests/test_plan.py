from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from gold_daytrader.schemas import Plan, verify_prices_against_levels


def test_example_is_valid(plan_dict: dict[str, Any]) -> None:
    Plan.model_validate(plan_dict)


def test_bullish_invalidation_must_be_below_zone(plan_dict: dict[str, Any]) -> None:
    plan_dict["scenarios"][0]["invalidation"] = 2650.0
    with pytest.raises(ValidationError, match="invalidation"):
        Plan.model_validate(plan_dict)


def test_bearish_geometry(plan_dict: dict[str, Any]) -> None:
    s = plan_dict["scenarios"][0]
    s.update(name="bearish", invalidation=2650.0, targets=[2620.0])
    Plan.model_validate(plan_dict)
    s["targets"] = [2641.0]
    with pytest.raises(ValidationError, match="objectifs"):
        Plan.model_validate(plan_dict)


def test_trigger_and_confirmation_required(plan_dict: dict[str, Any]) -> None:
    plan_dict["scenarios"][0]["confirmation"] = ""
    with pytest.raises(ValidationError):
        Plan.model_validate(plan_dict)


def test_undecided_allowed_with_abstention(plan_dict: dict[str, Any]) -> None:
    plan_dict.update(
        bias="undecided",
        scenarios=[],
        scalping_zones=[],
        abstention={"active": True, "reasons": ["Preuves insuffisantes"]},
    )
    Plan.model_validate(plan_dict)


def test_undecided_without_neutral_scenario_forces_abstention(plan_dict: dict[str, Any]) -> None:
    plan_dict["bias"] = "undecided"
    with pytest.raises(ValidationError, match="abstention"):
        Plan.model_validate(plan_dict)


def test_abstention_needs_reasons(plan_dict: dict[str, Any]) -> None:
    plan_dict["abstention"] = {"active": True, "reasons": []}
    with pytest.raises(ValidationError, match="motivée"):
        Plan.model_validate(plan_dict)


def test_confidence_is_percentage(plan_dict: dict[str, Any]) -> None:
    plan_dict["confidence_pct"] = 120
    with pytest.raises(ValidationError):
        Plan.model_validate(plan_dict)


def test_evidence_cannot_be_both_for_and_against(plan_dict: dict[str, Any]) -> None:
    plan_dict["evidence_against"] = ["MAC-01"]
    with pytest.raises(ValidationError, match="pour et contre"):
        Plan.model_validate(plan_dict)


def test_scalping_window_order(plan_dict: dict[str, Any]) -> None:
    plan_dict["scalping_zones"][0]["valid_window_paris"] = ["11:30", "09:00"]
    with pytest.raises(ValidationError):
        Plan.model_validate(plan_dict)


def test_prices_match_computed_levels(plan_dict: dict[str, Any]) -> None:
    plan = Plan.model_validate(plan_dict)
    levels = [2640.5, 2645.0, 2636.0, 2660.0, 2672.5]
    assert verify_prices_against_levels(plan, levels, tolerance=0.5) == []
    errors = verify_prices_against_levels(plan, levels[:-1], tolerance=0.5)
    assert errors == ["S1.targets[1]=2672.5 ne correspond à aucun niveau calculé (±0.5)"]
    assert verify_prices_against_levels(plan, [2672.0, *levels[:-1]], tolerance=0.5) == []
