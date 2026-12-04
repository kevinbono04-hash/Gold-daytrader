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


Timeframe = Literal["5m", "15m", "1h"]


class TriggerRule(StrictModel):
    """Règle vérifiable par le code (v1.2) : clôture d'une bougie au-delà d'un niveau calculé."""

    kind: Literal["close_above", "close_below"]
    level: Price
    timeframe: Timeframe


class EarlyEntry(StrictModel):
    """v1.3 — entrée ANTICIPÉE / AGRESSIVE : prix fixé avant le mouvement, confirmation encore absente."""

    price: Price = Field(
        description="Prix limite : l'entrée est possible si une mèche 5m le touche avant le déclencheur"
    )
    stop: Price = Field(description="Stop propre à l'entrée anticipée")
    condition: str = Field(min_length=1, description="Conditions en clair (contexte requis avant de l'utiliser)")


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
    # --- v1.2 (Trading Desk) : règles suivies par le code, gestion du risque, lien éventuel au labo
    trigger_rule: TriggerRule | None = None
    confirmation_rule: TriggerRule | None = Field(
        default=None, description="Facultatif : sans règle, la confirmation reste à observer manuellement"
    )
    invalidation_other_side: Price | None = Field(
        default=None, description="Scénario neutre (range) : invalidation de l'autre côté de la zone"
    )
    risk_management: str = Field(default="", description="Gestion du risque en clair (ex. stop au point mort après T1)")
    early_entry: EarlyEntry | None = Field(default=None, description="v1.3 : entrée anticipée (facultative)")
    after_tp1: str = Field(default="", description="v1.3 : gestion après TP1 (obligatoire en v1.3)")
    no_entry_if: list[str] = Field(default_factory=list, description="v1.3 : conditions propres où ne pas entrer")
    active_from: AwareDatetime | None = Field(
        default=None, description="Avant cette heure, ni déclenchement ni invalidation (ex. fin du blackout d'une news)"
    )
    active_until: AwareDatetime | None = Field(
        default=None, description="Après cette heure sans déclenchement : EXPIRÉ (ex. fin de la séance US)"
    )
    related_setup: str | None = Field(
        default=None,
        pattern=r"^[a-z][a-z0-9_]*$",
        description="Setup du catalogue qui ressemble au scénario : information seulement, le scénario reste NON TESTÉ",
    )

    @model_validator(mode="after")
    def _geometry(self) -> Scenario:
        _check_zone(self.zone_of_interest, f"{self.id}.zone_of_interest")
        if self.active_from and self.active_until and self.active_from >= self.active_until:
            raise ValueError(f"{self.id}: active_from doit précéder active_until")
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
        elif self.invalidation_other_side is not None:
            lo, hi = sorted((self.invalidation, self.invalidation_other_side))
            if not (lo < low and hi > high):
                raise ValueError(f"{self.id}: un range s'invalide de part et d'autre de la zone")
        return self


def _check_v13(s: Scenario) -> None:
    """Fiche opérationnelle v1.3 : TP1–TP3, expiration, gestion après TP1, entrée anticipée cohérente."""
    if len(s.targets) > 3:
        raise ValueError(f"{s.id} : v1.3 : trois objectifs au plus (TP1, TP2, TP3)")
    if s.active_until is None:
        raise ValueError(f"{s.id} : v1.3 exige active_until (expiration)")
    if not s.after_tp1.strip():
        raise ValueError(f"{s.id} : v1.3 exige after_tp1 (gestion après TP1)")
    e, tr = s.early_entry, s.trigger_rule
    if e is None or tr is None or s.name == "neutral":
        return
    if s.name == "bullish" and not (e.stop < e.price < tr.level):
        raise ValueError(f"{s.id} : entrée anticipée BUY : stop < prix < déclencheur")
    if s.name == "bearish" and not (tr.level < e.price < e.stop):
        raise ValueError(f"{s.id} : entrée anticipée SELL : déclencheur < prix < stop")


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


Importance = Literal["haute", "moyenne", "faible"]


class KeyLevel(StrictModel):
    """Niveau à surveiller (v1.2) : prix recopié de computed/, justification et importance."""

    price: Price
    label: str = Field(min_length=1, description="Ex. 'PDH', 'High Asie', 'EQH 15m'")
    justification: str = Field(min_length=1)
    importance: Importance


class Synthesis(StrictModel):
    """Analyse du jour rédigée par le Director (v1.2) : c'est le cœur du rapport."""

    direction: str = Field(min_length=1, description="Direction de la journée et pourquoi")
    macro: str = Field(min_length=1, description="Contexte macro (Fed, données, consensus trouvé ou not_found)")
    technical: str = Field(min_length=1, description="Lecture multi-unités de temps (1D → 5m)")
    dollar_rates: str = Field(min_length=1, description="Influence du dollar et des taux")
    events: str = Field(min_length=1, description="Événements du jour et risques de surprise")
    intraday: str = Field(min_length=1, description="Plan de séance : zones à surveiller, moments à éviter")


class Disagreement(StrictModel):
    """Désaccord entre agents (v1.2), et comment le Director le tranche (ou non)."""

    topic: str = Field(min_length=1)
    positions: list[str] = Field(min_length=2, description="Une ligne par agent, avec l'identifiant du finding")
    resolution: str = Field(min_length=1, description="Arbitrage du Director, ou 'non tranché'")


class Plan(StrictModel):
    schema_version: Literal["1.0", "1.1", "1.2", "1.3"] = SCHEMA_VERSION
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
    # --- v1.2 (Trading Desk) : analyse complète + scénarios libres suivis par le code
    synthesis: Synthesis | None = None
    key_levels: list[KeyLevel] = Field(default_factory=list)
    agent_disagreements: list[Disagreement] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistency(self) -> Plan:
        if self.schema_version == "1.1":
            return self._check_v11()
        if self.schema_version in ("1.2", "1.3"):
            return self._check_v12()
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

    def _check_v12(self) -> Plan:
        """Règles v1.2 : analyse obligatoire, scénarios libres suivables, catalogue permis."""
        if self.synthesis is None:
            raise ValueError("v1.2 : 'synthesis' (analyse du jour) est obligatoire")
        if not self.key_levels:
            raise ValueError("v1.2 : au moins un niveau clé (key_levels) est obligatoire")
        if self.bias in ("bullish", "bearish") and self.confidence_pct < 50:
            raise ValueError("v1.2 : biais directionnel avec une confiance < 50 % → 'neutral' ou 'undecided'")
        if self.decision is not None:
            raise ValueError("v1.2 : 'decision' est réservé au plan de laboratoire v1.1")
        ids = [s.id for s in self.scenarios] + [c.id for c in self.catalog_scenarios]
        if len(ids) != len(set(ids)):
            raise ValueError("identifiants de scénarios dupliqués (libres et catalogue confondus)")
        overlap = set(self.evidence_for) & set(self.evidence_against)
        if overlap:
            raise ValueError(f"preuves à la fois pour et contre : {sorted(overlap)}")
        if not self.abstention.active and not ids:
            raise ValueError("sans scénario, le plan doit être une abstention")
        for s in self.scenarios:
            if s.trigger_rule is None:
                raise ValueError(f"{s.id} : v1.2 exige trigger_rule (déclencheur suivi par le code)")
            if s.name == "neutral" and s.invalidation_other_side is None:
                raise ValueError(f"{s.id} : un scénario neutre exige invalidation_other_side")
            if self.schema_version == "1.3":
                _check_v13(s)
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
            if s.early_entry is not None:
                out += [
                    (f"{s.id}.early_entry.price", s.early_entry.price),
                    (f"{s.id}.early_entry.stop", s.early_entry.stop),
                ]
            for name in ("trigger_rule", "confirmation_rule"):
                rule = getattr(s, name)
                if rule is not None:
                    out.append((f"{s.id}.{name}.level", rule.level))
            if s.invalidation_other_side is not None:
                out.append((f"{s.id}.invalidation_other_side", s.invalidation_other_side))
        out += [(f"key_levels[{i}].price", k.price) for i, k in enumerate(self.key_levels)]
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
