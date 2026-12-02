"""Résumé compact d'un run pour le Director (aucun calcul nouveau : mise en forme de computed/*)."""

from __future__ import annotations

import json
from zoneinfo import ZoneInfo

from ..report.levels import level_map
from ..schemas.computed import (
    CalendarOutput,
    CorrelationOutput,
    LiquidityOutput,
    ProfileOutput,
    RatesOutput,
    SessionsOutput,
    StructureOutput,
    VolatilityOutput,
)
from ..schemas.evidence import EvidenceMatrix
from .io import Run

PARIS = ZoneInfo("Europe/Paris")


def brief(run: Run) -> str:
    c = run.computed
    out = [
        f"as_of {run.as_of.isoformat()} ({run.as_of.astimezone(PARIS):%a %d/%m %H:%M} Paris) — données {run.dq.status}"
    ]
    out += [f"  dq {x.feed}/{x.name}: {x.detail}" for x in run.dq.checks if x.status in ("warn", "fail")]
    sess, vol = c.get("sessions"), c.get("volatility")
    ref = sess.reference_price if isinstance(sess, SessionsOutput) else None
    atr = {a.timeframe: round(a.value, 2) for a in vol.atr} if isinstance(vol, VolatilityOutput) else {}
    out.append(
        f"prix de référence {ref} ; ATR {atr} ; ADR20 {round(vol.adr_20, 2) if isinstance(vol, VolatilityOutput) and vol.adr_20 else None}"
    )
    st = c.get("structure")
    if isinstance(st, StructureOutput):
        for t in st.timeframes:
            ev = t.recent_events[-1] if t.recent_events else None
            out.append(
                f"  {t.timeframe}: {t.trend}"
                + (
                    f" (dernier {ev.type} {ev.direction} @ {ev.level:.2f}, {ev.break_time:%d/%m %H:%M} UTC)"
                    if ev
                    else ""
                )
            )
        out.append(f"  conflits: {st.trend_conflicts}")
    prof = c.get("volume_profile")
    if isinstance(prof, ProfileOutput):
        out += [f"  profil {p.name}: VAL {p.val} POC {p.poc} VAH {p.vah}" for p in prof.profiles]
    liq = c.get("liquidity")
    if isinstance(liq, LiquidityOutput):
        out.append("  liquidité: " + "; ".join(f"{p.id} {p.price:.2f} {p.status}" for p in liq.pools))
    a15 = atr.get("15m")
    out.append("carte (id calculés → computed/...#id) :")
    for r in level_map([lv for _, lv in run.levels().values()], ref, a15, max_atr=25):
        out.append(f"  {r.price:>9.2f} {'' if r.is_reference else f'{r.distance_atr:+5.1f}ATR'}  {r.label}")
    cal = c.get("calendar")
    if isinstance(cal, CalendarOutput):
        out += [f"  événement {e.time_paris} {e.name} rang {e.tier}" for e in cal.events] or [
            "  aucun événement saisi dans les 48 h"
        ]
    rates = c.get("rates")
    if isinstance(rates, RatesOutput):
        out.append(
            "  taux: "
            + "; ".join(f"{s.series} {s.last_value} ({s.last_date}) Δ {s.change} {s.change_unit}" for s in rates.series)
        )
    corr = c.get("correlations")
    if isinstance(corr, CorrelationOutput):
        out.append(
            "  corrélations: " + "; ".join(f"{x.pair} {x.window_days}j {x.pearson} {x.flag}" for x in corr.correlations)
        )
    mp = run.dir / "evidence_matrix.json"
    if mp.exists():
        m = EvidenceMatrix.model_validate_json(mp.read_text())
        out.append(f"matrice: {m.independent_groups_by_direction}")
        for g in m.groups:
            out.append(f"  {g.id} {g.direction} s{g.max_strength}: " + ", ".join(g.findings))
        for row in m.rows:
            stale = "/PÉRIMÉ" if row.stale else ""
            out.append(
                f"    {row.finding_id} [{row.type}/{row.implication}/s{row.strength}{stale}] {row.statement[:160]}"
            )
    val = run.dir / "agents" / "_validation.json"
    if val.exists():
        v = json.loads(val.read_text())
        out.append(f"validation: ok={v['ok']} erreurs={v['errors']}")
    return "\n".join(out)
