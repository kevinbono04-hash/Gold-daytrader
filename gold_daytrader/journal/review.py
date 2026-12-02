"""Plan vs réalité pour une journée. Déterministe : n'utilise que des prix postérieurs à as_of.

Approximation assumée : le déclencheur et la confirmation (textuels) ne sont pas évalués ;
un scénario est « déclenché » dès que le prix touche sa zone (scénario neutre de range : le
bord d'où part la jambe), puis on regarde ce qui est
atteint en premier entre l'invalidation et le 1er objectif (même barre → invalidation).
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd

from ..director.io import Run
from ..schemas.computed import SessionsOutput, VolatilityOutput
from ..schemas.journal import JournalEntry, ScenarioReview
from ..schemas.plan import Plan
from ..schemas.risk_check import RiskCheckReport

NEUTRAL_BAND_ATR = 0.5  # biais neutre « juste » si le mouvement reste < 0,5 ATR journalier


def _scenario(s: object, bars: pd.DataFrame, rc: dict[str, object]) -> ScenarioReview:
    from ..schemas.plan import Scenario

    assert isinstance(s, Scenario)
    lo, hi = s.zone_of_interest
    d = 1 if (s.name == "bullish" or (s.name == "neutral" and s.invalidation < lo)) else -1
    chk = rc.get(s.id)
    verdict = getattr(chk, "verdict", None)
    if verdict == "BLOCK":
        return ScenarioReview(id=s.id, name=s.name, outcome="déjà caduc", risk_verdict=verdict)
    if s.name == "neutral":  # jambe de range : seul le bord d'où part la jambe compte
        touched = bars.loc[bars["low"] <= lo] if d == 1 else bars.loc[bars["high"] >= hi]
    else:
        touched = bars.loc[(bars["low"] <= hi) & (bars["high"] >= lo)]
    if touched.empty:
        return ScenarioReview(id=s.id, name=s.name, outcome="non déclenché", risk_verdict=verdict)
    t0 = touched["time"].iloc[0]
    after = bars.loc[bars["time"] >= t0]
    rr1 = getattr(chk, "reward_risk", None) if chk is not None else s.reward_risk
    for _, b in after.iterrows():
        hit_inv = b["low"] <= s.invalidation if d == 1 else b["high"] >= s.invalidation
        hit_tgt = b["high"] >= s.targets[0] if d == 1 else b["low"] <= s.targets[0]
        if hit_inv:
            return ScenarioReview(
                id=s.id,
                name=s.name,
                outcome="invalidé",
                touched_at=t0,
                resolved_at=b["time"],
                hypothetical_r=-1.0,
                risk_verdict=verdict,
            )
        if hit_tgt:
            return ScenarioReview(
                id=s.id, name=s.name, outcome="objectif atteint", touched_at=t0, resolved_at=b["time"],
                hypothetical_r=float(rr1) if rr1 is not None else None, risk_verdict=verdict,
            )  # fmt: skip
    return ScenarioReview(id=s.id, name=s.name, outcome="ouvert", touched_at=t0, risk_verdict=verdict)


def review_day(
    run: Run, plan: Plan, bars_after: pd.DataFrame, until: datetime, risk: RiskCheckReport | None
) -> JournalEntry:
    """`bars_after` : barres 5m normalisées couvrant (as_of, until]."""
    bars = bars_after.loc[
        (bars_after["time"] >= pd.Timestamp(run.as_of)) & (bars_after["available_at"] <= pd.Timestamp(until))
    ]
    sess = run.computed.get("sessions")
    ref = sess.reference_price if isinstance(sess, SessionsOutput) else None
    vol = run.computed.get("volatility")
    atr1d = next((a.value for a in vol.atr if a.timeframe == "1D"), None) if isinstance(vol, VolatilityOutput) else None
    notes: list[str] = [
        "Déclencheurs et confirmations non évalués : un scénario est compté dès que sa zone est touchée"
    ]
    close = float(bars["close"].iloc[-1]) if len(bars) else None
    move = round(close - ref, 2) if close is not None and ref is not None else None
    rng = round(float(bars["high"].max() - bars["low"].min()), 2) if len(bars) else None
    move_atr = round(move / atr1d, 3) if move is not None and atr1d else None
    outcome, brier = "non évalué", None
    p = plan.confidence_pct / 100
    if move is not None and not plan.abstention.active:
        if plan.bias in ("bullish", "bearish"):
            hit = (move > 0) if plan.bias == "bullish" else (move < 0)
            outcome, brier = ("juste" if hit else "faux"), round((p - (1.0 if hit else 0.0)) ** 2, 4)
        elif plan.bias == "neutral" and move_atr is not None:
            hit = abs(move_atr) < NEUTRAL_BAND_ATR
            outcome, brier = ("juste" if hit else "faux"), round((p - (1.0 if hit else 0.0)) ** 2, 4)
    if not len(bars):
        notes.append("aucune barre après as_of : journée non évaluable")
    rc = {c.scenario_id: c for c in risk.scenarios} if risk else {}
    return JournalEntry(
        as_of=run.as_of,
        evaluated_until=until,
        bias=plan.bias,
        confidence_pct=plan.confidence_pct,
        abstention=plan.abstention.active,
        reference_price=ref,
        close_at_end=close,
        move=move,
        move_atr_1d=move_atr,
        range_after=rng,
        range_after_atr_1d=round(rng / atr1d, 3) if rng is not None and atr1d else None,
        bias_outcome=outcome,  # type: ignore[arg-type]
        brier=brier,
        scenarios=[_scenario(s, bars, rc) for s in plan.scenarios] if len(bars) else [],  # type: ignore[arg-type]
        notes=notes,
    )
