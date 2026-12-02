"""Étape 1 (déterministe) : walk-forward des setups, test final, règle naïve A.

Respecte docs/phase5b/protocol.md : rien n'est ajusté sur le test ; les paramètres du test
sont choisis sur les 12 mois précédant le test.
"""

from __future__ import annotations

import itertools
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..quant.market import Market, load_market, ns
from ..quant.run import SetupsConfig
from ..quant.setups import detect
from ..quant.sim import Signal, run_sequential
from ..schemas.config import Settings
from .days import Day
from .engine import evaluate_scenario, index_signals
from .metrics import accuracy, brier, bss_with_ci, calibration_bins, p_up, trade_stats

TRAIN = (date(2023, 11, 1), date(2025, 6, 30))
VALID = (date(2025, 7, 1), date(2026, 2, 28))
TEST = (date(2026, 3, 1), date(2026, 12, 1))
CLEAN_TEST = (date(2026, 3, 1), date(2026, 5, 31))
SELECT_FOR_TEST = (date(2025, 3, 1), date(2026, 2, 28))
FOLDS = [((date(2023, 11, 1), date(2024, 10, 31)), (date(2024, 11, 1), date(2025, 1, 31)))]
for k in range(1, 5):
    s = pd.Timestamp("2023-11-01") + pd.DateOffset(months=3 * k)
    FOLDS.append(
        (
            (s.date(), (s + pd.DateOffset(months=12) - pd.Timedelta(days=1)).date()),
            ((s + pd.DateOffset(months=12)).date(), (s + pd.DateOffset(months=15) - pd.Timedelta(days=1)).date()),
        )
    )


EXCLUDED_DAYS = {date(2025, 4, 14), date(2025, 4, 15), date(2025, 4, 16), date(2025, 4, 17)}  # panne fournisseur (QC)


def _in(ts: pd.Timestamp, span: tuple[date, date]) -> bool:
    return span[0] <= ts.date() <= span[1]


class SignalBank:
    """Signaux calculés une fois par (setup, réglage) sur tout l'historique (détecteurs causaux)."""

    def __init__(self, mk: Market, cfg: SetupsConfig, settings: Settings) -> None:
        self.mk, self.cfg, self.settings = mk, cfg, settings
        self._cache: dict[tuple[str, tuple[tuple[str, float], ...]], list[Signal]] = {}

    def get(self, setup: str, params: dict[str, float]) -> list[Signal]:
        key = (setup, tuple(sorted(params.items())))
        if key not in self._cache:
            self._cache[key] = detect(setup, self.mk, params, self.cfg.common.swing_n, self.settings)
        return self._cache[key]

    def trades_in(self, setup: str, params: dict[str, float], span: tuple[date, date], tick: float) -> list[float]:
        sig = [s for s in self.get(setup, params) if _in(self.mk.m5["time"].iloc[s.entry_i], span)]
        c = self.cfg.common
        return [
            t.r
            for t in run_sequential(
                sig, self.mk.m5, c.max_hold_bars, c.slippage_points * tick, c.spread_assumption_points * tick
            )
        ]


def grid(cfg: SetupsConfig, setup: str) -> list[dict[str, float]]:
    sd = cfg.setups[setup]
    keys = list(sd.grid)
    return [
        {**sd.params, **dict(zip(keys, combo, strict=True))} for combo in itertools.product(*(sd.grid[k] for k in keys))
    ] or [sd.params]


def choose(
    bank: SignalBank, setup: str, span: tuple[date, date], tick: float
) -> tuple[dict[str, float], float | None, int]:
    best: tuple[dict[str, float], float | None, int] = (bank.cfg.setups[setup].params, None, 0)
    for p in grid(bank.cfg, setup):
        r = bank.trades_in(setup, p, span, tick)
        if len(r) >= 30 and (best[1] is None or float(np.mean(r)) > best[1]):
            best = (p, float(np.mean(r)), len(r))
    return best


def walk_forward(bank: SignalBank, setup: str, tick: float) -> list[dict[str, Any]]:
    out = []
    for fit, ev in FOLDS:
        p, fit_r, fit_n = choose(bank, setup, fit, tick)
        r = bank.trades_in(setup, p, ev, tick)
        out.append(
            {
                "ajustement": [str(fit[0]), str(fit[1])],
                "evaluation": [str(ev[0]), str(ev[1])],
                "params": p,
                "r_ajustement": None if fit_r is None else round(fit_r, 4),
                "n_ajustement": fit_n,
                "n_hors_echantillon": len(r),
                "r_moyen_hors_echantillon": round(float(np.mean(r)), 4) if r else None,
            }
        )
    return out


def system_a(days: list[Day], train_days: list[Day]) -> tuple[float, float, int]:
    """Retourne (p0, confiance de A apprise sur l'entraînement, n jours directionnels)."""
    ys = [d.y for d in train_days if d.y is not None]
    p0 = float(np.mean(ys))
    hits = [
        int((d.trend_4h == 1) == bool(d.y)) for d in train_days if d.y is not None and d.trend_4h == d.trend_1h != 0
    ]
    return p0, float(np.mean(hits)) if hits else 0.5, len(hits)


def a_bias(d: Day, conf: float) -> str:
    if conf < 0.5 or d.trend_4h != d.trend_1h or d.trend_4h == 0:
        return "undecided"
    return "bullish" if d.trend_4h == 1 else "bearish"


def evaluate_system_a(
    days: list[Day],
    p0: float,
    conf: float,
    bank: SignalBank,
    params: dict[str, dict[str, float]],
    setups: list[str],
    catalog: dict[str, dict[str, Any]],
    tick: float,
) -> dict[str, Any]:
    c = bank.cfg.common
    idx = {s: index_signals(bank.get(s, params[s]), bank.mk.m5) for s in setups}
    rows = []
    for d in days:
        if d.y is None:
            continue
        bias = a_bias(d, conf)
        outcomes = []
        if bias != "undecided":
            direction = "long" if bias == "bullish" else "short"
            for s in setups:
                outcomes.append(
                    asdict(
                        evaluate_scenario(
                            s,
                            direction,
                            d.as_of,
                            d.end,
                            idx[s],
                            bank.mk.m5,
                            catalog,
                            c.max_hold_bars,
                            c.slippage_points * tick,
                            c.spread_assumption_points * tick,
                        )
                    )
                )
        rows.append(
            {
                "jour": str(d.day),
                "biais": bias,
                "confiance_pct": round(100 * conf, 1) if bias != "undecided" else None,
                "p_up": round(p_up(bias, 100 * conf, p0), 4),
                "y": d.y,
                "regime_vol": d.vol_regime,
                "regime_tendance": d.trend_regime,
                "scenarios": outcomes,
            }
        )
    return summarize_rows(rows, p0)


def summarize_rows(rows: list[dict[str, Any]], p0: float) -> dict[str, Any]:
    p = [float(r["p_up"]) for r in rows]
    y = [int(r["y"]) for r in rows]
    bss, ci = bss_with_ci(p, y, p0) if rows else (None, None)
    trades = [o["r"] for r in rows for o in r["scenarios"] if o["status"] == "trade"]
    statuses: dict[str, int] = {}
    for r in rows:
        for o in r["scenarios"]:
            statuses[o["status"]] = statuses.get(o["status"], 0) + 1
    regimes: dict[str, Any] = {}
    for key in ("regime_vol", "regime_tendance"):
        for val in sorted({str(r[key]) for r in rows}):
            sub = [r for r in rows if r[key] == val]
            tr = [o["r"] for r in sub for o in r["scenarios"] if o["status"] == "trade"]
            regimes[f"{key}={val}"] = {
                "jours": len(sub),
                **accuracy([str(r["biais"]) for r in sub], [int(r["y"]) for r in sub]),
                "trades": len(tr),
                "r_moyen": round(float(np.mean(tr)), 4) if tr else None,
            }
    return {
        "jours": len(rows),
        "p0_climatologie": round(p0, 4),
        **accuracy([str(r["biais"]) for r in rows], y),
        "brier": round(brier(p, y), 4) if rows else None,
        "brier_reference_climatologie": round(brier([p0] * len(y), y), 4) if rows else None,
        "bss": bss,
        "bss_ic95": ci,
        "calibration": calibration_bins(p, y),
        "scenarios_par_statut": statuses,
        "trades_confirmes": trade_stats(trades),
        "regimes": regimes,
        "detail": rows,
    }


def run_stage1(
    m5_bars: pd.DataFrame,
    days_all: list[Day],
    cfg: SetupsConfig,
    settings: Settings,
    catalog: dict[str, dict[str, Any]],
    tick: float,
    out: Path,
) -> dict[str, Any]:
    mk = load_market(m5_bars, cfg.common.atr_period)
    bank = SignalBank(mk, cfg, settings)
    setups = list(cfg.setups)
    res: dict[str, Any] = {"setups": {}}
    test_params: dict[str, dict[str, float]] = {}
    for s in setups:
        wf = walk_forward(bank, s, tick)
        p, fit_r, fit_n = choose(bank, s, SELECT_FOR_TEST, tick)
        test_params[s] = p
        r_test = bank.trades_in(s, p, TEST, tick)
        r_clean = bank.trades_in(s, p, CLEAN_TEST, tick)
        valued = [f for f in wf if f["r_moyen_hors_echantillon"] is not None]
        res["setups"][s] = {
            "statut_catalogue": catalog.get(s, {}).get("status"),
            "walk_forward": wf,
            "plis_positifs": f"{sum(1 for f in valued if float(f['r_moyen_hors_echantillon']) > 0)}/{len(valued)}",
            "params_test": p,
            "selection_test": {"r_moyen": None if fit_r is None else round(fit_r, 4), "n": fit_n},
            "test": trade_stats(r_test),
            "test_propre_mars_mai": trade_stats(r_clean),
        }
        (out / "progress.txt").write_text(f"setup {s} fait\n")
    days_all = [d for d in days_all if d.day not in EXCLUDED_DAYS]
    train_days = [d for d in days_all if TRAIN[0] <= d.day <= TRAIN[1]]
    test_days = [d for d in days_all if TEST[0] <= d.day <= TEST[1]]
    p0, conf, n_dir = system_a(days_all, train_days)
    active = [s for s in setups if catalog.get(s, {}).get("status") != "quarantined"]
    res["systeme_A"] = {
        "p0_entrainement": round(p0, 4),
        "confiance_apprise_entrainement": round(conf, 4),
        "jours_directionnels_entrainement": n_dir,
        "test": evaluate_system_a(test_days, p0, conf, bank, test_params, active, catalog, tick),
        "test_propre_mars_mai": evaluate_system_a(
            [d for d in test_days if d.day <= CLEAN_TEST[1]], p0, conf, bank, test_params, active, catalog, tick
        ),
    }
    res["params_test"] = test_params
    # statistiques d'ENTRAÎNEMENT par setup (seule « probabilité statistique » autorisée au Director)
    stats = {}
    for s in active:
        r = bank.trades_in(s, test_params[s], TRAIN, tick)
        st = trade_stats(r)
        stats[s] = {
            "source": f"backtest_entrainement:{s}:{TRAIN[0]}..{TRAIN[1]}",
            "sample_n": st["n"],
            "taux_gain_pct": None if st["taux_gain"] is None else round(100 * float(st["taux_gain"]), 1),
            "r_moyen": st["r_moyen"],
        }
    stats["regle_A"] = {
        "source": f"regle_A_entrainement:{TRAIN[0]}..{TRAIN[1]}",
        "sample_n": n_dir,
        "taux_gain_pct": round(100 * conf, 1),
        "r_moyen": None,
    }
    res["setup_stats_entrainement"] = stats
    res["jours"] = {"entrainement": len(train_days), "test": len(test_days)}
    (out / "stage1.json").write_text(
        json.dumps(res, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8"
    )
    return res


__all__ = ["ns", "run_stage1"]
