"""python -m gold_daytrader.quant --history tests/fixtures/xauusd/history_XAUUSD_M5.csv.gz [--out runs/backtest]"""

from __future__ import annotations

import argparse
from pathlib import Path

from ..schemas.config import load_config
from .market import read_history
from .run import load_setups, run_backtest, to_markdown


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--history", required=True)
    p.add_argument("--setups", default="config/setups.yaml")
    p.add_argument("--config", default="config")
    p.add_argument("--out", default="runs/backtest")
    p.add_argument("--only", nargs="*")
    a = p.parse_args(argv)
    cfg = load_config(a.config)
    rep = run_backtest(
        read_history(a.history),
        load_setups(a.setups),
        cfg.settings,
        cfg.risk.contract.tick_size,
        f"twelvedata:XAU/USD:M5 ({Path(a.history).name})",
        a.only,
    )
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "backtest.json").write_text(rep.model_dump_json(indent=2) + "\n", encoding="utf-8")
    md = to_markdown(rep)
    (out / "backtest.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
