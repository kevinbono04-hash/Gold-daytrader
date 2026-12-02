"""Barres XAUUSD via l'API REST OANDA v20 (compte démo) — LECTURE SEULE.

Seul l'endpoint de bougies `/v3/instruments/{instrument}/candles` est utilisé. Aucun endpoint
de compte ou d'ordre n'est appelé (garde-fou : tests/test_guardrails.py).

Jeton : variable d'environnement (par défaut OANDA_API_TOKEN). Dans la session cloud, le
proxy réseau injecte le vrai jeton ; une valeur factice suffit alors côté code.
"""

from __future__ import annotations

import json
import os
import urllib.parse
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from ..schemas.config import SourceEntry
from .bars import granularity_delta, normalize_bars
from .base import DataAdapter, FetchOutput, register
from .http import Fetcher, http_get

PRACTICE_URL = "https://api-fxpractice.oanda.com"
MAX_CANDLES = 5000
PROXY_INJECTED = "injected-by-proxy"


def _parse_time(s: str) -> datetime:
    # OANDA : '2026-11-25T10:05:00.000000000Z' (nanosecondes)
    base, _, frac = s.rstrip("Z").partition(".")
    dt = datetime.fromisoformat(base).replace(tzinfo=UTC)
    return dt + timedelta(microseconds=int((frac or "0")[:6].ljust(6, "0")))


def parse_candles(payload: dict[str, Any]) -> tuple[pd.DataFrame, int]:
    """Convertit une réponse OANDA en barres brutes. Renvoie (barres complètes, nb incomplètes)."""
    rows: list[dict[str, Any]] = []
    incomplete = 0
    for c in payload.get("candles", []):
        if not c.get("complete", False):
            incomplete += 1
            continue
        mid = c.get("mid") or {}
        bid = c.get("bid") or {}
        ask = c.get("ask") or {}
        if not mid and bid and ask:
            mid = {k: (float(bid[k]) + float(ask[k])) / 2 for k in ("o", "h", "l", "c")}
        rows.append(
            {
                "time": _parse_time(c["time"]),
                "open": float(mid["o"]),
                "high": float(mid["h"]),
                "low": float(mid["l"]),
                "close": float(mid["c"]),
                "tick_volume": float(c.get("volume", "nan")),
                "bid_close": float(bid["c"]) if "c" in bid else float("nan"),
                "ask_close": float(ask["c"]) if "c" in ask else float("nan"),
            }
        )
    df = pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "tick_volume", "bid_close", "ask_close"])
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df, incomplete


def _rfc3339(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class OandaPriceAdapter(DataAdapter):
    name = "api_price"
    proxy = True  # tick_volume = ticks OANDA, pas un volume réel

    def __init__(
        self,
        instrument: str = "XAU_USD",
        granularity: str = "M5",
        base_url: str = PRACTICE_URL,
        token_env: str = "OANDA_API_TOKEN",
        default_lookback: timedelta = timedelta(days=5),
        fetcher: Fetcher = http_get,
    ) -> None:
        super().__init__(source=f"oanda:{instrument}:{granularity}", provider="oanda")
        self.instrument = instrument
        self.granularity = granularity
        self.base_url = base_url.rstrip("/")
        self.token_env = token_env
        self.default_lookback = default_lookback
        self.fetcher = fetcher

    def _request(self, start: datetime, end: datetime) -> dict[str, Any]:
        params = {
            "granularity": self.granularity,
            "price": "MBA",
            "from": _rfc3339(start),
            "to": _rfc3339(end),
        }
        url = f"{self.base_url}/v3/instruments/{self.instrument}/candles?{urllib.parse.urlencode(params)}"
        token = os.environ.get(self.token_env) or PROXY_INJECTED
        body = self.fetcher(url, {"Authorization": f"Bearer {token}", "Accept-Datetime-Format": "RFC3339"})
        data: dict[str, Any] = json.loads(body)
        return data

    def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
        start = start or as_of - self.default_lookback
        step = granularity_delta(self.granularity)
        chunk = step * (MAX_CANDLES - 1)
        frames: list[pd.DataFrame] = []
        incomplete = 0
        t = start
        while t < as_of:
            end = min(t + chunk, as_of)
            df, inc = parse_candles(self._request(t, end))
            frames.append(df)
            incomplete += inc
            t = end
        raw = pd.concat(frames, ignore_index=True) if frames else parse_candles({})[0]
        raw = raw.drop_duplicates(subset="time", keep="last")
        notes = ["volume = nombre de ticks OANDA (proxy), jamais un volume réel"]
        if incomplete:
            notes.append(f"{incomplete} bougie(s) incomplète(s) ignorée(s)")
        return FetchOutput(normalize_bars(raw, self.granularity), ts_column="time", notes=tuple(notes))


@register("api_price")
def _factory(entry: SourceEntry, feed: str) -> DataAdapter:
    o = entry.options
    if entry.provider != "oanda":
        raise ValueError(f"api_price : fournisseur non pris en charge : {entry.provider}")
    return OandaPriceAdapter(
        instrument=str(o.get("instrument", "XAU_USD")),
        granularity=str(o.get("granularity", "M5")),
        base_url=str(o.get("base_url", PRACTICE_URL)),
        token_env=entry.api_key_env or "OANDA_API_TOKEN",
    )
