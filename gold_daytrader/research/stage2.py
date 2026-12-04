"""Étape 2 : comparaison appariée A (règle naïve) / B (Director seul) / C (multi-agents).

1. `freeze` : empreinte SHA-256 de chaque plan_B.json / plan_C.json (et du brouillon de C),
   enregistrée AVANT tout calcul d'issue (docs/phase5b/results/plans_manifest.json).
2. `evaluate` : vérifie les empreintes, puis calcule les issues (mêmes données, mêmes règles).

Le brouillon de C (`plan_C_draft.json`, avant contradicteur) est évalué à titre **exploratoire**
seulement : il ne compte pour aucun critère (S1/S2/S3) et sert à mesurer l'effet du contradicteur.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np

from ..quant.market import load_market
from ..quant.run import load_setups
from ..schemas.config import load_config
from ..schemas.plan import Plan
from .days import Day
from .engine import evaluate_scenario, index_signals, load_catalog
from .metrics import accuracy, brier, bss_with_ci, p_up, paired_diff_ci, trade_stats
from .stage1 import SignalBank, a_bias

SYSTEMS = ("B", "C")
EXPLORATORY = {"C_brouillon": "plan_C_draft.json"}  # hors critères
PLAN_GLOB = ("plan_B.json", "plan_C.json", "plan_C_draft.json")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def freeze(root: Path, out: Path) -> dict[str, str]:
    files = sorted(p for name in PLAN_GLOB for p in root.glob(f"*/{name}"))
    manifest = {str(p.relative_to(root)): sha256(p) for p in files}
    out.write_text(json.dumps({"cree_le": datetime.now().astimezone().isoformat(), "plans": manifest}, indent=1) + "\n")
    return manifest


def load_plan(path: Path) -> Plan:
    plan = Plan.model_validate_json(path.read_text(encoding="utf-8"))
    if plan.schema_version != "1.1":
        raise ValueError(f"{path} : plan v1.1 attendu")
    return plan


def evaluate_stage2(
    root: Path, days: list[Day], stage1: dict[str, Any], m5_bars: Any, manifest_path: Path
) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text())["plans"]
    for rel, h in manifest.items():
        if sha256(root / rel) != h:
            raise RuntimeError(f"plan modifié après gel : {rel}")
    cfg = load_config("config")
    setups = load_setups("config/setups.yaml")
    catalog = load_catalog()
    tick = cfg.risk.contract.tick_size
    c = setups.common
    p0 = float(stage1["systeme_A"]["p0_entrainement"])
    conf_a = float(stage1["systeme_A"]["confiance_apprise_entrainement"])
    params = stage1["params_test"]
    mk = load_market(m5_bars, c.atr_period)
    bank = SignalBank(mk, setups, cfg.settings)
    idx = {s: index_signals(bank.get(s, params[s]), mk.m5) for s in params}
    by_day = {d.day: d for d in days}
    rows: list[dict[str, Any]] = []
    for run in sorted(p for p in root.iterdir() if p.is_dir()):
        dd = by_day.get(date.fromisoformat(run.name))
        if dd is None or dd.y is None:
            continue
        row: dict[str, Any] = {
            "jour": run.name,
            "y": dd.y,
            "regime_vol": dd.vol_regime,
            "regime_tendance": dd.trend_regime,
        }
        ba = a_bias(dd, conf_a)
        scen_a = (
            []
            if ba == "undecided"
            else [(s, "long" if ba == "bullish" else "short") for s in params if catalog[s]["status"] != "quarantined"]
        )
        entries = {"A": (ba, 100 * conf_a, scen_a, "no_trade" if ba == "undecided" else ba)}
        plan_files = {sysname: f"plan_{sysname}.json" for sysname in SYSTEMS} | EXPLORATORY
        for sysname, fname in plan_files.items():
            f = run / fname
            if f.exists():
                pl = load_plan(f)
                entries[sysname] = (
                    pl.bias,
                    pl.confidence_pct,
                    [(s.setup_id, s.direction) for s in pl.catalog_scenarios],
                    pl.decision or "",
                )
        for name, (bias, conf, scen, decision) in entries.items():
            outs = []
            for setup_id, direction in scen:
                o = evaluate_scenario(
                    setup_id,
                    direction,
                    dd.as_of,
                    dd.end,
                    idx.get(setup_id, (np.array([], dtype=np.int64), [])),
                    mk.m5,
                    catalog,
                    c.max_hold_bars,
                    c.slippage_points * tick,
                    c.spread_assumption_points * tick,
                )
                outs.append(
                    {
                        "setup": setup_id,
                        "direction": direction,
                        "statut": o.status,
                        "r": o.r,
                        "conditions": o.conditions,
                    }
                )
            row[name] = {
                "biais": bias,
                "confiance": conf if bias != "undecided" else None,
                "decision": decision,
                "p_up": p_up(bias, conf, p0),
                "scenarios": outs,
                "r_jour": round(sum(x["r"] for x in outs if x["statut"] == "trade"), 4),
            }
        rows.append(row)
    common = [r for r in rows if all(s in r for s in ("A", *SYSTEMS))]
    res: dict[str, Any] = {"jours_communs": len(common), "p0": p0, "systemes": {}, "comparaisons": {}, "detail": rows}
    y = [r["y"] for r in common]
    explo = [s for s in EXPLORATORY if common and all(s in r for r in common)]
    for s in ("A", *SYSTEMS, *explo):
        p = [r[s]["p_up"] for r in common]
        trades = [o["r"] for r in common for o in r[s]["scenarios"] if o["statut"] == "trade"]
        bss, ci = bss_with_ci(p, y, p0) if common else (None, None)
        res["systemes"][s] = {
            **accuracy([r[s]["biais"] for r in common], y),
            "brier": round(brier(p, y), 4) if common else None,
            "bss": bss,
            "bss_ic95": ci,
            "decisions": {
                k: sum(1 for r in common if r[s]["decision"] == k)
                for k in ("bullish", "bearish", "neutral", "no_trade")
            },
            "scenarios_proposes": sum(len(r[s]["scenarios"]) for r in common),
            "trades_confirmes": trade_stats(trades),
        }
    pairs = [("C", "A"), ("C", "B"), ("B", "A")] + [("C", e) for e in explo]
    for a, b in pairs:
        if not common:
            break

        def sq(s: str) -> list[float]:
            return [float((r[s]["p_up"] - r["y"]) ** 2) for r in common]

        res["comparaisons"][f"{a}-{b}"] = {
            "diff_brier (négatif = {a} meilleur)".replace("{a}", a): paired_diff_ci(sq(a), sq(b)),
            "diff_r_par_jour (positif = {a} meilleur)".replace("{a}", a): paired_diff_ci(
                [r[a]["r_jour"] for r in common], [r[b]["r_jour"] for r in common]
            ),
        }
    res["exploratoire"] = {e: "évalué hors critères (effet du contradicteur)" for e in explo}
    return res
