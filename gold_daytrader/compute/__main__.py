"""python -m gold_daytrader.compute --as-of 2026-12-01T07:00:00+01:00 [--sources fichier.yaml]

Lance le Data Steward puis, s'il n'est pas 'failed', le compute engine.
"""

from __future__ import annotations

import argparse
from datetime import datetime

from ..schemas.config import load_config
from ..steward.run import collect_feeds, run_steward, write_outputs
from .run import run_compute, write_computed


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Data Steward + compute engine")
    p.add_argument("--as-of", required=True)
    p.add_argument("--config", default="config")
    p.add_argument("--sources", default=None)
    p.add_argument("--runs", default="runs")
    a = p.parse_args(argv)
    as_of = datetime.fromisoformat(a.as_of)
    if as_of.tzinfo is None:
        p.error("--as-of doit contenir un fuseau")
    cfg = load_config(a.config, sources_path=a.sources)
    feeds = collect_feeds(cfg, as_of)
    dq = run_steward(cfg, as_of, feeds)
    write_outputs(dq, a.runs)
    print(f"Data Steward : {dq.status.upper()}")
    if not dq.report_allowed:
        print("Abstention : données 'failed', pas de calcul.")
        return 2
    outputs = run_compute(cfg, as_of, feeds)
    d = write_computed(outputs, as_of, a.runs)
    for name, m in outputs.items():
        print(f"  {name:<15} {m.status:<14} {len(m.levels):>3} niveaux")
    print(f"→ {d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
