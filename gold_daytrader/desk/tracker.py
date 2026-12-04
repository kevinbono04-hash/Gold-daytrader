"""Suivi des scénarios libres pendant la séance, à partir des seules bougies 5m postérieures à as_of.

Règles (toutes mécaniques, documentées dans le rapport) :
- Déclencheur et confirmation : clôture d'une bougie 5m, 15m ou 1h au-delà du niveau de la règle.
  Les bougies 15m et 1h sont reconstruites depuis le 5m ; une bougie dont la dernière barre 5m
  manque n'est pas comptée.
- Avant déclenchement, l'idée est invalidée par une **clôture 5m** au-delà de l'invalidation.
- Après déclenchement, l'invalidation agit comme un stop : **mèche** au-delà = stop touché.
- Objectifs : mèche qui atteint le prix, après la bougie de déclenchement. Si stop et objectif
  tombent dans la même bougie 5m, le stop est compté en premier (hypothèse prudente).
- Fenêtre d'activité du scénario : avant `active_from`, ni déclenchement ni invalidation ;
  après `active_until` sans déclenchement, le scénario est EXPIRÉ.
- Aucune barre dont la clôture est postérieure à `until` n'est lue (pas de look-ahead).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

import pandas as pd

from ..schemas.desk import LevelEvent, ScenarioTrack, TrackEvent, TrackingReport, TrackStatus
from ..schemas.plan import Plan, Scenario, TriggerRule

ALERT_ATR = 0.5  # « approche » d'un niveau : à moins de 0,5 ATR 15m
TF = {"5m": timedelta(minutes=5), "15m": timedelta(minutes=15), "1h": timedelta(hours=1)}
STEP = TF["5m"]


def candle_closes(bars: pd.DataFrame) -> list[tuple[datetime, float, float, float, dict[str, float]]]:
    """Pour chaque barre 5m : (clôture, high, low, close, {tf: close des bougies tf qui se ferment ici})."""
    out = []
    times = pd.to_datetime(bars["time"], utc=True).tolist()
    highs, lows, cls = (bars[c].astype(float).tolist() for c in ("high", "low", "close"))
    for t0, high, low, close in zip(times, highs, lows, cls, strict=True):
        end = t0.to_pydatetime() + STEP
        closes = {"5m": close}
        for tf in ("15m", "1h"):
            if (end - end.replace(minute=0, second=0, microsecond=0)) % TF[tf] == timedelta(0):
                closes[tf] = close
        out.append((end, high, low, close, closes))
    return out


def _rule_met(rule: TriggerRule, closes: dict[str, float]) -> float | None:
    c = closes.get(rule.timeframe)
    if c is None:
        return None
    ok = c > rule.level if rule.kind == "close_above" else c < rule.level
    return c if ok else None


@dataclass
class _State:
    status: TrackStatus = "EN ATTENTE"
    events: list[TrackEvent] = field(default_factory=list)
    entry: float | None = None
    confirmed: bool = False
    hit: set[int] = field(default_factory=set)
    zone_seen: bool = False
    done: bool = False


def _bounds(s: Scenario) -> tuple[float, float]:
    if s.name == "neutral" and s.invalidation_other_side is not None:
        lo, hi = sorted((s.invalidation, s.invalidation_other_side))
        return lo, hi
    return (s.invalidation, float("inf")) if s.name == "bullish" else (float("-inf"), s.invalidation)


def track_scenario(s: Scenario, candles: list[tuple[datetime, float, float, float, dict[str, float]]]) -> _State:
    st = _State()
    lo_inv, hi_inv = _bounds(s)
    zlo, zhi = s.zone_of_interest
    assert s.trigger_rule is not None
    for end, high, low, close, closes in candles:
        if st.done:
            break
        if not st.zone_seen and low <= zhi and high >= zlo:
            st.zone_seen = True
            st.events.append(TrackEvent(time=end, kind="zone_atteinte", price=close))
        if st.entry is None:
            if s.active_from is not None and end <= s.active_from:
                continue
            if s.active_until is not None and end > s.active_until:
                st.status, st.done = "EXPIRÉ", True
                st.events.append(TrackEvent(time=s.active_until, kind="expire", detail="fin de la fenêtre d'activité"))
                continue
            if close < lo_inv or close > hi_inv:
                st.status, st.done = "INVALIDÉ", True
                st.events.append(
                    TrackEvent(time=end, kind="invalide_avant_declenchement", price=close, detail="clôture 5m")
                )
                continue
            px = _rule_met(s.trigger_rule, closes)
            if px is not None:
                st.entry, st.status = px, "DÉCLENCHÉ"
                st.events.append(
                    TrackEvent(time=end, kind="declenche", price=px, detail=f"clôture {s.trigger_rule.timeframe}")
                )
            continue
        # après déclenchement
        if low <= lo_inv or high >= hi_inv:
            stop = lo_inv if low <= lo_inv else hi_inv
            st.events.append(TrackEvent(time=end, kind="stop_touche", price=stop))
            if st.status != "OBJECTIF ATTEINT":
                st.status = "INVALIDÉ"
            st.done = True
            continue
        if s.confirmation_rule is not None and not st.confirmed:
            px = _rule_met(s.confirmation_rule, closes)
            if px is not None:
                st.confirmed = True
                st.events.append(TrackEvent(time=end, kind="confirme", price=px))
        for i, t in enumerate(s.targets):
            if i in st.hit:
                continue
            if (t > st.entry and high >= t) or (t <= st.entry and low <= t):
                st.hit.add(i)
                st.status = "OBJECTIF ATTEINT"
                st.events.append(TrackEvent(time=end, kind="objectif_atteint", price=t, detail=f"T{i + 1}"))
        if len(st.hit) == len(s.targets):
            st.done = True
    return st


def track_levels(
    plan: Plan, candles: list[tuple[datetime, float, float, float, dict[str, float]]], atr15: float | None
) -> list[LevelEvent]:
    out: list[LevelEvent] = []
    for k in plan.key_levels:
        if k.importance == "faible":
            continue
        near = touched = False
        for end, high, low, _close, _ in candles:
            if not touched and low <= k.price <= high:
                touched = True
                out.append(
                    LevelEvent(
                        time=end, kind="touche", level_label=k.label, level_price=k.price, importance=k.importance
                    )
                )
                break
            dist = min(abs(high - k.price), abs(low - k.price))
            if not near and atr15 and dist <= ALERT_ATR * atr15:
                near = True
                out.append(
                    LevelEvent(time=end, kind="approche", level_label=k.label, level_price=k.price,
                               importance=k.importance, distance_usd=round(dist, 2))
                )  # fmt: skip
    return sorted(out, key=lambda e: e.time)


def track_plan(
    plan: Plan,
    bars: pd.DataFrame,
    until: datetime,
    labels: dict[str, str],
    plan_file: str,
    plan_sha256: str,
    atr15: float | None,
    final: bool,
) -> TrackingReport:
    """`bars` : barres 5m normalisées (colonnes time, open, high, low, close), heure de début en UTC."""
    b = bars.loc[pd.to_datetime(bars["time"], utc=True) >= pd.Timestamp(plan.as_of)].copy()
    b = b.loc[pd.to_datetime(b["time"], utc=True) + STEP <= pd.Timestamp(until)].sort_values("time")
    candles = candle_closes(b)
    data_until = candles[-1][0] if candles else None
    tracks: list[ScenarioTrack] = []
    for s in plan.scenarios:
        if s.trigger_rule is None:
            continue
        st = track_scenario(s, candles)
        if final and st.status == "EN ATTENTE":
            st.status = "EXPIRÉ"
            st.events.append(
                TrackEvent(time=data_until or until, kind="expire", detail="fin de séance sans déclenchement")
            )
        conf: Literal["observée", "non observée", "non codée"] = (
            "non codée" if s.confirmation_rule is None
            else "observée" if st.confirmed
            else "non observée"
        )  # fmt: skip
        tracks.append(
            ScenarioTrack(
                scenario_id=s.id, label=labels.get(s.id, "NON TESTÉ"), status=st.status,  # type: ignore[arg-type]
                confirmation=conf, events=st.events,
            )
        )  # fmt: skip
    notes = []
    if plan.catalog_scenarios:
        notes.append("Scénarios du catalogue : évalués par le moteur de setups au journal du soir.")
    if not candles:
        notes.append("Aucune bougie 5m après as_of : rien à suivre pour l'instant.")
    return TrackingReport(
        run_id=plan.run_id, plan_file=plan_file, plan_sha256=plan_sha256, data_until=data_until, final=final,
        scenarios=tracks, levels=track_levels(plan, candles, atr15), notes=notes,
    )  # fmt: skip
