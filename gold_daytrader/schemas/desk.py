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


class SignalTarget(StrictModel):
    price: Price
    reward_risk: float | None = Field(description="R:R calculé par le Risk Manager (None si non calculé)")


class SignalCard(StrictModel):
    """Fiche signal d'un scénario : conditions explicites, toutes recopiées ou calculées par le code."""

    scenario_id: str
    side: Literal["BUY", "SELL", "RANGE"]
    label: TestLabel
    entry_now: str = Field(default="AUCUNE ENTRÉE", description="Mode d'entrée possible maintenant (cycle de vie v1.3)")
    early_entry: str | None = Field(default=None, description="Entrée ANTICIPÉE / AGRESSIVE en clair, si prévue")
    expiry: str = Field(default="fin de séance", description="Condition d'expiration")
    after_tp1: str = ""
    status: str = Field(description="Statut du suivi au moment du rapport, ou 'non suivi'")
    status_at: AwareDatetime | None = Field(description="Clôture de la dernière bougie lue par le suivi")
    active_from: AwareDatetime | None
    active_until: AwareDatetime | None
    entry_condition: str = Field(description="Condition d'entrée en clair, générée depuis trigger_rule")
    check_times: str = Field(description="Quand vérifier la clôture (minutes de l'heure, heure de Paris)")
    trigger_level: Price
    entry_reference: float | None = Field(description="Entrée de référence du Risk Manager (glissement inclus)")
    confirmation: str
    invalidation: Price
    invalidation_rule: str
    stop_distance_usd: float | None
    stop_atr_15m: float | None
    targets: list[SignalTarget]
    risk_verdict: str | None
    risk_notes: list[str] = Field(default_factory=list)
    do_not_enter: list[str] = Field(default_factory=list)
    management: str
    basis: str = Field(description="Données sur lesquelles repose la fiche (prix de référence, heure, source)")


class SignalCards(StrictModel):
    run_id: AwareDatetime
    plan_file: str
    generated_at: AwareDatetime
    cards: list[SignalCard]
    disclaimer: str


# --- v1.3 : cycle de vie (addendum GOLD DESK v1.1)

LifeStatus = Literal[
    "BROUILLON", "EN ATTENTE", "ZONE ATTEINTE", "DÉCLENCHEUR OBSERVÉ", "CONFIRMÉ",
    "TP1 ATTEINT", "TP2 ATTEINT", "TP3 ATTEINT", "INVALIDÉ", "STOP ATTEINT", "EXPIRÉ",
]  # fmt: skip
LifeEventKind = Literal[
    "zone_atteinte", "entree_anticipee_possible", "declencheur_observe", "confirmation",
    "entree_confirmee", "entree_confirmee_non_exploitable", "invalide", "tp1", "tp2", "tp3",
    "stop_atteint", "expire",
]  # fmt: skip
EntryMode = Literal["ANTICIPÉE", "CONFIRMÉE"]


class LifeEvent(StrictModel):
    time: AwareDatetime = Field(description="Clôture (UTC) de la bougie 5m qui constate l'événement")
    kind: LifeEventKind
    price: Price | None = None
    detail: str = ""


class TheoreticalTrade(StrictModel):
    """Trade théorique du scénario (jamais une position réelle). Entrée ANTICIPÉE ou CONFIRMÉE."""

    mode: EntryMode
    entry_time: AwareDatetime
    entry_price: Price
    stop: Price
    targets_hit: list[int] = Field(default_factory=list, description="Indices TP atteints (1 = TP1)")
    stop_hit_at: AwareDatetime | None = None
    closed: bool = False


class ScenarioLifecycle(StrictModel):
    scenario_id: str
    side: Literal["BUY", "SELL", "RANGE"]
    status: LifeStatus
    events: list[LifeEvent] = Field(default_factory=list)
    trades: list[TheoreticalTrade] = Field(default_factory=list)
    entry_now: str = Field(description="AUCUNE ENTRÉE / ENTRÉE ANTICIPÉE POSSIBLE / ENTRÉE CONFIRMÉE / …")


class LifecycleReport(StrictModel):
    run_id: AwareDatetime
    plan_file: str
    plan_sha256: str
    data_until: AwareDatetime | None
    final: bool
    scenarios: list[ScenarioLifecycle]
    rules: list[str] = Field(description="Règles de transition et de priorité appliquées (documentation)")


class ManualPosition(StrictModel):
    """Position réellement exécutée par l'utilisateur. N'influence jamais le scénario théorique."""

    recorded_at: AwareDatetime
    scenario_id: str | None
    side: Literal["BUY", "SELL"]
    entry_price: Price
    entry_time: AwareDatetime
    size_lots: float | None = Field(default=None, gt=0)
    stop: Price | None = None
    targets: list[Price] = Field(default_factory=list)
    exit_price: Price | None = None
    exit_time: AwareDatetime | None = None
    comment: str = ""


class PositionReview(StrictModel):
    """Classement de l'entrée réelle par le code, par rapport au cycle de vie du scénario."""

    entry_type: Literal[
        "ANTICIPÉE (prévue au plan)", "ANTICIPÉE (hors plan)", "SUR DÉCLENCHEUR (non confirmée)", "CONFIRMÉE",
        "TARDIVE (TP1 déjà atteint)", "APRÈS INVALIDATION", "HORS SCÉNARIO",
    ]  # fmt: skip
    explanation: str
