"""Liquidité : equal highs/lows, pools de référence (veille, semaine, sessions), sweeps.

Définitions (paramètres dans settings.compute) :
- equal highs : ≥ 2 swing highs confirmés dans les N dernières barres dont l'écart max est
  ≤ tol = eq_tolerance_atr × ATR(TF). Niveau du pool = le plus haut des sommets. (symétrique)
- 'pierced' : dépassé par la dernière barre ou presque, moins de K barres écoulées depuis.
- un pool balayé puis franchi par K clôtures consécutives au-delà du niveau devient 'broken'
  (le sweep reste publié dans `sweeps`).
- sweep d'un pool côté achat (niveau L) : première barre postérieure à la formation dont le
  plus haut dépasse L + Y (Y = sweep_min_penetration_atr × ATR) ; si une clôture repasse
  sous L dans cette barre ou les K suivantes → 'swept', sinon → 'broken'. Rien → 'intact'.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from ..schemas.computed import ComputedLevel, LiquidityPool, SweepEvent, Timeframe
from .structure import find_swings


@dataclass
class PoolCandidate:
    id: str
    side: str  # buy_side | sell_side
    price: float
    timeframe: Timeframe | None
    source: str
    touches: int
    formed_at: datetime | None
    scope: str = "internal"


def equal_levels(df: pd.DataFrame, n: int, tol: float, lookback: int, tf: Timeframe) -> list[PoolCandidate]:
    if len(df) < 2 * n + 1:
        return []
    start = max(0, len(df) - lookback)
    piv = [p for p in find_swings(df, n) if p.idx >= start]
    out: list[PoolCandidate] = []
    for kind, side, label in (("high", "buy_side", "eqh"), ("low", "sell_side", "eql")):
        pts = sorted((p for p in piv if p.kind == kind), key=lambda p: p.price)
        groups: list[list[int]] = []
        for k, p in enumerate(pts):
            if groups and p.price - pts[groups[-1][0]].price <= tol:
                groups[-1].append(k)
            else:
                groups.append([k])
        for g in groups:
            if len(g) < 2:
                continue
            members = [pts[k] for k in g]
            price = max(m.price for m in members) if kind == "high" else min(m.price for m in members)
            last_idx = max(m.idx for m in members) + n  # confirmation du dernier sommet
            out.append(
                PoolCandidate(
                    id=f"{label}_{tf.lower()}_{len([o for o in out if o.side == side])}",
                    side=side,
                    price=price,
                    timeframe=tf,
                    source="equal_highs" if kind == "high" else "equal_lows",
                    touches=len(members),
                    formed_at=pd.Timestamp(df["end"].iloc[last_idx]).to_pydatetime(),
                )
            )
    return out


def evaluate_pool(
    pool: PoolCandidate, bars: pd.DataFrame, pen: float, k: int, tf: Timeframe
) -> tuple[str, SweepEvent | None]:
    after = bars if pool.formed_at is None else bars.loc[bars["time"] >= pd.Timestamp(pool.formed_at)]
    after = after.reset_index(drop=True)
    L = pool.price
    for j in range(len(after)):
        hi, lo = float(after["high"].iloc[j]), float(after["low"].iloc[j])
        pierced = hi > L + pen if pool.side == "buy_side" else lo < L - pen
        if not pierced:
            continue
        for m in range(j, min(j + k + 1, len(after))):
            c = float(after["close"].iloc[m])
            if (pool.side == "buy_side" and c < L) or (pool.side == "sell_side" and c > L):
                extreme = (
                    float(after["high"].iloc[j : m + 1].max())
                    if pool.side == "buy_side"
                    else float(after["low"].iloc[j : m + 1].min())
                )
                ev = SweepEvent(
                    pool_id=pool.id,
                    side=pool.side,  # type: ignore[arg-type]
                    level=L,
                    extreme=extreme,
                    penetration=abs(extreme - L),
                    sweep_time=pd.Timestamp(after["time"].iloc[j]).to_pydatetime(),
                    reclaim_time=pd.Timestamp(after["end"].iloc[m]).to_pydatetime(),
                    timeframe=tf,
                )
                # après le sweep : K clôtures consécutives au-delà du niveau = niveau accepté → cassé
                closes = after["close"].to_numpy()[m + 1 :]
                beyond = (closes > L) if pool.side == "buy_side" else (closes < L)
                run = 0
                for b in beyond:
                    run = run + 1 if b else 0
                    if run >= k:
                        return "broken", ev
                return "swept", ev
        if j + k + 1 <= len(after):
            return "broken", None
        return "pierced", None  # dépassé, mais K barres pas encore écoulées : issue indécise
    return "intact", None


def classify_scope(pool: PoolCandidate, pdl: float | None, pdh: float | None) -> str:
    if pool.source in ("prev_day_high", "prev_day_low", "prev_week_high", "prev_week_low"):
        return "external"
    if pdl is not None and pdh is not None and not (pdl <= pool.price <= pdh):
        return "external"
    return "internal"


def to_outputs(
    cands: list[tuple[PoolCandidate, str, SweepEvent | None]], pdl: float | None, pdh: float | None
) -> tuple[list[LiquidityPool], list[SweepEvent], list[ComputedLevel]]:
    pools: list[LiquidityPool] = []
    sweeps: list[SweepEvent] = []
    levels: list[ComputedLevel] = []
    for c, status, ev in cands:
        pools.append(
            LiquidityPool(
                id=c.id,
                side=c.side,  # type: ignore[arg-type]
                price=c.price,
                timeframe=c.timeframe,
                source=c.source,
                touches=c.touches,
                scope=classify_scope(c, pdl, pdh),  # type: ignore[arg-type]
                status=status,  # type: ignore[arg-type]
                formed_at=c.formed_at,
            )
        )
        if ev:
            sweeps.append(ev)
        if c.source in ("equal_highs", "equal_lows"):
            levels.append(
                ComputedLevel(
                    id=c.id,
                    price=c.price,
                    kind=c.source,  # type: ignore[arg-type]
                    timeframe=c.timeframe,
                    time=c.formed_at,
                    label=f"{'Equal highs' if c.side == 'buy_side' else 'Equal lows'} {c.timeframe} "
                    f"({c.touches} touches)",
                    status=status,  # type: ignore[arg-type]
                )
            )
    return pools, sweeps, levels
