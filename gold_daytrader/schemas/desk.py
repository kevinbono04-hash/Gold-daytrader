"""Sorties du Trading Desk (v1.2) : étiquettes des scénarios, gel du plan, suivi, décisions manuelles.

Tout est produit par le CODE. Aucun agent n'écrit ces fichiers.
"""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, Field

from .common import Price, StrictModel

TestLabel = Literal["TESTÉ", "NON TESTÉ"]
TrackStatus = Literal["EN ATTENTE", "DÉCLENCHÉ", "OBJECTIF ATTEINT", "INVALIDÉ", "EXPIRÉ"]


class SetupEvidence(StrictModel):
    """Résultat historique d'un setup du catalogue, toujours avec sa période et ses limites."""

    setup_id: str
    catalog_status: str = Field(description="validated / exploratory / quarantined (config/setups_catalog.yaml)")
    period: str = Field(description="Période de mesure, ex. 'test 2026-03-01 → 2026-12-01'")
    n_trades: int | None
    r_mean: float | None = Field(description="R moyen après coûts")
    r_mean_ci95: list[float] | None
    win_rate: float | None
    profit_factor: float | None
    source: str = Field(description="Fichier et clé d'origine")
    limits: list[str] = Field(min_length=1)


class ScenarioLabel(StrictModel):
    scenario_id: str
    kind: Literal["libre", "catalogue"]
    label: TestLabel
    explanation: str = Field(min_length=1)
    evidence: SetupEvidence | None = None


class ScenarioLabels(StrictModel):
    run_id: AwareDatetime
    generated_at: AwareDatetime
    labels: list[ScenarioLabel]


class FreezeRecord(StrictModel):
    """Empreinte d'une version de plan. Le plan du matin est la version 1 ; une mise à jour intraday
    crée une nouvelle version, elle ne remplace jamais la précédente."""

    file: str
    version: int = Field(ge=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    frozen_at: AwareDatetime
    reason: str = Field(min_length=1)


class FreezeLog(StrictModel):
    run_id: AwareDatetime
    versions: list[FreezeRecord] = Field(min_length=1)


TrackEventKind = Literal[
    "zone_atteinte",
    "declenche",
    "confirme",
    "invalide_avant_declenchement",
    "stop_touche",
    "objectif_atteint",
    "expire",
]


class TrackEvent(StrictModel):
    time: AwareDatetime = Field(description="Heure de clôture de la bougie qui constate l'événement (UTC)")
    kind: TrackEventKind
    price: Price | None = None
    detail: str = ""


class ScenarioTrack(StrictModel):
    scenario_id: str
    label: TestLabel
    status: TrackStatus
    confirmation: Literal["observée", "non observée", "non codée"]
    events: list[TrackEvent] = Field(default_factory=list)


class LevelEvent(StrictModel):
    time: AwareDatetime
    kind: Literal["approche", "touche"]
    level_label: str
    level_price: Price
    importance: str
    distance_usd: float | None = None


class TrackingReport(StrictModel):
    run_id: AwareDatetime
    plan_file: str
    plan_sha256: str
    data_until: AwareDatetime | None = Field(description="Clôture de la dernière bougie 5m lue (aucune donnée après)")
    final: bool
    scenarios: list[ScenarioTrack]
    levels: list[LevelEvent] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ManualDecision(StrictModel):
    """Décision prise par l'utilisateur, enregistrée telle qu'il la décrit (aucune exécution)."""

    recorded_at: AwareDatetime
    text: str = Field(min_length=1)
    scenario_id: str | None = None
