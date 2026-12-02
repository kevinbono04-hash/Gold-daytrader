"""Moteur de backtest : simulation et statistiques vérifiées à la main, détecteurs sans look-ahead."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from gold_daytrader.quant.market import load_market, read_history
from gold_daytrader.quant.run import load_setups
from gold_daytrader.quant.setups import asia_break, bos_retest, detect, eq_sweep, va_rejection
from gold_daytrader.quant.sim import Signal, run_sequential, simulate
from gold_daytrader.quant.stats import bootstrap_mean_ci, max_drawdown, profit_factor, wilson
from gold_daytrader.schemas import load_config

from .conftest import ROOT

T0 = datetime(2026, 11, 24, 10, 0, tzinfo=UTC)


def m5(
    rows: Sequence[tuple[float, float, float, float]], start: datetime = T0, gap_after: int | None = None
) -> pd.DataFrame:
    times = []
    t = start
    for i in range(len(rows)):
        times.append(t)
        t += timedelta(minutes=5) if gap_after is None or i != gap_after else timedelta(days=2)
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    df.insert(0, "time", pd.to_datetime(times, utc=True))
    return df


# --- simulation ------------------------------------------------------------------------------


def test_long_target_hand_checked() -> None:
    bars = m5([(100, 100, 100, 100), (100, 101, 99.5, 100.5), (100.5, 104.5, 100, 104)])
    # entrée 100 + 0,10 = 100,10 ; risque 100,10 − 98 = 2,10 ; objectif 104 touché ; sortie 104 − 0,10 = 103,90
    # R = (103,90 − 100,10 − 0,20) / 2,10 = 3,60 / 2,10 = 1,7143
    tr = simulate(Signal("x", 0, 1, 100.0, 98.0, 104.0), bars, max_hold=10, slip=0.10, spread=0.20)
    assert tr is not None and tr.exit_reason == "target" and tr.r == pytest.approx(1.7143)


def test_stop_has_priority_in_same_bar() -> None:
    bars = m5([(100, 100, 100, 100), (100, 105, 97, 101)])
    tr = simulate(Signal("x", 0, 1, 100.0, 98.0, 104.0), bars, max_hold=10, slip=0.0, spread=0.0)
    assert tr is not None and tr.exit_reason == "stop" and tr.r == pytest.approx(-1.0)


def test_short_time_exit_and_weekend_exit() -> None:
    bars = m5([(100, 100, 100, 100), (100, 100.5, 99.5, 99.0), (99, 99.5, 98.5, 99.2), (99.2, 99.3, 99, 99.1)])
    tr = simulate(Signal("x", 0, -1, 100.0, 102.0, 90.0), bars, max_hold=2, slip=0.0, spread=0.0)
    assert tr is not None and tr.exit_reason == "time" and tr.r == pytest.approx((100 - 99.2) / 2)
    wk = m5([(100, 100, 100, 100), (100, 100.5, 99.5, 99.0), (99, 99.5, 90, 91)], gap_after=1)
    tr = simulate(Signal("x", 0, -1, 100.0, 102.0, 90.0), wk, max_hold=10, slip=0.0, spread=0.0)
    assert tr is not None and tr.exit_reason == "weekend" and tr.exit_price == 99.0


def test_one_trade_at_a_time() -> None:
    bars = m5([(100, 100, 100, 100)] * 2 + [(100, 101, 99, 100)] * 8)
    sigs = [Signal("x", 0, 1, 100, 95, 110), Signal("x", 3, 1, 100, 95, 110)]
    trades = run_sequential(sigs, bars, max_hold=4, slip=0, spread=0)
    assert len(trades) == 1  # le 2e signal arrive pendant le 1er trade (sortie à l'index 4)


# --- statistiques ----------------------------------------------------------------------------


def test_wilson_hand_checked() -> None:
    lo, hi = wilson(5, 10)  # type: ignore[misc]
    assert (lo, hi) == pytest.approx((0.2366, 0.7634), abs=1e-4)
    assert wilson(0, 0) is None


def test_drawdown_and_profit_factor() -> None:
    r = np.array([1.0, -1.0, -1.0, 2.0, -0.5])
    assert max_drawdown(r) == 2.0  # sommet 1, creux −1
    assert profit_factor(r) == pytest.approx(3.0 / 2.5)


def test_bootstrap_is_reproducible_and_contains_mean() -> None:
    x = np.array([1.0, -1.0, 2.0, -1.0, 0.5, 1.5, -1.0, 2.0])
    a, b = bootstrap_mean_ci(x, 2000), bootstrap_mean_ci(x, 2000)
    assert a == b and a is not None and a[0] < x.mean() < a[1]


# --- détecteurs : pas de look-ahead sur données réelles -------------------------------------

HIST = ROOT / "tests" / "fixtures" / "xauusd" / "history_XAUUSD_M5.csv.gz"
CUT = pd.Timestamp("2026-08-01T00:00Z")


@pytest.fixture(scope="module")
def markets() -> tuple[object, object]:
    bars = read_history(str(HIST))
    bars = bars.loc[bars["time"] < pd.Timestamp("2026-09-01T00:00Z")]
    return load_market(bars), load_market(bars.loc[bars["available_at"] <= CUT])


@pytest.mark.parametrize("name", ["eq_sweep", "va_rejection", "asia_break", "bos_retest"])
def test_detectors_have_no_lookahead(name: str, markets: tuple[object, object]) -> None:
    """Les signaux antérieurs à la coupure sont identiques avec ou sans les données postérieures."""
    full, cut = markets
    cfg = load_setups(ROOT / "config" / "setups.yaml")
    settings = load_config(ROOT / "config").settings
    p = cfg.setups[name].params
    a = detect(name, full, p, cfg.common.swing_n, settings)  # type: ignore[arg-type]
    b = detect(name, cut, p, cfg.common.swing_n, settings)  # type: ignore[arg-type]
    t_full = full.m5["time"]  # type: ignore[attr-defined]
    t_cut = cut.m5["time"]  # type: ignore[attr-defined]

    def key(s: Signal, t: pd.Series) -> tuple[object, ...]:
        return (t.iloc[s.entry_i], s.direction, round(s.entry, 4), round(s.stop, 4), round(s.target, 4))

    before_full = [key(s, t_full) for s in a if t_full.iloc[s.entry_i] + pd.Timedelta(minutes=5) <= CUT]
    before_cut = [key(s, t_cut) for s in b if t_cut.iloc[s.entry_i] + pd.Timedelta(minutes=5) <= CUT]
    assert before_full == before_cut and len(before_full) > 0


def test_signal_geometry_on_real_data(markets: tuple[object, object]) -> None:
    full, _ = markets
    cfg = load_setups(ROOT / "config" / "setups.yaml")
    settings = load_config(ROOT / "config").settings
    for name in ("eq_sweep", "va_rejection", "asia_break", "bos_retest"):
        for s in detect(name, full, cfg.setups[name].params, cfg.common.swing_n, settings):  # type: ignore[arg-type]
            if s.direction == 1:
                assert s.stop < s.entry < s.target, (name, s)
            else:
                assert s.target < s.entry < s.stop, (name, s)


__all__ = ["asia_break", "bos_retest", "eq_sweep", "va_rejection"]
