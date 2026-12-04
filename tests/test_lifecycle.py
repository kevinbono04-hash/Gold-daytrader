"""Cycle de vie v1.3 (addendum GOLD DESK v1.1) : statuts, entrées anticipée/confirmée, cas ambigus, positions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from pydantic import ValidationError

from gold_daytrader.desk.lifecycle import review_position, run_plan
from gold_daytrader.schemas.desk import ManualPosition
from gold_daytrader.schemas.plan import Plan

FIX = Path(__file__).resolve().parent / "fixtures" / "desk"
T0 = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
Bar = tuple[float, float, float]


def _sc(**kw: Any) -> dict[str, Any]:
    s: dict[str, Any] = {
        "id": "S1", "name": "bullish", "zone_of_interest": [2000.0, 2002.0],
        "trigger": "clôture 15m > 2005", "confirmation": "clôture 1h > 2005", "invalidation": 1995.0,
        "targets": [2015.0, 2025.0, 2035.0],
        "trigger_rule": {"kind": "close_above", "level": 2005.0, "timeframe": "15m"},
        "confirmation_rule": None, "after_tp1": "stop au point mort",
        "active_until": (T0 + timedelta(hours=8)).isoformat(),
    }  # fmt: skip
    s.update(kw)
    return s


def _plan(*scen: dict[str, Any]) -> Plan:
    return Plan.model_validate(
        {
            "schema_version": "1.3", "run_id": T0.isoformat(), "as_of": T0.isoformat(), "bias": "undecided",
            "confidence_pct": 50, "confidence_rationale": "test", "evidence_for": [], "evidence_against": [],
            "scenarios": list(scen) or [_sc()], "abstention": {"active": False, "reasons": []},
            "synthesis": {k: "x" for k in ("direction", "macro", "technical", "dollar_rates", "events", "intraday")},
            "key_levels": [{"price": 2005.0, "label": "PDH", "justification": "x", "importance": "haute"}],
        }
    )  # fmt: skip


def _run(plan: Plan, path: list[Bar], final: bool = False):  # type: ignore[no-untyped-def]
    rows, prev = [], path[0][2]
    for i, (h, lo, c) in enumerate(path):
        rows.append({"time": T0 + timedelta(minutes=5 * i), "open": prev, "high": h, "low": lo, "close": c})
        prev = c
    return run_plan(plan, pd.DataFrame(rows), T0 + timedelta(hours=9), "plan.json", "0" * 64, final).scenarios[0]


FLAT: Bar = (2003.0, 2001.0, 2002.0)
UP: Bar = (2007.0, 2004.0, 2006.0)  # 3e barre = clôture 15m au-dessus de 2005


def test_real_case_s1_2026_12_04() -> None:
    plan = Plan.model_validate_json((FIX / "plan_2026-12-04_update_1.json").read_text())
    bars = pd.read_csv(FIX / "xauusd_m5_2026-12-04_post_nfp.csv", parse_dates=["time"])
    s1 = run_plan(plan, bars, datetime(2026, 12, 4, 17, 15, tzinfo=UTC), "plan_update_1.json", "x").scenarios[0]
    got = [(e.time.strftime("%H:%M"), e.kind) for e in s1.events]
    assert got == [
        ("13:55", "zone_atteinte"), ("14:15", "declencheur_observe"), ("14:45", "tp1"),
        ("15:00", "confirmation"), ("15:00", "entree_confirmee_non_exploitable"), ("16:10", "tp2"),
    ]  # fmt: skip
    assert s1.status == "TP2 ATTEINT" and s1.trades == []  # aucune entrée confirmée exploitable
    pos = ManualPosition(
        recorded_at=datetime(2026, 12, 4, 13, 59, tzinfo=UTC), scenario_id="S1", side="BUY", entry_price=3712.0,
        entry_time=datetime(2026, 12, 4, 13, 58, tzinfo=UTC),
    )  # fmt: skip
    rv = review_position(pos, s1)
    assert rv.entry_type == "ANTICIPÉE (hors plan)"  # jamais requalifiée en CONFIRMÉE
    assert s1.events[3].kind == "confirmation"  # le scénario n'est pas modifié par la position


def test_trigger_without_confirmation_rule_is_confirmed_entry_then_tps() -> None:
    s = _run(_plan(), [FLAT, FLAT, UP, (2016.0, 2006.0, 2014.0), (2026.0, 2014.0, 2024.0)])
    assert [e.kind for e in s.events] == ["zone_atteinte", "declencheur_observe", "entree_confirmee", "tp1", "tp2"]
    assert s.status == "TP2 ATTEINT" and s.trades[0].mode == "CONFIRMÉE" and s.trades[0].targets_hit == [1, 2]


def test_stop_and_tp_same_bar_counts_stop() -> None:
    s = _run(_plan(), [FLAT, FLAT, UP, (2030.0, 1990.0, 2000.0)])
    assert s.status == "STOP ATTEINT" and "tp1" not in [e.kind for e in s.events]


def test_trigger_and_confirmation_on_same_close() -> None:
    conf = {"kind": "close_above", "level": 2005.0, "timeframe": "1h"}
    path = [FLAT] * 11 + [(2007.0, 2004.0, 2006.0)]  # la 12e barre ferme à la fois une 15m et une 1h
    s = _run(_plan(_sc(confirmation_rule=conf)), path)
    kinds = [e.kind for e in s.events]
    assert kinds[-3:] == ["declencheur_observe", "confirmation", "entree_confirmee"] and s.status == "CONFIRMÉ"


def test_early_entry_distinct_and_not_on_trigger_bar() -> None:
    early = {"price": 2000.5, "stop": 1997.0, "condition": "retest de la zone"}
    s = _run(_plan(_sc(early_entry=early)), [(2003.0, 2000.4, 2002.0), FLAT, UP, (2016.0, 2006.0, 2014.0)])
    assert [e.kind for e in s.events][:2] == ["zone_atteinte", "entree_anticipee_possible"]
    assert s.trades[0].mode == "ANTICIPÉE" and s.trades[0].targets_hit == [1]
    # touche du prix anticipé seulement dans la bougie du déclencheur : pas d'entrée anticipée (ordre inconnu)
    s2 = _run(_plan(_sc(early_entry=early)), [FLAT, FLAT, (2007.0, 2000.4, 2006.0)])
    assert "entree_anticipee_possible" not in [e.kind for e in s2.events]


def test_early_entry_stopped_same_bar() -> None:
    early = {"price": 2001.0, "stop": 1999.0, "condition": "x"}
    s = _run(_plan(_sc(early_entry=early)), [(2003.0, 1998.5, 2001.5)])
    assert s.trades[0].stop_hit_at is not None and s.trades[0].closed


def test_status_never_goes_back_and_expiry() -> None:
    s = _run(_plan(_sc(active_until=(T0 + timedelta(minutes=10)).isoformat())), [FLAT, FLAT, FLAT, UP])
    assert s.status == "EXPIRÉ" and s.events[-1].kind == "expire"
    inv = _run(_plan(), [FLAT, (2001.0, 1993.0, 1994.0), UP, UP, UP])
    assert inv.status == "INVALIDÉ" and "declencheur_observe" not in [e.kind for e in inv.events]


@pytest.mark.parametrize(
    ("change", "msg"),
    [
        ({"targets": [2015.0, 2025.0, 2035.0, 2045.0]}, "trois objectifs"),
        ({"active_until": None}, "active_until"),
        ({"after_tp1": ""}, "after_tp1"),
        ({"early_entry": {"price": 2006.0, "stop": 1997.0, "condition": "x"}}, "anticipée BUY"),
    ],
)
def test_v13_rejects(change: dict[str, Any], msg: str) -> None:
    with pytest.raises(ValidationError, match=msg):
        _plan(_sc(**change))
