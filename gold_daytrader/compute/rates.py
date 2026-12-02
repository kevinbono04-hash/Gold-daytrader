"""Variations des séries journalières FRED (taux, GVZ) : calculées ici, jamais par un agent."""

from __future__ import annotations

import pandas as pd

from ..schemas.computed import SeriesStat

HORIZONS = (1, 5, 20)
BP_SERIES = {"DGS2", "DGS10", "DFII10", "T10YIE"}  # en % → variations en points de base


def series_stats(df: pd.DataFrame) -> list[SeriesStat]:
    out: list[SeriesStat] = []
    for series, sub in df.sort_values("date").groupby("series", sort=True):
        vals = sub["value"].astype(float).to_numpy()
        dates = sub["date"].to_numpy()
        bp = series in BP_SERIES
        changes: dict[str, float | None] = {}
        for h in HORIZONS:
            if len(vals) > h:
                d = float(vals[-1] - vals[-1 - h])
                changes[f"{h}d"] = round(d * 100, 1) if bp else round(d, 4)
            else:
                changes[f"{h}d"] = None
        out.append(
            SeriesStat(
                series=str(series),
                last_value=float(vals[-1]),
                last_date=pd.Timestamp(dates[-1]).date().isoformat(),
                change_unit="pb" if bp else "points",
                change=changes,
                observations=len(vals),
            )
        )
    return out
