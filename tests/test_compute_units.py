"""Tests unitaires du compute engine sur des séries construites à la main (valeurs vérifiées à la main)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from gold_daytrader.compute import correlations, liquidity, orderflow, structure, volatility
from gold_daytrader.compute.bars import resample
from gold_daytrader.compute.sessions import session_windows, trading_day
from gold_daytrader.compute.volume_profile import build_profile
from gold_daytrader.schemas import load_config

from .conftest import ROOT

T0 = datetime(2026, 11, 24, 10, 0, tzinfo=UTC)  # mardi, marché ouvert


def bars(
    rows: Sequence[tuple[float, float, float, float]], step_min: int = 15, vol: list[float] | None = None
) -> pd.DataFrame:
    """rows = (open, high, low, close) ; barres consécutives à partir de T0."""
    t = pd.to_datetime([T0 + timedelta(minutes=step_min * i) for i in range(len(rows))], utc=True)
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    df.insert(0, "time", t)
    df["end"] = df["time"] + pd.Timedelta(minutes=step_min)
    df["tick_volume"] = vol if vol is not None else float("nan")
    return df


# --- ré-échantillonnage ----------------------------------------------------------------------


def _m5(start: str, n: int) -> pd.DataFrame:
    t = pd.date_range(start, periods=n, freq="5min", tz="UTC")
    df = pd.DataFrame(
        {
            "time": t,
            "open": range(n),
            "high": [x + 2 for x in range(n)],
            "low": [x - 1 for x in range(n)],
            "close": [x + 1 for x in range(n)],
        }
    )
    df["available_at"] = df["time"] + pd.Timedelta(minutes=5)
    df["tick_volume"] = float("nan")
    return df


def test_resample_15m_values_and_partial_bar() -> None:
    df = _m5("2026-11-24T10:00Z", 7)  # 10:00 → 10:35 ; la barre 10:30 n'a que 2 barres 5m
    r = resample(df, "15m")
    assert list(r["time"].dt.strftime("%H:%M")) == ["10:00", "10:15", "10:30"]
    first = r.iloc[0]
    assert (first["open"], first["high"], first["low"], first["close"]) == (
        0,
        4,
        -1,
        3,
    )  # o=0, h=max(2,3,4), l=-1, c=2+1
    assert list(r["complete"]) == [True, True, False]


@pytest.mark.parametrize(
    ("ts", "day_start_utc"),
    [
        ("2026-12-01T06:00Z", "2026-11-30T22:00Z"),  # hiver : 17:00 NY = 22:00 UTC
        ("2026-07-01T06:00Z", "2026-06-30T21:00Z"),  # été : 17:00 NY = 21:00 UTC
    ],
)
def test_daily_bar_anchored_on_new_york_17h(ts: str, day_start_utc: str) -> None:
    df = _m5(ts, 3)
    r = resample(df, "1D")
    assert r["time"].iloc[0] == pd.Timestamp(day_start_utc)
    assert r["end"].iloc[0] == pd.Timestamp(day_start_utc) + pd.Timedelta(days=1)


def test_trading_day_label() -> None:
    assert (
        trading_day(datetime(2026, 11, 30, 23, 0, tzinfo=UTC)).isoformat() == "2026-12-01"
    )  # lundi 18:00 NY → journée du mardi
    assert trading_day(datetime(2026, 12, 1, 21, 59, tzinfo=UTC)).isoformat() == "2026-12-01"


# --- structure -------------------------------------------------------------------------------

# n = 1. Indices :      0    1    2    3    4    5    6    7    8
STRUCT = [
    (10, 11, 9, 10),  # 0
    (10, 12, 9, 11),  # 1
    (11, 15, 10, 14),  # 2  swing high 15 (confirmé à la clôture de 3)
    (14, 14, 11, 12),  # 3
    (12, 13, 8, 9),  # 4  swing low 8 (confirmé à 5)
    (9, 12, 9, 11),  # 5
    (11, 16, 11, 15.5),  # 6  clôture 15.5 > 15 → BOS haussier (tendance indéfinie)
    (15, 15.5, 13, 14),  # 7
    (14, 14, 7, 7.5),  # 8  clôture 7.5 < 8 → CHoCH baissier
]


def test_swings_hand_checked() -> None:
    piv = structure.find_swings(bars(STRUCT), 1)
    assert [(p.idx, p.kind, p.price) for p in piv] == [(2, "high", 15), (4, "low", 8), (6, "high", 16)]


def test_bos_then_choch_hand_checked() -> None:
    trend, _swings, events, sh, sl = structure.analyze_structure(bars(STRUCT), 1)
    assert [(e.type, e.direction, e.level) for e in events] == [("bos", "bullish", 15), ("choch", "bearish", 8)]
    assert trend == "bearish"
    assert events[0].break_time == T0 + timedelta(minutes=15 * 7)  # fin de la barre 6
    assert sh is not None and sh.price == 16 and sl is not None and sl.price == 8


def test_no_lookahead_on_unconfirmed_swing() -> None:
    # le swing high en 2 n'est confirmé qu'à la clôture de 3 : une clôture au-dessus en 3 ne casse rien
    rows = [(10, 11, 9, 10), (10, 12, 9, 11), (11, 15, 10, 14), (14, 14.5, 11, 14.2)]
    rows[3] = (14, 14.9, 11, 14.8)
    _, _, events, _, _ = structure.analyze_structure(bars(rows), 1)
    assert events == []


def test_trend_conflicts() -> None:
    from gold_daytrader.schemas.computed import TimeframeStructure

    tfs = [
        TimeframeStructure(timeframe="1D", bars=1, trend="bearish"),
        TimeframeStructure(timeframe="1H", bars=1, trend="bullish"),
        TimeframeStructure(timeframe="5m", bars=1, trend="undefined"),
    ]
    assert structure.trend_conflicts(tfs) == ["1D bearish vs 1H bullish"]


# --- volatilité ------------------------------------------------------------------------------


def test_atr_wilder_hand_checked() -> None:
    df = bars([(10, 12, 8, 11), (11, 13, 10, 12), (12, 16, 11, 15), (15, 15, 9, 10)])
    # TR = [4, max(3,2,1)=3, max(5,4,1)=5, max(6,0,6)=6] ; ATR3 = mean(4,3,5)=4 ; puis (4*2+6)/3 = 14/3
    assert volatility.atr_wilder(df, 3) == pytest.approx(14 / 3)
    assert volatility.atr_wilder(df.head(2), 3) is None


# --- liquidité -------------------------------------------------------------------------------


def test_equal_highs_and_sweep_hand_checked() -> None:
    rows = [
        (10, 11, 9, 10),
        (10, 20.0, 9, 11),  # 1 : sommet 20.0
        (11, 12, 9, 10),
        (10, 13, 9, 11),
        (11, 20.2, 10, 12),  # 4 : sommet 20.2 (écart 0.2 ≤ tol 0.5) → equal highs, niveau 20.2
        (12, 13, 10, 11),
        (11, 14, 10, 13),
        (13, 21.0, 12, 19.5),  # 7 : dépasse 20.2 + 0.1 puis clôture 19.5 < 20.2 → sweep
        (19, 19.5, 15, 16),
    ]
    df = bars(rows)
    pools = liquidity.equal_levels(df, n=1, tol=0.5, lookback=100, tf="15m")
    eqh = [p for p in pools if p.side == "buy_side"]
    assert len(eqh) == 1 and eqh[0].price == 20.2 and eqh[0].touches == 2
    assert eqh[0].formed_at == df["end"].iloc[5].to_pydatetime()  # confirmé à la clôture de la barre 5
    status, ev = liquidity.evaluate_pool(eqh[0], df, pen=0.1, k=3, tf="15m")
    assert status == "swept" and ev is not None
    assert ev.extreme == 21.0 and ev.penetration == pytest.approx(0.8)
    assert ev.sweep_time == df["time"].iloc[7].to_pydatetime()


def test_swept_then_accepted_becomes_broken() -> None:
    pool = liquidity.PoolCandidate(
        id="x", side="sell_side", price=10, timeframe="15m", source="prev_day_low", touches=1, formed_at=None
    )
    # sweep sous 10 puis réintégration (clôture 10,2), puis 3 clôtures sous 10 → niveau accepté par en dessous
    df = bars([(10.5, 10.6, 9.7, 10.2), (10.2, 10.3, 9.9, 9.9), (9.9, 10, 9.6, 9.7), (9.7, 9.8, 9.4, 9.5)])
    status, ev = liquidity.evaluate_pool(pool, df, pen=0.1, k=3, tf="15m")
    assert status == "broken" and ev is not None  # le sweep reste documenté
    status2, _ = liquidity.evaluate_pool(pool, df.head(3), pen=0.1, k=3, tf="15m")
    assert status2 == "swept"  # seulement 2 clôtures sous le niveau ensuite


def test_pool_broken_when_no_reclaim() -> None:
    pool = liquidity.PoolCandidate(
        id="x", side="buy_side", price=10, timeframe="15m", source="equal_highs", touches=2, formed_at=None
    )
    df = bars(
        [(9, 10.5, 9, 10.4), (10.4, 11, 10.2, 10.8), (10.8, 11.5, 10.5, 11), (11, 12, 10.6, 11.5), (11.5, 12, 11, 11.8)]
    )
    assert liquidity.evaluate_pool(pool, df, pen=0.1, k=3, tf="15m")[0] == "broken"
    assert liquidity.evaluate_pool(pool, df, pen=5, k=3, tf="15m")[0] == "intact"
    # dépassement sur l'avant-dernière barre : moins de K barres ensuite → issue indécise
    assert liquidity.evaluate_pool(pool, df.tail(2).reset_index(drop=True), pen=0.1, k=3, tf="15m")[0] == "pierced"


# --- profil TPO ------------------------------------------------------------------------------


def test_tpo_profile_hand_checked() -> None:
    # cases de 1 $ à partir de 100 : barres [100-102.5], [101-102.5], [101.2-101.8], [101.5-103.2]
    df = bars(
        [(100, 102.5, 100, 101), (101, 102.5, 101, 102), (101.5, 101.8, 101.2, 101.6), (102, 103.2, 101.5, 103)],
        step_min=5,
    )
    p = build_profile(df, bin_size=1.0, va_pct=70, nodes=2)
    assert p is not None and p.method == "tpo"
    # comptes par case [100,101,102,103] = [1, 4, 3, 1] ; POC = 101.5 (centre de la case 101)
    assert list(p.counts) == [1, 4, 3, 1]
    assert p.poc == 101.5
    # VA 70 % de 9 = 6.3 : POC(4) + case 102 (3) = 7 ≥ 6.3 → VAL = 101.5, VAH = 102.5
    assert (p.val, p.vah) == (101.5, 102.5)


# --- order flow (proxy) ----------------------------------------------------------------------


def test_orderflow_proxy_and_divergence() -> None:
    rows = [
        (10, 11, 9, 10.5),
        (10.5, 15, 10, 14.5),
        (14.5, 14.6, 12, 12.5),
        (12.5, 13, 11, 11.5),
        (11.5, 16, 11, 12),
        (12, 12.5, 10, 10.5),
        (10.5, 11, 9.5, 10),
    ]
    vol = [100.0, 500, 50, 400, 10, 300, 10]
    df = bars(rows, vol=vol)
    assert orderflow.has_volume(df)
    assert list(orderflow.cvd(df)) == [100, 600, 550, 150, 160, -140, -150]
    div = orderflow.divergences(df, 1)
    # sommets 15 (CVD 600) puis 16 (CVD 160) : plus haut plus haut, CVD plus haut plus bas → baissière
    assert [d.type for d in div] == ["bearish"] and div[0].price_points == (15, 16)
    assert not orderflow.has_volume(bars(rows))


# --- corrélations ----------------------------------------------------------------------------


def _series(vals: list[float]) -> pd.Series:
    idx = [datetime(2026, 9, 1).date() + timedelta(days=i) for i in range(len(vals))]
    return pd.Series(vals, index=pd.Index(idx))


@pytest.mark.parametrize(
    ("rates", "flag"),
    [([-1, -2, 1, -3, 2, -1], "as_expected"), ([1, 2, -1, 3, -2, 1], "inverted"), ([1, -1, -1, 1, 1, -1], "weak")],
)
def test_correlation_flags(rates: list[float], flag: str) -> None:
    xau = _series([1, 2, -1, 3, -2, 1])
    c = correlations.correlation(xau, _series(rates), 6, "negative", 0.3, "XAU vs TEST")
    assert c.flag == flag and c.n == 6


def test_correlation_insufficient() -> None:
    c = correlations.correlation(_series([1, 2]), _series([1, 2]), 20, "negative", 0.3, "x")
    assert c.flag == "insufficient_data" and c.pearson is None


# --- sessions --------------------------------------------------------------------------------


def test_sessions_follow_each_dst() -> None:
    s = load_config(ROOT / "config").settings
    win = {n: (a, b) for n, a, b in session_windows(datetime(2026, 3, 16).date(), s)}  # US en heure d'été, pas l'UE
    assert win["new_york"][0] == datetime(2026, 3, 16, 12, 0, tzinfo=UTC)  # 08:00 EDT = 13:00 Paris
    assert win["london"][0] == datetime(2026, 3, 16, 8, 0, tzinfo=UTC)
    win = {n: (a, b) for n, a, b in session_windows(datetime(2026, 12, 1).date(), s)}
    assert win["new_york"][0] == datetime(2026, 12, 1, 13, 0, tzinfo=UTC)
    assert win["asia"] == (datetime(2026, 12, 1, 0, 0, tzinfo=UTC), datetime(2026, 12, 1, 6, 0, tzinfo=UTC))
