"""Rendu du rapport quotidien (Markdown + HTML autonome, une colonne, lisible sur iPhone).

Le rendu ne calcule rien : il met en forme plan.json, la matrice des preuves et computed/*.json.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from ..director.io import Run
from ..schemas.agent_report import AgentReport
from ..schemas.common import Found
from ..schemas.computed import (
    CalendarOutput,
    LiquidityOutput,
    ProfileOutput,
    SessionsOutput,
    StructureOutput,
    VolatilityOutput,
)
from ..schemas.config import ProjectConfig
from ..schemas.desk import ScenarioLabels, TrackingReport
from ..schemas.evidence import EvidenceMatrix
from ..schemas.plan import Plan
from ..schemas.risk_check import RiskCheckReport
from .levels import level_map, value_area_position

PARIS = "Europe/Paris"


@dataclass
class Section:
    title: str
    paragraphs: list[str] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    table: list[list[str]] = field(default_factory=list)  # 1re ligne = en-tête


def _p(x: float | None) -> str:
    return "—" if x is None else f"{x:,.2f}".replace(",", " ")


EVENT_FR = {
    "zone_atteinte": "zone atteinte",
    "declenche": "déclenché",
    "confirme": "confirmé",
    "invalide_avant_declenchement": "invalidé avant déclenchement",
    "stop_touche": "stop touché",
    "objectif_atteint": "objectif atteint",
    "expire": "expiré",
}
VERDICT_ICON = {"PASS": "✅ PASS", "WARN": "⚠️ WARN", "BLOCK": "⛔ BLOCK"}


def _profile(run: Run, name: str) -> tuple[float | None, float | None, float | None]:
    prof = run.computed.get("volume_profile")
    if isinstance(prof, ProfileOutput):
        for pr in prof.profiles:
            if pr.name == name:
                return pr.val, pr.poc, pr.vah
    return None, None, None


def _desk_files(run: Run) -> tuple[ScenarioLabels | None, TrackingReport | None]:
    lp, tp = run.dir / "scenario_labels.json", run.dir / "tracking.json"
    lab = ScenarioLabels.model_validate_json(lp.read_text(encoding="utf-8")) if lp.exists() else None
    trk = TrackingReport.model_validate_json(tp.read_text(encoding="utf-8")) if tp.exists() else None
    return lab, trk


def signal_sections(run: Run, plan: Plan, risk: RiskCheckReport | None) -> list[Section]:
    from ..desk.freeze import latest
    from ..desk.signals import build_cards

    lab, trk = _desk_files(run)
    rec = latest(run.dir)
    from ..schemas.desk import LifecycleReport

    lp = run.dir / "lifecycle.json"
    life = LifecycleReport.model_validate_json(lp.read_text(encoding="utf-8")) if lp.exists() else None
    sc = build_cards(plan, rec.file if rec else "plan.json", lab, risk, trk, life=life)
    head = Section("Signaux du jour")
    head.paragraphs.append(sc.disclaimer)
    head.paragraphs.append(sc.cards[0].basis if sc.cards else "**Aucun signal** : pas de scénario suivable.")
    out = [head]
    tz = ZoneInfo(PARIS)
    for c in sc.cards:
        state = c.status + (f" à {c.status_at.astimezone(tz):%H:%M}" if c.status_at else "")
        window = (f"{c.active_from.astimezone(tz):%H:%M}" if c.active_from else "dès le gel") + (
            f" → {c.active_until.astimezone(tz):%H:%M}" if c.active_until else " → fin de séance"
        )
        sec = Section(f"Signal {c.scenario_id} · {c.side} — {c.label}")
        sec.paragraphs.append(f"État : **{state}** · actif {window} (heure de Paris) · **{c.entry_now}**")
        tg = " · ".join(
            f"TP{i + 1} {_p(t.price)}" + (f" (R:R {t.reward_risk})" if t.reward_risk is not None else "")
            for i, t in enumerate(c.targets)
        )
        stop = f"{_p(c.invalidation)}" + (
            f" ({c.stop_distance_usd} $, {c.stop_atr_15m} × ATR 15m)" if c.stop_distance_usd is not None else ""
        )
        sec.bullets += [
            f"**Entrée confirmée** : {c.entry_condition}. {c.check_times}.",
            f"**Entrée anticipée** : {c.early_entry or 'aucune prévue'}",
            f"**Confirmation** : {c.confirmation}",
            f"**Stop** : {stop}. {c.invalidation_rule}.",
            f"**Objectifs** : {tg}. Risk Manager : {c.risk_verdict or 'not_found'}"
            + (f" ({' ; '.join(c.risk_notes)})" if c.risk_notes else ""),
            "**Ne pas entrer** : " + " ; ".join(c.do_not_enter),
            f"**Après TP1** : {c.after_tp1 or '—'}",
            f"**Expiration** : {c.expiry}",
            f"**Gestion** : {c.management}",
        ]
        out.append(sec)
    return out


def _evidence_line(lab: object) -> str:
    ev = getattr(lab, "evidence", None)
    if ev is None:
        return ""
    ci = f" IC95 [{ev.r_mean_ci95[0]:+.2f} ; {ev.r_mean_ci95[1]:+.2f}]" if ev.r_mean_ci95 else ""
    r = f"R moyen {ev.r_mean:+.3f}{ci}" if ev.r_mean is not None else "R moyen not_found"
    return f"{ev.setup_id} — {ev.period} — {ev.n_trades} trades — {r} — limites : " + " ; ".join(ev.limits)


def build_sections(
    run: Run,
    plan: Plan,
    matrix: EvidenceMatrix | None,
    reports: dict[str, AgentReport],
    cfg: ProjectConfig,
    risk: RiskCheckReport | None = None,
) -> list[Section]:
    tz = ZoneInfo(PARIS)
    as_paris = run.as_of.astimezone(tz)
    sess = run.computed.get("sessions")
    ref = sess.reference_price if isinstance(sess, SessionsOutput) else None
    vol = run.computed.get("volatility")
    atr15 = (
        next((a.value for a in vol.atr if a.timeframe == "15m"), None) if isinstance(vol, VolatilityOutput) else None
    )
    val, _poc, vah = _profile(run, "prev_day")
    secs: list[Section] = []

    # --- Signaux : fiches générées par le code (gelées, état du suivi au moment du rapport)
    secs += signal_sections(run, plan, risk)

    # --- A. Direction du jour
    a = Section("A. Direction du jour")
    if plan.abstention.active:
        a.paragraphs.append("**⛔ ABSTENTION** : " + " ; ".join(plan.abstention.reasons))
    a.paragraphs.append(f"Biais **{plan.bias}** — confiance **{plan.confidence_pct} %**.")
    if ref is not None:
        a.paragraphs.append(f"Prix de référence **{_p(ref)}** ({value_area_position(ref, val, vah)}).")
    if plan.synthesis:
        syn = plan.synthesis
        a.paragraphs.append(syn.direction)
        a.bullets += [
            f"**Macro** : {syn.macro}",
            f"**Technique multi-unités de temps** : {syn.technical}",
            f"**Dollar et taux** : {syn.dollar_rates}",
            f"**Événements** : {syn.events}",
        ]
    a.paragraphs.append(plan.confidence_rationale)
    a.bullets += [f"Élément contraire : {x}" for x in plan.unresolved_conflicts] if plan.synthesis else []
    a.bullets += [f"Lecture invalidée si : {x}" for x in plan.plan_invalidated_if]
    a.paragraphs.append(
        f"_{as_paris:%d/%m/%Y %H:%M} Paris — données {run.dq.status.upper()} — directions uniquement : aucun ordre, la taille et l'exécution restent ta décision._"
    )
    secs.append(a)

    # --- B. Agenda et fenêtres
    b = Section("B. Agenda et fenêtres à éviter")
    cal = run.computed.get("calendar")
    if isinstance(cal, CalendarOutput):
        for e in cal.events:
            cons = e.consensus.get("value", "not_found") if e.consensus.get("status") == "found" else "not_found"
            bo = (
                f" — éviter {e.blackout_start.astimezone(tz):%H:%M}–{e.blackout_end.astimezone(tz):%H:%M}"
                if e.blackout_start and e.blackout_end
                else ""
            )
            b.bullets.append(f"{e.time_paris} — **{e.name}** (rang {e.tier}) — consensus : {cons}{bo}")
    macro = reports.get("macro-event-risk")
    if macro:
        for me in macro.events:
            cons = f"{me.consensus.value} ({me.consensus.source})" if isinstance(me.consensus, Found) else "not_found"
            b.bullets.append(
                f"{me.time_paris.astimezone(tz):%d/%m %H:%M} — **{me.name}** (rang {me.tier}, ajouté par l'agent macro) — consensus : {cons} — "
                f"éviter {me.blackout.start.astimezone(tz):%H:%M}–{me.blackout.end.astimezone(tz):%H:%M}"
            )
    if risk and risk.avoid_windows_paris:
        b.bullets.append("Fenêtres du jour : " + " ; ".join(risk.avoid_windows_paris))
    if not b.bullets:
        b.paragraphs.append("Aucun événement saisi dans les 48 h.")
    if isinstance(sess, SessionsOutput):
        b.table = [["Session", "Paris", "État", "Haut", "Bas"]] + [
            [w.name, f"{w.start_paris}–{w.end_paris}", w.state, _p(w.high), _p(w.low)] for w in sess.windows
        ]
        b.paragraphs.append(
            "Fixings LBMA (Paris) : " + ", ".join(f"{k.upper()} {v}" for k, v in sess.lbma_fixings_paris.items())
        )
        if sess.dst_mismatch_us_eu:
            b.paragraphs.append(
                "⚠️ Changement d'heure US/UE décalé : New York ouvre une heure plus tôt que d'habitude (heure de Paris)."
            )
    secs.append(b)

    # --- C. Carte des niveaux
    c = Section("C. Niveaux à surveiller")
    if plan.key_levels:
        c.paragraphs.append("**Niveaux retenus par le Director** (prix calculés par le code) :")
        order = {"haute": 0, "moyenne": 1, "faible": 2}
        c.bullets += [
            f"**{_p(k.price)}** — {k.label} — importance {k.importance}"
            + (f" ({(k.price - ref) / atr15:+.1f} ATR15m)" if ref is not None and atr15 else "")
            + f" : {k.justification}"
            for k in sorted(plan.key_levels, key=lambda k: (order[k.importance], -k.price))
        ]
        c.paragraphs.append("Carte complète des niveaux calculés :")
    rows = level_map([lv for _, lv in run.levels().values()], ref, atr15)
    c.table = [["Niveau", "Prix", "Écart $", "Écart ATR15m"]] + [
        [
            "**" + r.label + "**" if r.is_reference else r.label,
            _p(r.price),
            "" if r.is_reference or r.distance is None else f"{r.distance:+,.2f}".replace(",", " "),
            "" if r.is_reference or r.distance_atr is None else f"{r.distance_atr:+.1f}",
        ]
        for r in rows
    ]
    st = run.computed.get("structure")
    if isinstance(st, StructureOutput):
        c.bullets.append("Tendances : " + " · ".join(f"{t.timeframe} {t.trend}" for t in st.timeframes))
        if st.trend_conflicts:
            c.bullets.append("Conflits : " + " ; ".join(st.trend_conflicts))
    prof = run.computed.get("volume_profile")
    if isinstance(prof, ProfileOutput):
        c.bullets += [
            f"Profil {pr.name} ({pr.method.upper()}) : VAL {_p(pr.val)} · POC {_p(pr.poc)} · VAH {_p(pr.vah)}"
            for pr in prof.profiles
        ]
    liq = run.computed.get("liquidity")
    if isinstance(liq, LiquidityOutput):
        c.bullets += [f"Liquidité {pl.source} {_p(pl.price)} : {pl.status} ({pl.scope})" for pl in liq.pools]
    if isinstance(vol, VolatilityOutput):
        c.bullets.append(
            "ATR : "
            + " · ".join(f"{x.timeframe} {_p(x.value)}" for x in vol.atr)
            + f" · range moyen 20 j {_p(vol.adr_20)}"
        )
    secs.append(c)

    # --- D. Scénarios
    d = Section("D. Scénarios")
    labels, tracking = _desk_files(run)
    lab_by = {x.scenario_id: x for x in labels.labels} if labels else {}
    trk_by = {x.scenario_id: x for x in tracking.scenarios} if tracking else {}
    by_id = {x.scenario_id: x for x in risk.scenarios} if risk else {}
    d.table = [
        [
            "Scénario",
            "Classement",
            "Suivi",
            "Zone",
            "Déclencheur",
            "Confirmation",
            "Invalidation",
            "Objectifs",
            "R:R",
            "Stop",
            "Risque / lot",
            "Risk Manager",
        ]
    ]
    for s in plan.scenarios:
        rc = by_id.get(s.id)
        lab = lab_by.get(s.id)
        trk = trk_by.get(s.id)
        d.table.append(
            [
                f"{s.id} {s.name}",
                lab.label if lab else "NON TESTÉ",
                f"{trk.status} (confirmation {trk.confirmation})" if trk else "EN ATTENTE",
                f"{_p(s.zone_of_interest[0])} – {_p(s.zone_of_interest[1])}",
                s.trigger,
                s.confirmation,
                _p(s.invalidation),
                " / ".join(_p(t) for t in s.targets),
                " / ".join(f"{x:.2f}" for x in rc.reward_risk_by_target) if rc else "—",
                f"{_p(rc.stop_distance_usd)} $ ({rc.stop_atr_15m} ATR15m)"
                if rc and rc.stop_distance_usd is not None
                else "—",
                f"{_p(rc.risk_per_lot_usd)} $" if rc and rc.risk_per_lot_usd is not None else "—",
                VERDICT_ICON[rc.verdict] if rc else "non évalué",
            ]
        )
        if rc:
            d.bullets += [f"{s.id} — {VERDICT_ICON[r.verdict]} {r.detail}" for r in rc.rules if r.verdict != "PASS"]
        if s.risk_management:
            d.bullets.append(f"{s.id} — gestion du risque : {s.risk_management}")
        if lab and lab.evidence:
            d.bullets.append(f"{s.id} — {lab.explanation} {_evidence_line(lab)}")
    for cs in plan.catalog_scenarios:
        lab = lab_by.get(cs.id)
        d.bullets.append(
            f"{cs.id} — setup du catalogue **{cs.setup_id}** ({cs.direction}) — "
            f"**{lab.label if lab else 'NON TESTÉ'}** — prix fixés par le code au déclenchement. "
            + (_evidence_line(lab) if lab else "")
            + (f" {cs.note}" if cs.note else "")
        )
    if plan.scalping_zones:
        d.bullets += [
            f"Scalping {_p(z.zone[0])} – {_p(z.zone[1])} ({z.valid_window_paris[0]}–{z.valid_window_paris[1]} Paris) : {z.required_confirmation}"
            for z in plan.scalping_zones
        ]
    d.bullets += [f"S'abstenir si : {x}" for x in plan.abstain_when]
    d.paragraphs.append(
        "Entrée de référence = bord de zone le moins favorable, glissement inclus. Le risque par lot est une information : la taille reste ta décision."
    )
    if plan.schema_version == "1.2":
        d.paragraphs.append(
            "**TESTÉ** = résultats historiques disponibles (période et limites indiquées), pas une stratégie rentable. "
            "**NON TESTÉ** = hypothèse des agents, sans avantage statistique démontré."
        )
    secs.append(d)

    # --- Plan intraday (v1.2)
    if plan.synthesis:
        it = Section("Plan intraday")
        it.paragraphs.append(plan.synthesis.intraday)
        if tracking:
            until = tracking.data_until.astimezone(tz).strftime("%H:%M") if tracking.data_until else "—"
            it.paragraphs.append(f"Suivi par le code jusqu'à {until} Paris ({tracking.plan_file}).")
            for t in tracking.scenarios:
                it.bullets += [
                    f"{e.time.astimezone(tz):%H:%M} — {t.scenario_id} {EVENT_FR[e.kind]}"
                    + (f" à {_p(e.price)}" if e.price is not None else "")
                    + (f" ({e.detail})" if e.detail else "")
                    for e in t.events
                ]
            it.bullets += [
                f"{e.time.astimezone(tz):%H:%M} — {e.kind} {e.level_label} {_p(e.level_price)} (importance {e.importance})"
                for e in tracking.levels
            ]
            it.bullets += tracking.notes
        from ..desk.decisions import load as load_decisions

        it.bullets += [
            f"{d.recorded_at.astimezone(tz):%H:%M} — décision manuelle"
            + (f" ({d.scenario_id})" if d.scenario_id else "")
            + f" : {d.text}"
            for d in load_decisions(run.dir)
        ]
        secs.append(it)

    # --- E. Vigilance et limites
    sec_e = Section("E. Confrontation des agents et limites")
    for dis in plan.agent_disagreements:
        sec_e.bullets.append(f"**Désaccord — {dis.topic}** : " + " | ".join(dis.positions) + f" → {dis.resolution}")
    if plan.evidence_for:
        sec_e.bullets.append("Preuves pour : " + ", ".join(plan.evidence_for))
    if plan.evidence_against:
        sec_e.bullets.append("Preuves contre : " + ", ".join(plan.evidence_against))
    if matrix:
        sec_e.bullets.append(
            "Groupes de preuves indépendants : "
            + ", ".join(f"{k} {v}" for k, v in matrix.independent_groups_by_direction.items() if v)
        )
    if not plan.synthesis:
        sec_e.bullets += [f"Conflit non résolu : {x}" for x in plan.unresolved_conflicts]
    ctr = reports.get("contrarian")
    if ctr:
        sec_e.bullets.append(f"Contradicteur : {ctr.summary}")
    for name, rep in reports.items():
        if name != "contrarian":
            sec_e.bullets.append(f"**{name}** ({rep.status}) : {rep.summary}")
    sec_e.bullets += [
        f"Données — {x.feed} / {x.name} : {x.detail}" for x in run.dq.checks if x.status in ("warn", "fail", "skipped")
    ]
    sec_e.bullets += [
        f"computed/{m} : {o.status} — {o.method_notes[0] if o.method_notes else ''}"
        for m, o in run.computed.items()
        if o.status != "ok"
    ]
    if risk:
        sec_e.bullets += [f"Rappel : {r.detail}" for r in risk.daily_rules] + risk.warnings
    else:
        sec_e.bullets.append("Risk Manager non exécuté : R:R et verdicts absents")
    secs.append(sec_e)
    return secs


_MD_BOLD = re.compile(r"\*\*(.+?)\*\*")


def to_markdown(title: str, secs: list[Section]) -> str:
    out = [f"# {title}", ""]
    for s in secs:
        out += [f"## {s.title}", ""]
        out += [p + "\n" for p in s.paragraphs]
        out += [f"- {b}" for b in s.bullets]
        if s.bullets:
            out.append("")
        if s.table:
            out.append("| " + " | ".join(s.table[0]) + " |")
            out.append("|" + "---|" * len(s.table[0]))
            out += ["| " + " | ".join(c.replace("|", "/") for c in row) + " |" for row in s.table[1:]]
            out.append("")
    return "\n".join(out).rstrip() + "\n"


_MD_ITAL = re.compile(r"(?<![\w*])_(.+?)_(?![\w*])")


def _inline(text: str) -> str:
    out = _MD_BOLD.sub(r"<strong>\1</strong>", html.escape(text))
    return _MD_ITAL.sub(r"<em>\1</em>", out)


CSS = """
:root{--bg:#fff;--fg:#1d1d1f;--muted:#6e6e73;--line:#e5e5ea;--accent:#b8860b}
@media (prefers-color-scheme:dark){:root{--bg:#111;--fg:#f2f2f7;--muted:#a1a1a6;--line:#2c2c2e;--accent:#e0b84c}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 -apple-system,system-ui,sans-serif}
main{max-width:720px;margin:0 auto;padding:16px}
h1{font-size:1.4rem;color:var(--accent)}h2{font-size:1.1rem;border-bottom:1px solid var(--line);padding-bottom:4px;margin-top:28px}
ul{padding-left:20px}li{margin:4px 0}
.table{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.9rem}
th,td{border:1px solid var(--line);padding:6px;text-align:left;vertical-align:top}th{color:var(--muted)}
"""


def to_html(title: str, secs: list[Section]) -> str:
    body = [f"<h1>{html.escape(title)}</h1>"]
    for s in secs:
        body.append(f"<h2>{html.escape(s.title)}</h2>")
        body += [f"<p>{_inline(p)}</p>" for p in s.paragraphs]
        if s.bullets:
            body.append("<ul>" + "".join(f"<li>{_inline(b)}</li>" for b in s.bullets) + "</ul>")
        if s.table:
            head = "".join(f"<th>{html.escape(c)}</th>" for c in s.table[0])
            rows = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in s.table[1:])
            body.append(f'<div class="table"><table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>')
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main>{''.join(body)}</main></body></html>\n"
    )


def write_report(
    run: Run,
    plan: Plan,
    matrix: EvidenceMatrix | None,
    reports: dict[str, AgentReport],
    cfg: ProjectConfig,
    risk: RiskCheckReport | None = None,
) -> tuple[Path, Path]:
    title = f"Plan XAUUSD — {run.as_of.astimezone(ZoneInfo(PARIS)):%d/%m/%Y}"
    secs = build_sections(run, plan, matrix, reports, cfg, risk)
    md, ht = run.dir / "report.md", run.dir / "report.html"
    md.write_text(to_markdown(title, secs), encoding="utf-8")
    ht.write_text(to_html(title, secs), encoding="utf-8")
    return md, ht
