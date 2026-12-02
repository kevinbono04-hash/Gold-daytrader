"""Simulation de sortie d'un trade sur barres 5m (stop prioritaire si stop et objectif dans la même barre)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .market import ns


@dataclass(frozen=True)
class Signal:
    setup: str
    entry_i: int  # index 5m de la barre de déclenchement (entrée à sa clôture)
    direction: int  # +1 achat, -1 vente
    entry: float  # clôture de la barre de déclenchement (avant glissement)
    stop: float
    target: float
    trace: tuple[tuple[str, str], ...] = ()  # (condition du catalogue, horodatage ISO UTC où elle est observée)


@dataclass(frozen=True)
class Trade:
    signal: Signal
    entry_time: pd.Timestamp
    exit_i: int
    exit_price: float
    exit_reason: str  # stop | target | time | weekend | data_end
    r: float


def simulate(signal: Signal, m5: pd.DataFrame, max_hold: int, slip: float, spread: float) -> Trade | None:
    h = m5["high"].to_numpy()
    lo = m5["low"].to_numpy()
    c = m5["close"].to_numpy()
    t = m5["time"]
    tn = ns(t)
    hour_ns = 3_600 * 10**9
    d = signal.direction
    entry = signal.entry + d * slip
    risk = abs(entry - signal.stop)
    if risk <= 0 or (d == 1 and signal.stop >= entry) or (d == -1 and signal.stop <= entry):
        return None
    n = len(m5)
    start = signal.entry_i + 1
    exit_price, reason, exit_i = None, "data_end", n - 1
    for j in range(start, min(start + max_hold, n)):
        if tn[j] - tn[j - 1] > hour_ns:  # week-end / pause longue : sortie à la dernière clôture
            exit_price, reason, exit_i = float(c[j - 1]), "weekend", j - 1
            break
        if (d == 1 and lo[j] <= signal.stop) or (d == -1 and h[j] >= signal.stop):
            exit_price, reason, exit_i = signal.stop, "stop", j
            break
        if (d == 1 and h[j] >= signal.target) or (d == -1 and lo[j] <= signal.target):
            exit_price, reason, exit_i = signal.target, "target", j
            break
    else:
        last = min(start + max_hold, n) - 1
        if last >= start:
            exit_price, reason, exit_i = float(c[last]), "time" if last < n - 1 else "data_end", last
    if exit_price is None:
        return None
    fill = exit_price - d * slip
    r = ((fill - entry) * d - spread) / risk
    return Trade(
        signal=signal,
        entry_time=t.iloc[signal.entry_i],
        exit_i=exit_i,
        exit_price=exit_price,
        exit_reason=reason,
        r=float(np.round(r, 4)),
    )


def run_sequential(signals: list[Signal], m5: pd.DataFrame, max_hold: int, slip: float, spread: float) -> list[Trade]:
    """Un seul trade à la fois : un signal est ignoré tant que le trade précédent n'est pas sorti."""
    trades: list[Trade] = []
    busy_until = -1
    for s in sorted(signals, key=lambda x: x.entry_i):
        if s.entry_i <= busy_until:
            continue
        tr = simulate(s, m5, max_hold, slip, spread)
        if tr is not None:
            trades.append(tr)
            busy_until = tr.exit_i
    return trades
