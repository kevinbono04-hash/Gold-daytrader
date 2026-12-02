"""Importe tous les adapters pour qu'ils s'enregistrent. Ajouter un adapter = une ligne ici."""

from . import (
    api_price_adapter,
    calendar_adapter,
    csv_adapter,
    fred_adapter,
    futures_adapter,
    twelvedata_adapter,
)

__all__ = [
    "api_price_adapter",
    "calendar_adapter",
    "csv_adapter",
    "fred_adapter",
    "futures_adapter",
    "twelvedata_adapter",
]
