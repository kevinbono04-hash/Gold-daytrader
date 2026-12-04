"""Cycle de vie v1.3 des scénarios (addendum GOLD DESK v1.1). Code pur, aucune IA, aucun ordre.

Lit les bougies 5m postérieures à as_of (et closes avant `until`) et produit des événements horodatés,
append-only : un statut ne recule jamais et n'est jamais réécrit après coup.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from ..schemas.desk import (
    LifecycleReport,
    LifeEvent,
    LifeStatus,
    ManualPosition,
    PositionReview,
    ScenarioLifecycle,
    TheoreticalTrade,
)
from ..schemas.plan import Plan, Scenario
from .tracker import STEP, _bounds, _rule_met, candle_closes

RULES = [
    "R1 Déclencheur et confirmation : CLÔTURE de bougie (5m, 15m ou 1h reconstruites depuis le 5m) ; "
    "une bougie 15m/1h incomplète n'est pas comptée.",
    "R2 Avant le déclencheur : invalidation sur clôture 5m au-delà du niveau (pas de mèche).",
    "R3 Après le déclencheur : stop et TP sur MÈCHE 5m, comptés à partir de la bougie SUIVANTE.",
    "R4 Stop et TP dans la même bougie 5m : le stop est compté en premier (ordre intrabougie inconnu).",
    "R5 Déclencheur et confirmation sur la même clôture (ex. 15m et 1h à l'heure pile) : les deux, "
    "déclencheur d'abord.",
    "R6 Entrée anticipée : mèche 5m qui touche son prix, sur une bougie STRICTEMENT antérieure à celle du "
    "déclencheur ; si son stop est touché dans la même bougie, le stop compte.",
    "R7 Entrée confirmée = clôture de la confirmation (ou du déclencheur s'il n'y a pas de règle de "
    "confirmation) ; si TP1 est déjà atteint avant, elle est NON EXPLOITABLE (mouvement consommé).",
    "R8 Avant active_from : rien n'est évalué. Après active_until sans déclencheur : EXPIRÉ.",
    "R9 Le statut ne recule jamais : une confirmation après TP1 est enregistrée comme événement, le statut "
    "reste TP1 ATTEINT. INVALIDÉ, STOP ATTEINT, EXPIRÉ et TP final sont terminaux.",
]
RANK: dict[LifeStatus, int] = {
    "BROUILLON": 0, "EN ATTENTE": 1, "ZONE ATTEINTE": 2, "DÉCLENCHEUR OBSERVÉ": 3, "CONFIRMÉ": 4,
    "TP1 ATTEINT": 5, "TP2 ATTEINT": 6, "TP3 ATTEINT": 7,
}  # fmt: skip
TERMINAL = {"INVALIDÉ", "STOP ATTEINT", "EXPIRÉ"}
SIDE = {"bullish": "BUY", "bearish": "SELL", "neutral": "RANGE"}


def _hit(price: float, high: float, low: float, ref: float) -> bool:
    return high >= price if price > ref else low <= price


def _advance(trade: TheoreticalTrade, s: Scenario, end: datetime, high: float, low: float) -> None:
    """Stop d'abord (R4), puis objectifs."""
    if trade.closed:
        return
    long = trade.stop < trade.entry_price
    if (low <= trade.stop) if long else (high >= trade.stop):
        trade.stop_hit_at, trade.closed = end, True
        return
    for i, t in enumerate(s.targets, start=1):
        if i not in trade.targets_hit and _hit(t, high, low, trade.entry_price):
            trade.targets_hit.append(i)
    if len(trade.targets_hit) == len(s.targets):
        trade.closed = True


def run_scenario(s: Scenario, candles: list[tuple[datetime, float, float, float, dict[str, float]]], final: bool,
                 until: datetime) -> ScenarioLifecycle:  # fmt: skip
    assert s.trigger_rule is not None
    ev: list[LifeEvent] = []
    status: LifeStatus = "EN ATTENTE"
    lo_inv, hi_inv = _bounds(s)
    zlo, zhi = s.zone_of_interest
    trig_at: datetime | None = None
    trig_px = 0.0
    confirmed = False
    early: TheoreticalTrade | None = None
    conf_trade: TheoreticalTrade | None = None

    def move(new: LifeStatus) -> None:
        nonlocal status
        if status in TERMINAL:
            return
        if new in TERMINAL or RANK[new] > RANK[status]:
            status = new

    for end, high, low, close, closes in candles:
        if status in TERMINAL and (early is None or early.closed) and (conf_trade is None or conf_trade.closed):
            break
        if s.active_from is not None and end <= s.active_from:
            continue
        for tr in (early, conf_trade):  # R3/R4 : trades ouverts sur une bougie précédente
            if tr is not None and tr.entry_time < end:
                _advance(tr, s, end, high, low)
        if trig_at is None:
            if status in TERMINAL:
                continue
            if s.active_until is not None and end > s.active_until:
                ev.append(LifeEvent(time=s.active_until, kind="expire", detail="fin de la fenêtre d'activité"))
                move("EXPIRÉ")
                continue
            if status == "EN ATTENTE" and low <= zhi and high >= zlo:  # zone d'abord (dans la bougie)
                ev.append(LifeEvent(time=end, kind="zone_atteinte", price=close))
                move("ZONE ATTEINTE")
            if close < lo_inv or close > hi_inv:  # R2
                ev.append(LifeEvent(time=end, kind="invalide", price=close, detail="clôture 5m avant déclencheur"))
                move("INVALIDÉ")
                continue
            px = _rule_met(s.trigger_rule, closes)
            e = s.early_entry
            if e is not None and early is None and px is None and _hit(e.price, high, low, close):  # R6
                early = TheoreticalTrade(mode="ANTICIPÉE", entry_time=end, entry_price=e.price, stop=e.stop)
                ev.append(LifeEvent(time=end, kind="entree_anticipee_possible", price=e.price, detail=e.condition))
                if (low <= e.stop) if e.stop < e.price else (high >= e.stop):
                    early.stop_hit_at, early.closed = end, True
            if px is not None:
                trig_at, trig_px = end, px
                ev.append(LifeEvent(time=end, kind="declencheur_observe", price=px,
                                    detail=f"clôture {s.trigger_rule.timeframe}"))  # fmt: skip
                move("DÉCLENCHEUR OBSERVÉ")
                if s.confirmation_rule is None:
                    confirmed = True
                    conf_trade = TheoreticalTrade(mode="CONFIRMÉE", entry_time=end, entry_price=px, stop=s.invalidation)
                    ev.append(
                        LifeEvent(time=end, kind="entree_confirmee", price=px, detail="pas de règle de confirmation")
                    )
                    move("CONFIRMÉ")
                else:
                    cx = _rule_met(s.confirmation_rule, closes)  # R5
                    if cx is not None:
                        confirmed = True
                        ev.append(LifeEvent(time=end, kind="confirmation", price=cx))
                        conf_trade = TheoreticalTrade(
                            mode="CONFIRMÉE", entry_time=end, entry_price=cx, stop=s.invalidation
                        )
                        ev.append(LifeEvent(time=end, kind="entree_confirmee", price=cx))
                        move("CONFIRMÉ")
            continue
        # après le déclencheur : niveau du scénario (R3/R4)
        if status not in TERMINAL and status != f"TP{len(s.targets)} ATTEINT":  # TP final : fin du suivi des niveaux
            if low <= lo_inv or high >= hi_inv:
                ev.append(LifeEvent(time=end, kind="stop_atteint", price=lo_inv if low <= lo_inv else hi_inv))
                move("STOP ATTEINT")
            else:
                for i, t in enumerate(s.targets, start=1):
                    kind = f"tp{i}"
                    if not any(x.kind == kind for x in ev) and _hit(t, high, low, trig_px):
                        ev.append(LifeEvent(time=end, kind=kind, price=t))  # type: ignore[arg-type]
                        move(f"TP{i} ATTEINT")  # type: ignore[arg-type]
        if not confirmed and s.confirmation_rule is not None:
            cx = _rule_met(s.confirmation_rule, closes)
            if cx is not None:
                confirmed = True
                ev.append(LifeEvent(time=end, kind="confirmation", price=cx))
                if any(x.kind == "tp1" for x in ev):  # R7
                    ev.append(LifeEvent(time=end, kind="entree_confirmee_non_exploitable", price=cx,
                                        detail="TP1 déjà atteint avant la confirmation"))  # fmt: skip
                elif status not in TERMINAL:
                    conf_trade = TheoreticalTrade(mode="CONFIRMÉE", entry_time=end, entry_price=cx, stop=s.invalidation)
                    ev.append(LifeEvent(time=end, kind="entree_confirmee", price=cx))
                move("CONFIRMÉ")
    if final and trig_at is None and status not in TERMINAL:
        ev.append(LifeEvent(time=candles[-1][0] if candles else until, kind="expire",
                            detail="fin de séance sans déclencheur"))  # fmt: skip
        status = "EXPIRÉ"
    trades = [t for t in (early, conf_trade) if t is not None]
    return ScenarioLifecycle(
        scenario_id=s.id, side=SIDE[s.name], status=status, events=ev, trades=trades,  # type: ignore[arg-type]
        entry_now=_entry_now(status, early, conf_trade, ev),
    )  # fmt: skip


def _entry_now(status: str, early: TheoreticalTrade | None, conf: TheoreticalTrade | None, ev: list[LifeEvent]) -> str:
    if status in TERMINAL or status.startswith("TP"):
        return "AUCUNE ENTRÉE (scénario terminé ou mouvement consommé)"
    if conf is not None and not conf.closed:
        return "ENTRÉE CONFIRMÉE (conditions remplies)"
    if any(e.kind == "entree_confirmee_non_exploitable" for e in ev):
        return "AUCUNE ENTRÉE (TP1 atteint avant la confirmation)"
    if status == "DÉCLENCHEUR OBSERVÉ":
        return "AUCUNE ENTRÉE CONFIRMÉE (déclencheur observé, confirmation attendue)"
    if early is not None and not early.closed:
        return "ENTRÉE ANTICIPÉE POSSIBLE (non confirmée, agressive)"
    return "AUCUNE ENTRÉE"


def run_plan(plan: Plan, bars: pd.DataFrame, until: datetime, plan_file: str, plan_sha256: str,
             final: bool = False) -> LifecycleReport:  # fmt: skip
    b = bars.loc[pd.to_datetime(bars["time"], utc=True) >= pd.Timestamp(plan.as_of)]
    b = b.loc[pd.to_datetime(b["time"], utc=True) + STEP <= pd.Timestamp(until)].sort_values("time")
    candles = candle_closes(b)
    return LifecycleReport(
        run_id=plan.run_id, plan_file=plan_file, plan_sha256=plan_sha256,
        data_until=candles[-1][0] if candles else None, final=final,
        scenarios=[run_scenario(s, candles, final, until) for s in plan.scenarios if s.trigger_rule is not None],
        rules=RULES,
    )  # fmt: skip


def review_position(pos: ManualPosition, life: ScenarioLifecycle | None) -> PositionReview:
    """Classe l'entrée réelle d'après les horodatages ; ne modifie jamais le cycle de vie du scénario."""
    if life is None or pos.scenario_id is None:
        return PositionReview(entry_type="HORS SCÉNARIO", explanation="aucun scénario associé")
    t = pos.entry_time

    def first(kind: str) -> datetime | None:
        return next((e.time for e in life.events if e.kind == kind), None)

    trig, conf, tp1, inv = first("declencheur_observe"), first("entree_confirmee"), first("tp1"), first("invalide")
    early = first("entree_anticipee_possible")
    if inv is not None and t >= inv and (trig is None or inv < trig):
        return PositionReview(entry_type="APRÈS INVALIDATION", explanation=f"scénario invalidé à {inv:%H:%M} UTC")
    if tp1 is not None and t >= tp1:
        return PositionReview(entry_type="TARDIVE (TP1 déjà atteint)", explanation=f"TP1 atteint à {tp1:%H:%M} UTC")
    if trig is None or t < trig:
        if early is not None and t >= early:
            return PositionReview(entry_type="ANTICIPÉE (prévue au plan)", explanation="prix d'entrée anticipée touché")
        return PositionReview(
            entry_type="ANTICIPÉE (hors plan)",
            explanation="entrée avant le déclencheur" + (f" ({trig:%H:%M} UTC)" if trig else " (jamais observé)")
            + ", sans entrée anticipée prévue ou touchée",
        )  # fmt: skip
    if conf is None or t < conf:
        return PositionReview(entry_type="SUR DÉCLENCHEUR (non confirmée)",
                              explanation=f"après le déclencheur ({trig:%H:%M} UTC), avant toute confirmation")  # fmt: skip
    return PositionReview(entry_type="CONFIRMÉE", explanation=f"après la confirmation ({conf:%H:%M} UTC)")
