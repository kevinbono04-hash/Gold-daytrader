"""Statistiques des trades (en R) : intervalles de confiance, drawdown, stabilité."""

from __future__ import annotations

import math

import numpy as np


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """Intervalle de Wilson pour une proportion k/n."""
    if n == 0:
        return None
    ph = k / n
    den = 1 + z * z / n
    centre = (ph + z * z / (2 * n)) / den
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return round(centre - half, 4), round(centre + half, 4)


def bootstrap_mean_ci(x: np.ndarray, samples: int, level: float = 0.95, seed: int = 0) -> tuple[float, float] | None:
    """IC du R moyen par bootstrap (graine fixe : résultat reproductible)."""
    if len(x) < 2:
        return None
    rng = np.random.default_rng(seed)
    means = rng.choice(x, size=(samples, len(x)), replace=True).mean(axis=1)
    a = (1 - level) / 2
    return round(float(np.quantile(means, a)), 4), round(float(np.quantile(means, 1 - a)), 4)


def max_drawdown(r: np.ndarray) -> float:
    """Plus forte baisse de la courbe cumulée des R (valeur positive)."""
    if len(r) == 0:
        return 0.0
    equity = np.concatenate([[0.0], np.cumsum(r)])
    peak = np.maximum.accumulate(equity)
    return round(float((peak - equity).max()), 4)


def profit_factor(r: np.ndarray) -> float | None:
    gains, losses = r[r > 0].sum(), -r[r < 0].sum()
    if losses == 0:
        return None
    return round(float(gains / losses), 4)
