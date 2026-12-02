"""Ré-échantillonnage des barres (5m → 15m, 1H ; 1H → 4H, 1D).

4H et 1D sont ancrés sur la journée de trading de l'or : 17:00 New York → 17:00 New York
(comme les bougies journalières des brokers). Une barre n'est marquée `complete` que si sa
fin est couverte par les données sources (pas de barre partielle traitée comme close).
"""

from __future__ import annotations

import pandas as pd

from ..market_hours import NEW_YORK

RULES: dict[str, str] = {"5m": "5min", "15m": "15min", "1H": "1h", "4H": "4h", "1D": "D"}
SOURCE_TF: dict[str, str] = {"5m": "M5", "15m": "M5", "1H": "H1", "4H": "H1", "1D": "H1"}
TRADING_DAY_SHIFT = pd.Timedelta(hours=7)  # 17:00 NY + 7 h = minuit


def _ny_anchored(times: pd.Series, rule: str) -> tuple[pd.Series, pd.Series]:
    wall = times.dt.tz_convert(NEW_YORK).dt.tz_localize(None) + TRADING_DAY_SHIFT
    key = wall.dt.floor(rule)
    step = pd.Timedelta(days=1) if rule == "D" else pd.Timedelta(rule)
    start = (key - TRADING_DAY_SHIFT).dt.tz_localize(NEW_YORK).dt.tz_convert("UTC")
    end = (key + step - TRADING_DAY_SHIFT).dt.tz_localize(NEW_YORK).dt.tz_convert("UTC")
    return start, end


def resample(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Agrège des barres normalisées (colonnes time, available_at, open…) vers le timeframe tf."""
    cols = ["time", "end", "open", "high", "low", "close", "tick_volume", "n_bars", "complete"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    rule = RULES[tf]
    if tf in ("4H", "1D"):
        start, end = _ny_anchored(df["time"], rule)
    else:
        start = df["time"].dt.floor(rule)
        end = start + pd.Timedelta(rule)
    g = df.assign(_start=start, _end=end).groupby("_start", sort=True)
    out = pd.DataFrame(
        {
            "end": g["_end"].first(),
            "open": g["open"].first(),
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].last(),
            "tick_volume": g["tick_volume"].sum(min_count=1),
            "n_bars": g.size(),
            "_last_avail": g["available_at"].max(),
        }
    )
    out.index.name = "time"
    out = out.reset_index()
    # complète si sa fin est couverte par les données sources (horizon = dernière fin de barre connue)
    out["complete"] = out["end"] <= df["available_at"].max()
    return out[cols]


def complete_only(df: pd.DataFrame) -> pd.DataFrame:
    return df.loc[df["complete"]].reset_index(drop=True)
