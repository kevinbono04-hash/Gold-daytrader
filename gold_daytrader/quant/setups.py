"""Détecteurs des 4 setups (docs/setups.md). Chaque décision n'utilise que des barres complètes."""

from __future__ import annotations

import bisect
import itertools
from collections.abc import Mapping
from datetime import datetime

import numpy as np
import pandas as pd

from ..compute.sessions import session_windows, trading_day
from ..compute.structure import analyze_structure, find_swings
from ..compute.volume_profile import build_profile
from ..schemas.config import Settings
from .market import Market, ns
from .sim import Signal

P = Mapping[str, float]


def _iso(t: object) -> str:
    return pd.Timestamp(t).isoformat()  # type: ignore[arg-type]


def _atr(mk: Market, k: int) -> float:
    return float(mk.atr15[k]) if k >= 0 and not np.isnan(mk.atr15[k]) else float("nan")


def eq_sweep(mk: Market, p: P, swing_n: int) -> list[Signal]:
    m15, m5 = mk.m15, mk.m5
    H, L, C = (m15[c].to_numpy() for c in ("high", "low", "close"))
    c5 = m5["close"].to_numpy()
    piv = sorted(find_swings(m15, swing_n), key=lambda q: q.idx)
    piv_idx = [q.idx for q in piv]  # fenêtre glissante : [k − lb, k − swing_n) — identique au filtre précédent
    out: list[Signal] = []
    used: set[tuple[int, float]] = set()
    lb, recl, win = int(p["eq_lookback_bars"]), int(p["reclaim_bars"]), int(p["trigger_window_bars"])
    for k in range(len(m15)):
        atr = _atr(mk, k - 1)
        if np.isnan(atr):
            continue
        tol, pen, buf = p["eq_tolerance_atr"] * atr, p["sweep_pen_atr"] * atr, p["stop_buffer_atr"] * atr
        recent = [q for q in piv[bisect.bisect_left(piv_idx, k - lb) : bisect.bisect_left(piv_idx, k - swing_n)]]
        for kind, d in (("high", -1), ("low", 1)):
            pts = sorted(q.price for q in recent if q.kind == kind)
            groups: list[list[float]] = []
            for x in pts:
                if groups and x - groups[-1][0] <= tol:
                    groups[-1].append(x)
                else:
                    groups.append([x])
            for g in groups:
                if len(g) < 2:
                    continue
                lvl = max(g) if kind == "high" else min(g)
                key = (d, round(lvl, 2))
                if key in used:
                    continue
                pierced = H[k] > lvl + pen if d == -1 else L[k] < lvl - pen
                if not pierced:
                    continue
                used.add(key)
                for m in range(k, min(k + recl, len(m15))):
                    if (d == -1 and C[m] < lvl) or (d == 1 and C[m] > lvl):
                        extreme = float(H[k : m + 1].max()) if d == -1 else float(L[k : m + 1].min())
                        start = int(mk.m5_last_of_15[m]) + 1
                        sweep_ref = L[k] if d == -1 else H[k]
                        for j in range(start, min(start + win, len(m5))):
                            if (d == -1 and c5[j] < sweep_ref) or (d == 1 and c5[j] > sweep_ref):
                                stop = extreme + buf if d == -1 else extreme - buf
                                entry = float(c5[j])
                                tgt = entry + d * p["target_r"] * abs(entry - stop)
                                trace = (
                                    ("pool", _iso(m15["end"].iloc[max(q.idx for q in recent) + swing_n])),
                                    ("sweep", _iso(m15["time"].iloc[k])),
                                    ("reclaim", _iso(m15["end"].iloc[m])),
                                    ("trigger_close", _iso(m5["end"].iloc[j])),
                                )
                                out.append(Signal("eq_sweep", j, d, entry, stop, tgt, trace))
                                break
                        break
    return out


def _day_labels(times: pd.Series) -> np.ndarray:
    return np.array([trading_day(t.to_pydatetime()) for t in times])


def va_rejection(mk: Market, p: P) -> list[Signal]:
    m15, m5 = mk.m15, mk.m5
    days15 = _day_labels(m15["time"])
    days5 = _day_labels(m5["time"])
    uniq = sorted(set(days15))
    out: list[Signal] = []
    for prev, day in itertools.pairwise(uniq):
        prof = build_profile(m5.loc[days5 == prev], 1.0, 70, 0)
        if prof is None:
            continue
        done = {1: False, -1: False}
        for k in np.flatnonzero(days15 == day):
            atr = _atr(mk, int(k) - 1)
            if np.isnan(atr):
                continue
            h, lo, c = float(m15["high"].iloc[k]), float(m15["low"].iloc[k]), float(m15["close"].iloc[k])
            for d, edge in ((-1, prof.vah), (1, prof.val)):
                if done[d]:
                    continue
                rejected = (
                    (h > edge + p["pen_atr"] * atr and c < edge)
                    if d == -1
                    else (lo < edge - p["pen_atr"] * atr and c > edge)
                )
                if not rejected:
                    continue
                stop = h + p["stop_buffer_atr"] * atr if d == -1 else lo - p["stop_buffer_atr"] * atr
                rr = (c - prof.poc) / (stop - c) if d == -1 else (prof.poc - c) / (c - stop)
                if rr >= p["min_rr"]:
                    t_end = _iso(m15["end"].iloc[k])
                    trace = (
                        ("prev_day_profile", _iso(m15["time"].iloc[k])),
                        ("wick_beyond_edge", t_end),
                        ("close_back_inside", t_end),
                        ("rr_to_poc", t_end),
                    )
                    out.append(Signal("va_rejection", int(mk.m5_last_of_15[k]), d, c, stop, prof.poc, trace))
                    done[d] = True
    return out


def asia_break(mk: Market, p: P, settings: Settings) -> list[Signal]:
    m15, m5 = mk.m15, mk.m5
    out: list[Signal] = []
    dates = sorted({t.date() for t in m15["time"].dt.tz_convert("Europe/Paris")})
    t15 = m15["time"]
    for day in dates:
        win = {n: (a, b) for n, a, b in session_windows(day, settings)}
        if "asia" not in win or "london" not in win:
            continue
        a0, a1 = (pd.Timestamp(x) for x in win["asia"])
        l0 = pd.Timestamp(win["london"][0])
        l1 = l0 + pd.Timedelta(minutes=p["window_minutes"])
        asia = m5.loc[(m5["time"] >= a0) & (m5["time"] < a1)]
        if len(asia) < 12:
            continue
        ah, al = float(asia["high"].max()), float(asia["low"].min())
        for k in np.flatnonzero((t15 >= l0) & (m15["end"] <= l1)):
            atr = _atr(mk, int(k) - 1)
            if np.isnan(atr):
                continue
            c = float(m15["close"].iloc[k])
            d = 1 if c > ah + p["break_pen_atr"] * atr else (-1 if c < al - p["break_pen_atr"] * atr else 0)
            if d == 0:
                continue
            stop = (
                float(m15["low"].iloc[k]) - p["stop_buffer_atr"] * atr
                if d == 1
                else float(m15["high"].iloc[k]) + p["stop_buffer_atr"] * atr
            )
            trace = (("asia_range", _iso(a1)), ("break_close", _iso(m15["end"].iloc[k])))
            out.append(
                Signal("asia_break", int(mk.m5_last_of_15[k]), d, c, stop, c + d * p["target_r"] * abs(c - stop), trace)
            )
            break
    return out


def bos_retest(mk: Market, p: P, swing_n: int) -> list[Signal]:
    m15, m5 = mk.m15, mk.m5
    _, _, events, _, _ = analyze_structure(m15, swing_n)
    lo5, hi5, c5 = (m5[c].to_numpy() for c in ("low", "high", "close"))
    end15 = ns(m15["end"])
    out: list[Signal] = []
    for ev in events:
        k = int(np.searchsorted(end15, pd.Timestamp(ev.break_time).value))
        atr = _atr(mk, k)
        if np.isnan(atr):
            continue
        d = 1 if ev.direction == "bullish" else -1
        lvl = ev.level
        start = mk.m5_index_at(pd.Timestamp(ev.break_time))
        stop_at = start + int(p["retest_window_bars"]) * 3
        touched = False
        t_retest: str | None = None
        ext: float | None = None  # ext : extrême du retest (plus bas en achat, plus haut en vente)
        for j in range(start, min(stop_at, len(m5))):
            if (d == 1 and c5[j] < lvl - p["fail_atr"] * atr) or (d == -1 and c5[j] > lvl + p["fail_atr"] * atr):
                break
            if (d == 1 and lo5[j] <= lvl + p["retest_tol_atr"] * atr) or (
                d == -1 and hi5[j] >= lvl - p["retest_tol_atr"] * atr
            ):
                if not touched:
                    t_retest = _iso(m5["time"].iloc[j])
                touched = True
                if d == 1:
                    ext = float(lo5[j]) if ext is None else min(ext, float(lo5[j]))
                else:
                    ext = float(hi5[j]) if ext is None else max(ext, float(hi5[j]))
            if touched and ((d == 1 and c5[j] > lvl) or (d == -1 and c5[j] < lvl)):
                assert ext is not None
                stop = float(ext) - p["stop_buffer_atr"] * atr if d == 1 else float(ext) + p["stop_buffer_atr"] * atr
                entry = float(c5[j])
                trace = (
                    ("bos", _iso(ev.break_time)),
                    ("retest", t_retest or ""),
                    ("close_back", _iso(m5["end"].iloc[j])),
                )
                out.append(
                    Signal("bos_retest", j, d, entry, stop, entry + d * p["target_r"] * abs(entry - stop), trace)
                )
                break
    return out


def detect(name: str, mk: Market, params: P, swing_n: int, settings: Settings) -> list[Signal]:
    if name == "eq_sweep":
        return eq_sweep(mk, params, swing_n)
    if name == "va_rejection":
        return va_rejection(mk, params)
    if name == "asia_break":
        return asia_break(mk, params, settings)
    if name == "bos_retest":
        return bos_retest(mk, params, swing_n)
    raise ValueError(f"setup inconnu : {name}")


__all__ = ["datetime", "detect"]
