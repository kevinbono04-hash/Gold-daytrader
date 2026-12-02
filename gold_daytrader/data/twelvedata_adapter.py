"""Barres XAU/USD via l'API Twelve Data (endpoint `time_series`) — LECTURE SEULE.

Authentification :
- si la variable d'environnement TWELVEDATA_API_KEY existe, la clé est envoyée en paramètre
  `apikey` (méthode documentée par Twelve Data). L'URL n'est jamais journalisée ni stockée ;
- sinon, en-tête `Authorization: apikey <factice>` que le proxy réseau de la session cloud
  remplace par la clé enregistrée dans l'environnement.

Limites connues : pas de bid/ask (contrôle de spread = 'skipped'), volume souvent absent
pour les métaux (et, s'il existe, c'est un proxy fournisseur). La barre en cours de formation
est renvoyée par l'API : le filtre as_of de la base l'écarte (sa fin est postérieure à as_of).
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from ..schemas.config import SourceEntry
from .bars import drop_off_hours, granularity_delta, normalize_bars
from .base import DataAdapter, FetchOutput, register
from .http import Fetcher, http_get

BASE_URL = "https://api.twelvedata.com"
MAX_OUTPUT = 5000
PROXY_INJECTED = "injected-by-proxy"
INTERVALS = {"M1": "1min", "M5": "5min", "M15": "15min", "H1": "1h", "H4": "4h", "D": "1day"}


class TwelveDataError(RuntimeError):
    pass


def parse_time_series(payload: dict[str, Any]) -> pd.DataFrame:
    if payload.get("status") == "error":
        raise TwelveDataError(f"Twelve Data {payload.get('code')}: {payload.get('message')}")
    rows = [
        {
            "time": datetime.fromisoformat(v["datetime"]).replace(tzinfo=UTC),  # requête faite avec timezone=UTC
            "open": float(v["open"]),
            "high": float(v["high"]),
            "low": float(v["low"]),
            "close": float(v["close"]),
            "tick_volume": float(v["volume"]) if v.get("volume") not in (None, "") else float("nan"),
        }
        for v in payload.get("values", [])
    ]
    df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "tick_volume"])
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df


class TwelveDataPriceAdapter(DataAdapter):
    name = "twelvedata"
    proxy = True

    def __init__(
        self,
        symbol: str = "XAU/USD",
        granularity: str = "M5",
        key_env: str = "TWELVEDATA_API_KEY",
        default_lookback: timedelta = timedelta(days=5),
        fetcher: Fetcher = http_get,
        keep_off_hours: bool = False,
        request_pause_s: float = 0.0,
    ) -> None:
        if granularity not in INTERVALS:
            raise ValueError(f"Twelve Data : granularité non prise en charge {granularity}")
        super().__init__(source=f"twelvedata:{symbol}:{granularity}", provider="twelvedata")
        self.symbol = symbol
        self.granularity = granularity
        self.key_env = key_env
        self.default_lookback = default_lookback
        self.fetcher = fetcher
        self.keep_off_hours = keep_off_hours
        self.request_pause_s = request_pause_s  # offre gratuite : quota d'appels par minute

    def _request(self, start: datetime, end: datetime) -> dict[str, Any]:
        fmt = "%Y-%m-%d %H:%M:%S"
        params = {
            "symbol": self.symbol,
            "interval": INTERVALS[self.granularity],
            "start_date": start.astimezone(UTC).strftime(fmt),
            "end_date": end.astimezone(UTC).strftime(fmt),
            "timezone": "UTC",
            "order": "asc",
            "outputsize": str(MAX_OUTPUT),
        }
        key = os.environ.get(self.key_env)
        headers = {"Authorization": f"apikey {PROXY_INJECTED}"}
        if key:
            params["apikey"] = key
            headers = {}
        url = f"{BASE_URL}/time_series?{urllib.parse.urlencode(params)}"
        try:
            body = self.fetcher(url, headers)
        except Exception as e:  # ne jamais propager l'URL (elle peut contenir la clé)
            raise TwelveDataError(f"Twelve Data : échec HTTP ({type(e).__name__})") from None
        data: dict[str, Any] = json.loads(body)
        return data

    def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
        start = start or as_of - self.default_lookback
        chunk = granularity_delta(self.granularity) * (MAX_OUTPUT - 1)
        frames: list[pd.DataFrame] = []
        t = start
        while t < as_of:
            if frames and self.request_pause_s:
                time.sleep(self.request_pause_s)
            end = min(t + chunk, as_of)
            frames.append(parse_time_series(self._request(t, end)))
            t = end
        raw = pd.concat(frames, ignore_index=True) if frames else parse_time_series({})
        raw = raw.drop_duplicates(subset="time", keep="last")
        notes = ["Twelve Data : pas de bid/ask ; volume absent ou proxy fournisseur"]
        if not self.keep_off_hours:
            raw, n = drop_off_hours(raw)
            if n:
                notes.append(f"{n} barre(s) hors séance (cotations indicatives) retirée(s)")
        return FetchOutput(normalize_bars(raw, self.granularity), ts_column="time", notes=tuple(notes))


@register("twelvedata")
def _factory(entry: SourceEntry, feed: str) -> DataAdapter:
    o = entry.options
    return TwelveDataPriceAdapter(
        symbol=str(o.get("symbol", "XAU/USD")),
        granularity=str(o.get("granularity", "M5")),
        key_env=entry.api_key_env or "TWELVEDATA_API_KEY",
        keep_off_hours=bool(o.get("keep_off_hours", False)),
    )
