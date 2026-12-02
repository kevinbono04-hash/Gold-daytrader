"""python -m gold_daytrader.risk --run runs/<date> : écrit risk_check.json et recopie les R:R dans plan.json."""

from __future__ import annotations

import argparse

from ..director.io import load_run
from ..schemas.config import load_config
from ..schemas.plan import Plan
from .manager import apply_to_plan, evaluate


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--config", default="config")
    a = p.parse_args(argv)
    cfg = load_config(a.config)
    run = load_run(a.run)
    plan_path = run.dir / "plan.json"
    plan = Plan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    report = evaluate(plan, run, cfg.risk)
    (run.dir / "risk_check.json").write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    plan_path.write_text(apply_to_plan(plan, report).model_dump_json(indent=2) + "\n", encoding="utf-8")
    for c in report.scenarios:
        print(
            f"{c.scenario_id} {c.verdict:<5} R:R {c.reward_risk} stop {c.stop_distance_usd} $ — "
            + " | ".join(r.detail for r in c.rules if r.verdict != "PASS")
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
