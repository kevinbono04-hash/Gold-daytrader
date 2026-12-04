"""python -m gold_daytrader.risk --run runs/<date> : écrit risk_check.json et recopie les R:R dans plan.json
(ou --file plan_update_N.json). Refuse un plan déjà gelé."""

from __future__ import annotations

import argparse

from ..desk.freeze import load_log
from ..director.io import load_run
from ..schemas.config import load_config
from ..schemas.plan import Plan
from .manager import apply_to_plan, evaluate


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--config", default="config")
    p.add_argument("--file", default="plan.json")
    a = p.parse_args(argv)
    cfg = load_config(a.config)
    run = load_run(a.run)
    log = load_log(run.dir)
    if log and any(v.file == a.file for v in log.versions):
        print(f"⛔ {a.file} est gelé : le Risk Manager s'exécute avant le gel (une mise à jour = un nouveau fichier)")
        return 2
    plan_path = run.dir / a.file
    plan = Plan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    report = evaluate(plan, run, cfg.risk)
    rc_name = "risk_check.json" if a.file == "plan.json" else f"risk_check_{plan_path.stem}.json"
    (run.dir / rc_name).write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    plan_path.write_text(apply_to_plan(plan, report).model_dump_json(indent=2) + "\n", encoding="utf-8")
    for c in report.scenarios:
        print(
            f"{c.scenario_id} {c.verdict:<5} R:R {c.reward_risk} stop {c.stop_distance_usd} $ — "
            + " | ".join(r.detail for r in c.rules if r.verdict != "PASS")
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
