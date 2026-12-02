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
from ..schemas.computed import CalendarOutput, ProfileOutput, SessionsOutput, StructureOutput, VolatilityOutput
from ..schemas.config import ProjectConfig
from ..schemas.evidence import EvidenceMatrix
from ..schemas.plan import Plan

PARIS = "Europe/Paris"


@dataclass
class Section:
    title: str
    paragraphs: list[str] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    table: list[list[str]] = field(default_factory=list)  # 1re ligne = en-tête


def _p(x: float | None) -> str:
    return "—" if x is None else f"{x:,.2f}".replace(",", " ")


def build_sections(
    run: Run, plan: Plan, matrix: EvidenceMatrix | None, reports: dict[str, AgentReport], cfg: ProjectConfig
) -> list[Section]:
    as_paris = run.as_of.astimezone(ZoneInfo(PARIS))
    secs: list[Section] = []
    head = Section(
        "Avertissement",
        paragraphs=[
            f"Plan généré le {as_paris:%d/%m/%Y à %H:%M} (Paris). Aide à la décision uniquement : aucun ordre n'est passé, l'exécution est 100 % manuelle.",
            f"Qualité des données : **{run.dq.status.upper()}**.",
        ],
    )
    if cfg.risk.risk_per_trade_pct > 1:
        head.paragraphs.append(
            f"Risque configuré : {cfg.risk.risk_per_trade_pct} % par trade — élevé pour du scalping."
        )
    secs.append(head)

    syn = Section("Synthèse")
    if plan.abstention.active:
        syn.paragraphs.append("**ABSTENTION** : " + " ; ".join(plan.abstention.reasons))
    syn.paragraphs.append(f"Biais : **{plan.bias}** — confiance {plan.confidence_pct} %.")
    syn.paragraphs.append(plan.confidence_rationale)
    secs.append(syn)

    if plan.scenarios:
        t = [["Scénario", "Zone", "Déclenchement", "Confirmation", "Invalidation", "Objectifs", "R:R"]]
        for s in plan.scenarios:
            t.append(
                [
                    f"{s.id} {s.name}",
                    f"{_p(s.zone_of_interest[0])} – {_p(s.zone_of_interest[1])}",
                    s.trigger,
                    s.confirmation,
                    _p(s.invalidation),
                    " / ".join(_p(x) for x in s.targets),
                    "Risk Manager (phase 4)" if s.reward_risk is None else f"{s.reward_risk:.2f}",
                ]
            )
        secs.append(Section("Scénarios", table=t))
    if plan.scalping_zones:
        secs.append(
            Section(
                "Zones de scalping",
                bullets=[
                    f"{_p(z.zone[0])} – {_p(z.zone[1])} ({z.valid_window_paris[0]}–{z.valid_window_paris[1]} Paris) : {z.required_confirmation}"
                    for z in plan.scalping_zones
                ],
            )
        )

    cal = run.computed.get("calendar")
    ev = Section("Événements et fenêtres interdites")
    if isinstance(cal, CalendarOutput) and cal.events:
        for e in cal.events:
            bo = (
                f" — blackout {e.blackout_start.astimezone(as_paris.tzinfo):%H:%M}–{e.blackout_end.astimezone(as_paris.tzinfo):%H:%M}"
                if e.blackout_start and e.blackout_end
                else ""
            )
            cons = e.consensus.get("value", "not_found") if e.consensus.get("status") == "found" else "not_found"
            ev.bullets.append(f"{e.time_paris} — {e.name} (rang {e.tier}) — consensus : {cons}{bo}")
    macro = reports.get("macro-event-risk")
    if macro:
        for me in macro.events:
            cons = (
                f"{me.consensus.value} ({me.consensus.source}, {me.consensus.corroboration})"
                if me.consensus.status == "found"
                else "not_found"
            )
            ev.bullets.append(
                f"[macro] {me.time_paris.astimezone(as_paris.tzinfo):%d/%m %H:%M} {me.name} — consensus : {cons} — volatilité {me.xau_volatility_risk}"
            )
    if not ev.bullets:
        ev.paragraphs.append("Aucun événement saisi dans les 48 h.")
    secs.append(ev)

    lv = Section("Niveaux clés (calculés)")
    sess = run.computed.get("sessions")
    if isinstance(sess, SessionsOutput):
        lv.table = [["Niveau", "Prix"]] + [[x.label, _p(x.price)] for x in sess.levels]
    prof = run.computed.get("volume_profile")
    if isinstance(prof, ProfileOutput):
        for pr in prof.profiles:
            lv.bullets.append(
                f"Profil {pr.name} ({pr.method}) : VAL {_p(pr.val)} · POC {_p(pr.poc)} · VAH {_p(pr.vah)}"
            )
    st = run.computed.get("structure")
    if isinstance(st, StructureOutput):
        lv.bullets.append("Tendances : " + " · ".join(f"{t.timeframe} {t.trend}" for t in st.timeframes))
        if st.trend_conflicts:
            lv.bullets.append("Conflits : " + " ; ".join(st.trend_conflicts))
    vol = run.computed.get("volatility")
    if isinstance(vol, VolatilityOutput):
        lv.bullets.append(
            "ATR : "
            + " · ".join(f"{a.timeframe} {_p(a.value)}" for a in vol.atr)
            + f" · range moyen 20 j {_p(vol.adr_20)}"
        )
    secs.append(lv)

    pr_sec = Section("Preuves")
    if plan.evidence_for:
        pr_sec.bullets.append("Pour : " + ", ".join(plan.evidence_for))
    if plan.evidence_against:
        pr_sec.bullets.append("Contre : " + ", ".join(plan.evidence_against))
    if matrix:
        pr_sec.bullets.append(
            "Groupes de preuves indépendants : "
            + ", ".join(f"{k} {v}" for k, v in matrix.independent_groups_by_direction.items() if v)
        )
    pr_sec.bullets += [f"Conflit non résolu : {c}" for c in plan.unresolved_conflicts]
    secs.append(pr_sec)

    ag = Section("Analyses des agents")
    for name, rep in reports.items():
        ag.bullets.append(f"**{name}** ({rep.status}) : {rep.summary}")
    secs.append(ag)

    inv = Section("Invalidation et abstention")
    inv.bullets = [f"Plan invalidé si : {x}" for x in plan.plan_invalidated_if] + [
        f"S'abstenir si : {x}" for x in plan.abstain_when
    ]
    secs.append(inv)

    lim = Section("Limites des données")
    lim.bullets = [
        f"{c.feed} / {c.name} : {c.detail}" for c in run.dq.checks if c.status in ("warn", "fail", "skipped")
    ]
    for m, out in run.computed.items():
        if out.status != "ok":
            lim.bullets.append(f"computed/{m} : {out.status} — {' ; '.join(out.method_notes[:1])}")
    secs.append(lim)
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


def _inline(text: str) -> str:
    return _MD_BOLD.sub(r"<strong>\1</strong>", html.escape(text))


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
    run: Run, plan: Plan, matrix: EvidenceMatrix | None, reports: dict[str, AgentReport], cfg: ProjectConfig
) -> tuple[Path, Path]:
    title = f"Plan XAUUSD — {run.as_of.astimezone(ZoneInfo(PARIS)):%d/%m/%Y}"
    secs = build_sections(run, plan, matrix, reports, cfg)
    md, ht = run.dir / "report.md", run.dir / "report.html"
    md.write_text(to_markdown(title, secs), encoding="utf-8")
    ht.write_text(to_html(title, secs), encoding="utf-8")
    return md, ht
