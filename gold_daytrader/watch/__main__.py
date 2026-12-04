"""python -m gold_daytrader.watch [--once] [--interval 120] [--db data/watch.sqlite] [--runs runs]

Boucle de surveillance. Variables : TWELVEDATA_API_KEY (clé), NTFY_TOPIC (sujet ntfy secret, facultatif).
Aucun ordre n'est jamais passé.
"""

from __future__ import annotations

import argparse
import time
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from ..data.base import build_adapter
from ..schemas.config import load_config
from .notify import Notifier
from .store import Store
from .worker import cycle


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--once", action="store_true")
    p.add_argument("--interval", type=int, default=120, help="secondes entre deux cycles (≥ 60)")
    p.add_argument("--db", default="data/watch.sqlite")
    p.add_argument("--runs", default="runs")
    p.add_argument("--config", default="config")
    a = p.parse_args(argv)
    if a.interval < 60:
        p.error("--interval doit être ≥ 60 s (quota Twelve Data)")
    cfg = load_config(a.config)
    entry = next(e for e in sorted(cfg.sources.feeds["xauusd_bars"], key=lambda e: e.priority) if e.enabled)
    adapter = build_adapter(entry, "xauusd_bars")

    def fetch(start: datetime, now: datetime) -> pd.DataFrame:
        return adapter.get(as_of=now, start=start).data

    Path(a.db).parent.mkdir(parents=True, exist_ok=True)
    store, notifier = Store(a.db), Notifier()
    while True:
        now = datetime.now(UTC)
        try:
            r = cycle(now, Path(a.runs), store, fetch, notifier)
            print(f"{now:%H:%M:%S} {r.reason} · appels {r.calls_today} · nouveaux {r.new_events}", flush=True)
        except Exception as e:
            print(f"{now:%H:%M:%S} erreur : {e}", flush=True)
        if a.once:
            return 0
        time.sleep(a.interval)


if __name__ == "__main__":
    raise SystemExit(main())
