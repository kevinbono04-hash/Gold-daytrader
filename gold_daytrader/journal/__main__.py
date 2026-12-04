"""Journal du soir : python -m gold_daytrader.journal --run runs/<date> [--until ISO] [--sources yaml]

Évalue le plan du jour contre les prix postérieurs à as_of (jusqu'à `until`, défaut : fin de la
journée de trading, 17:00 New York, ou maintenant si plus tôt) et écrit journal.json / journal.md.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta

from ..data.base import build_adapter
from ..director.io import load_run
from ..market_hours import NEW_YORK
from ..schemas.config import load_config
from ..schemas.plan import Plan
from ..schemas.risk_check import RiskCheckReport
from .review import review_day


def default_until(as_of: datetime) -> datetime:
    ny = as_of.astimezone(NEW_YORK)
    end = ny.replace(hour=17, minute=0, second=0, microsecond=0)
    if ny >= end:
        end += timedelta(days=1)
    return min(end.astimezone(UTC), datetime.now(UTC))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--until", default=None)
    p.add_argument("--config", default="config")
    p.add_argument("--sources", default=None)
    a = p.parse_args(argv)
    cfg = load_config(a.config, sources_path=a.sources)
    run = load_run(a.run)
    until = datetime.fromisoformat(a.until) if a.until else default_until(run.as_of)
    entry = next(e for e in sorted(cfg.sources.feeds["xauusd_bars"], key=lambda e: e.priority) if e.enabled)
    bars = build_adapter(entry, "xauusd_bars").get(as_of=until, start=run.as_of - timedelta(minutes=5)).data
    plan = Plan.model_validate_json((run.dir / "plan.json").read_text())
    rc_path = run.dir / "risk_check.json"
    risk = RiskCheckReport.model_validate_json(rc_path.read_text()) if rc_path.exists() else None
    if plan.schema_version == "1.1" or plan.catalog_scenarios:
        from ..quant.run import load_setups
        from ..research.engine import load_catalog
        from .review import review_catalog_day

        hist = build_adapter(entry, "xauusd_bars").get(as_of=until, start=run.as_of - timedelta(days=10)).data
        j = review_catalog_day(
            run, plan, hist, until, load_setups(), load_catalog(), cfg.risk.contract.tick_size, cfg.settings
        )
        if plan.schema_version == "1.2":  # scénarios libres (géométrie du plan) + scénarios du catalogue (moteur)
            free = review_day(run, plan, bars, until, risk)
            j = free.model_copy(update={"scenarios": free.scenarios + j.scenarios, "notes": free.notes + j.notes})
    else:
        j = review_day(run, plan, bars, until, risk)
    (run.dir / "journal.json").write_text(j.model_dump_json(indent=2) + "\n", encoding="utf-8")
    lines = [
        f"# Journal — {run.as_of:%d/%m/%Y}",
        "",
        f"Biais {j.bias} ({j.confidence_pct} %) → **{j.bias_outcome}** ; mouvement {j.move} $ ({j.move_atr_1d} ATR 1D) ; Brier {j.brier}.",
        "",
    ] + [
        f"- {s.id} {s.name} : **{s.outcome}**"
        + (f" ({s.hypothetical_r:+.2f} R)" if s.hypothetical_r is not None else "")
        for s in j.scenarios
    ]
    lines += ["", *[f"_{n}_" for n in j.notes]]
    (run.dir / "journal.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
