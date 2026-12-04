"""Trading Desk v1.2 : schéma du plan, étiquettes, gel, suivi des scénarios, décisions manuelles."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from pydantic import ValidationError

from gold_daytrader.desk import decisions
from gold_daytrader.desk.freeze import freeze, latest, verify
from gold_daytrader.desk.labels import label_plan, load_stage1
from gold_daytrader.desk.tracker import track_plan
from gold_daytrader.research.engine import load_catalog
from gold_daytrader.schemas.plan import Plan

ROOT = Path(__file__).resolve().parents[1]
AS_OF = "2026-12-01T07:00:00+01:00"  # 06:00 UTC
T0 = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)


def _scenario(**kw: Any) -> dict[str, Any]:
    s: dict[str, Any] = {
        "id": "S1",
        "name": "bullish",
        "zone_of_interest": [2000.0, 2002.0],
        "trigger": "clôture 15m au-dessus de 2005",
        "confirmation": "clôture 5m au-dessus de 2008",
        "invalidation": 1995.0,
        "targets": [2015.0, 2025.0],
        "trigger_rule": {"kind": "close_above", "level": 2005.0, "timeframe": "15m"},
        "confirmation_rule": {"kind": "close_above", "level": 2008.0, "timeframe": "5m"},
        "risk_management": "stop au point mort après T1",
    }
    s.update(kw)
    return s


def _plan(**kw: Any) -> dict[str, Any]:
    p: dict[str, Any] = {
        "schema_version": "1.2",
        "run_id": AS_OF,
        "as_of": AS_OF,
        "bias": "bullish",
        "confidence_pct": 53,
        "confidence_rationale": "structure haussière, taux en baisse",
        "evidence_for": ["MS-01"],
        "evidence_against": ["MAC-02"],
        "scenarios": [_scenario()],
        "abstention": {"active": False, "reasons": []},
        "synthesis": {
            "direction": "Légèrement haussier.",
            "macro": "Fed : consensus not_found.",
            "technical": "1D haussier, 1H range.",
            "dollar_rates": "Taux réels en baisse.",
            "events": "Aucun rang 1.",
            "intraday": "Surveiller 2005 à l'ouverture de Londres.",
        },
        "key_levels": [
            {"price": 2005.0, "label": "PDH", "justification": "plus haut d'hier", "importance": "haute"},
            {"price": 1990.0, "label": "PDL", "justification": "plus bas d'hier", "importance": "faible"},
        ],
        "agent_disagreements": [
            {"topic": "taux", "positions": ["MAC-02 baissier", "MS-01 haussier"], "resolution": "non tranché"}
        ],
    }
    p.update(kw)
    return p


def _bars(path: list[tuple[float, float, float]], start: datetime = T0) -> pd.DataFrame:
    """Barres 5m (high, low, close) à partir de `start` ; open = close précédent."""
    rows, prev = [], path[0][2]
    for i, (h, lo, c) in enumerate(path):
        rows.append({"time": start + timedelta(minutes=5 * i), "open": prev, "high": h, "low": lo, "close": c})
        prev = c
    return pd.DataFrame(rows)


# --- schéma


def test_plan_v12_valid_and_v10_still_valid() -> None:
    plan = Plan.model_validate(_plan())
    assert plan.synthesis is not None and plan.key_levels[0].importance == "haute"
    v10 = _plan(schema_version="1.0")
    for k in ("synthesis", "key_levels", "agent_disagreements"):
        v10.pop(k)
    Plan.model_validate(v10)


@pytest.mark.parametrize(
    ("change", "msg"),
    [
        ({"synthesis": None}, "synthesis"),
        ({"key_levels": []}, "key_levels"),
        ({"confidence_pct": 45}, "confiance < 50"),
        ({"scenarios": [_scenario(trigger_rule=None)]}, "trigger_rule"),
        ({"decision": "bullish"}, "decision"),
    ],
)
def test_plan_v12_rejects(change: dict[str, Any], msg: str) -> None:
    with pytest.raises(ValidationError, match=msg):
        Plan.model_validate(_plan(**change))


def test_neutral_scenario_needs_both_sides() -> None:
    rng = _scenario(name="neutral", invalidation=1995.0, targets=[2001.0])
    with pytest.raises(ValidationError, match="invalidation_other_side"):
        Plan.model_validate(_plan(bias="neutral", confidence_pct=50, scenarios=[rng]))
    with pytest.raises(ValidationError, match="de part et d'autre"):
        Plan.model_validate(_plan(scenarios=[{**rng, "invalidation_other_side": 2001.0}]))
    ok = Plan.model_validate(
        _plan(bias="neutral", confidence_pct=50, scenarios=[{**rng, "invalidation_other_side": 2010.0}])
    )
    assert ok.scenarios[0].invalidation_other_side == 2010.0


def test_all_prices_include_rules_and_levels() -> None:
    where = {w for w, _ in Plan.model_validate(_plan()).all_prices()}
    assert {"S1.trigger_rule.level", "S1.confirmation_rule.level", "key_levels[0].price"} <= where


# --- étiquettes


def test_labels_catalog_tested_free_untested() -> None:
    plan = Plan.model_validate(
        _plan(
            scenarios=[_scenario(related_setup="va_rejection")],
            catalog_scenarios=[{"id": "S2", "setup_id": "va_rejection", "direction": "long"}],
        )
    )
    lab = {
        x.scenario_id: x
        for x in label_plan(
            plan,
            load_stage1(ROOT / "docs/phase5b/results/stage1.json"),
            load_catalog(ROOT / "config/setups_catalog.yaml"),
        ).labels
    }
    assert lab["S2"].label == "TESTÉ" and lab["S2"].evidence is not None
    ev = lab["S2"].evidence
    assert ev.period.startswith("test 2026-03-01") and ev.n_trades and ev.n_trades > 30
    assert any("aucun avantage démontré" in x for x in ev.limits)
    assert any("exploratoire" in x for x in ev.limits)
    assert lab["S1"].label == "NON TESTÉ" and "ne s'appliquent pas" in lab["S1"].explanation


def test_labels_without_lab_results() -> None:
    plan = Plan.model_validate(_plan(catalog_scenarios=[{"id": "S2", "setup_id": "va_rejection", "direction": "long"}]))
    lab = label_plan(plan, None, load_catalog(ROOT / "config/setups_catalog.yaml")).labels
    assert {x.scenario_id: x.label for x in lab} == {"S2": "NON TESTÉ", "S1": "NON TESTÉ"}


# --- gel


def test_freeze_is_immutable_and_versioned(tmp_path: Path) -> None:
    (tmp_path / "plan.json").write_text(Plan.model_validate(_plan()).model_dump_json())
    (tmp_path / "plan_update_1.json").write_text(Plan.model_validate(_plan(confidence_pct=55)).model_dump_json())
    with pytest.raises(RuntimeError, match="version 1"):
        freeze(tmp_path, "plan_update_1.json", "maj")
    assert freeze(tmp_path, "plan.json").version == 1
    with pytest.raises(RuntimeError, match="déjà gelé"):
        freeze(tmp_path, "plan.json")
    assert freeze(tmp_path, "plan_update_1.json", "après CPI").version == 2
    rec = latest(tmp_path)
    assert rec is not None and rec.file == "plan_update_1.json" and verify(tmp_path) == []
    (tmp_path / "plan.json").write_text((tmp_path / "plan.json").read_text().replace("53", "60"))
    assert verify(tmp_path) == ["v1 plan.json : modifié après gel"]
    with pytest.raises(RuntimeError, match="modifié"):
        freeze(tmp_path, "plan_update_1.json")


def test_invalid_plan_is_never_frozen(tmp_path: Path) -> None:
    (tmp_path / "plan.json").write_text('{"schema_version": "1.2"}')
    with pytest.raises(ValidationError):
        freeze(tmp_path)


# --- décisions manuelles


def test_manual_decisions_log(tmp_path: Path) -> None:
    decisions.record(tmp_path, "Pris S1 à 2006, 1 lot", "S1", now=T0)
    decisions.record(tmp_path, "Pas d'entrée sur S2", now=T0 + timedelta(hours=1))
    got = decisions.load(tmp_path)
    assert [d.scenario_id for d in got] == ["S1", None] and got[0].recorded_at == T0


# --- suivi


def _track(plan: Plan, bars: pd.DataFrame, until: datetime, final: bool = False, atr15: float | None = 4.0):  # type: ignore[no-untyped-def]
    return track_plan(plan, bars, until, {"S1": "NON TESTÉ"}, "plan.json", "0" * 64, atr15, final)


def test_trigger_on_15m_close_then_confirmation_and_targets() -> None:
    plan = Plan.model_validate(_plan())
    # 06:00-06:10 : zone touchée ; 06:10 clôture 2006 (bougie 15m 06:00-06:15 se ferme à 06:15) ;
    # 5m à 2006 avant 06:15 ne déclenche pas (règle 15m) ; puis 2009 (confirmation), 2016 (T1), 2026 (T2)
    bars = _bars(
        [
            (2003, 2001, 2002),
            (2007, 2002, 2006),
            (2007, 2005, 2006),
            (2010, 2006, 2009),
            (2016, 2009, 2015),
            (2026, 2014, 2025),
        ]
    )
    rep = _track(plan, bars, T0 + timedelta(hours=1))
    t = rep.scenarios[0]
    kinds = [e.kind for e in t.events]
    assert kinds == ["zone_atteinte", "declenche", "confirme", "objectif_atteint", "objectif_atteint"]
    trig = t.events[1]
    assert trig.time == T0 + timedelta(minutes=15) and trig.price == 2006
    assert t.status == "OBJECTIF ATTEINT" and t.confirmation == "observée"


def test_invalidated_before_trigger_on_5m_close() -> None:
    plan = Plan.model_validate(_plan())
    bars = _bars([(2001, 1996, 1997), (1998, 1993, 1994), (2010, 1994, 2009)])
    t = _track(plan, bars, T0 + timedelta(hours=1)).scenarios[0]
    assert t.status == "INVALIDÉ" and t.events[-1].kind == "invalide_avant_declenchement"


def test_stop_counted_before_target_in_same_bar() -> None:
    plan = Plan.model_validate(_plan())
    bars = _bars([(2003, 2001, 2002), (2007, 2002, 2006), (2007, 2005, 2006), (2030, 1990, 2000)])
    t = _track(plan, bars, T0 + timedelta(hours=1)).scenarios[0]
    assert t.status == "INVALIDÉ" and t.events[-1].kind == "stop_touche" and t.confirmation == "non observée"


def test_no_look_ahead_and_expiry() -> None:
    plan = Plan.model_validate(_plan())
    # avant as_of : barre à 2030 ignorée ; après `until` : barre à 2030 ignorée
    early = _bars([(2030, 2020, 2025)], start=T0 - timedelta(minutes=5))
    mid = _bars([(2003, 2001, 2002), (2003, 2001, 2002)])
    late = _bars([(2030, 2020, 2029)], start=T0 + timedelta(minutes=10))
    bars = pd.concat([early, mid, late], ignore_index=True)
    rep = _track(plan, bars, T0 + timedelta(minutes=10), final=True)
    assert rep.data_until == T0 + timedelta(minutes=10)
    t = rep.scenarios[0]
    assert t.status == "EXPIRÉ" and [e.kind for e in t.events] == ["zone_atteinte", "expire"]


def test_level_alerts_skip_low_importance() -> None:
    plan = Plan.model_validate(_plan())
    bars = _bars([(2003.5, 2001, 2002), (2005.5, 2002, 2003), (1991, 1989, 1990)])
    rep = _track(plan, bars, T0 + timedelta(hours=1))
    assert [(e.kind, e.level_label) for e in rep.levels] == [("approche", "PDH"), ("touche", "PDH")]


# --- leçon du 2026-12-04 : invalidations collées au prix avant le NFP


def test_risk_blocks_invalidation_too_close_real_case() -> None:
    import json

    from gold_daytrader.risk.manager import evaluate_scenario
    from gold_daytrader.schemas.config import load_config

    run = ROOT / "runs" / "2026-12-04"
    plan = Plan.model_validate_json((run / "plan.json").read_text())
    vol = json.loads((run / "computed_v1" / "volatility.json").read_text())
    atr15 = next(a["value"] for a in vol["atr"] if a["timeframe"] == "15m")
    risk = load_config(ROOT / "config").risk
    for s in plan.scenarios:  # prix de référence du plan du matin : 3646.93443
        c = evaluate_scenario(s, risk, 3646.93443, atr15, None)
        assert c.verdict == "BLOCK" and any(r.rule == "invalidation_too_close" for r in c.rules), s.id
    far = plan.scenarios[0].model_copy(update={"invalidation": 3631.08206})
    assert not any(
        r.rule == "invalidation_too_close" for r in evaluate_scenario(far, risk, 3646.93443, atr15, None).rules
    )


def test_activity_window_ignores_pre_news_noise_and_expires() -> None:
    start, end = T0 + timedelta(minutes=10), T0 + timedelta(minutes=30)
    plan = Plan.model_validate(
        _plan(scenarios=[_scenario(active_from=start.isoformat(), active_until=end.isoformat())])
    )
    # 06:00-06:10 : clôture sous l'invalidation (bruit avant la news) → ignorée ; ensuite rien ne déclenche
    path: list[tuple[float, float, float]] = [(2001.0, 1990.0, 1992.0), (1996.0, 1990.0, 1993.0)] + [
        (2003.0, 2001.0, 2002.0)
    ] * 6
    bars = _bars(path)
    t = _track(plan, bars, T0 + timedelta(hours=1)).scenarios[0]
    assert t.status == "EXPIRÉ" and t.events[-1].time == end
    assert "invalide_avant_declenchement" not in [e.kind for e in t.events]
    with pytest.raises(ValidationError, match="active_from"):
        Plan.model_validate(_plan(scenarios=[_scenario(active_from=end.isoformat(), active_until=start.isoformat())]))


def test_signal_cards_are_explicit() -> None:
    from gold_daytrader.desk.signals import build_cards
    from gold_daytrader.schemas.risk_check import RiskCheckReport

    run = ROOT / "runs" / "2026-12-04"
    plan = Plan.model_validate_json((run / "plan_update_1.json").read_text())
    risk = RiskCheckReport.model_validate_json((run / "risk_check_plan_update_1.json").read_text())
    sc = build_cards(plan, "plan_update_1.json", None, risk, None)
    s1, s2 = sc.cards
    assert s1.side == "ACHAT" and s2.side == "VENTE" and s1.label == "NON TESTÉ"
    assert s1.entry_condition == "ACHAT seulement après clôture 15m au-dessus de 3712.50"
    assert s1.targets[0].reward_risk == 1.88 and s1.status == "non suivi"
    assert any("T1" in x for x in s1.do_not_enter) and "pas des prévisions" in sc.disclaimer
