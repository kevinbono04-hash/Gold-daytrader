"""Import CSV de barres (exports broker / TradingView) — repli universel.

Colonnes attendues (après `column_map`) : time, open, high, low, close et optionnellement
tick_volume, bid_close, ask_close. `time` peut être ISO 8601 (avec ou sans fuseau) ou un
horodatage Unix en secondes (export TradingView). Sans fuseau, `timezone` est OBLIGATOIRE :
on ne devine jamais le fuseau d'un fichier.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from ..schemas.config import SourceEntry
from .bars import drop_off_hours, normalize_bars
from .base import DataAdapter, FetchOutput, register


def _parse_time(col: pd.Series, timezone: str | None) -> pd.Series:
    if pd.api.types.is_numeric_dtype(col):
        return pd.to_datetime(col, unit="s", utc=True)
    parsed = pd.to_datetime(col, format="ISO8601")
    if getattr(parsed.dt, "tz", None) is None:
        if timezone is None:
            raise ValueError("CSV : horodatages sans fuseau et option 'timezone' absente")
        parsed = parsed.dt.tz_localize(timezone, ambiguous="raise", nonexistent="raise")
    return parsed.dt.tz_convert("UTC")


class CsvBarsAdapter(DataAdapter):
    name = "csv"

    def __init__(
        self,
        path: Path | str,
        granularity: str = "M5",
        timezone: str | None = None,
        column_map: dict[str, str] | None = None,
        proxy_volume: bool = True,
        source: str | None = None,
        provider: str = "manual_export",
        drop_off_hours: bool = False,
    ) -> None:
        super().__init__(source=source or f"csv:{Path(path).name}", provider=provider, proxy=proxy_volume)
        self.path = Path(path)
        self.granularity = granularity
        self.timezone = timezone
        self.column_map = column_map or {}
        self.proxy_volume = proxy_volume
        self.drop_off_hours = drop_off_hours

    def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
        if not self.path.exists():
            empty = normalize_bars(pd.DataFrame({"time": pd.to_datetime([], utc=True)}), self.granularity)
            return FetchOutput(empty, "time", (f"fichier introuvable : {self.path}",), status="not_found")
        df = pd.read_csv(self.path).rename(columns=self.column_map)
        df.columns = [c.strip().lower() for c in df.columns]
        if "volume" in df.columns and "tick_volume" not in df.columns:
            df = df.rename(columns={"volume": "tick_volume"})
        missing = {"time", "open", "high", "low", "close"} - set(df.columns)
        if missing:
            raise ValueError(f"CSV {self.path.name} : colonnes manquantes {sorted(missing)}")
        df["time"] = _parse_time(df["time"], self.timezone)
        notes = ["volume CSV = ticks broker (proxy)"] if self.proxy_volume else []
        if self.drop_off_hours:  # à n'activer que si le fuseau du fichier est sûr
            df, n = drop_off_hours(df)
            if n:
                notes.append(f"{n} barre(s) hors séance retirée(s)")
        return FetchOutput(normalize_bars(df, self.granularity), ts_column="time", notes=tuple(notes))


@register("csv")
def _factory(entry: SourceEntry, feed: str) -> DataAdapter:
    o = entry.options
    if "path" not in o:
        raise ValueError(f"csv ({feed}) : option 'path' requise")
    cmap = {str(k[4:]): str(v) for k, v in o.items() if k.startswith("col_")}  # col_<source>=<cible>
    tz = o.get("timezone")
    return CsvBarsAdapter(
        path=str(o["path"]),
        granularity=str(o.get("granularity", "M5")),
        timezone=str(tz) if tz is not None else None,
        column_map=cmap,
        proxy_volume=entry.proxy_volume,
        source=str(o.get("source", f"csv:{feed}")),
        provider=entry.provider,
        drop_off_hours=bool(o.get("drop_off_hours", False)),
    )
