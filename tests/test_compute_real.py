"""Compute engine sur données RÉELLES figées (Twelve Data + FRED), mardi 1er décembre 2026 07:00 Paris."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest
import yaml

from gold_daytrader.compute.run import load_levels, run_compute, write_computed
from gold_daytrader.schemas import Plan, verify_prices_against_levels
from gold_daytrader.schemas.computed import COMPUTED_MODELS, ComputedBase
from gold_daytrader.schemas.config import ProjectConfig, load_config
from gold_daytrader.steward import collect_feeds

from .conftest import ROOT, load_example

FIX = ROOT / "tests" / "fixtures"
AS_OF = datetime.fromisoformat("2026-12-01T07:00:00+01:00")


def _cfg(sources: Path = FIX / "sources.fixtures.yaml") -> ProjectConfig:
    return load_config(ROOT / "config", sources_path=sources)


@pytest.fixture(scope="module")
def outputs() -> dict[str, ComputedBase]:
    import os

    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        cfg = _cfg()
        return run_compute(cfg, AS_OF, collect_feeds(cfg, AS_OF))
    finally:
        os.chdir(cwd)


def _lv(outputs: dict[str, ComputedBase], module: str, lid: str) -> float:
    return next(lv.price for lv in outputs[module].levels if lv.id == lid)


def test_all_modules_valid(outputs: dict[str, ComputedBase]) -> None:
    assert set(outputs) == set(COMPUTED_MODELS)
    for name, m in outputs.items():
        COMPUTED_MODELS[name].model_validate_json(m.model_dump_json())
        assert all(lv.time is None or lv.time <= AS_OF for lv in m.levels)


def test_previous_day_levels_match_raw_h1(outputs: dict[str, ComputedBase]) -> None:
    h1 = pd.read_csv(FIX / "xauusd" / "twelvedata_XAUUSD_H1.csv")
    h1["time"] = pd.to_datetime(h1["time"], utc=True)
    # journée du lundi 30/11 : dimanche 29/11 22:00 UTC (17:00 NY) → lundi 30/11 22:00 UTC
    day = h1.loc[(h1["time"] >= "2026-11-29T22:00Z") & (h1["time"] < "2026-11-30T22:00Z")]
    assert _lv(outputs, "sessions", "pdh") == pytest.approx(day["high"].max())
    assert _lv(outputs, "sessions", "pdl") == pytest.approx(day["low"].min())
    assert _lv(outputs, "sessions", "pdc") == pytest.approx(day["close"].iloc[-1])


def test_asia_session_matches_raw_m5(outputs: dict[str, ComputedBase]) -> None:
    m5 = pd.read_csv(FIX / "xauusd" / "twelvedata_XAUUSD_M5.csv")
    m5["time"] = pd.to_datetime(m5["time"], utc=True)
    asia = m5.loc[(m5["time"] >= "2026-12-01T00:00Z") & (m5["time"] < "2026-12-01T06:00Z")]
    assert _lv(outputs, "sessions", "asia_high") == pytest.approx(asia["high"].max())
    assert _lv(outputs, "sessions", "asia_low") == pytest.approx(asia["low"].min())


def test_limits_are_labelled(outputs: dict[str, ComputedBase]) -> None:
    assert outputs["orderflow"].status == "not_available"  # aucune donnée de volume
    prof = outputs["volume_profile"]
    assert prof.status == "degraded" and all(p.method == "tpo" for p in prof.profiles)  # type: ignore[attr-defined]
    corr = outputs["correlations"]
    assert {c.window_days for c in corr.correlations} == {20, 60}  # type: ignore[attr-defined]


def test_no_lookahead_truncated_inputs_give_same_result(outputs: dict[str, ComputedBase], tmp_path: Path) -> None:
    """Rejouer avec des fichiers coupés à as_of doit donner EXACTEMENT les mêmes niveaux."""
    src = yaml.safe_load((FIX / "sources.fixtures.yaml").read_text())
    cut = pd.Timestamp(AS_OF)
    for feed, gran in (("xauusd_bars", "5min"), ("xauusd_bars_h1", "1h")):
        entry = src["feeds"][feed][0]
        df = pd.read_csv(ROOT / entry["options"]["path"])
        t = pd.to_datetime(df["time"], utc=True)
        p = tmp_path / f"{feed}.csv"
        df.loc[t + pd.Timedelta(gran) <= cut].to_csv(p, index=False)
        entry["options"]["path"] = str(p)
    fred_dir = tmp_path / "fred"
    fred_dir.mkdir()
    for f in (FIX / "fred").glob("*.csv"):
        d = pd.read_csv(f)
        d.loc[pd.to_datetime(d.iloc[:, 0]) < pd.Timestamp("2026-11-28")].to_csv(fred_dir / f.name, index=False)
    for feed in ("us_rates", "gold_drivers"):
        src["feeds"][feed][0]["options"]["fixture_dir"] = str(fred_dir)
    src["feeds"]["economic_calendar"][0]["options"]["path"] = str(ROOT / "config" / "calendar_manual.yaml")
    sp = tmp_path / "sources.yaml"
    sp.write_text(yaml.safe_dump(src))
    cfg = _cfg(sp)
    truncated = run_compute(cfg, AS_OF, collect_feeds(cfg, AS_OF))
    for name in outputs:
        a = [(lv.id, round(lv.price, 6)) for lv in outputs[name].levels]
        b = [(lv.id, round(lv.price, 6)) for lv in truncated[name].levels]
        assert a == b, name
    ca = json.loads(outputs["correlations"].model_dump_json())["correlations"]
    cb = json.loads(truncated["correlations"].model_dump_json())["correlations"]
    assert ca == cb


def test_written_levels_feed_plan_verification(outputs: dict[str, ComputedBase], tmp_path: Path) -> None:
    d = write_computed(outputs, AS_OF, tmp_path)
    levels = load_levels(d)
    assert len(levels) == sum(len(m.levels) for m in outputs.values())
    prices = [lv.price for lv in levels]
    plan = load_example("plan.json")
    pdh, pdl, asia_h = (
        _lv(outputs, "sessions", "pdh"),
        _lv(outputs, "sessions", "pdl"),
        _lv(outputs, "sessions", "asia_high"),
    )
    plan["scenarios"][0].update(
        zone_of_interest=[pdl, pdl], invalidation=_lv(outputs, "sessions", "asia_low"), targets=[asia_h, pdh]
    )
    plan["scalping_zones"] = []
    p = Plan.model_validate(plan)
    assert verify_prices_against_levels(p, prices, tolerance=0.5) == []
    plan["scenarios"][0]["targets"] = [asia_h, 9999.0]
    assert verify_prices_against_levels(Plan.model_validate(plan), prices, tolerance=0.5) != []


def test_rates_have_full_history(outputs: dict[str, ComputedBase]) -> None:
    rates = outputs["rates"]
    stats = {s.series: s for s in rates.series}  # type: ignore[attr-defined]
    assert set(stats) == {"DGS2", "DGS10", "DFII10", "T10YIE", "GVZCLS"}
    for s in stats.values():
        assert s.change["20d"] is not None, s.series  # régression : GVZ n'avait que 8 jours d'historique
    assert stats["DFII10"].change_unit == "pb" and stats["GVZCLS"].change_unit == "points"
