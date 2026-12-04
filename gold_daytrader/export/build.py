"""Assemble `runs/<date>/*.json` en un seul objet pour l'interface GOLD DESK.

Règles : lecture seule (aucun fichier du run n'est écrit), aucun calcul de marché (on recopie et on
relie), donnée absente → `not_found`. Les bougies sont celles de la source du moteur, bornées à
`until` (pas de look-ahead).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ..desk.freeze import latest, verify
from ..schemas.plan import Plan

NOT_FOUND: dict[str, str] = {"status": "not_found"}
# Les 10 rôles du cahier des charges → agent réel qui les couvre aujourd'hui (None = non développé).
DESK_ROLES: list[tuple[str, str | None]] = [
    ("Trading Director", "director"),
    ("Macro", "macro-event-risk"),
    ("News", "macro-event-risk"),
    ("Technique", "market-structure"),
    ("Liquidité", "market-structure"),
    ("Order Flow (proxy)", "order-flow"),
    ("Volume", None),
    ("Quant", None),
    ("Risk Manager", "risk"),
    ("Contradicteur", "contrarian"),
]


def _read(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _by_id(items: list[dict[str, Any]] | None, key: str = "scenario_id") -> dict[str, dict[str, Any]]:
    return {x[key]: x for x in items or []}


def bars_payload(bars: pd.DataFrame | None, until: datetime) -> list[list[float]]:
    """[[début UTC en secondes, open, high, low, close], ...] — seules les bougies closes avant `until`."""
    if bars is None or bars.empty:
        return []
    t = pd.to_datetime(bars["time"], utc=True)
    keep = bars.loc[t + pd.Timedelta(minutes=5) <= pd.Timestamp(until)].copy()
    ts = [int(x.timestamp()) for x in pd.to_datetime(keep["time"], utc=True)]
    ohlc = keep[["open", "high", "low", "close"]].astype(float).values.tolist()
    return [[float(t), *row] for t, row in zip(ts, ohlc, strict=True)]


def build_desk(run_dir: Path, bars: pd.DataFrame | None = None, until: datetime | None = None) -> dict[str, Any]:
    run_dir = Path(run_dir)
    rec = latest(run_dir)
    plan_file = rec.file if rec else "plan.json"
    plan_path = run_dir / plan_file
    plan = Plan.model_validate_json(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else None
    labels = _by_id((_read(run_dir / "scenario_labels.json") or {}).get("labels"))
    rc_name = "risk_check.json" if plan_file == "plan.json" else f"risk_check_{Path(plan_file).stem}.json"
    risk = _read(run_dir / rc_name) or {}
    risks = _by_id(risk.get("scenarios"))
    tracking = _read(run_dir / "tracking.json")
    if tracking and rec and tracking.get("plan_sha256") != rec.sha256:
        tracking = None  # suivi d'une autre version du plan : ignoré plutôt que mal attribué
    tracks = _by_id((tracking or {}).get("scenarios"))

    scenarios = []
    for s in plan.scenarios if plan else []:
        d = s.model_dump(mode="json")
        d["label"] = labels.get(s.id, {}).get("label", "NON TESTÉ")
        d["label_explanation"] = labels.get(s.id, {}).get("explanation")
        r = risks.get(s.id)
        d["risk"] = {"verdict": r["verdict"], "rules": r["rules"]} if r else NOT_FOUND
        t = tracks.get(s.id)
        d["track"] = t if t else {"status": "non suivi", "events": [], "confirmation": None}
        scenarios.append(d)

    agents = []
    for p in sorted((run_dir / "agents").glob("*.json")):
        if p.name.startswith("_"):
            continue
        a = _read(p)
        agents.append(
            {
                "agent": a.get("agent", p.stem),
                "status": a.get("status"),
                "summary": a.get("summary"),
                "findings": [
                    {k: f.get(k) for k in ("id", "statement", "xau_implication", "strength")}
                    for f in a.get("findings", [])
                ],
                "challenges": a.get("challenges", []),
                "missing": (a.get("data_quality") or {}).get("missing", []),
            }
        )
    present = {a["agent"] for a in agents} | ({"director"} if plan else set()) | ({"risk"} if risk else set())
    roles = [
        {"role": r, "agent": ag, "state": "non développé" if ag is None else "lancé" if ag in present else "non lancé"}
        for r, ag in DESK_ROLES
    ]

    computed = {}
    for p in sorted((run_dir / "computed").glob("*.json")):
        c = _read(p)
        if "module" in c:
            computed[c["module"]] = {"status": c.get("status"), "method_notes": c.get("method_notes", [])}
    cal = _read(run_dir / "computed" / "calendar.json") or {}
    dq = _read(run_dir / "data_quality.json") or {}
    decisions_path = run_dir / "decisions.jsonl"
    decisions = (
        [json.loads(x) for x in decisions_path.read_text(encoding="utf-8").splitlines() if x.strip()]
        if decisions_path.exists()
        else []
    )
    signals = None
    if plan:
        from ..desk.signals import build_cards
        from ..schemas.desk import LifecycleReport, ScenarioLabels, TrackingReport
        from ..schemas.risk_check import RiskCheckReport

        sl = run_dir / "scenario_labels.json"
        lp = run_dir / "lifecycle.json"
        signals = build_cards(
            plan,
            plan_file,
            ScenarioLabels.model_validate_json(sl.read_text(encoding="utf-8")) if sl.exists() else None,
            RiskCheckReport.model_validate(risk) if risk else None,
            TrackingReport.model_validate(tracking) if tracking else None,
            life=LifecycleReport.model_validate_json(lp.read_text(encoding="utf-8")) if lp.exists() else None,
        ).model_dump(mode="json")
    until = until or datetime.now(UTC)
    payload = bars_payload(bars, until)
    return {
        "desk_schema": "0.1",
        "generated_at": datetime.now(UTC).isoformat(),
        "run_id": run_dir.name,
        "as_of": plan.as_of.isoformat() if plan else None,
        "freeze": {
            "file": plan_file,
            "version": rec.version if rec else None,
            "sha256": rec.sha256 if rec else None,
            "frozen_at": rec.frozen_at.isoformat() if rec else None,
            "verify_errors": verify(run_dir) if rec else ["plan non gelé"],
        },
        "plan": (
            {k: v for k, v in plan.model_dump(mode="json").items() if k != "scenarios"} | {"scenarios": scenarios}
            if plan
            else NOT_FOUND
        ),
        "risk": {k: risk.get(k) for k in ("reference_price", "avoid_windows_paris", "daily_rules", "warnings")},
        "tracking": tracking or NOT_FOUND,
        "signals": signals or NOT_FOUND,
        "agents": agents,
        "roles": roles,
        "calendar": cal.get("events", []),
        "data_quality": {"status": dq.get("status"), "checks": dq.get("checks", [])},
        "computed": computed,
        "decisions": decisions,
        "journal": _read(run_dir / "journal.json") or NOT_FOUND,
        "bars": {"timeframe": "5m", "source": "xauusd_bars", "until": until.isoformat(), "data": payload},
    }
