"""Rejeu historique.

python -m gold_daytrader.replay prepare  --from 2026-11-03 --to 2026-12-01 [--hour 07:00] [--root runs/replay]
python -m gold_daytrader.replay journal  [--root runs/replay]
python -m gold_daytrader.replay evaluate [--root runs/replay]

`prepare` : Data Steward + compute engine pour chaque jour ouvré à <hour> Paris, sur données figées.
Les agents et le Director sont ensuite lancés par la session (mode rejeu, sans web).
`journal` : plan vs réalité de chaque jour (prix jusqu'à 17:00 New York).
`evaluate` : évaluation agrégée (calibration, invalidations, abstentions).
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from ..compute.run import run_compute, write_computed
from ..data.base import build_adapter
from ..director.io import load_run
from ..journal.aggregate import evaluate, to_markdown
from ..journal.review import review_day
from ..market_hours import NEW_YORK, market_is_open
from ..schemas.config import load_config
from ..schemas.journal import JournalEntry
from ..schemas.plan import Plan
from ..schemas.risk_check import RiskCheckReport
from ..steward.run import collect_feeds, run_steward, write_outputs

PARIS = ZoneInfo("Europe/Paris")
REPLAY_SOURCES = "tests/fixtures/sources.replay.yaml"


def trading_dates(start: date, end: date, hour: time) -> list[datetime]:
    out = []
    d = start
    while d <= end:
        as_of = datetime.combine(d, hour, PARIS)
        if d.weekday() < 5 and market_is_open(as_of):
            out.append(as_of)
        d += timedelta(days=1)
    return out


def prepare(root: Path, dates: list[datetime], config: str, sources: str) -> None:
    cfg = load_config(config, sources_path=sources)
    for as_of in dates:
        feeds = collect_feeds(cfg, as_of)
        dq = run_steward(cfg, as_of, feeds)
        write_outputs(dq, root)
        status = dq.status
        if dq.report_allowed:
            write_computed(run_compute(cfg, as_of, feeds), as_of, root)
        print(f"{as_of:%Y-%m-%d %H:%M} Paris : données {status}")


def end_of_day(as_of: datetime) -> datetime:
    ny = as_of.astimezone(NEW_YORK)
    end = ny.replace(hour=17, minute=0, second=0, microsecond=0)
    return end if ny < end else end + timedelta(days=1)


def journal(root: Path, config: str, sources: str) -> list[JournalEntry]:
    cfg = load_config(config, sources_path=sources)
    entry = next(e for e in cfg.sources.feeds["xauusd_bars"] if e.enabled)
    out: list[JournalEntry] = []
    for d in sorted(p for p in root.iterdir() if (p / "plan.json").exists()):
        run = load_run(d)
        until = end_of_day(run.as_of)
        bars = build_adapter(entry, "xauusd_bars").get(as_of=until, start=run.as_of - timedelta(minutes=5)).data
        plan = Plan.model_validate_json((d / "plan.json").read_text())
        rc = d / "risk_check.json"
        risk = RiskCheckReport.model_validate_json(rc.read_text()) if rc.exists() else None
        j = review_day(run, plan, bars, until, risk)
        (d / "journal.json").write_text(j.model_dump_json(indent=2) + "\n", encoding="utf-8")
        out.append(j)
        print(
            f"{d.name} : biais {j.bias} ({j.confidence_pct} %) → {j.bias_outcome} ; "
            + ", ".join(f"{s.id} {s.outcome}" for s in j.scenarios)
        )
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["prepare", "journal", "evaluate"])
    p.add_argument("--from", dest="start")
    p.add_argument("--to", dest="end")
    p.add_argument("--hour", default="07:00")
    p.add_argument("--root", default="runs/replay")
    p.add_argument("--config", default="config")
    p.add_argument("--sources", default=REPLAY_SOURCES)
    a = p.parse_args(argv)
    root = Path(a.root)
    if a.cmd == "prepare":
        h, m = (int(x) for x in a.hour.split(":"))
        prepare(
            root, trading_dates(date.fromisoformat(a.start), date.fromisoformat(a.end), time(h, m)), a.config, a.sources
        )
    elif a.cmd == "journal":
        journal(root, a.config, a.sources)
    else:
        entries = [
            JournalEntry.model_validate_json((d / "journal.json").read_text())
            for d in sorted(root.iterdir())
            if (d / "journal.json").exists()
        ]
        ev = evaluate(entries)
        (root / "evaluation.json").write_text(ev.model_dump_json(indent=2) + "\n", encoding="utf-8")
        md = to_markdown(ev)
        (root / "evaluation.md").write_text(md, encoding="utf-8")
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
