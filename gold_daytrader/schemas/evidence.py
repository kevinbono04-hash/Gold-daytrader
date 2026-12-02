"""Matrice des preuves (calculée par le code) : runs/<date>/evidence_matrix.json."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, Field

from .common import SCHEMA_VERSION, FindingType, StrictModel, XauImplication


class EvidenceRow(StrictModel):
    finding_id: str
    agent: str
    statement: str
    type: FindingType
    implication: XauImplication
    strength: int = Field(ge=0, le=3)
    sources: list[str]
    newest_evidence: AwareDatetime | None
    age_hours: float | None
    stale: bool
    group: str = Field(description="Groupe d'indépendance : findings partageant une donnée = même groupe")


class IndependenceGroup(StrictModel):
    id: str
    data: list[str]
    findings: list[str]
    implications: list[XauImplication]
    max_strength: int = Field(ge=0, le=3)
    direction: Literal["bullish", "bearish", "neutral", "unclear", "mixed"]


class EvidenceMatrix(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    as_of: AwareDatetime
    rows: list[EvidenceRow]
    groups: list[IndependenceGroup]
    independent_groups_by_direction: dict[str, int]
    disagreements: list[str]
    stale_after_hours: float
