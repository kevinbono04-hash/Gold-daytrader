"""Interface commune des adapters de données.

Règle 6 (pas de look-ahead) : chaque DataFrame renvoyé porte une colonne `available_at`
(UTC) = instant où la donnée était réellement connue. `DataAdapter.get()` supprime toute
ligne dont `available_at` > `as_of`, quel que soit l'adapter. Les sous-classes
n'implémentent que `_fetch()` et ne peuvent pas contourner ce filtre.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import ClassVar, Literal

import pandas as pd
from pydantic import AwareDatetime, Field

from ..market_hours import require_aware
from ..schemas.common import StrictModel
from ..schemas.config import SourceEntry

AdapterStatus = Literal["ok", "stale", "not_found", "not_available"]


class AdapterMetadata(StrictModel):
    source: str = Field(min_length=1, description="Ex. 'oanda:XAU_USD:M5', 'FRED:DFII10'")
    adapter: str
    provider: str
    as_of: AwareDatetime
    retrieved_at: AwareDatetime
    timezone: Literal["UTC"] = "UTC"
    proxy: bool = Field(description="True si volume/delta = proxy broker (OTC), jamais le flux global")
    latency_ms: float = Field(ge=0)
    status: AdapterStatus
    rows: int = Field(ge=0)
    first_ts: AwareDatetime | None = None
    last_ts: AwareDatetime | None = None
    last_available_at: AwareDatetime | None = None
    dropped_after_as_of: int = Field(default=0, ge=0, description="Lignes retirées par le filtre as_of")
    notes: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class AdapterResult:
    data: pd.DataFrame
    meta: AdapterMetadata


@dataclass(frozen=True)
class FetchOutput:
    data: pd.DataFrame
    ts_column: str | None
    notes: tuple[str, ...] = ()
    status: AdapterStatus | None = None


def to_utc_series(s: pd.Series, what: str) -> pd.Series:
    """Convertit en datetime UTC ; refuse les horodatages sans fuseau."""
    out = pd.to_datetime(s)
    if getattr(out.dt, "tz", None) is None:
        raise ValueError(f"{what} : horodatages sans fuseau")
    return out.dt.tz_convert("UTC")


class DataAdapter(ABC):
    """Adapter de données. Ajouter une source = une sous-classe + `@register` + une ligne sources.yaml."""

    name: ClassVar[str]
    proxy: ClassVar[bool] = False

    def __init__(self, source: str, provider: str, proxy: bool | None = None) -> None:
        self.source = source
        self.provider = provider
        self.is_proxy = type(self).proxy if proxy is None else proxy

    @abstractmethod
    def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
        """Récupère les données. Doit fournir une colonne `available_at` (UTC)."""

    def get(self, as_of: datetime, start: datetime | None = None) -> AdapterResult:
        require_aware(as_of, "as_of")
        if start is not None:
            require_aware(start, "start")
            if start > as_of:
                raise ValueError("start doit être <= as_of")
        as_of_utc = pd.Timestamp(as_of).tz_convert("UTC")
        t0 = time.monotonic()
        out = self._fetch(as_of, start)
        latency_ms = (time.monotonic() - t0) * 1000
        df = out.data
        if "available_at" not in df.columns:
            raise ValueError(f"{self.name}: colonne available_at manquante")
        df = df.copy()
        df["available_at"] = to_utc_series(df["available_at"], f"{self.name}.available_at")
        mask = df["available_at"] <= as_of_utc
        dropped = int((~mask).sum())
        df = df.loc[mask].reset_index(drop=True)
        if start is not None and out.ts_column is not None:
            df = df.loc[df[out.ts_column] >= pd.Timestamp(start).tz_convert("UTC")].reset_index(drop=True)

        status: AdapterStatus = out.status or ("ok" if len(df) else "not_found")

        def _ts(v: object) -> datetime | None:
            if v is None or bool(pd.isna(v)):  # type: ignore[call-overload,unused-ignore]
                return None
            return pd.Timestamp(v).to_pydatetime()  # type: ignore[arg-type]

        ts_col = out.ts_column
        meta = AdapterMetadata(
            source=self.source,
            adapter=self.name,
            provider=self.provider,
            as_of=as_of,
            retrieved_at=datetime.now(UTC),
            proxy=self.is_proxy,
            latency_ms=latency_ms,
            status=status,
            rows=len(df),
            first_ts=_ts(df[ts_col].min()) if ts_col and len(df) else None,
            last_ts=_ts(df[ts_col].max()) if ts_col and len(df) else None,
            last_available_at=_ts(df["available_at"].max()) if len(df) else None,
            dropped_after_as_of=dropped,
            notes=list(out.notes),
        )
        return AdapterResult(data=df, meta=meta)


AdapterFactory = Callable[[SourceEntry, str], DataAdapter]
_REGISTRY: dict[str, AdapterFactory] = {}


def register(name: str) -> Callable[[AdapterFactory], AdapterFactory]:
    def deco(factory: AdapterFactory) -> AdapterFactory:
        if name in _REGISTRY:
            raise ValueError(f"adapter '{name}' déjà enregistré")
        _REGISTRY[name] = factory
        return factory

    return deco


def build_adapter(entry: SourceEntry, feed: str) -> DataAdapter:
    """Construit l'adapter décrit par une entrée de config/sources.yaml."""
    from . import _load_all  # noqa: F401  (enregistre les adapters)

    try:
        factory = _REGISTRY[entry.adapter]
    except KeyError as e:
        raise ValueError(f"adapter inconnu : {entry.adapter} (connus : {sorted(_REGISTRY)})") from e
    return factory(entry, feed)


def registered_adapters() -> list[str]:
    from . import _load_all  # noqa: F401

    return sorted(_REGISTRY)
