"""Phase 5b.

python -m gold_daytrader.research qc      : contrôle qualité de l'historique long
python -m gold_daytrader.research stage1  : walk-forward, test final, système A
python -m gold_daytrader.research freeze  : gel SHA-256 des plans B/C (avant toute issue)
python -m gold_daytrader.research stage2  : comparaison appariée A/B/C (vérifie le gel)
"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..data.bars import drop_off_hours
from ..market_hours import expected_bar_starts
from ..quant.market import read_history
from ..quant.run import load_setups
from ..schemas.config import load_config
from .days import build_days
from .engine import load_catalog
from .stage1 import TEST, TRAIN, run_stage1
from .stage2 import evaluate_stage2, freeze

M5 = "tests/fixtures/xauusd/long_XAUUSD_M5.csv.gz"
H1 = "tests/fixtures/xauusd/long_XAUUSD_H1.csv.gz"
OUT = Path("docs/phase5b/results")
RUNS_5B = Path("runs/5b")


def load_bars(path: str) -> pd.DataFrame:
    df = read_history(path)
    df, _ = drop_off_hours(df)
    return df


def qc(m5: pd.DataFrame, h1: pd.DataFrame) -> dict[str, Any]:
    t = m5["time"]
    exp = expected_bar_starts(t.min().to_pydatetime(), t.max().to_pydatetime(), timedelta(minutes=5))
    have = set(t.dt.to_pydatetime())
    miss = [e for e in exp if e not in have]
    by_month = pd.Series(1, index=pd.DatetimeIndex(miss)).resample("MS").sum() if miss else pd.Series(dtype=int)
    diffs = m5["close"].diff().abs()
    med = float(diffs.median())
    bad_ohlc = int(
        (
            (m5["high"] < m5["low"])
            | (m5["high"] < m5[["open", "close"]].max(axis=1))
            | (m5["low"] > m5[["open", "close"]].min(axis=1))
        ).sum()
    )
    # cohérence 5m → 1H : plus haut / plus bas horaires reconstruits vs barres 1H fournies
    r = m5.set_index("time").resample("1h").agg({"high": "max", "low": "min"}).dropna()
    j = r.join(h1.set_index("time")[["high", "low"]], rsuffix="_h1", how="inner")
    dev = (j["high"] - j["high_h1"]).abs().combine((j["low"] - j["low_h1"]).abs(), max)
    return {
        "barres_5m": len(m5),
        "periode": [str(t.min()), str(t.max())],
        "attendues": len(exp),
        "manquantes": len(miss),
        "manquantes_pct": round(100 * len(miss) / max(1, len(exp)), 3),
        "mois_les_plus_troues": {str(k)[:10]: int(v) for k, v in by_month.sort_values(ascending=False).head(5).items()},
        "doublons": int(t.duplicated().sum()),
        "ohlc_incoherents": bad_ohlc,
        "sauts_sup_15x_mediane": int((diffs > 15 * med).sum()),
        "ecart_5m_vs_1H_mediane": round(float(dev.median()), 4),
        "ecart_5m_vs_1H_p99": round(float(dev.quantile(0.99)), 4),
        "heures_comparees": len(j),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["qc", "stage1", "freeze", "stage2"])
    a = p.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    if a.cmd == "freeze":
        man = freeze(RUNS_5B, OUT / "plans_manifest.json")
        print(f"{len(man)} plans gelés -> {OUT / 'plans_manifest.json'}")
        return 0
    m5, h1 = load_bars(M5), load_bars(H1)
    if a.cmd == "qc":
        res = qc(m5, h1)
        (OUT / "qc.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    cfg = load_config("config")
    if a.cmd == "stage2":
        days2 = build_days(m5, h1, TRAIN[0], TEST[1], {k: v for k, v in cfg.settings.compute.swing_lookback.items()})
        s1 = json.loads((OUT / "stage1.json").read_text())
        res2 = evaluate_stage2(RUNS_5B, days2, s1, m5, OUT / "plans_manifest.json")
        (OUT / "stage2.json").write_text(json.dumps(res2, ensure_ascii=False, indent=1, default=str) + "\n")
        print(json.dumps({k: v for k, v in res2.items() if k != "detail"}, ensure_ascii=False, indent=1, default=str))
        return 0
    setups = load_setups("config/setups.yaml")
    days = build_days(m5, h1, TRAIN[0], TEST[1], {k: v for k, v in cfg.settings.compute.swing_lookback.items()})
    res = run_stage1(m5, days, setups, cfg.settings, load_catalog(), cfg.risk.contract.tick_size, OUT)
    print(
        json.dumps({k: v for k, v in res.items() if k != "systeme_A"}, ensure_ascii=False, indent=1, default=str)[:4000]
    )
    a_ = res["systeme_A"]
    print({k: v for k, v in a_.items() if k not in ("test", "test_propre_mars_mai")})
    for key in ("test", "test_propre_mars_mai"):
        t = a_[key]
        print(key, {k: v for k, v in t.items() if k not in ("detail", "regimes", "calibration")})
    return 0


__all__ = ["date", "np"]

if __name__ == "__main__":
    raise SystemExit(main())
