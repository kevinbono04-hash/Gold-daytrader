"""Types communs à tous les contrats JSON."""

from __future__ import annotations

import re
from typing import Annotated, Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION: Final = "1.0"

RunStatus = Literal["ok", "degraded", "failed"]
SourceStatus = Literal["ok", "stale", "not_found"]
FindingType = Literal["fact", "expectation", "hypothesis"]
XauImplication = Literal["bullish", "bearish", "neutral", "unclear"]
Corroboration = Literal["single_source", "corroborated", "divergent"]

AgentName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")]
FindingId = Annotated[str, Field(pattern=r"^[A-Z]{2,4}-\d{2,}$")]
HHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Strength = Annotated[int, Field(ge=0, le=3, description="0 = nulle, 1 = faible, 2 = moyenne, 3 = forte")]
Price = Annotated[float, Field(gt=0)]


class StrictModel(BaseModel):
    """Base : champs inconnus refusés, valeurs revalidées à l'affectation."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True, str_strip_whitespace=True)


class SourceRef(StrictModel):
    """Une source de données consultée, avec son état."""

    name: str = Field(min_length=1, description="Ex. 'FRED:DFII10', 'broker:XAUUSD:5m'")
    timestamp: AwareDatetime | None = None
    proxy: bool = False
    status: SourceStatus

    @model_validator(mode="after")
    def _timestamp_required_when_found(self) -> SourceRef:
        if self.status != "not_found" and self.timestamp is None:
            raise ValueError("une source 'ok' ou 'stale' doit avoir un horodatage")
        return self


class DataQualityBlock(StrictModel):
    sources: list[SourceRef] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class Evidence(StrictModel):
    """Preuve citée : toujours une source et un horodatage (règle 'pas de chiffre inventé')."""

    source: str = Field(min_length=1)
    value: str | float | None = None
    timestamp: AwareDatetime
    url: str | None = None
    proxy: bool = False


class Found(StrictModel):
    """Valeur trouvée : valeur + source + horodatage obligatoires."""

    status: Literal["found"] = "found"
    value: str | float
    unit: str | None = None
    source: str = Field(min_length=1)
    timestamp: AwareDatetime
    url: str | None = None
    reference_period: str | None = Field(
        default=None,
        pattern=r"^\d{4}(-(0[1-9]|1[0-2]|Q[1-4]))?$",
        description="Période de référence du chiffre (ex. '2026-11') : vérifiée contre l'événement",
    )
    corroboration: Corroboration = Field(
        default="single_source",
        description="'corroborated' = 2 sources indépendantes concordantes ; 'divergent' = sources en désaccord",
    )
    corroborating_sources: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _corroboration_needs_second_source(self) -> Found:
        if self.corroboration != "single_source" and not self.corroborating_sources:
            raise ValueError("corroboration/divergence : citer la seconde source")
        return self


class NotFound(StrictModel):
    """Valeur introuvable : on l'écrit, on ne l'estime jamais."""

    status: Literal["not_found"] = "not_found"
    note: str | None = None


SourcedValue = Annotated[Found | NotFound, Field(discriminator="status")]


_SENTENCE_END = re.compile(r"[.!?…]+(?:\s|$)")


def count_sentences(text: str) -> int:
    """Compte approximatif des phrases (fins de phrase + reliquat éventuel)."""
    text = text.strip()
    if not text:
        return 0
    ends = len(_SENTENCE_END.findall(text))
    trailing = 0 if _SENTENCE_END.search(text[-1] + " ") else 1
    return ends + trailing
