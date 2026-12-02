"""Évaluation d'un scénario du catalogue sur une journée : un trade n'est compté que si le
déclencheur ET toutes les confirmations obligatoires ont été observés par le code.

Les signaux viennent des détecteurs causaux de gold_daytrader.quant.setups (une décision à
l'instant t n'utilise que des barres complètes ≤ t ; testé par troncature).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from ..quant.market import ns
from ..quant.sim import Signal, simulate

REQUIRED: dict[str, tuple[str, ...]] = {
    "va_rejection": ("wick_beyond_edge", "close_back_inside", "rr_to_poc"),
    "asia_break": ("asia_range", "break_close"),
    "eq_sweep": ("pool", "sweep", "reclaim", "trigger_close"),
    "bos_retest": ("bos", "retest", "close_back"),
}


def load_catalog(path: Path | str = "config/setups_catalog.yaml") -> dict[str, dict[str, object]]:
    data: dict[str, dict[str, object]] = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["setups"]
    return data


def active_setups(catalog: dict[str, dict[str, object]]) -> list[str]:
    return [k for k, v in catalog.items() if v.get("status") != "quarantined"]


@dataclass
class ScenarioOutcome:
    setup_id: str
    direction: str
    status: str  # trade | pas de déclencheur | abstention : <raison> | refusé : <raison>
    conditions: list[tuple[str, str]] = field(default_factory=list)
    entry_time: str | None = None
    entry: float | None = None
    stop: float | None = None
    target: float | None = None
    exit_price: float | None = None
    exit_reason: str | None = None
    r: float | None = None


def index_signals(signals: list[Signal], m5: pd.DataFrame) -> tuple[np.ndarray, list[Signal]]:
    ends = ns(m5["time"]) + 5 * 60 * 10**9
    order = sorted(signals, key=lambda s: s.entry_i)
    return np.array([ends[s.entry_i] for s in order], dtype=np.int64), order


def evaluate_scenario(
    setup_id: str,
    direction: str,
    as_of: datetime,
    end: datetime,
    indexed: tuple[np.ndarray, list[Signal]],
    m5: pd.DataFrame,
    catalog: dict[str, dict[str, object]],
    max_hold: int,
    slip: float,
    spread: float,
    blackouts: list[tuple[datetime, datetime]] | None = None,
) -> ScenarioOutcome:
    if setup_id not in catalog:
        return ScenarioOutcome(setup_id, direction, "refusé : setup hors catalogue")
    if catalog[setup_id].get("status") == "quarantined":
        return ScenarioOutcome(setup_id, direction, "refusé : setup en quarantaine")
    d = 1 if direction == "long" else -1
    times, sigs = indexed
    a, b = pd.Timestamp(as_of).value, pd.Timestamp(end).value
    lo, hi = int(np.searchsorted(times, a, side="right")), int(np.searchsorted(times, b, side="right"))
    for s, t in zip(sigs[lo:hi], times[lo:hi], strict=True):
        if s.direction != d:
            continue
        names = {c for c, _ in s.trace}
        missing = [c for c in REQUIRED[setup_id] if c not in names]
        if missing:  # ne devrait pas arriver : les détecteurs n'émettent que des signaux complets
            return ScenarioOutcome(setup_id, direction, f"refusé : confirmations absentes {missing}", list(s.trace))
        entry_ts = pd.Timestamp(int(t), tz="UTC")
        if blackouts and any(b0 <= entry_ts.to_pydatetime() <= b1 for b0, b1 in blackouts):
            return ScenarioOutcome(
                setup_id, direction, "abstention : entrée en fenêtre de blackout", list(s.trace), entry_ts.isoformat()
            )
        tr = simulate(s, m5, max_hold, slip, spread)
        if tr is None:
            return ScenarioOutcome(setup_id, direction, "refusé : géométrie invalide", list(s.trace))
        return ScenarioOutcome(
            setup_id, direction, "trade", list(s.trace), entry_ts.isoformat(), round(s.entry + d * slip, 4),
            round(s.stop, 4), round(s.target, 4), round(tr.exit_price, 4), tr.exit_reason, tr.r,
        )  # fmt: skip
    return ScenarioOutcome(setup_id, direction, "pas de déclencheur")
