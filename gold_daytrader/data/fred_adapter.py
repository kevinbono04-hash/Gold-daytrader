"""Séries FRED (DGS2, DGS10, DFII10, T10YIE, GVZCLS…) via le CSV public, SANS clé d'API.

URL : https://fred.stlouisfed.org/graph/fredgraph.csv?id=SERIE

Look-ahead : une valeur datée du jour J n'est pas connue à J 00:00. On la considère
disponible à J 00:00 UTC + `availability_lag_hours` (46 h par défaut, soit J+1 22:00 UTC,
hypothèse prudente : FRED publie les taux du Trésor le jour ouvré suivant). Les jours sans
valeur (fériés, '.') sont retirés et comptés dans les notes.
"""

from __future__ import annotations

import io
import urllib.parse
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import pandas as pd

from ..schemas.config import SourceEntry
from .base import DataAdapter, FetchOutput, register
from .http import Fetcher, http_get

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
DEFAULT_LAG_HOURS = 46.0


def parse_fred_csv(text: str, series: str) -> tuple[pd.DataFrame, int]:
    """Renvoie (date, value) sans les valeurs manquantes, et le nombre de valeurs manquantes."""
    df = pd.read_csv(io.StringIO(text), dtype=str)
    date_col = next((c for c in df.columns if c.lower() in ("observation_date", "date")), None)
    if date_col is None or series not in df.columns:
        raise ValueError(f"FRED {series} : format CSV inattendu (colonnes {list(df.columns)})")
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df[date_col], format="%Y-%m-%d").dt.tz_localize("UTC"),
            "value": pd.to_numeric(df[series].replace(".", None), errors="coerce"),
        }
    )
    missing = int(out["value"].isna().sum())
    return out.dropna(subset=["value"]).reset_index(drop=True), missing


class FredAdapter(DataAdapter):
    name = "fred"

    def __init__(
        self,
        series: Sequence[str],
        availability_lag_hours: float = DEFAULT_LAG_HOURS,
        fixture_dir: Path | str | None = None,
        fetcher: Fetcher = http_get,
    ) -> None:
        if not series:
            raise ValueError("FRED : au moins une série")
        super().__init__(source="FRED:" + "+".join(series), provider="FRED")
        self.series = list(series)
        self.lag = pd.Timedelta(hours=availability_lag_hours)
        self.fixture_dir = Path(fixture_dir) if fixture_dir else None
        self.fetcher = fetcher

    def _text(self, series: str, start: datetime | None) -> str | None:
        if self.fixture_dir is not None:
            p = self.fixture_dir / f"{series}.csv"
            return p.read_text(encoding="utf-8") if p.exists() else None
        params = {"id": series}
        if start is not None:
            params["cosd"] = start.date().isoformat()
        return self.fetcher(f"{FRED_CSV_URL}?{urllib.parse.urlencode(params)}", {}).decode("utf-8")

    def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
        frames: list[pd.DataFrame] = []
        notes: list[str] = [f"disponibilité supposée : date + {self.lag}"]
        for s in self.series:
            text = self._text(s, start)
            if text is None:
                notes.append(f"{s} : not_found")
                continue
            df, missing = parse_fred_csv(text, s)
            if missing:
                notes.append(f"{s} : {missing} jour(s) sans valeur (fériés) ignoré(s)")
            df["series"] = s
            df["available_at"] = df["date"] + self.lag
            frames.append(df)
        data = (
            pd.concat(frames, ignore_index=True)
            if frames
            else pd.DataFrame(
                {
                    "date": pd.to_datetime([], utc=True),
                    "value": [],
                    "series": [],
                    "available_at": pd.to_datetime([], utc=True),
                }
            )
        )
        return FetchOutput(data[["series", "date", "value", "available_at"]], ts_column="date", notes=tuple(notes))

    def latest_by_series(self, df: pd.DataFrame) -> dict[str, pd.Timestamp | None]:
        return {
            s: (df.loc[df["series"] == s, "date"].max() if (df["series"] == s).any() else None) for s in self.series
        }


@register("fred")
def _factory(entry: SourceEntry, feed: str) -> DataAdapter:
    o = entry.options
    fixture_dir = o.get("fixture_dir")
    return FredAdapter(
        series=entry.series,
        availability_lag_hours=float(o.get("availability_lag_hours", DEFAULT_LAG_HOURS)),
        fixture_dir=str(fixture_dir) if fixture_dir is not None else None,
    )
