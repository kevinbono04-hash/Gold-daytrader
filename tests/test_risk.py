"""Risk Manager consultatif : valeurs vérifiées à la main."""

from __future__ import annotations

from typing import Literal

import pytest

from gold_daytrader.risk.manager import apply_to_plan, direction_of, evaluate_scenario
from gold_daytrader.schemas import load_config
from gold_daytrader.schemas.plan import Plan, Scenario

from .conftest import ROOT, load_example

RISK = load_config(ROOT / "config").risk  # glissement 10 pts × 0,01 = 0,10 $ ; contrat 100 oz ; R:R min 1,5


def sc(
    name: Literal["bullish", "bearish", "neutral"],
    zone: tuple[float, float],
    inv: float,
    targets: list[float],
    sid: str = "S1",
) -> Scenario:
    return Scenario(
        id=sid, name=name, zone_of_interest=zone, trigger="t", confirmation="c", invalidation=inv, targets=targets
    )


def test_long_hand_checked() -> None:
    # entrée = haut de zone 100 + 0,10 = 100,10 ; risque = 100,10 − 95 + 0,10 = 5,20
    # R:R = (110 − 100,10)/5,20 = 1,90 ; (120 − 100,10)/5,20 = 3,83 ; risque/lot = 5,20 × 100 = 520 $
    r = evaluate_scenario(sc("bullish", (98, 100), 95, [110, 120]), RISK, ref=101, atr15=4, atr1h=8)
    assert r.direction == "long" and r.entry_reference == 100.10
    assert r.stop_distance_usd == 5.20 and r.reward_risk_by_target == [1.9, 3.83]
    assert r.risk_per_lot_usd == 520.0 and r.stop_atr_15m == 1.3
    assert r.verdict == "PASS"


def test_short_low_rr_is_only_a_warning() -> None:
    # entrée = 100 − 0,10 = 99,90 ; risque = 103 − 99,90 + 0,10 = 3,20 ; R:R = (99,90 − 96)/3,20 = 1,22 < 1,5
    r = evaluate_scenario(sc("bearish", (100, 101), 103, [96]), RISK, ref=100.5, atr15=4, atr1h=8)
    assert r.direction == "short" and r.reward_risk == 1.22
    assert r.verdict == "WARN"  # consultatif : pas de blocage


def test_neutral_leg_direction_and_entry() -> None:
    s = sc("neutral", (3595.5, 3642.5), 3571.3, [3610.5])
    assert direction_of(s) == "long"
    r = evaluate_scenario(s, RISK, ref=3600, atr15=7, atr1h=18)
    # jambe longue depuis le bas de zone : entrée 3595,60 ; risque 3595,60 − 3571,30 + 0,10 = 24,40 ; R:R 14,90/24,40 = 0,61
    assert r.entry_reference == 3595.6 and r.stop_distance_usd == 24.4 and r.reward_risk == 0.61
    assert r.verdict == "WARN"


def test_block_only_when_invalidated_or_impossible() -> None:
    assert evaluate_scenario(sc("bullish", (98, 100), 95, [110]), RISK, ref=94, atr15=4, atr1h=8).verdict == "BLOCK"
    reached = evaluate_scenario(sc("bullish", (98, 100), 95, [110]), RISK, ref=111, atr15=4, atr1h=8)
    assert reached.verdict == "WARN" and any(x.rule == "target_reached" for x in reached.rules)


@pytest.mark.parametrize(("atr15", "atr1h", "rule"), [(20, 40, "stop_noise"), (4, 1, "stop_wide"), (4, 8, "stop_size")])
def test_stop_size_flags(atr15: float, atr1h: float, rule: str) -> None:
    r = evaluate_scenario(sc("bullish", (98, 100), 95, [110]), RISK, ref=101, atr15=atr15, atr1h=atr1h)
    assert any(x.rule == rule for x in r.rules)


def test_apply_to_plan_copies_rr() -> None:
    from gold_daytrader.schemas.risk_check import RiskCheckReport

    plan = Plan.model_validate(load_example("plan.json"))
    s = plan.scenarios[0]
    r = evaluate_scenario(s, RISK, ref=2650, atr15=4, atr1h=8)
    rep = RiskCheckReport(run_id=plan.run_id, as_of=plan.as_of, account_currency="EUR", scenarios=[r])
    out = apply_to_plan(plan, rep)
    assert out.scenarios[0].reward_risk == r.reward_risk and out.scenarios[0].risk_check_ref == "risk_check.json#S1"
