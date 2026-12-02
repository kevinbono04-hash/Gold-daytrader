"""Journées d'évaluation : prix de référence (07:00 Paris), issue (17:00 New York), régimes, tendances.

Tout est calculé sans look-ahead : la tendance et les régimes d'un jour n'utilisent que des
barres complètes avant 07:00 Paris ; l'issue n'est lue qu'après.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ..compute.bars import complete_only, resample
from ..compute.structure import find_swings
from ..market_hours import NEW_YORK, market_is_open
from ..quant.market import ns

PARIS = ZoneInfo("Europe/Paris")


def trend_series(df: pd.DataFrame, n: int) -> np.ndarray:
    """Tendance après la clôture de chaque barre (+1 haussier, −1 baissier, 0 indéfini).

    Même logique que compute.structure.analyze_structure (cassure en clôture du dernier swing
    confirmé), calculée en une passe : la valeur à l'index i n'utilise que les barres ≤ i.
    """
    piv = find_swings(df, n)
    by_confirm: dict[int, list[tuple[str, float]]] = {}
    for p in piv:
        by_confirm.setdefault(p.idx + n, []).append((p.kind, p.price))
    closes = df["close"].to_numpy()
    out = np.zeros(len(df), dtype=int)
    trend = 0
    hi: float | None = None
    lo: float | None = None
    hi_broken = lo_broken = True
    for i in range(len(df)):
        c = float(closes[i])
        if hi is not None and not hi_broken and c > hi:
            trend, hi_broken = 1, True
        if lo is not None and not lo_broken and c < lo:
            trend, lo_broken = -1, True
        for kind, price in by_confirm.get(i, []):
            if kind == "high":
                hi, hi_broken = price, False
            else:
                lo, lo_broken = price, False
        out[i] = trend
    return out


@dataclass(frozen=True)
class Day:
    day: date
    as_of: datetime
    end: datetime
    ref_price: float
    close_end: float
    y: int | None  # 1 hausse, 0 baisse, None égalité / indisponible
    trend_4h: int
    trend_1h: int
    vol_regime: str
    trend_regime: str
    atr_1d: float


def build_days(m5: pd.DataFrame, h1: pd.DataFrame, start: date, end: date, swing_n: dict[str, int]) -> list[Day]:
    """m5 / h1 : barres normalisées (time, available_at, open, high, low, close)."""
    t5 = ns(m5["time"])
    end5 = t5 + 5 * 60 * 10**9
    c5 = m5["close"].to_numpy()
    f1h = complete_only(resample(h1, "1H"))
    f4h = complete_only(resample(h1, "4H"))
    fd = complete_only(resample(h1, "1D"))
    tr1, tr4 = trend_series(f1h, swing_n["1H"]), trend_series(f4h, swing_n["4H"])
    e1, e4, ed = ns(f1h["end"]), ns(f4h["end"]), ns(fd["end"])
    tr_d = pd.concat(
        [fd["high"] - fd["low"], (fd["high"] - fd["close"].shift()).abs(), (fd["low"] - fd["close"].shift()).abs()],
        axis=1,
    ).max(axis=1)
    atr_d = tr_d.ewm(alpha=1 / 14, adjust=False).mean().to_numpy()
    out: list[Day] = []
    d = start
    while d <= end:
        as_of = datetime.combine(d, time(7, 0), PARIS)
        ny_end = datetime.combine(d, time(17, 0), NEW_YORK)
        if d.weekday() < 5 and market_is_open(as_of):
            a = pd.Timestamp(as_of).value
            b = pd.Timestamp(ny_end).value
            i_ref = int(np.searchsorted(end5, a, side="right")) - 1
            i_end = int(np.searchsorted(end5, b, side="right")) - 1
            k1 = int(np.searchsorted(e1, a, side="right")) - 1
            k4 = int(np.searchsorted(e4, a, side="right")) - 1
            kd = int(np.searchsorted(ed, a, side="right")) - 1
            if (
                i_ref >= 0
                and i_end > i_ref
                and k1 >= 0
                and k4 >= 0
                and kd >= 120
                and end5[i_end] > a + 6 * 3600 * 10**9
            ):
                ref, close = float(c5[i_ref]), float(c5[i_end])
                hist = atr_d[kd - 119 : kd + 1]
                q1, q2 = np.quantile(hist, [1 / 3, 2 / 3])
                vol = "basse" if atr_d[kd] <= q1 else "haute" if atr_d[kd] > q2 else "moyenne"
                r20 = float(fd["close"].iloc[kd] - fd["close"].iloc[kd - 20])
                trend_reg = "plat" if abs(r20) < atr_d[kd] else ("hausse" if r20 > 0 else "baisse")
                out.append(
                    Day(
                        d,
                        as_of,
                        ny_end,
                        ref,
                        close,
                        None if close == ref else int(close > ref),
                        int(tr4[k4]),
                        int(tr1[k1]),
                        vol,
                        trend_reg,
                        float(atr_d[kd]),
                    )
                )
        d += timedelta(days=1)
    return out
