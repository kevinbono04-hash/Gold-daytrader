"""Phase 5b : schéma v1.1, moteur de scénarios, métriques (valeurs vérifiées à la main)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from gold_daytrader.compute.structure import analyze_structure
from gold_daytrader.quant.sim import Signal
from gold_daytrader.research.days import trend_series
from gold_daytrader.research.engine import evaluate_scenario, index_signals, load_catalog
from gold_daytrader.research.metrics import accuracy, brier, bss_with_ci, p_up, paired_diff_ci
from gold_daytrader.schemas.plan import Plan

from .conftest import ROOT

CAT = load_catalog(ROOT / "config" / "setups_catalog.yaml")


def _plan(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "schema_version": "1.1",
        "run_id": "2026-03-04T07:00:00+01:00",
        "as_of": "2026-03-04T07:00:00+01:00",
        "bias": "bullish",
        "confidence_pct": 60,
        "confidence_rationale": "x",
        "decision": "bullish",
        "catalog_scenarios": [{"id": "S1", "setup_id": "asia_break", "direction": "long"}],
        "abstention": {"active": False, "reasons": []},
    }
    base.update(kw)
    return base


def test_v11_confidence_rule() -> None:
    Plan.model_validate(_plan())
    with pytest.raises(ValidationError, match="< 50"):
        Plan.model_validate(_plan(confidence_pct=45))
    Plan.model_validate(_plan(bias="undecided", confidence_pct=45, decision="no_trade", catalog_scenarios=[]))


def test_v11_decision_consistency() -> None:
    with pytest.raises(ValidationError, match="suivre le biais"):
        Plan.model_validate(_plan(decision="bearish", catalog_scenarios=[]))
    with pytest.raises(ValidationError, match="incompatible"):
        Plan.model_validate(_plan(catalog_scenarios=[{"id": "S1", "setup_id": "asia_break", "direction": "short"}]))
    with pytest.raises(ValidationError, match="no_trade"):
        Plan.model_validate(_plan(abstention={"active": True, "reasons": ["CPI"]}))
    p = Plan.model_validate(
        _plan(
            bias="undecided",
            confidence_pct=40,
            decision="neutral",
            catalog_scenarios=[
                {"id": "S1", "setup_id": "va_rejection", "direction": "short"},
                {"id": "S2", "setup_id": "va_rejection", "direction": "long"},
            ],
        )
    )
    assert p.p_up is None


def test_v10_plans_still_valid() -> None:
    """Les plans de la Phase 5 (v1.0) restent lisibles : aucune réécriture rétroactive."""
    Plan.model_validate_json((ROOT / "runs" / "replay" / "2026-11-03" / "plan.json").read_text())


def test_catalog_quarantine() -> None:
    assert CAT["bos_retest"]["status"] == "quarantined"
    assert {k for k, v in CAT.items() if v["status"] != "quarantined"} == {"va_rejection", "asia_break", "eq_sweep"}


# --- moteur -----------------------------------------------------------------------------


def _m5(n: int, start: datetime) -> pd.DataFrame:
    t = pd.to_datetime([start + timedelta(minutes=5 * i) for i in range(n)], utc=True)
    df = pd.DataFrame({"time": t, "open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0})
    df.loc[6:, ["high"]] = 104.5  # l'objectif 104 est atteint à partir de la barre 6
    return df


T0 = datetime(2026, 3, 4, 8, 0, tzinfo=UTC)


def test_engine_counts_only_confirmed_trades() -> None:
    m5 = _m5(20, T0)
    trace = (("asia_range", "x"), ("break_close", "y"))
    sig = Signal("asia_break", 3, 1, 100.0, 98.0, 104.0, trace)
    idx = index_signals([sig], m5)
    kw: dict[str, Any] = {"indexed": idx, "m5": m5, "catalog": CAT, "max_hold": 48, "slip": 0.1, "spread": 0.2}
    out = evaluate_scenario("asia_break", "long", T0, T0 + timedelta(hours=8), **kw)
    # entrée 100,10 ; risque 2,10 ; objectif 104 ; sortie 103,90 ; R = (3,80 − 0,20)/2,10 = 1,7143
    assert out.status == "trade" and out.r == pytest.approx(1.7143) and out.exit_reason == "target"
    assert evaluate_scenario("asia_break", "short", T0, T0 + timedelta(hours=8), **kw).status == "pas de déclencheur"
    # signal antérieur à as_of : ignoré
    assert (
        evaluate_scenario("asia_break", "long", T0 + timedelta(hours=1), T0 + timedelta(hours=8), **kw).status
        == "pas de déclencheur"
    )
    # confirmation manquante → jamais compté comme trade
    bad = index_signals([Signal("asia_break", 3, 1, 100.0, 98.0, 104.0, (("asia_range", "x"),))], m5)
    assert evaluate_scenario(
        "asia_break", "long", T0, T0 + timedelta(hours=8), **{**kw, "indexed": bad}
    ).status.startswith("refusé : confirmations absentes")
    # blackout
    bo = [(T0 + timedelta(minutes=10), T0 + timedelta(minutes=30))]
    assert evaluate_scenario("asia_break", "long", T0, T0 + timedelta(hours=8), **kw, blackouts=bo).status.startswith(
        "abstention"
    )
    # quarantaine
    assert (
        evaluate_scenario("bos_retest", "long", T0, T0 + timedelta(hours=8), **kw).status
        == "refusé : setup en quarantaine"
    )


# --- tendance en une passe = analyse complète ----------------------------------------------


def test_trend_series_matches_analyze_structure() -> None:
    rng = np.random.default_rng(3)
    c = 100 + np.cumsum(rng.normal(0, 1, 300))
    df = pd.DataFrame(
        {"open": c, "high": c + rng.uniform(0.1, 1, 300), "low": c - rng.uniform(0.1, 1, 300), "close": c}
    )
    df.insert(0, "time", pd.date_range("2026-01-05", periods=300, freq="1h", tz="UTC"))
    df["end"] = df["time"] + pd.Timedelta(hours=1)
    ts = trend_series(df, 3)
    code = {"bullish": 1, "bearish": -1, "undefined": 0}
    for i in (20, 77, 150, 299):
        assert ts[i] == code[analyze_structure(df.iloc[: i + 1].reset_index(drop=True), 3)[0]]


# --- métriques ------------------------------------------------------------------------------


def test_brier_and_skill_hand_checked() -> None:
    assert (
        p_up("bullish", 60, 0.5) == 0.6
        and p_up("bearish", 70, 0.5) == pytest.approx(0.3)
        and p_up("undecided", 40, 0.47) == 0.47
    )
    p, y = [0.6, 0.3, 0.5, 0.5], [1, 0, 1, 0]
    # (0,16 + 0,09 + 0,25 + 0,25) / 4 = 0,1875 ; climatologie 0,5 → 0,25 ; BSS = 1 − 0,1875/0,25 = 0,25
    assert brier(p, y) == pytest.approx(0.1875)
    bss, ci = bss_with_ci(p, y, 0.5)
    assert bss == pytest.approx(0.25) and ci[0] <= bss <= ci[1]


def test_paired_diff_and_accuracy() -> None:
    m, (lo, hi) = paired_diff_ci([1.0, 2.0, 3.0], [0.0, 1.0, 2.0])
    assert m == 1.0 and lo == hi == 1.0
    a = accuracy(["bullish", "bearish", "undecided"], [1, 1, 0])
    assert a["jours_directionnels"] == 2 and a["justes"] == 1
