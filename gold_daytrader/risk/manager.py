"""Risk Manager : chiffres et verdicts par scénario.

Conventions (docs/vision.md §5) :
- direction : bullish → long ; bearish → short ; neutral → long si l'invalidation est sous la
  zone, short si elle est au-dessus (jambe de range).
- entrée de référence = bord de zone le MOINS favorable (long : haut de zone ; short : bas de
  zone) ± glissement. Exception : scénario neutre de range → bord d'où part la jambe (long : bas
  de zone ; short : haut de zone) ± glissement.
- risque = |entrée − invalidation| + glissement (sortie) ; R:R_i = gain_i / risque.
- 1 point = tick_size (0,01 $) ; risque par lot = risque $ × taille de contrat.
- BLOCK uniquement : prix déjà au-delà de l'invalidation, ou R:R ≤ 0 (géométrie impossible).
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from ..director.io import Run
from ..schemas.computed import CalendarOutput, SessionsOutput, VolatilityOutput
from ..schemas.config import RiskConfig
from ..schemas.plan import Plan, Scenario
from ..schemas.risk_check import RiskCheckReport, RuleResult, ScenarioRiskCheck, Verdict, worst

PARIS = ZoneInfo("Europe/Paris")


def _atr(run: Run, tf: str) -> float | None:
    vol = run.computed.get("volatility")
    if isinstance(vol, VolatilityOutput):
        return next((a.value for a in vol.atr if a.timeframe == tf), None)
    return None


def reference_price(run: Run) -> float | None:
    s = run.computed.get("sessions")
    return s.reference_price if isinstance(s, SessionsOutput) else None


def direction_of(s: Scenario) -> str | None:
    if s.name == "bullish":
        return "long"
    if s.name == "bearish":
        return "short"
    lo, hi = s.zone_of_interest
    if s.invalidation < lo:
        return "long"
    if s.invalidation > hi:
        return "short"
    return None


def _invalidation_gap(s: Scenario, ref: float) -> float:
    """Distance entre le prix de référence et l'invalidation la plus proche (les deux côtés pour un range)."""
    sides = [s.invalidation] + ([s.invalidation_other_side] if s.invalidation_other_side is not None else [])
    return min(abs(ref - x) for x in sides)


def evaluate_scenario(
    s: Scenario, risk: RiskConfig, ref: float | None, atr15: float | None, atr1h: float | None
) -> ScenarioRiskCheck:
    slip = risk.slippage_assumption_points * risk.contract.tick_size
    rules: list[RuleResult] = []
    d = direction_of(s)
    lo, hi = s.zone_of_interest
    if d is None:
        rules.append(
            RuleResult(
                rule="geometry",
                verdict="BLOCK",
                detail="invalidation à l'intérieur de la zone : direction indéterminable",
            )
        )
        return ScenarioRiskCheck(scenario_id=s.id, verdict="BLOCK", rules=rules)
    if s.name == "neutral":
        entry = lo + slip if d == "long" else hi - slip
    else:
        entry = hi + slip if d == "long" else lo - slip
    stop = abs(entry - s.invalidation) + slip
    gains = [(t - entry) if d == "long" else (entry - t) for t in s.targets]
    rr = [round(g / stop, 2) for g in gains] if stop > 0 else []

    if stop <= 0 or not rr or rr[0] <= 0:
        rules.append(
            RuleResult(
                rule="geometry",
                verdict="BLOCK",
                detail="1er objectif du mauvais côté de l'entrée de référence (R:R ≤ 0)",
            )
        )
    elif rr[0] < risk.min_reward_risk:
        rules.append(
            RuleResult(
                rule="min_reward_risk",
                verdict="WARN",
                detail=f"R:R {rr[0]:.2f} vers le 1er objectif < {risk.min_reward_risk}",
            )
        )
    else:
        rules.append(
            RuleResult(rule="min_reward_risk", verdict="PASS", detail=f"R:R {rr[0]:.2f} ≥ {risk.min_reward_risk}")
        )

    atr_mult = round(stop / atr15, 2) if atr15 else None
    if atr15 and stop < risk.stop_noise_atr_15m * atr15:
        rules.append(
            RuleResult(
                rule="stop_noise",
                verdict="WARN",
                detail=f"stop {stop:.2f} $ < {risk.stop_noise_atr_15m} × ATR 15m ({atr15:.2f}) : dans le bruit",
            )
        )
    elif atr1h and stop > risk.stop_wide_atr_1h * atr1h:
        rules.append(
            RuleResult(
                rule="stop_wide",
                verdict="WARN",
                detail=f"stop {stop:.2f} $ > {risk.stop_wide_atr_1h} × ATR 1H ({atr1h:.2f}) : large",
            )
        )
    elif atr15:
        rules.append(RuleResult(rule="stop_size", verdict="PASS", detail=f"stop {stop:.2f} $ = {atr_mult} × ATR 15m"))

    if ref is not None:
        invalid = ref <= s.invalidation if d == "long" else ref >= s.invalidation
        reached = ref >= s.targets[0] if d == "long" else ref <= s.targets[0]
        if invalid:
            rules.append(
                RuleResult(
                    rule="already_invalidated",
                    verdict="BLOCK",
                    detail=f"prix de référence {ref:.2f} déjà au-delà de l'invalidation {s.invalidation:.2f}",
                )
            )
        elif reached:
            rules.append(
                RuleResult(
                    rule="target_reached",
                    verdict="WARN",
                    detail=f"prix de référence {ref:.2f} déjà au-delà du 1er objectif {s.targets[0]:.2f}",
                )
            )
        elif atr15 and (gap := _invalidation_gap(s, ref)) < risk.min_invalidation_distance_atr_15m * atr15:
            rules.append(
                RuleResult(
                    rule="invalidation_too_close",
                    verdict="BLOCK",
                    detail=f"invalidation à {gap:.2f} $ du prix de référence {ref:.2f} "
                    f"< {risk.min_invalidation_distance_atr_15m} × ATR 15m ({atr15:.2f}) : tombera sur le bruit",
                )
            )
        else:
            rules.append(
                RuleResult(
                    rule="price_position",
                    verdict="PASS",
                    detail=f"prix de référence {ref:.2f} entre invalidation et 1er objectif",
                )
            )

    verdict: Verdict = worst([r.verdict for r in rules])
    return ScenarioRiskCheck(
        scenario_id=s.id,
        verdict=verdict,
        rules=rules,
        direction=d,  # type: ignore[arg-type]
        entry_reference=round(entry, 2),
        stop_distance_usd=round(stop, 2),
        stop_distance_points=round(stop / risk.contract.tick_size, 0),
        stop_atr_15m=atr_mult,
        reward_risk=rr[0] if rr else None,
        reward_risk_by_target=rr,
        risk_per_lot_usd=round(stop * risk.contract.contract_size, 2),
    )


def _news_windows(run: Run, day_events_only: bool = True) -> list[str]:
    cal = run.calendar()
    out: list[str] = []
    if isinstance(cal, CalendarOutput):
        today = run.as_of.astimezone(PARIS).date()
        for e in cal.events:
            if e.tier in (1, 2) and e.blackout_start and e.blackout_end:
                if day_events_only and e.time_utc.astimezone(PARIS).date() != today:
                    continue
                out.append(
                    f"{e.blackout_start.astimezone(PARIS):%H:%M}–{e.blackout_end.astimezone(PARIS):%H:%M} {e.name} (rang {e.tier})"
                )
    return out


def evaluate(plan: Plan, run: Run, risk: RiskConfig, run_id: datetime | None = None) -> RiskCheckReport:
    ref = reference_price(run)
    atr15, atr1h = _atr(run, "15m"), _atr(run, "1H")
    checks = [evaluate_scenario(s, risk, ref, atr15, atr1h) for s in plan.scenarios]
    windows = _news_windows(run)
    if windows:
        for c in checks:
            c.rules.append(
                RuleResult(
                    rule="news_blackout", verdict="WARN", detail="ne pas entrer pendant : " + " ; ".join(windows)
                )
            )
            c.verdict = worst([r.verdict for r in c.rules])
    daily = [
        RuleResult(
            rule="risk_per_trade",
            verdict="PASS",
            detail=f"rappel : {risk.risk_per_trade_pct} % par trade configuré"
            + (" — élevé pour du scalping" if risk.risk_per_trade_pct > 1 else ""),
        ),
        RuleResult(
            rule="max_trades_per_day",
            verdict="PASS",
            detail=f"rappel : {risk.max_trades_per_day} trades maximum par jour (suivi réel en phase 5)",
        ),
        RuleResult(
            rule="max_daily_loss",
            verdict="PASS",
            detail=f"rappel : perte journalière maximale {risk.max_daily_loss_pct} %",
        ),
    ]
    warnings = [
        f"spread non vérifiable (pas de bid/ask) : vérifier sur le broker qu'il est ≤ {risk.max_spread_points:.0f} points"
    ]
    if ref is None:
        warnings.append("prix de référence indisponible : position du prix non évaluée")
    return RiskCheckReport(
        run_id=run_id or plan.run_id,
        as_of=plan.as_of,
        account_currency=risk.account_currency,
        scenarios=checks,
        reference_price=ref,
        daily_rules=daily,
        avoid_windows_paris=windows,
        warnings=warnings,
    )


def apply_to_plan(plan: Plan, report: RiskCheckReport) -> Plan:
    """Recopie le R:R calculé dans le plan (le Director ne le saisit jamais)."""
    by_id = {c.scenario_id: c for c in report.scenarios}
    scenarios = [
        s.model_copy(
            update={
                "reward_risk": max(0.0, by_id[s.id].reward_risk or 0.0)
                if s.id in by_id and by_id[s.id].reward_risk is not None
                else None,
                "risk_check_ref": f"risk_check.json#{s.id}",
            }
        )
        for s in plan.scenarios
    ]
    return plan.model_copy(update={"scenarios": scenarios})
