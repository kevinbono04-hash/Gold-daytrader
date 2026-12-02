"""Calendrier économique — saisie manuelle `config/calendar_manual.yaml` (phase 1).

Les dates/heures viennent des calendriers officiels (BLS, BEA, Fed) ; le consensus est
facultatif et, s'il est fourni, doit être sourcé et horodaté (`Found`) ou `not_found`.

Look-ahead :
- un événement n'existe qu'à partir de `known_since` (publication du calendrier officiel) ;
- un consensus horodaté après `as_of` est remplacé par `not_found` ;
- AUCUN chiffre publié (« actual ») n'est accepté dans ce fichier.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

import pandas as pd
import yaml
from pydantic import AwareDatetime, Field, model_validator

from ..schemas.common import Found, NotFound, SourcedValue, StrictModel
from ..schemas.config import SourceEntry
from .base import DataAdapter, FetchOutput, register

CALENDAR_COLUMNS = [
    "time",
    "available_at",
    "name",
    "country",
    "tier",
    "reference_period",
    "official_source",
    "consensus",
    "previous",
]


class ManualCalendarEvent(StrictModel):
    name: str = Field(min_length=1)
    country: str = Field(pattern=r"^[A-Z]{2,3}$")
    tier: Literal[1, 2, 3]
    time: AwareDatetime
    reference_period: str | None = Field(default=None, pattern=r"^\d{4}(-(0[1-9]|1[0-2]|Q[1-4]))?$")
    official_source: str = Field(min_length=1, description="URL du calendrier officiel (BLS, BEA, Fed…)")
    known_since: AwareDatetime
    consensus: SourcedValue = Field(default_factory=NotFound)
    previous: SourcedValue = Field(default_factory=NotFound)

    @model_validator(mode="after")
    def _checks(self) -> ManualCalendarEvent:
        if self.known_since > self.time:
            raise ValueError(f"{self.name} : known_since postérieur à l'événement")
        for label, v in (("consensus", self.consensus), ("previous", self.previous)):
            if (
                isinstance(v, Found)
                and v.reference_period
                and self.reference_period
                and label == "consensus"
                and v.reference_period != self.reference_period
            ):
                raise ValueError(
                    f"{self.name} : consensus pour {v.reference_period}, événement pour {self.reference_period}"
                )
        if isinstance(self.consensus, Found) and self.consensus.timestamp > self.time:
            raise ValueError(f"{self.name} : consensus horodaté après la publication")
        return self


class ManualCalendar(StrictModel):
    events: list[ManualCalendarEvent] = Field(default_factory=list)


def load_manual_calendar(path: Path) -> ManualCalendar:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return ManualCalendar.model_validate(raw)


class ManualCalendarAdapter(DataAdapter):
    name = "calendar"

    def __init__(self, path: Path | str) -> None:
        super().__init__(source=f"calendar:{Path(path).name}", provider="manual_yaml")
        self.path = Path(path)

    def _fetch(self, as_of: datetime, start: datetime | None) -> FetchOutput:
        if not self.path.exists():
            empty = pd.DataFrame({c: [] for c in CALENDAR_COLUMNS})
            empty["time"] = pd.to_datetime([], utc=True)
            empty["available_at"] = pd.to_datetime([], utc=True)
            return FetchOutput(empty, "time", (f"calendrier introuvable : {self.path}",), status="not_found")
        cal = load_manual_calendar(self.path)
        rows: list[dict[str, object]] = []
        hidden = 0
        for e in cal.events:
            consensus: SourcedValue = e.consensus
            if isinstance(consensus, Found) and consensus.timestamp > as_of:
                consensus = NotFound(note="consensus saisi après as_of (masqué)")
                hidden += 1
            rows.append(
                {
                    "time": e.time,
                    "available_at": e.known_since,
                    "name": e.name,
                    "country": e.country,
                    "tier": e.tier,
                    "reference_period": e.reference_period,
                    "official_source": e.official_source,
                    "consensus": consensus.model_dump(mode="json"),
                    "previous": (
                        e.previous.model_dump(mode="json")
                        if not (isinstance(e.previous, Found) and e.previous.timestamp > as_of)
                        else NotFound(note="masqué (après as_of)").model_dump(mode="json")
                    ),
                }
            )
        df = pd.DataFrame(rows, columns=CALENDAR_COLUMNS)
        df["time"] = pd.to_datetime(df["time"], utc=True)
        df["available_at"] = pd.to_datetime(df["available_at"], utc=True)
        notes = (f"{hidden} consensus masqué(s) car postérieur(s) à as_of",) if hidden else ()
        return FetchOutput(df.sort_values("time").reset_index(drop=True), ts_column=None, notes=notes)


@register("calendar")
def _factory(entry: SourceEntry, feed: str) -> DataAdapter:
    return ManualCalendarAdapter(path=str(entry.options.get("path", "config/calendar_manual.yaml")))
