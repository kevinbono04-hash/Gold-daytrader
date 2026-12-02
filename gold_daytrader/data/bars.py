"""Format normalisé des barres OHLC.

Colonnes : time (début de barre, UTC), available_at (fin de barre, UTC), open, high, low,
close, tick_volume (nombre de ticks du fournisseur — PROXY, jamais un volume réel),
bid_close, ask_close (optionnels, NaN si inconnus).
"""

from __future__ import annotations

from datetime import timedelta

import pandas as pd

GRANULARITIES: dict[str, timedelta] = {
    "M1": timedelta(minutes=1),
    "M5": timedelta(minutes=5),
    "M15": timedelta(minutes=15),
    "H1": timedelta(hours=1),
    "H4": timedelta(hours=4),
    "D": timedelta(days=1),
}

BAR_COLUMNS = ["time", "available_at", "open", "high", "low", "close", "tick_volume", "bid_close", "ask_close"]


def granularity_delta(g: str) -> timedelta:
    try:
        return GRANULARITIES[g]
    except KeyError as e:
        raise ValueError(f"granularité inconnue : {g} (connues : {list(GRANULARITIES)})") from e


def drop_off_hours(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Retire les barres qui débutent marché fermé (week-end, pause 17:00-18:00 NY).

    Certains fournisseurs (ex. Twelve Data) publient des cotations indicatives hors séance :
    elles fausseraient ATR, profils de volume et niveaux.
    """
    from ..market_hours import market_is_open

    if df.empty:
        return df, 0
    keep = [market_is_open(t) for t in pd.to_datetime(df["time"], utc=True).dt.to_pydatetime()]
    mask = pd.Series(keep, index=df.index)
    return df.loc[mask].reset_index(drop=True), int((~mask).sum())


def normalize_bars(df: pd.DataFrame, granularity: str) -> pd.DataFrame:
    """Ajoute available_at, complète les colonnes optionnelles, trie par time."""
    out = df.copy()
    for col in ("open", "high", "low", "close", "tick_volume", "bid_close", "ask_close"):
        if col not in out.columns:
            out[col] = float("nan")
    out["available_at"] = out["time"] + pd.Timedelta(granularity_delta(granularity))
    for col in ("open", "high", "low", "close", "tick_volume", "bid_close", "ask_close"):
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")
    return out[BAR_COLUMNS].sort_values("time", kind="stable").reset_index(drop=True)
