from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest

from gold_daytrader.data.api_price_adapter import OandaPriceAdapter, parse_candles
from gold_daytrader.data.base import DataAdapter, FetchOutput, build_adapter
from gold_daytrader.data.calendar_adapter import ManualCalendarAdapter, ManualCalendarEvent
from gold_daytrader.data.csv_adapter import CsvBarsAdapter
from gold_daytrader.data.fred_adapter import FredAdapter
from gold_daytrader.data.futures_adapter import FuturesStubAdapter
from gold_daytrader.schemas.config import SourceEntry

from .conftest import ROOT
from .synthetic import synthetic_bars, write_csv

FIX = ROOT / "tests" / "fixtures"
AS_OF = datetime(2026, 11, 25, 7, 0, tzinfo=UTC)


# --- Base : filtre as_of non contournable -------------------------------------------------


class _Leaky(DataAdapter):
    name = "leaky"

    def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
        t = pd.to_datetime(["2026-11-25T06:00Z", "2026-11-25T07:00Z", "2026-11-25T08:00Z"], utc=True)
        return FetchOutput(pd.DataFrame({"time": t, "available_at": t, "v": [1, 2, 3]}), "time")


def test_base_drops_rows_after_as_of() -> None:
    res = _Leaky("leaky", "test").get(AS_OF)
    assert list(res.data["v"]) == [1, 2]  # available_at == as_of est accepté
    assert res.meta.dropped_after_as_of == 1
    assert res.meta.last_available_at == AS_OF


def test_base_rejects_naive_and_inverted() -> None:
    with pytest.raises(ValueError, match="fuseau"):
        _Leaky("l", "t").get(datetime(2026, 11, 25, 7))
    with pytest.raises(ValueError, match="start"):
        _Leaky("l", "t").get(AS_OF, start=AS_OF + timedelta(hours=1))


def test_base_requires_available_at() -> None:
    class _Bad(DataAdapter):
        name = "bad"

        def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
            return FetchOutput(pd.DataFrame({"time": []}), "time")

    with pytest.raises(ValueError, match="available_at"):
        _Bad("b", "t").get(AS_OF)


def test_unknown_adapter() -> None:
    with pytest.raises(ValueError, match="inconnu"):
        build_adapter(SourceEntry(adapter="nope", provider="x", priority=1), "f")


# --- OANDA (format documenté v20, réseau simulé) -------------------------------------------


def _candle(t: str, c: float, complete: bool = True) -> dict[str, object]:
    def px(d: float) -> dict[str, str]:
        return {"o": f"{c - 0.5 + d:.3f}", "h": f"{c + 1 + d:.3f}", "l": f"{c - 1 + d:.3f}", "c": f"{c + d:.3f}"}

    return {"complete": complete, "volume": 123, "time": t, "mid": px(0), "bid": px(-0.15), "ask": px(0.15)}


class FakeOanda:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, url: str, headers: Mapping[str, str]) -> bytes:
        self.calls.append(url)
        assert headers["Authorization"].startswith("Bearer ")
        q = parse_qs(urlparse(url).query)
        start = datetime.fromisoformat(q["from"][0])
        end = datetime.fromisoformat(q["to"][0])
        candles = []
        t = start - timedelta(minutes=start.minute % 5, seconds=start.second)  # grille 5 min, comme OANDA
        t = t if t >= start else t + timedelta(minutes=5)
        while t < end:
            candles.append(_candle(t.strftime("%Y-%m-%dT%H:%M:%S.000000000Z"), 2650.0))
            t += timedelta(minutes=5)
        return json.dumps({"instrument": "XAU_USD", "granularity": "M5", "candles": candles}).encode()


def test_parse_candles() -> None:
    df, inc = parse_candles(
        {
            "candles": [
                _candle("2026-11-25T10:05:00.000000000Z", 2650.0),
                _candle("2026-11-25T10:10:00.000000000Z", 1, False),
            ]
        }
    )
    assert inc == 1 and len(df) == 1
    row = df.iloc[0]
    assert row["time"] == pd.Timestamp("2026-11-25T10:05:00Z")
    assert (
        row["close"] == 2650.0
        and row["bid_close"] == pytest.approx(2649.85)
        and row["ask_close"] == pytest.approx(2650.15)
    )


def test_oanda_adapter_read_only_and_as_of(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OANDA_API_TOKEN", raising=False)
    fake = FakeOanda()
    a = OandaPriceAdapter(fetcher=fake)
    as_of = datetime(2026, 11, 25, 7, 2, tzinfo=UTC)
    res = a.get(as_of, start=as_of - timedelta(days=20))
    assert all("/v3/instruments/XAU_USD/candles?" in u for u in fake.calls)
    assert len(fake.calls) >= 2  # découpage par blocs de 5000 bougies
    assert res.meta.proxy is True
    # la bougie 06:55-07:00 est complète ; la 07:00-07:05 se termine après as_of → exclue
    assert res.data["time"].max() == pd.Timestamp("2026-11-25T06:55Z")
    assert res.data["time"].is_unique


# --- CSV -------------------------------------------------------------------------------------


def test_csv_roundtrip(tmp_path: Path) -> None:
    df = synthetic_bars(datetime(2026, 11, 24, tzinfo=UTC), AS_OF)
    p = tmp_path / "b.csv"
    write_csv(df, str(p))
    res = CsvBarsAdapter(p).get(AS_OF)
    assert res.meta.rows == len(df) and res.meta.proxy is True
    assert res.data["close"].iloc[-1] == pytest.approx(df["close"].iloc[-1])


def test_csv_naive_needs_timezone(tmp_path: Path) -> None:
    p = tmp_path / "naive.csv"
    p.write_text("time,open,high,low,close\n2026-11-24 10:00:00,1,2,0.5,1.5\n")
    with pytest.raises(ValueError, match="timezone"):
        CsvBarsAdapter(p).get(AS_OF)
    res = CsvBarsAdapter(p, timezone="Europe/Paris").get(AS_OF)
    assert res.data["time"].iloc[0] == pd.Timestamp("2026-11-24T09:00Z")


def test_csv_tradingview_unix_and_mapping(tmp_path: Path) -> None:
    p = tmp_path / "tv.csv"
    ts = int(datetime(2026, 11, 24, 10, tzinfo=UTC).timestamp())
    p.write_text(f"time,open,high,low,close,Volume\n{ts},1,2,0.5,1.5,42\n")
    res = CsvBarsAdapter(p).get(AS_OF)
    assert res.data["time"].iloc[0] == pd.Timestamp("2026-11-24T10:00Z")
    assert res.data["tick_volume"].iloc[0] == 42


def test_csv_missing_file() -> None:
    res = CsvBarsAdapter("/nonexistent.csv").get(AS_OF)
    assert res.meta.status == "not_found" and res.meta.rows == 0


# --- FRED (fixtures réelles) ---------------------------------------------------------------


def test_fred_real_fixture_respects_publication_lag() -> None:
    a = FredAdapter(["DFII10", "GVZCLS"], fixture_dir=FIX / "fred")
    res = a.get(datetime(2026, 11, 25, 7, 0, tzinfo=UTC))
    dfii = res.data.loc[res.data["series"] == "DFII10"]
    # la valeur du 24/11 n'est disponible que le 25/11 à 22:00 UTC → la dernière connue est celle du 23/11
    assert dfii["date"].max() == pd.Timestamp("2026-11-23", tz="UTC")
    assert dfii["value"].iloc[-1] == pytest.approx(2.79)
    assert res.meta.dropped_after_as_of > 0


def test_fred_holidays_are_noted() -> None:
    res = FredAdapter(["DFII10"], fixture_dir=FIX / "fred").get(datetime(2026, 12, 1, 7, tzinfo=UTC))
    assert pd.Timestamp("2026-11-26", tz="UTC") not in set(res.data["date"])
    assert any("fériés" in n for n in res.meta.notes)


def test_fred_missing_series() -> None:
    res = FredAdapter(["NOPE"], fixture_dir=FIX / "fred").get(AS_OF)
    assert res.meta.status == "not_found"


# --- Calendrier ----------------------------------------------------------------------------


def test_calendar_masks_future_consensus_and_unknown_events() -> None:
    a = ManualCalendarAdapter(FIX / "calendar" / "calendar_test.yaml")
    res = a.get(datetime(2026, 12, 2, 6, tzinfo=UTC))
    assert list(res.data["name"]) == ["Employment Situation (NFP)"]  # l'autre n'est connu que le 05/12
    assert res.data["consensus"].iloc[0]["status"] == "not_found"  # consensus saisi le 03/12
    res2 = a.get(datetime(2026, 12, 4, 6, tzinfo=UTC))
    assert res2.data["consensus"].iloc[0]["value"] == 50


def test_calendar_rejects_actual_and_period_mismatch() -> None:
    base = {
        "name": "CPI",
        "country": "US",
        "tier": 1,
        "time": "2026-12-10T08:30:00-05:00",
        "reference_period": "2026-11",
        "official_source": "https://www.bls.gov",
        "known_since": "2026-11-01T00:00:00Z",
    }
    with pytest.raises(ValueError):
        ManualCalendarEvent.model_validate({**base, "actual": 3.1})
    bad = {
        "status": "found",
        "value": 3.0,
        "source": "x",
        "timestamp": "2026-12-09T00:00:00Z",
        "reference_period": "2026-10",
    }
    with pytest.raises(ValueError, match="consensus pour 2026-10"):
        ManualCalendarEvent.model_validate({**base, "consensus": bad})


def test_repo_calendar_is_valid() -> None:
    res = ManualCalendarAdapter(ROOT / "config" / "calendar_manual.yaml").get(datetime(2026, 12, 2, 6, tzinfo=UTC))
    assert res.meta.status == "ok"


# --- Futures (stub) ------------------------------------------------------------------------


def test_futures_stub() -> None:
    res = FuturesStubAdapter().get(AS_OF)
    assert res.meta.status == "not_available" and res.meta.rows == 0


# --- Twelve Data (format documenté, réseau simulé) ----------------------------------------


class FakeTwelveData:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, url: str, headers: Mapping[str, str]) -> bytes:
        from gold_daytrader.data.twelvedata_adapter import BASE_URL

        self.calls.append(url)
        assert url.startswith(f"{BASE_URL}/time_series?")
        q = parse_qs(urlparse(url).query)
        assert headers.get("Authorization", "").startswith("apikey ") or q.get("apikey") == ["k-test"]
        assert q["timezone"] == ["UTC"] and q["symbol"] == ["XAU/USD"]
        start = datetime.fromisoformat(q["start_date"][0]).replace(tzinfo=UTC)
        end = datetime.fromisoformat(q["end_date"][0]).replace(tzinfo=UTC)
        t = start.replace(minute=start.minute - start.minute % 5, second=0)
        values = []
        while t <= end:  # l'API renvoie aussi la barre en cours de formation
            values.append(
                {
                    "datetime": t.strftime("%Y-%m-%d %H:%M:%S"),
                    "open": "2650.1",
                    "high": "2651",
                    "low": "2649.5",
                    "close": "2650.4",
                }
            )
            t += timedelta(minutes=5)
        return json.dumps({"meta": {"symbol": "XAU/USD"}, "values": values, "status": "ok"}).encode()


def test_twelvedata_adapter_excludes_forming_bar(monkeypatch: pytest.MonkeyPatch) -> None:
    from gold_daytrader.data.twelvedata_adapter import TwelveDataPriceAdapter

    monkeypatch.delenv("TWELVEDATA_API_KEY", raising=False)
    fake = FakeTwelveData()
    as_of = datetime(2026, 11, 25, 7, 2, tzinfo=UTC)
    res = TwelveDataPriceAdapter(fetcher=fake).get(as_of, start=as_of - timedelta(days=20))
    assert len(fake.calls) >= 2
    assert res.data["time"].max() == pd.Timestamp("2026-11-25T06:55Z")  # 07:00 en formation → exclue
    assert res.data["time"].is_unique and res.meta.proxy is True
    assert res.data["bid_close"].isna().all()


def test_twelvedata_error_payload() -> None:
    from gold_daytrader.data.twelvedata_adapter import TwelveDataError, parse_time_series

    with pytest.raises(TwelveDataError, match="401"):
        parse_time_series({"code": 401, "message": "invalid api key", "status": "error"})


def test_disabled_source_is_skipped() -> None:
    from gold_daytrader.schemas.config import load_config

    cfg = load_config(ROOT / "config")
    bars = cfg.sources.feeds["xauusd_bars"]
    assert bars[0].adapter == "twelvedata"
    assert next(e for e in bars if e.adapter == "api_price").enabled is False


def test_twelvedata_key_from_env_goes_in_query(monkeypatch: pytest.MonkeyPatch) -> None:
    from gold_daytrader.data.twelvedata_adapter import TwelveDataPriceAdapter

    monkeypatch.setenv("TWELVEDATA_API_KEY", "k-test")
    fake = FakeTwelveData()
    TwelveDataPriceAdapter(fetcher=fake).get(AS_OF, start=AS_OF - timedelta(hours=2))
    assert "apikey=k-test" in fake.calls[0]


def test_twelvedata_http_error_hides_url(monkeypatch: pytest.MonkeyPatch) -> None:
    from gold_daytrader.data.twelvedata_adapter import TwelveDataError, TwelveDataPriceAdapter

    def boom(url: str, headers: Mapping[str, str]) -> bytes:
        raise OSError(f"failed {url}")

    monkeypatch.setenv("TWELVEDATA_API_KEY", "k-secret")
    with pytest.raises(TwelveDataError) as ei:
        TwelveDataPriceAdapter(fetcher=boom).get(AS_OF, start=AS_OF - timedelta(hours=2))
    assert "k-secret" not in str(ei.value) and ei.value.__cause__ is None
