"""GC / MGC (CME), Time & Sales, carnet — STUB.

Interface prête : brancher Databento ou Rithmic plus tard en remplaçant ce fichier (ou en
ajoutant un adapter + une ligne dans sources.yaml), sans toucher aux agents.
Renvoie toujours un résultat vide au statut `not_available`.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from ..schemas.config import SourceEntry
from .bars import normalize_bars
from .base import DataAdapter, FetchOutput, register


class FuturesStubAdapter(DataAdapter):
    name = "futures"

    def __init__(self, symbol: str = "GC") -> None:
        super().__init__(source=f"futures:{symbol}", provider="stub")

    def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
        empty = normalize_bars(pd.DataFrame({"time": pd.to_datetime([], utc=True)}), "M5")
        return FetchOutput(empty, "time", ("source GC/MGC non branchée (stub)",), status="not_available")


@register("futures")
def _factory(entry: SourceEntry, feed: str) -> DataAdapter:
    return FuturesStubAdapter(symbol=str(entry.options.get("symbol", "GC")))
