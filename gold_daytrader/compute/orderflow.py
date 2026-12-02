"""Order flow PROXY : CVD approximé par barre et divergences.

Méthode (proxy, jamais le flux global) : delta d'une barre = tick_volume × signe(close − open)
(0 si close = open). CVD = somme cumulée sur la journée de trading. C'est une approximation
grossière de la « tick rule » faute de ticks. Sans volume, le module renvoie 'not_available'.
Divergence baissière : 2 derniers swing highs 5m en plus haut plus haut alors que le CVD à ces
barres fait un plus haut plus bas (symétrique en haussier).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..schemas.computed import Divergence
from .structure import find_swings

NEEDED_FOR_CONFIRMATION = [
    "Time & Sales GC/MGC (CME) avec côté agresseur, pour un delta réel",
    "Volume réel des futures (et non des ticks broker OTC)",
    "Carnet d'ordres (DOM) pour confirmer une absorption",
]


def has_volume(bars: pd.DataFrame) -> bool:
    v = bars["tick_volume"]
    return bool(v.notna().any() and float(v.fillna(0).sum()) > 0)


def bar_delta(bars: pd.DataFrame) -> pd.Series:
    return bars["tick_volume"].fillna(0) * np.sign(bars["close"] - bars["open"])


def cvd(bars: pd.DataFrame) -> pd.Series:
    return bar_delta(bars).cumsum()


def divergences(bars: pd.DataFrame, n: int) -> list[Divergence]:
    c = cvd(bars).to_numpy()
    piv = find_swings(bars, n)
    out: list[Divergence] = []
    for kind in ("high", "low"):
        pts = [p for p in piv if p.kind == kind][-2:]
        if len(pts) < 2:
            continue
        a, b = pts
        ca, cb = float(c[a.idx]), float(c[b.idx])
        t = (
            pd.Timestamp(bars["time"].iloc[a.idx]).to_pydatetime(),
            pd.Timestamp(bars["time"].iloc[b.idx]).to_pydatetime(),
        )
        if kind == "high" and b.price > a.price and cb < ca:
            out.append(Divergence(type="bearish", price_points=(a.price, b.price), cvd_points=(ca, cb), times=t))
        if kind == "low" and b.price < a.price and cb > ca:
            out.append(Divergence(type="bullish", price_points=(a.price, b.price), cvd_points=(ca, cb), times=t))
    return out
