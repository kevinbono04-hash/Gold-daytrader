"""Contrôle déterministe d'un plan (brouillon ou final) avant publication."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from ..schemas.agent_report import AgentReport
from ..schemas.config import Settings
from ..schemas.plan import Plan, verify_prices_against_levels
from .io import Run

PARIS = ZoneInfo("Europe/Paris")


def automatic_abstention_reasons(run: Run) -> list[str]:
    reasons: list[str] = []
    if run.dq.status == "failed":
        reasons.append("Data Steward : données 'failed'")
    cal = run.calendar()
    if cal:
        for e in cal.events:
            if e.tier == 1 and e.blackout_start and e.blackout_end and e.blackout_start <= run.as_of <= e.blackout_end:
                reasons.append(f"News de rang 1 en cours de blackout : {e.name} ({e.time_paris} Paris)")
    return reasons


def _window(day: datetime, hhmm: str) -> datetime:
    h, m = hhmm.split(":")
    return day.astimezone(PARIS).replace(hour=int(h), minute=int(m), second=0, microsecond=0)


def check_plan(
    plan_json: str, run: Run, settings: Settings, reports: dict[str, AgentReport]
) -> tuple[Plan | None, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        plan = Plan.model_validate_json(plan_json)
    except ValidationError as e:
        return None, [f"schéma invalide : {e}"], []
    if plan.as_of != run.as_of:
        errors.append(f"as_of du plan {plan.as_of.isoformat()} ≠ run {run.as_of.isoformat()}")
    known = {f.id for r in reports.values() for f in r.findings}
    for fid in plan.evidence_for + plan.evidence_against:
        if fid not in known:
            errors.append(f"preuve {fid} introuvable dans les rapports d'agents")
    prices = [lv.price for _, lv in run.levels().values()]
    errors += verify_prices_against_levels(plan, prices, settings.compute.plan_price_tolerance_usd)
    for reason in automatic_abstention_reasons(run):
        if not plan.abstention.active:
            errors.append(f"abstention obligatoire : {reason}")
    cal = run.calendar()
    if cal:
        for z in plan.scalping_zones:
            start, end = _window(run.as_of, z.valid_window_paris[0]), _window(run.as_of, z.valid_window_paris[1])
            for ev in cal.events:
                if (
                    ev.tier in (1, 2)
                    and ev.blackout_start
                    and ev.blackout_end
                    and start < ev.blackout_end
                    and ev.blackout_start < end
                ):
                    errors.append(
                        f"zone de scalping {z.valid_window_paris} chevauche le blackout de {ev.name} "
                        f"({ev.blackout_start.astimezone(PARIS):%H:%M}-{ev.blackout_end.astimezone(PARIS):%H:%M} Paris)"
                    )
    if plan.bias != "undecided" and not plan.evidence_for:
        warnings.append("biais directionnel sans preuve 'pour'")
    if any(s.reward_risk is not None for s in plan.scenarios):
        errors.append("reward_risk doit rester vide : il est calculé par le Risk Manager")
    return plan, errors, warnings
