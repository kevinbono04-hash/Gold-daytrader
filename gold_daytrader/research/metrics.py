"""Métriques de la Phase 5b (définitions : docs/phase5b/protocol.md §4)."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import Any

import numpy as np

from ..quant.stats import bootstrap_mean_ci, max_drawdown, profit_factor, wilson


def p_up(bias: str, confidence_pct: float, p0: float) -> float:
    c = confidence_pct / 100
    return c if bias == "bullish" else (1 - c) if bias == "bearish" else p0


def brier(p: Sequence[float] | np.ndarray, y: Sequence[int] | np.ndarray) -> float:
    a, b = np.asarray(p, float), np.asarray(y, float)
    return float(np.mean((a - b) ** 2))


def bss_with_ci(
    p: Sequence[float], y: Sequence[int], p0: float, samples: int = 2000, seed: int = 0
) -> tuple[float, tuple[float, float]]:
    """Brier Skill Score contre la climatologie p0, IC 95 % par bootstrap apparié des jours."""
    a, b = np.asarray(p, float), np.asarray(y, float)
    ref = np.full_like(a, p0)
    bss = 1 - brier(a, b) / brier(ref, b)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), size=(samples, len(a)))
    se = ((a[idx] - b[idx]) ** 2).mean(axis=1)
    sr = ((ref[idx] - b[idx]) ** 2).mean(axis=1)
    boot = 1 - se / np.where(sr == 0, np.nan, sr)
    return round(bss, 4), (round(float(np.nanquantile(boot, 0.025)), 4), round(float(np.nanquantile(boot, 0.975)), 4))


def paired_diff_ci(
    x: Sequence[float], z: Sequence[float], samples: int = 2000, seed: int = 0
) -> tuple[float, tuple[float, float]]:
    """Moyenne de (x − z) et IC 95 % par bootstrap apparié."""
    d = np.asarray(x, float) - np.asarray(z, float)
    rng = np.random.default_rng(seed)
    m = d[rng.integers(0, len(d), size=(samples, len(d)))].mean(axis=1)
    return round(float(d.mean()), 4), (round(float(np.quantile(m, 0.025)), 4), round(float(np.quantile(m, 0.975)), 4))


def calibration_bins(
    p: Sequence[float], y: Sequence[int], edges: Sequence[float] = (0, 0.4, 0.5, 0.6, 1.0001)
) -> list[dict[str, object]]:
    a, b = np.asarray(p, float), np.asarray(y, float)
    out: list[dict[str, object]] = []
    for lo, hi in itertools.pairwise(edges):
        m = (a >= lo) & (a < hi)
        out.append(
            {
                "bin": f"{lo:.2f}–{min(hi, 1):.2f}",
                "n": int(m.sum()),
                "p_moyen": round(float(a[m].mean()), 3) if m.any() else None,
                "frequence_hausse": round(float(b[m].mean()), 3) if m.any() else None,
            }
        )
    return out


def trade_stats(r: Sequence[float], samples: int = 2000) -> dict[str, Any]:
    x = np.asarray(r, float)
    wins = int((x > 0).sum())
    return {
        "n": len(x),
        "r_moyen": round(float(x.mean()), 4) if len(x) else None,
        "r_moyen_ic95": bootstrap_mean_ci(x, samples) if len(x) >= 2 else None,
        "taux_gain": round(wins / len(x), 4) if len(x) else None,
        "taux_gain_ic95": wilson(wins, len(x)),
        "r_total": round(float(x.sum()), 3),
        "profit_factor": profit_factor(x) if len(x) else None,
        "drawdown_max_r": max_drawdown(x),
    }


def accuracy(bias: Sequence[str], y: Sequence[int]) -> dict[str, object]:
    pairs = [(b, t) for b, t in zip(bias, y, strict=True) if b in ("bullish", "bearish")]
    hits = sum((b == "bullish") == bool(t) for b, t in pairs)
    return {
        "jours_directionnels": len(pairs),
        "justes": hits,
        "precision": round(hits / len(pairs), 4) if pairs else None,
        "precision_ic95": wilson(hits, len(pairs)),
    }
