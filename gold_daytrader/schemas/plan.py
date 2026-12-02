"""plan.json produit par le Trading Director."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from .common import HHMM, SCHEMA_VERSION, FindingId, Price, StrictModel

Bias = Literal["bullish", "bearish", "neutral", "undecided"]
ScenarioDirection = Literal["bullish", "bearish", "neutral"]
PriceZone = tuple[Price, Price]


def _check_zone(zone: PriceZone, what: str) -> None:
    if zone[0] > zone[1]:
        raise ValueError(f"{what}: borne basse > borne haute ({zone[0]} > {zone[1]})")


class Scenario(StrictModel):
    id: Annotated[str, Field(pattern=r"^S\d+$")]
    name: ScenarioDirection
    zone_of_interest: PriceZone
    trigger: str = Field(min_length=1, description="Condition de déclenchement explicite")
    confirmation: str = Field(
        min_length=1, description="Confirmation explicite : un niveau seul n'est jamais un signal"
    )
    invalidation: Price
    targets: list[Price] = Field(min_length=1)
    reward_risk: float | None = Field(
        default=None, ge=0, description="Rempli par le Risk Manager (script), jamais par le LLM"
    )
    risk_check_ref: str | None = Field(default=None, pattern=r"^risk_check\.json#S\d+$")

    @model_validator(mode="after")
    def _geometry(self) -> Scenario:
        _check_zone(self.zone_of_interest, f"{self.id}.zone_of_interest")
        low, high = self.zone_of_interest
        if self.name == "bullish":
            if self.invalidation >= low:
                raise ValueError(f"{self.id}: invalidation haussière doit être sous la zone")
            if any(t <= high for t in self.targets):
                raise ValueError(f"{self.id}: objectifs haussiers doivent être au-dessus de la zone")
        elif self.name == "bearish":
            if self.invalidation <= high:
                raise ValueError(f"{self.id}: invalidation baissière doit être au-dessus de la zone")
            if any(t >= low for t in self.targets):
                raise ValueError(f"{self.id}: objectifs baissiers doivent être sous la zone")
        return self


class ScalpingZone(StrictModel):
    zone: PriceZone
    required_confirmation: str = Field(min_length=1)
    valid_window_paris: tuple[HHMM, HHMM]

    @model_validator(mode="after")
    def _valid(self) -> ScalpingZone:
        _check_zone(self.zone, "scalping zone")
        if self.valid_window_paris[0] >= self.valid_window_paris[1]:
            raise ValueError("valid_window_paris : début >= fin")
        return self


class Abstention(StrictModel):
    active: bool
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _reasons(self) -> Abstention:
        if self.active and not self.reasons:
            raise ValueError("une abstention doit être motivée")
        return self


class CatalogScenario(StrictModel):
    """Scénario v1.1 : un setup du catalogue + une direction. Les prix (déclencheur, stop, objectifs)
    sont déterminés par le CODE au moment où les conditions sont observées, jamais par le LLM."""

    id: Annotated[str, Field(pattern=r"^S\d+$")]
    setup_id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    direction: Literal["long", "short"]
    note: str = ""


class StatisticalProbability(StrictModel):
    """Probabilité calculée par le code (taux historique), jamais saisie par un agent."""

    value_pct: float = Field(ge=0, le=100)
    source: str = Field(min_length=1, description="Ex. 'regle_A:entrainement', 'backtest:va_rejection'")
    sample_n: int = Field(ge=0)


class Plan(StrictModel):
    schema_version: Literal["1.0", "1.1"] = SCHEMA_VERSION
    run_id: AwareDatetime
    as_of: AwareDatetime
    bias: Bias
    confidence_pct: int = Field(ge=0, le=100)
    confidence_rationale: str = Field(min_length=1)
    evidence_for: list[FindingId] = Field(default_factory=list)
    evidence_against: list[FindingId] = Field(default_factory=list)
    unresolved_conflicts: list[str] = Field(default_factory=list)
    scenarios: list[Scenario] = Field(default_factory=list)
    scalping_zones: list[ScalpingZone] = Field(default_factory=list)
    abstention: Abstention
    abstain_when: list[str] = Field(default_factory=list)
    plan_invalidated_if: list[str] = Field(default_factory=list)
    # --- v1.1 (Phase 5b) : biais, confiance, probabilité statistique et décision séparés
    decision: Literal["bullish", "bearish", "neutral", "no_trade"] | None = None
    statistical_probability: StatisticalProbability | None = None
    catalog_scenarios: list[CatalogScenario] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistency(self) -> Plan:
        if self.schema_version == "1.1":
            return self._check_v11()
        ids = [s.id for s in self.scenarios]
        if len(ids) != len(set(ids)):
            raise ValueError("identifiants de scénarios dupliqués")
        overlap = set(self.evidence_for) & set(self.evidence_against)
        if overlap:
            raise ValueError(f"preuves à la fois pour et contre : {sorted(overlap)}")
        if not self.abstention.active and not self.scenarios:
            raise ValueError("sans scénario, le plan doit être une abstention")
        if (
            self.bias == "undecided"
            and not self.abstention.active
            and not any(s.name == "neutral" for s in self.scenarios)
        ):
            raise ValueError("biais 'undecided' sans scénario neutre exploitable → abstention obligatoire")
        return self

    def _check_v11(self) -> Plan:
        """Règles v1.1 : confiance = P(biais juste) ; biais directionnel ⇔ confiance ≥ 50 %."""
        directional = self.bias in ("bullish", "bearish")
        if directional and self.confidence_pct < 50:
            raise ValueError("v1.1 : biais directionnel avec une confiance < 50 % → le biais doit être 'undecided'")
        if self.bias == "neutral":
            raise ValueError("v1.1 : le biais est bullish, bearish ou undecided ; 'neutral' est une décision")
        if self.decision is None:
            raise ValueError("v1.1 : 'decision' est obligatoire")
        if self.scenarios:
            raise ValueError("v1.1 : scénarios libres interdits, utiliser catalog_scenarios")
        if self.decision in ("bullish", "bearish") and self.decision != self.bias:
            raise ValueError("v1.1 : une décision directionnelle doit suivre le biais")
        if self.decision == "no_trade" and self.catalog_scenarios:
            raise ValueError("v1.1 : décision no_trade sans scénario")
        if self.abstention.active and self.decision != "no_trade":
            raise ValueError("v1.1 : abstention active ⇒ décision no_trade")
        wanted = {"bullish": {"long"}, "bearish": {"short"}, "neutral": {"long", "short"}, "no_trade": set()}[
            self.decision
        ]
        for s in self.catalog_scenarios:
            if s.direction not in wanted:
                raise ValueError(f"{s.id} : direction {s.direction} incompatible avec la décision {self.decision}")
        ids = [s.id for s in self.catalog_scenarios]
        if len(ids) != len(set(ids)):
            raise ValueError("identifiants de scénarios dupliqués")
        return self

    @property
    def p_up(self) -> float | None:
        """Probabilité de hausse implicite (None si undecided : la climatologie s'applique)."""
        c = self.confidence_pct / 100
        return c if self.bias == "bullish" else (1 - c) if self.bias == "bearish" else None

    def all_prices(self) -> list[tuple[str, float]]:
        """Tous les prix cités, avec leur emplacement (pour la vérification contre computed/)."""
        out: list[tuple[str, float]] = []
        for s in self.scenarios:
            out += [(f"{s.id}.zone_of_interest[{i}]", p) for i, p in enumerate(s.zone_of_interest)]
            out.append((f"{s.id}.invalidation", s.invalidation))
            out += [(f"{s.id}.targets[{i}]", p) for i, p in enumerate(s.targets)]
        for n, z in enumerate(self.scalping_zones):
            out += [(f"scalping_zones[{n}].zone[{i}]", p) for i, p in enumerate(z.zone)]
        return out


def verify_prices_against_levels(plan: Plan, computed_levels: list[float], tolerance: float) -> list[str]:
    """Renvoie la liste des prix du plan qui ne correspondent à aucun niveau calculé.

    Règle 2 : tout prix du plan est recopié depuis computed/*.json. Liste vide = conforme.
    """
    if tolerance < 0:
        raise ValueError("tolerance doit être >= 0")
    errors: list[str] = []
    for where, price in plan.all_prices():
        if not any(abs(price - lvl) <= tolerance for lvl in computed_levels):
            errors.append(f"{where}={price} ne correspond à aucun niveau calculé (±{tolerance})")
    return errors
