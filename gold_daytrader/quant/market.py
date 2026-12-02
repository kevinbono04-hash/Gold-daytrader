"""Données préparées pour le backtest : 5m, 15m complètes, ATR 15m causal, correspondances d'index."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..compute.bars import complete_only, resample
from ..compute.volatility import true_range


@dataclass
class Market:
    m5: pd.DataFrame  # time, end, open, high, low, close
    m15: pd.DataFrame  # barres 15m complètes
    atr15: np.ndarray  # ATR Wilder causal à la clôture de chaque barre 15m (nan avant `period` barres)
    m5_last_of_15: np.ndarray  # index de la dernière barre 5m de chaque barre 15m
    t5: np.ndarray  # instants de début des barres 5m (int64 ns)

    def m5_index_at(self, ts: pd.Timestamp) -> int:
        """Index de la première barre 5m qui commence à ts ou après."""
        return int(np.searchsorted(self.t5, ts.value))


def ns(s: pd.Series) -> np.ndarray:
    """Instants UTC en nanosecondes (int64), quelle que soit la résolution interne (ns/µs)."""
    out: np.ndarray = s.dt.tz_convert("UTC").dt.tz_localize(None).astype("datetime64[ns]").to_numpy().astype("int64")
    return out


def wilder_atr_series(df: pd.DataFrame, period: int) -> np.ndarray:
    tr = true_range(df).to_numpy(dtype=float)
    out = np.full(len(tr), np.nan)
    if len(tr) < period:
        return out
    atr = float(np.mean(tr[:period]))
    out[period - 1] = atr
    for i in range(period, len(tr)):
        atr = (atr * (period - 1) + tr[i]) / period
        out[i] = atr
    return out


def load_market(bars: pd.DataFrame, atr_period: int = 14) -> Market:
    """`bars` : barres 5m normalisées (time UTC, available_at, open, high, low, close, tick_volume)."""
    m5 = complete_only(resample(bars, "5m")).reset_index(drop=True)
    m15 = complete_only(resample(bars, "15m")).reset_index(drop=True)
    t5 = ns(m5["time"])
    ends15 = ns(m15["end"])
    last5 = np.searchsorted(t5, ends15) - 1  # dernière barre 5m commencée avant la fin de la 15m
    return Market(m5=m5, m15=m15, atr15=wilder_atr_series(m15, atr_period), m5_last_of_15=last5, t5=t5)


def read_history(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df["available_at"] = df["time"] + pd.Timedelta(minutes=5)
    if "tick_volume" not in df.columns:
        df["tick_volume"] = float("nan")
    return df
