from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from gold_daytrader.schemas.config import ProjectConfig, SourcesConfig, load_config
from gold_daytrader.schemas.data_quality import DataQualityReport
from gold_daytrader.steward import collect_feeds, run_steward, write_outputs
from gold_daytrader.steward.__main__ import main as steward_cli

from .conftest import ROOT
from .synthetic import synthetic_bars, write_csv

FIX = ROOT / "tests" / "fixtures"
AS_OF = datetime(2026, 11, 25, 9, 0, tzinfo=UTC)  # mercredi 10:00 Paris, marché ouvert


def _cfg(csv_path: Path, primary_fails: bool = False) -> ProjectConfig:
    base = load_config(ROOT / "config")
    bars: list[dict[str, object]] = [
        {
            "adapter": "csv",
            "provider": "test",
            "priority": 2,
            "proxy_volume": True,
            "options": {"path": str(csv_path), "granularity": "M5"},
        }
    ]
    if primary_fails:
        bars.insert(0, {"adapter": "csv", "provider": "absent", "priority": 1, "options": {"path": "/nonexistent.csv"}})
    sources = SourcesConfig.model_validate(
        {
            "feeds": {
                "xauusd_bars": bars,
                "us_rates": [
                    {
                        "adapter": "fred",
                        "provider": "FRED",
                        "priority": 1,
                        "series": ["DGS2", "DGS10", "DFII10", "T10YIE"],
                        "options": {"fixture_dir": str(FIX / "fred")},
                    }
                ],
                "gold_drivers": [
                    {
                        "adapter": "fred",
                        "provider": "FRED",
                        "priority": 1,
                        "series": ["GVZCLS"],
                        "options": {"fixture_dir": str(FIX / "fred")},
                    }
                ],
                "economic_calendar": [
                    {
                        "adapter": "calendar",
                        "provider": "manual",
                        "priority": 1,
                        "options": {"path": str(FIX / "calendar" / "calendar_test.yaml")},
                    }
                ],
                "futures": [{"adapter": "futures", "provider": "stub", "priority": 1}],
            }
        }
    )
    return base.model_copy(update={"sources": sources})


def _run(tmp_path: Path, df: pd.DataFrame, as_of: datetime = AS_OF, **kw: bool) -> DataQualityReport:
    p = tmp_path / "bars.csv"
    write_csv(df, str(p))
    cfg = _cfg(p, **kw)
    return run_steward(cfg, as_of, collect_feeds(cfg, as_of))


def _check(r: DataQualityReport, name: str, feed: str = "xauusd_bars") -> str:
    return next(c.status for c in r.checks if c.name == name and c.feed == feed)


def _clean(as_of: datetime = AS_OF) -> pd.DataFrame:
    return synthetic_bars(as_of - timedelta(days=8), as_of)


def test_clean_data_is_ok(tmp_path: Path) -> None:
    r = _run(tmp_path, _clean())
    bad = [(c.feed, c.name, c.detail) for c in r.checks if c.status in ("warn", "fail")]
    assert r.status == "ok", bad
    assert _check(r, "xau_vs_gc", "futures") == "skipped"
    src = {s.name: s for s in r.sources}
    assert src["csv:xauusd_bars"].proxy is True


def test_gap_detected(tmp_path: Path) -> None:
    df = _clean()
    hole = (df["time"] >= pd.Timestamp("2026-11-24T10:00Z")) & (df["time"] < pd.Timestamp("2026-11-24T11:00Z"))
    r = _run(tmp_path, df.loc[~hole])
    assert _check(r, "gaps") == "warn" and r.status == "degraded"
    detail = next(c.detail for c in r.checks if c.name == "gaps")
    assert "60 min" in detail and "2026-11-24 10:00" in detail


def test_massive_gaps_fail(tmp_path: Path) -> None:
    df = _clean()
    r = _run(tmp_path, df.iloc[::2])
    assert _check(r, "gaps") == "fail" and r.status == "failed"


def test_duplicates_fail(tmp_path: Path) -> None:
    df = _clean()
    r = _run(tmp_path, pd.concat([df, df.iloc[[10]]]).sort_values("time"))
    assert _check(r, "duplicates") == "fail"


def test_timezone_shift_detected(tmp_path: Path) -> None:
    df = _clean()
    df["time"] = df["time"] + pd.Timedelta(hours=1)  # export en UTC+1 lu comme UTC
    r = _run(tmp_path, df, as_of=AS_OF + timedelta(hours=1))
    assert _check(r, "tz_alignment") == "warn"
    assert "décalage de fuseau probable de +1 h" in next(c.detail for c in r.checks if c.name == "tz_alignment")


def test_stale_feed_fails(tmp_path: Path) -> None:
    df = _clean(AS_OF - timedelta(hours=2))
    r = _run(tmp_path, df)
    assert _check(r, "freshness") == "fail" and r.status == "failed"
    assert next(s for s in r.sources if s.name.startswith("csv")).status == "stale"


def test_weekend_freshness_uses_last_close(tmp_path: Path) -> None:
    sat = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)
    r = _run(tmp_path, _clean(sat), as_of=sat)
    assert _check(r, "freshness") == "ok"


def test_wide_spread_warns(tmp_path: Path) -> None:
    df = _clean()
    df.loc[df.index[-1], "ask_close"] = df["bid_close"].iloc[-1] + 0.80  # 80 points > 40
    r = _run(tmp_path, df)
    assert _check(r, "spread") == "warn"


def test_spike_and_ohlc(tmp_path: Path) -> None:
    df = _clean()
    i = df.index[100]
    df.loc[i, ["close", "high"]] = [df.loc[i, "close"] + 60, df.loc[i, "close"] + 61]
    df.loc[df.index[200], "high"] = df.loc[df.index[200], "low"] - 1
    r = _run(tmp_path, df)
    assert _check(r, "spikes") == "warn"
    assert "UTC" in next(c.detail for c in r.checks if c.name == "spikes")  # sauts datés
    assert _check(r, "ohlc_sanity") == "fail"


def test_fallback_is_reported(tmp_path: Path) -> None:
    r = _run(tmp_path, _clean(), primary_fails=True)
    assert _check(r, "fallback") == "warn"
    assert _check(r, "availability") == "ok"


def test_no_bars_fails_and_writes_abstention(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path / "absent.csv")
    r = run_steward(cfg, AS_OF, collect_feeds(cfg, AS_OF))
    assert r.status == "failed" and not r.report_allowed
    out = write_outputs(r, tmp_path / "runs")
    assert out == tmp_path / "runs" / "2026-11-25" / "data_quality.json"
    assert (out.parent / "ABSTENTION.md").exists()
    DataQualityReport.model_validate_json(out.read_text())


def test_fred_freshness_in_report(tmp_path: Path) -> None:
    r = _run(tmp_path, _clean())
    dfii = next(c for c in r.checks if c.name == "freshness:DFII10")
    assert dfii.status == "ok" and "2026-11-23" in dfii.detail


def test_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    p = tmp_path / "bars.csv"
    write_csv(_clean(), str(p))
    src = tmp_path / "sources.yaml"
    src.write_text(_cfg(p).sources.model_dump_json())  # JSON est du YAML valide
    code = steward_cli(["--as-of", AS_OF.isoformat(), "--sources", str(src), "--runs", str(tmp_path / "runs")])
    assert code == 0
    assert "statut : OK" in capsys.readouterr().out


REAL = ROOT / "tests" / "fixtures" / "sources.fixtures.yaml"
REAL_AS_OF = datetime.fromisoformat("2026-12-01T07:00:00+01:00")


def test_real_fixture_day(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Rejeu sur données RÉELLES figées (Twelve Data + FRED) au mardi 1er décembre 2026, 07:00 Paris."""
    monkeypatch.chdir(ROOT)
    cfg = load_config(ROOT / "config", sources_path=REAL)
    feeds = collect_feeds(cfg, REAL_AS_OF)
    bars = feeds["xauusd_bars"].result
    assert bars is not None and any("hors séance" in n for n in bars.meta.notes)
    r = run_steward(cfg, REAL_AS_OF, feeds)
    assert _check(r, "tz_alignment") == "ok"
    assert _check(r, "gaps") == "ok" and _check(r, "freshness") == "ok"
    assert _check(r, "spread") == "skipped"  # Twelve Data ne fournit pas de bid/ask
    assert _check(r, "freshness:DFII10", "us_rates") == "ok"
    assert r.status in ("ok", "degraded") and r.report_allowed
    # aucune donnée postérieure à as_of
    assert bars.data["available_at"].max() <= pd.Timestamp(REAL_AS_OF)


def test_twelvedata_drops_off_hours_quotes() -> None:
    from gold_daytrader.data.bars import drop_off_hours

    df = pd.read_csv(ROOT / "tests" / "fixtures" / "xauusd" / "twelvedata_XAUUSD_M5.csv")
    df["time"] = pd.to_datetime(df["time"], utc=True)
    kept, n = drop_off_hours(df)
    sat = kept["time"].dt.tz_convert("America/New_York").dt.day_of_week == 5
    assert n > 0 and not sat.any()
