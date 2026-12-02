"""Profil de marché : TPO (temps passé par prix) ou volume si le volume existe.

Sans volume (cas Twelve Data), le profil est un TPO : chaque barre 5m ajoute 1 unité à chaque
case de prix qu'elle touche. Avec volume, la barre répartit son volume uniformément sur ces cases.
- POC : case de plus forte valeur (égalité → la plus proche du milieu du range).
- Zone de valeur : on part du POC et on ajoute la case voisine (au-dessus ou au-dessous) de plus
  forte valeur jusqu'à atteindre value_area_pct % du total (égalité → au-dessus).
- Prix publiés = CENTRE des cases. HVN/LVN = maxima/minima locaux du profil lissé (3 cases).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd


@dataclass
class ProfileResult:
    method: Literal["tpo", "volume"]
    bin_size: float
    poc: float
    vah: float
    val: float
    hvn: list[float]
    lvn: list[float]
    counts: np.ndarray
    base: float


def build_profile(bars: pd.DataFrame, bin_size: float, va_pct: float, nodes: int) -> ProfileResult | None:
    if bars.empty:
        return None
    base = math.floor(float(bars["low"].min()) / bin_size) * bin_size
    top = float(bars["high"].max())
    nb = math.floor((top - base) / bin_size) + 1
    counts = np.zeros(nb)
    vol = bars["tick_volume"]
    method: Literal["tpo", "volume"] = "volume" if vol.notna().any() and float(vol.fillna(0).sum()) > 0 else "tpo"
    for lo, hi, v in zip(bars["low"], bars["high"], vol.fillna(0), strict=True):
        a = math.floor((float(lo) - base) / bin_size)
        b = min(math.floor((float(hi) - base) / bin_size), nb - 1)
        w = 1.0 if method == "tpo" else float(v) / (b - a + 1)
        counts[a : b + 1] += w
    center = (nb - 1) / 2
    mx = counts.max()
    poc_i = min((i for i in range(nb) if counts[i] == mx), key=lambda i: (abs(i - center), i))
    target = counts.sum() * va_pct / 100
    lo_i = hi_i = poc_i
    acc = counts[poc_i]
    while acc < target and (lo_i > 0 or hi_i < nb - 1):
        up = counts[hi_i + 1] if hi_i < nb - 1 else -1.0
        dn = counts[lo_i - 1] if lo_i > 0 else -1.0
        if up >= dn:
            hi_i += 1
            acc += up
        else:
            lo_i -= 1
            acc += dn

    def price(i: int) -> float:
        return round(base + (i + 0.5) * bin_size, 6)

    smooth = np.convolve(counts, np.ones(3) / 3, mode="same")
    peaks = [i for i in range(1, nb - 1) if smooth[i] > smooth[i - 1] and smooth[i] >= smooth[i + 1] and i != poc_i]
    troughs = [i for i in range(1, nb - 1) if smooth[i] < smooth[i - 1] and smooth[i] <= smooth[i + 1]]
    hvn = [price(i) for i in sorted(peaks, key=lambda i: -smooth[i])[:nodes]]
    lvn = [price(i) for i in sorted(troughs, key=lambda i: smooth[i])[:nodes]]
    return ProfileResult(
        method, bin_size, price(poc_i), price(hi_i), price(lo_i), sorted(hvn), sorted(lvn), counts, base
    )
