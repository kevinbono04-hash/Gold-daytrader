"""Contrats des sorties du compute engine : runs/<date>/computed/<module>.json.

Chaque module publie des `levels` identifiés : ce sont les SEULS prix que les agents et le
Director ont le droit de recopier (vérification par `verify_prices_against_levels`).
"""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from .common import SCHEMA_VERSION, Price, SourceRef, StrictModel

Timeframe = Literal["1D", "4H", "1H", "15m", "5m"]
ComputeStatus = Literal["ok", "degraded", "not_available"]
Trend = Literal["bullish", "bearish", "undefined"]
Direction = Literal["bullish", "bearish"]

LevelKind = Literal[
    "swing_high",
    "swing_low",
    "bos",
    "choch",
    "equal_highs",
    "equal_lows",
    "session_high",
    "session_low",
    "prev_day_high",
    "prev_day_low",
    "prev_day_close",
    "prev_week_high",
    "prev_week_low",
    "day_open",
    "week_open",
    "poc",
    "vah",
    "val",
    "hvn",
    "lvn",
]


class ComputedLevel(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    price: Price
    kind: LevelKind
    timeframe: Timeframe | None = None
    time: AwareDatetime | None = Field(default=None, description="Instant de formation du niveau (UTC)")
    label: str = Field(min_length=1)
    status: Literal["intact", "pierced", "swept", "broken", "n/a"] = Field(
        default="n/a", description="pierced = dépassé, réintégration encore possible (moins de K barres écoulées)"
    )


class ComputedBase(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    module: str
    run_id: AwareDatetime
    as_of: AwareDatetime
    status: ComputeStatus
    inputs: list[SourceRef] = Field(default_factory=list)
    method_notes: list[str] = Field(default_factory=list, description="Méthode, paramètres, limites (ex. proxy)")
    levels: list[ComputedLevel] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_level_ids(self) -> ComputedBase:
        ids = [lv.id for lv in self.levels]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{self.module} : identifiants de niveaux dupliqués")
        for lv in self.levels:
            if lv.time is not None and lv.time > self.as_of:
                raise ValueError(f"{self.module} : niveau {lv.id} postérieur à as_of (look-ahead)")
        return self


# --- structure ------------------------------------------------------------------------------


class Swing(StrictModel):
    kind: Literal["high", "low"]
    price: Price
    time: AwareDatetime
    confirmed_at: AwareDatetime


class StructureEvent(StrictModel):
    type: Literal["bos", "choch"]
    direction: Direction
    level: Price
    swing_time: AwareDatetime
    break_time: AwareDatetime
    close: Price


class TimeframeStructure(StrictModel):
    timeframe: Timeframe
    bars: int = Field(ge=0)
    trend: Trend
    last_swing_high: Swing | None = None
    last_swing_low: Swing | None = None
    recent_swings: list[Swing] = Field(default_factory=list)
    recent_events: list[StructureEvent] = Field(default_factory=list)


class StructureOutput(ComputedBase):
    module: Literal["structure"] = "structure"
    timeframes: list[TimeframeStructure] = Field(default_factory=list)
    trend_conflicts: list[str] = Field(
        default_factory=list, description="Paires de TF en désaccord (constat, pas d'avis)"
    )


# --- liquidité ------------------------------------------------------------------------------


class LiquidityPool(StrictModel):
    id: str
    side: Literal["buy_side", "sell_side"] = Field(
        description="buy_side = au-dessus des sommets ; sell_side = sous les creux"
    )
    price: Price
    timeframe: Timeframe | None
    source: str = Field(description="equal_highs, prev_day_high, asia_high…")
    touches: int = Field(ge=1)
    scope: Literal["internal", "external"]
    status: Literal["intact", "pierced", "swept", "broken"]
    formed_at: AwareDatetime | None = None


class SweepEvent(StrictModel):
    pool_id: str
    side: Literal["buy_side", "sell_side"]
    level: Price
    extreme: Price
    penetration: float = Field(ge=0)
    sweep_time: AwareDatetime
    reclaim_time: AwareDatetime
    timeframe: Timeframe


class LiquidityOutput(ComputedBase):
    module: Literal["liquidity"] = "liquidity"
    pools: list[LiquidityPool] = Field(default_factory=list)
    sweeps: list[SweepEvent] = Field(default_factory=list)


# --- profil (TPO ou volume) -----------------------------------------------------------------


class Profile(StrictModel):
    name: str
    method: Literal["tpo", "volume"]
    start: AwareDatetime
    end: AwareDatetime
    complete: bool
    bin_size: float = Field(gt=0)
    poc: Price
    vah: Price
    val: Price
    value_area_pct: float = Field(gt=0, le=100)
    hvn: list[Price] = Field(default_factory=list)
    lvn: list[Price] = Field(default_factory=list)

    @model_validator(mode="after")
    def _order(self) -> Profile:
        if not (self.val <= self.poc <= self.vah):
            raise ValueError(f"profil {self.name} : VAL <= POC <= VAH non respecté")
        return self


class ProfileOutput(ComputedBase):
    module: Literal["volume_profile"] = "volume_profile"
    profiles: list[Profile] = Field(default_factory=list)


# --- order flow (proxy) ---------------------------------------------------------------------


class Divergence(StrictModel):
    type: Literal["bearish", "bullish"]
    price_points: tuple[Price, Price]
    cvd_points: tuple[float, float]
    times: tuple[AwareDatetime, AwareDatetime]


class OrderflowOutput(ComputedBase):
    module: Literal["orderflow"] = "orderflow"
    proxy: Literal[True] = True
    method: str = ""
    cvd_last: float | None = None
    cvd_change_session: float | None = None
    divergences: list[Divergence] = Field(default_factory=list)
    needed_for_confirmation: list[str] = Field(default_factory=list)


# --- volatilité -----------------------------------------------------------------------------


class AtrValue(StrictModel):
    timeframe: Timeframe
    period: int = Field(ge=1)
    value: float = Field(gt=0)


class SessionRangeStats(StrictModel):
    session: str
    days: int = Field(ge=0)
    mean_range: float | None = None
    median_range: float | None = None
    last_range: float | None = None


class VolatilityOutput(ComputedBase):
    module: Literal["volatility"] = "volatility"
    atr: list[AtrValue] = Field(default_factory=list)
    adr_20: float | None = None
    today_range: float | None = None
    session_ranges: list[SessionRangeStats] = Field(default_factory=list)


# --- sessions -------------------------------------------------------------------------------


class SessionWindow(StrictModel):
    name: str
    start: AwareDatetime
    end: AwareDatetime
    start_paris: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_paris: str = Field(pattern=r"^\d{2}:\d{2}$")
    state: Literal["done", "in_progress", "upcoming"]
    high: Price | None = None
    low: Price | None = None


class SessionsOutput(ComputedBase):
    module: Literal["sessions"] = "sessions"
    trading_day: str
    windows: list[SessionWindow] = Field(default_factory=list)
    lbma_fixings_paris: dict[str, str] = Field(default_factory=dict)
    dst_mismatch_us_eu: bool
    reference_price: Price | None = Field(default=None, description="Dernière clôture 5m complète à as_of")
    reference_time: AwareDatetime | None = None


# --- corrélations ---------------------------------------------------------------------------


class Correlation(StrictModel):
    pair: str
    window_days: int = Field(ge=2)
    n: int = Field(ge=0)
    pearson: float | None = Field(default=None, ge=-1, le=1)
    expected_sign: Literal["negative", "positive"]
    flag: Literal["as_expected", "weak", "inverted", "insufficient_data"]


class CorrelationOutput(ComputedBase):
    module: Literal["correlations"] = "correlations"
    correlations: list[Correlation] = Field(default_factory=list)


# --- séries journalières (taux, GVZ) -----------------------------------------------------


class SeriesStat(StrictModel):
    series: str
    last_value: float = Field(description="Dernière valeur dans l'unité de la série (taux en %, GVZ en points)")
    last_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    change_unit: Literal["pb", "points"] = Field(description="Unité des VARIATIONS (pb = points de base)")
    change: dict[str, float | None] = Field(description="Variation sur 1, 5, 20 observations")
    observations: int = Field(ge=1)


class RatesOutput(ComputedBase):
    module: Literal["rates"] = "rates"
    series: list[SeriesStat] = Field(default_factory=list)


# --- calendrier (heures officielles + blackout calculé depuis risk.yaml) ----------------------


class CalendarEventOut(StrictModel):
    name: str
    country: str
    tier: Literal[1, 2, 3]
    time_utc: AwareDatetime
    time_paris: str = Field(pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
    reference_period: str | None = None
    official_source: str
    blackout_start: AwareDatetime | None = None
    blackout_end: AwareDatetime | None = None
    consensus: dict[str, object]
    previous: dict[str, object]


class CalendarOutput(ComputedBase):
    module: Literal["calendar"] = "calendar"
    horizon_hours: int = Field(ge=1)
    events: list[CalendarEventOut] = Field(default_factory=list)


COMPUTED_MODELS: dict[str, type[ComputedBase]] = {
    "structure": StructureOutput,
    "liquidity": LiquidityOutput,
    "volume_profile": ProfileOutput,
    "orderflow": OrderflowOutput,
    "volatility": VolatilityOutput,
    "sessions": SessionsOutput,
    "correlations": CorrelationOutput,
    "rates": RatesOutput,
    "calendar": CalendarOutput,
}
