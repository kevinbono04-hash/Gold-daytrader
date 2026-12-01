"""Enveloppe commune à tous les agents : runs/<date>/agents/<agent>.json."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from .common import (
    SCHEMA_VERSION,
    AgentName,
    DataQualityBlock,
    Evidence,
    FindingId,
    FindingType,
    Price,
    RunStatus,
    SourcedValue,
    Strength,
    StrictModel,
    XauImplication,
    count_sentences,
)


class Finding(StrictModel):
    id: FindingId
    statement: str = Field(min_length=1)
    type: FindingType
    xau_implication: XauImplication
    strength: Strength
    evidence: list[Evidence] = Field(default_factory=list)
    depends_on_data: list[str] = Field(
        default_factory=list,
        description="Flux de données sous-jacents ; sert au Director à repérer les preuves non indépendantes.",
    )

    @model_validator(mode="after")
    def _facts_need_evidence(self) -> Finding:
        if self.type in ("fact", "expectation") and not self.evidence:
            raise ValueError(f"{self.id}: un '{self.type}' doit citer au moins une preuve")
        if self.evidence and not self.depends_on_data:
            raise ValueError(f"{self.id}: depends_on_data est requis dès qu'une preuve est citée")
        return self


class EventScenarios(StrictModel):
    above: str = Field(min_length=1, description="Chiffre au-dessus du consensus")
    inline: str = Field(min_length=1)
    below: str = Field(min_length=1)


class TimeWindow(StrictModel):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def _ordered(self) -> TimeWindow:
        if self.end <= self.start:
            raise ValueError("la fin de fenêtre doit être postérieure au début")
        return self


class MarketProbability(StrictModel):
    """Probabilité implicite issue d'une donnée de marché citée (ex. FedWatch). Jamais estimée."""

    outcome: str = Field(min_length=1)
    probability_pct: float = Field(ge=0, le=100)
    source: str = Field(min_length=1)
    timestamp: AwareDatetime
    url: str | None = None


class MacroEvent(StrictModel):
    time_paris: AwareDatetime
    name: str = Field(min_length=1)
    tier: Literal[1, 2, 3]
    consensus: SourcedValue
    previous: SourcedValue
    revision: SourcedValue
    scenarios: EventScenarios
    xau_volatility_risk: Literal["low", "medium", "high"]
    blackout: TimeWindow
    market_probabilities: list[MarketProbability] = Field(default_factory=list)

    @model_validator(mode="after")
    def _blackout_covers_event(self) -> MacroEvent:
        if not (self.blackout.start <= self.time_paris <= self.blackout.end):
            raise ValueError(f"{self.name}: la fenêtre de blackout doit contenir l'heure de l'événement")
        return self


class LevelRef(StrictModel):
    """Niveau cité par un agent : recopié depuis computed/*.json, jamais calculé par le LLM."""

    label: str = Field(min_length=1)
    price: Price
    timeframe: Literal["1D", "4H", "1H", "15m", "5m"] | None = None
    source_ref: str = Field(min_length=1, description="Ex. 'computed/liquidity.json#eqh_15m_1'")


class Challenge(StrictModel):
    target_agent: AgentName
    finding_id: FindingId
    argument: str = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1, description="Aucune objection sans preuve")


class AgentReport(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    agent: AgentName
    run_id: AwareDatetime
    as_of: AwareDatetime
    status: RunStatus
    data_quality: DataQualityBlock
    findings: list[Finding] = Field(default_factory=list)
    events: list[MacroEvent] = Field(default_factory=list)
    levels: list[LevelRef] = Field(default_factory=list)
    invalidations: list[str] = Field(default_factory=list)
    challenges: list[Challenge] = Field(default_factory=list)
    summary: Annotated[str, Field(min_length=1, max_length=800)]

    @field_validator("summary")
    @classmethod
    def _max_three_sentences(cls, v: str) -> str:
        if count_sentences(v) > 3:
            raise ValueError("summary : 3 phrases maximum")
        return v

    @model_validator(mode="after")
    def _consistency(self) -> AgentReport:
        ids = [f.id for f in self.findings]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"identifiants de findings dupliqués : {sorted(dupes)}")
        for f in self.findings:
            for e in f.evidence:
                if e.timestamp > self.as_of:
                    raise ValueError(f"{f.id}: preuve postérieure à as_of (look-ahead)")
        for s in self.data_quality.sources:
            if s.timestamp is not None and s.timestamp > self.as_of:
                raise ValueError(f"source {s.name} postérieure à as_of (look-ahead)")
        if self.status == "failed" and self.findings:
            raise ValueError("un rapport 'failed' ne doit contenir aucun finding")
        return self
