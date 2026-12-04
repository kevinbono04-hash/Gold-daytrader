"""Contrôle déterministe d'un plan (brouillon ou final) avant publication."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from ..schemas.agent_report import AgentReport
from ..schemas.config import Settings
from ..schemas.plan import Plan, verify_prices_against_levels
from ..schemas.risk_check import RiskCheckReport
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
    plan_json: str,
    run: Run,
    settings: Settings,
    reports: dict[str, AgentReport],
    risk_file: str = "risk_check.json",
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
        # leçon du 2026-12-04 : un scénario ne doit pas pouvoir s'invalider sur le bruit d'avant une news de rang 1
        pending = [
            ev for ev in cal.events if ev.tier == 1 and ev.blackout_end and ev.blackout_end > plan.as_of
        ]  # fmt: skip
        for s in plan.scenarios:
            for ev in pending:
                assert ev.blackout_end is not None
                if s.active_from is None or s.active_from < ev.blackout_end:
                    errors.append(
                        f"{s.id} : active_from doit être ≥ fin du blackout de {ev.name} "
                        f"({ev.blackout_end.astimezone(PARIS):%H:%M} Paris), sinon le scénario s'invalide avant la news"
                    )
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
    rc_path = run.dir / risk_file
    rc = RiskCheckReport.model_validate_json(rc_path.read_text(encoding="utf-8")) if rc_path.exists() else None
    rr_by_id = {c.scenario_id: c.reward_risk for c in rc.scenarios} if rc else {}
    for s in plan.scenarios:
        if s.reward_risk is None:
            continue
        expected = rr_by_id.get(s.id)
        if expected is None or abs(max(0.0, expected) - s.reward_risk) > 1e-6:
            errors.append(f"{s.id} : reward_risk {s.reward_risk} ne vient pas du Risk Manager ({risk_file})")
    return plan, errors, warnings
