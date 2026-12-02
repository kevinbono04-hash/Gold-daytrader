"""Barres SYNTHÉTIQUES pour tester la LOGIQUE du Steward (pas des données de marché).

Les fixtures de marché réelles sont dans tests/fixtures/ (capturées via gold_daytrader.data.capture).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from gold_daytrader.market_hours import expected_bar_starts


def synthetic_bars(start: datetime, end: datetime, seed: int = 0, spread: float = 0.25) -> pd.DataFrame:
    times = expected_bar_starts(start, end, timedelta(minutes=5))
    rng = np.random.default_rng(seed)
    close = 2650 + np.cumsum(rng.normal(0, 0.8, len(times)))
    open_ = np.concatenate([[2650.0], close[:-1]])
    high = np.maximum(open_, close) + rng.uniform(0.05, 0.6, len(times))
    low = np.minimum(open_, close) - rng.uniform(0.05, 0.6, len(times))
    return pd.DataFrame(
        {
            "time": pd.to_datetime(times, utc=True),
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": rng.integers(20, 400, len(times)).astype(float),
            "bid_close": close - spread / 2,
            "ask_close": close + spread / 2,
        }
    )


def write_csv(df: pd.DataFrame, path: str) -> None:
    out = df.copy()
    out["time"] = out["time"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    out.to_csv(path, index=False)
