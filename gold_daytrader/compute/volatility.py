"""ATR (Wilder), range journalier moyen, ranges par session."""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from ..schemas.computed import SessionRangeStats
from ..schemas.config import Settings
from .sessions import session_windows


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr


def atr_wilder(df: pd.DataFrame, period: int) -> float | None:
    """ATR de Wilder : moyenne simple des `period` premiers TR (le 1er TR = high-low), puis lissage
    ATR_t = (ATR_{t-1} × (p-1) + TR_t) / p. None si moins de `period` barres."""
    tr = true_range(df).to_numpy()
    if len(tr) < period:
        return None
    atr = float(np.mean(tr[:period]))
    for x in tr[period:]:
        atr = (atr * (period - 1) + float(x)) / period
    return atr


def adr(daily_complete: pd.DataFrame, n: int = 20) -> float | None:
    if daily_complete.empty:
        return None
    rng = (daily_complete["high"] - daily_complete["low"]).tail(n)
    return float(rng.mean())


def session_range_stats(
    h1: pd.DataFrame, as_of: datetime, settings: Settings, days: int = 20
) -> list[SessionRangeStats]:
    """Ranges des sessions des `days` derniers jours ouvrés, à partir des barres 1H (bornes arrondies à l'heure)."""
    if h1.empty:
        return []
    dates = sorted({t.date() for t in h1["time"].dt.tz_convert("Europe/Paris")})
    ranges: dict[str, list[float]] = {name: [] for name in settings.sessions}
    for d in dates:
        for name, start, end in session_windows(d, settings):
            if end > as_of:
                continue
            sel = h1.loc[(h1["time"] >= pd.Timestamp(start)) & (h1["time"] < pd.Timestamp(end))]
            if len(sel):
                ranges[name].append(float(sel["high"].max() - sel["low"].min()))
    out: list[SessionRangeStats] = []
    for name, r in ranges.items():
        last = r[-days:]
        out.append(
            SessionRangeStats(
                session=name,
                days=len(last),
                mean_range=float(np.mean(last)) if last else None,
                median_range=float(np.median(last)) if last else None,
                last_range=last[-1] if last else None,
            )
        )
    return out
