"""Fiches signal : chaque scénario du plan gelé traduit en conditions explicites (entrée, confirmation,
invalidation, objectifs, R:R, moments interdits). Tout vient du plan, du Risk Manager et du suivi : aucun
prix n'est inventé ni recalculé ici, sauf le texte des conditions.
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from ..schemas.desk import LifecycleReport, ScenarioLabels, SignalCard, SignalCards, SignalTarget, TrackingReport
from ..schemas.plan import Plan, Scenario
from ..schemas.risk_check import RiskCheckReport

PARIS = ZoneInfo("Europe/Paris")
SIDE = {"bullish": "BUY", "bearish": "SELL", "neutral": "RANGE"}
CHECK = {"5m": "toutes les 5 minutes", "15m": "à :00, :15, :30 et :45", "1h": "à chaque heure pile"}
DISCLAIMER = (
    "Conditions, pas des prévisions. NON TESTÉ = aucune statistique ne valide le scénario. "
    "Exécution manuelle uniquement ; vérifier la clôture sur le graphique du broker (léger écart de prix possible)."
)


def _rule_text(kind: str, level: float, tf: str) -> str:
    return f"clôture {tf} {'au-dessus de' if kind == 'close_above' else 'sous'} {level:.2f}"


def card(
    s: Scenario,
    label: str,
    risk: RiskCheckReport | None,
    tracking: TrackingReport | None,
    reference: str,
    life: LifecycleReport | None = None,
) -> SignalCard:
    assert s.trigger_rule is not None
    tr = s.trigger_rule
    rc = next((c for c in risk.scenarios if c.scenario_id == s.id), None) if risk else None
    tk = next((t for t in tracking.scenarios if t.scenario_id == s.id), None) if tracking else None
    lc = next((x for x in life.scenarios if x.scenario_id == s.id), None) if life else None
    rr = rc.reward_risk_by_target if rc else []
    e = s.early_entry
    early = (
        f"ANTICIPÉE / AGRESSIVE : {SIDE[s.name]} à {e.price:.2f} si une mèche 5m le touche avant le déclencheur ; "
        f"stop {e.stop:.2f} ; {e.condition}. Confirmation encore absente."
        if e
        else None
    )
    expiry = (
        f"sans déclencheur à {s.active_until.astimezone(PARIS):%H:%M} Paris : EXPIRÉ"
        if s.active_until
        else "fin de séance"
    )
    side = SIDE[s.name]
    beyond = "sous" if s.name == "bullish" else "au-dessus de"
    inval = f"avant l'entrée : clôture 5m {beyond} {s.invalidation:.2f} → idée annulée ; après l'entrée : stop à {s.invalidation:.2f}"
    if s.invalidation_other_side is not None:
        inval = f"range : clôture 5m hors de {s.invalidation:.2f} – {s.invalidation_other_side:.2f} → idée annulée"
    dont = [f"pendant {w} (heure de Paris)" for w in (risk.avoid_windows_paris if risk else [])]
    if s.active_from:
        dont.insert(0, f"avant {s.active_from.astimezone(PARIS):%H:%M} Paris")
    if s.active_until:
        dont.append(f"après {s.active_until.astimezone(PARIS):%H:%M} Paris (scénario expiré)")
    dont.append(f"si le prix a déjà atteint {s.targets[0]:.2f} (T1) avant le déclenchement : mouvement consommé")
    dont.append("si le statut n'est plus « EN ATTENTE » ou « ZONE ATTEINTE » (déjà déclenché, invalidé ou expiré)")
    dont.append("si les données ont plus de 10 minutes de retard (aucune confirmation sur donnée périmée)")
    dont += s.no_entry_if
    conf = s.confirmation
    if s.confirmation_rule:
        c = s.confirmation_rule
        conf = f"{_rule_text(c.kind, c.level, c.timeframe)} ({CHECK[c.timeframe]}). {s.confirmation}"
    return SignalCard(
        scenario_id=s.id, side=side, label=label,  # type: ignore[arg-type]
        status=lc.status if lc else tk.status if tk else "non suivi",
        status_at=life.data_until if lc and life else tracking.data_until if tracking else None,
        entry_now=lc.entry_now if lc else "non suivi", early_entry=early, expiry=expiry, after_tp1=s.after_tp1,
        active_from=s.active_from, active_until=s.active_until,
        entry_condition=f"{side} seulement après {_rule_text(tr.kind, tr.level, tr.timeframe)}",
        check_times=f"Clôtures {tr.timeframe} {CHECK[tr.timeframe]} (heure de Paris)",
        trigger_level=tr.level, entry_reference=rc.entry_reference if rc else None,
        confirmation=conf, invalidation=s.invalidation, invalidation_rule=inval,
        stop_distance_usd=rc.stop_distance_usd if rc else None, stop_atr_15m=rc.stop_atr_15m if rc else None,
        targets=[SignalTarget(price=t, reward_risk=rr[i] if i < len(rr) else None) for i, t in enumerate(s.targets)],
        risk_verdict=rc.verdict if rc else None,
        risk_notes=[r.detail for r in rc.rules if r.verdict != "PASS"] if rc else [],
        do_not_enter=dont, management=s.risk_management or "—", basis=reference,
    )  # fmt: skip


def build_cards(
    plan: Plan,
    plan_file: str,
    labels: ScenarioLabels | None,
    risk: RiskCheckReport | None,
    tracking: TrackingReport | None,
    now: datetime | None = None,
    life: LifecycleReport | None = None,
) -> SignalCards:
    lab = {x.scenario_id: x.label for x in labels.labels} if labels else {}
    if tracking and tracking.plan_file != plan_file:
        tracking = None  # suivi d'une autre version : ignoré
    if life and life.plan_file != plan_file:
        life = None
    ref = risk.reference_price if risk else None
    basis = (
        f"Plan {plan_file} (données au {plan.as_of.astimezone(PARIS):%d/%m %H:%M} Paris) ; prix de référence "
        + (f"{ref:.2f}" if ref is not None else "not_found")
        + " ; bougies XAU/USD Twelve Data (spot OTC, pas de volume)"
    )
    cards = [
        card(s, lab.get(s.id, "NON TESTÉ"), risk, tracking, basis, life)
        for s in plan.scenarios
        if s.trigger_rule is not None
    ]
    return SignalCards(
        run_id=plan.run_id, plan_file=plan_file, generated_at=now or datetime.now(UTC), cards=cards,
        disclaimer=DISCLAIMER,
    )  # fmt: skip
