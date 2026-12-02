"""python -m gold_daytrader.steward --as-of 2026-11-27T07:00:00+01:00 [--sources fichier.yaml]"""

from __future__ import annotations

import argparse
from datetime import datetime

from ..schemas.config import load_config
from .run import collect_feeds, run_steward, write_outputs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Data Steward : contrôles qualité → data_quality.json")
    p.add_argument("--as-of", required=True, help="ISO 8601 avec fuseau, ex. 2026-11-27T07:00:00+01:00")
    p.add_argument("--config", default="config")
    p.add_argument("--sources", default=None, help="sources.yaml alternatif (ex. fixtures)")
    p.add_argument("--runs", default="runs")
    a = p.parse_args(argv)
    as_of = datetime.fromisoformat(a.as_of)
    if as_of.tzinfo is None:
        p.error("--as-of doit contenir un fuseau")
    cfg = load_config(a.config, sources_path=a.sources)
    report = run_steward(cfg, as_of, collect_feeds(cfg, as_of))
    path = write_outputs(report, a.runs)
    for c in report.checks:
        print(f"[{c.status:>7}] {c.feed:<18} {c.name:<18} {c.detail}")
    print(f"\nstatut : {report.status.upper()} → {path}")
    return 2 if report.status == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
