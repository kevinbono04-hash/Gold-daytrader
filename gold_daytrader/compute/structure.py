"""Structure de marché : swings (fractales), BOS / CHoCH, tendance par timeframe.

Définitions (testables, sans look-ahead) :
- swing high en i : high[i] > max(high[i-n..i-1]) et high[i] >= max(high[i+1..i+n]) ;
  il n'est CONFIRMÉ qu'à la clôture de la barre i+n (avant, il n'existe pas).
- cassure haussière : première CLÔTURE au-dessus du dernier swing high confirmé et non cassé.
  Si la tendance était baissière → CHoCH haussier ; sinon → BOS haussier. Symétrique en baisse.
- tendance : direction de la dernière cassure ('undefined' tant qu'il n'y en a pas).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd

from ..schemas.computed import ComputedLevel, StructureEvent, Swing, TimeframeStructure, Trend


@dataclass
class _Pivot:
    idx: int
    kind: str  # "high" | "low"
    price: float


def find_swings(df: pd.DataFrame, n: int) -> list[_Pivot]:
    """Pivots fractals (indices de barres) ; la confirmation est à idx + n."""
    highs, lows = df["high"].to_numpy(), df["low"].to_numpy()
    out: list[_Pivot] = []
    for i in range(n, len(df) - n):
        if highs[i] > highs[i - n : i].max() and highs[i] >= highs[i + 1 : i + n + 1].max():
            out.append(_Pivot(i, "high", float(highs[i])))
        if lows[i] < lows[i - n : i].min() and lows[i] <= lows[i + 1 : i + n + 1].min():
            out.append(_Pivot(i, "low", float(lows[i])))
    return out


def _ts(df: pd.DataFrame, i: int, col: str = "time") -> pd.Timestamp:
    return pd.Timestamp(df[col].iloc[i])


def analyze_structure(
    df: pd.DataFrame, n: int
) -> tuple[Trend, list[Swing], list[StructureEvent], Swing | None, Swing | None]:
    """Parcourt les barres dans l'ordre ; chaque swing n'est utilisable qu'après sa confirmation."""
    pivots = find_swings(df, n)
    by_confirm: dict[int, list[_Pivot]] = {}
    for p in pivots:
        by_confirm.setdefault(p.idx + n, []).append(p)
    closes = df["close"].to_numpy()
    trend: Trend = "undefined"
    swings: list[Swing] = []
    events: list[StructureEvent] = []
    last_high: _Pivot | None = None
    last_low: _Pivot | None = None
    high_broken = low_broken = True

    def to_swing(p: _Pivot) -> Swing:
        return Swing(
            kind="high" if p.kind == "high" else "low",
            price=p.price,
            time=_ts(df, p.idx).to_pydatetime(),
            confirmed_at=_ts(df, p.idx + n, "end").to_pydatetime(),
        )

    for i in range(len(df)):
        # 1) cassures sur la clôture de la barre i, avec les swings confirmés AVANT i
        c = float(closes[i])
        if last_high is not None and not high_broken and c > last_high.price:
            etype: Literal["bos", "choch"] = "choch" if trend == "bearish" else "bos"
            events.append(
                StructureEvent(
                    type=etype,
                    direction="bullish",
                    level=last_high.price,
                    swing_time=_ts(df, last_high.idx).to_pydatetime(),
                    break_time=_ts(df, i, "end").to_pydatetime(),
                    close=c,
                )
            )
            trend, high_broken = "bullish", True
        if last_low is not None and not low_broken and c < last_low.price:
            etype = "choch" if trend == "bullish" else "bos"
            events.append(
                StructureEvent(
                    type=etype,
                    direction="bearish",
                    level=last_low.price,
                    swing_time=_ts(df, last_low.idx).to_pydatetime(),
                    break_time=_ts(df, i, "end").to_pydatetime(),
                    close=c,
                )
            )
            trend, low_broken = "bearish", True
        # 2) swings confirmés à la clôture de i (utilisables à partir de i+1)
        for p in by_confirm.get(i, []):
            swings.append(to_swing(p))
            if p.kind == "high":
                last_high, high_broken = p, False
            else:
                last_low, low_broken = p, False

    sh = next((s for s in reversed(swings) if s.kind == "high"), None)
    sl = next((s for s in reversed(swings) if s.kind == "low"), None)
    return trend, swings, events, sh, sl


def timeframe_structure(
    tf: str, df: pd.DataFrame, n: int, history: int
) -> tuple[TimeframeStructure, list[ComputedLevel]]:
    trend, swings, events, sh, sl = analyze_structure(df, n)
    out = TimeframeStructure(
        timeframe=tf,  # type: ignore[arg-type]
        bars=len(df),
        trend=trend,
        last_swing_high=sh,
        last_swing_low=sl,
        recent_swings=swings[-history:],
        recent_events=events[-history:],
    )
    key = tf.lower()
    levels: list[ComputedLevel] = []
    for k, s in enumerate(reversed(swings[-history:])):
        levels.append(
            ComputedLevel(
                id=f"swing_{s.kind}_{key}_{k}",
                price=s.price,
                kind="swing_high" if s.kind == "high" else "swing_low",
                timeframe=tf,  # type: ignore[arg-type]
                time=s.confirmed_at,
                label=f"Swing {'haut' if s.kind == 'high' else 'bas'} {tf} ({s.time:%d/%m %H:%M} UTC)",
            )
        )
    if events:
        e = events[-1]
        levels.append(
            ComputedLevel(
                id=f"last_break_{key}",
                price=e.level,
                kind=e.type,
                timeframe=tf,  # type: ignore[arg-type]
                time=e.break_time,
                label=f"Dernier {e.type.upper()} {'haussier' if e.direction == 'bullish' else 'baissier'} {tf}",
            )
        )
    return out, levels


def trend_conflicts(tfs: list[TimeframeStructure]) -> list[str]:
    out: list[str] = []
    defined = [t for t in tfs if t.trend != "undefined"]
    for i, a in enumerate(defined):
        for b in defined[i + 1 :]:
            if a.trend != b.trend:
                out.append(f"{a.timeframe} {a.trend} vs {b.timeframe} {b.trend}")
    return out
