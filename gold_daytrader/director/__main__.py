"""Outils du Director.

python -m gold_daytrader.director validate   --run runs/2026-12-02 [--agents a b]
python -m gold_daytrader.director matrix     --run runs/2026-12-02
python -m gold_daytrader.director check-plan --run runs/2026-12-02 --file plan_draft.json
python -m gold_daytrader.director report     --run runs/2026-12-02
python -m gold_daytrader.director levels     --run runs/2026-12-02   (liste des niveaux citables)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..schemas.agent_report import AgentReport
from ..schemas.config import load_config
from ..schemas.evidence import EvidenceMatrix
from ..schemas.plan import Plan
from ..schemas.risk_check import RiskCheckReport
from .io import load_run
from .matrix import build_matrix
from .plan_check import automatic_abstention_reasons, check_plan
from .validate import validate_agents


def _reports(run_dir: str, names: list[str]) -> dict[str, AgentReport]:
    run = load_run(run_dir)
    return {n: run.load_agent(n) for n in names if run.agent_path(n).exists()}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["validate", "matrix", "check-plan", "report", "levels", "abstention", "brief"])
    p.add_argument("--run", required=True)
    p.add_argument("--config", default="config")
    p.add_argument("--agents", nargs="*")
    p.add_argument("--file", default="plan.json")
    a = p.parse_args(argv)
    cfg = load_config(a.config)
    run = load_run(a.run)
    analysis = [x.name for x in cfg.settings.agents if x.enabled and x.stage == "analysis"]

    if a.cmd == "brief":
        from .brief import brief

        print(brief(run))
        return 0
    if a.cmd == "levels":
        for ref, (_, lv) in run.levels().items():
            print(f"{lv.price:>10.2f}  {ref}  — {lv.label}")
        return 0
    if a.cmd == "abstention":
        reasons = automatic_abstention_reasons(run)
        print(json.dumps(reasons, ensure_ascii=False))
        return 1 if reasons else 0
    if a.cmd == "validate":
        res = validate_agents(run, cfg.settings, a.agents)
        out = {"ok": res.ok, "errors": res.errors, "warnings": res.warnings}
        (run.dir / "agents").mkdir(exist_ok=True)
        (run.dir / "agents" / "_validation.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if res.ok else 1
    if a.cmd == "matrix":
        reports = _reports(a.run, [*analysis, "contrarian"])
        m = build_matrix(reports)
        (run.dir / "evidence_matrix.json").write_text(m.model_dump_json(indent=2) + "\n")
        for r in m.rows:
            print(
                f"{r.finding_id:<8} {r.group:<4} {r.implication:<8} s{r.strength} {'PÉRIMÉ ' if r.stale else ''}{r.agent}: {r.statement}"
            )
        print("groupes indépendants :", m.independent_groups_by_direction)
        for d in m.disagreements:
            print("désaccord :", d)
        return 0
    if a.cmd == "check-plan":
        reports = _reports(a.run, [*analysis, "contrarian"])
        plan, errors, warnings = check_plan(
            (run.dir / a.file).read_text(),
            run,
            cfg.settings,
            reports,
            "risk_check.json" if a.file == "plan.json" else f"risk_check_{Path(a.file).stem}.json",
        )
        print(json.dumps({"ok": not errors, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
        return 0 if plan and not errors else 1
    if a.cmd == "report":
        from ..desk.freeze import latest
        from ..report.render import write_report

        last = latest(run.dir)  # par défaut : dernière version gelée (plan du matin ou mise à jour)
        plan_file = a.file if a.file != "plan.json" or last is None else last.file
        plan = Plan.model_validate_json((run.dir / plan_file).read_text())
        mp = run.dir / "evidence_matrix.json"
        matrix = EvidenceMatrix.model_validate_json(mp.read_text()) if mp.exists() else None
        rc = run.dir / ("risk_check.json" if plan_file == "plan.json" else f"risk_check_{Path(plan_file).stem}.json")
        risk = RiskCheckReport.model_validate_json(rc.read_text()) if rc.exists() else None
        md, ht = write_report(run, plan, matrix, _reports(a.run, [*analysis, "contrarian"]), cfg, risk)
        print(md, ht)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
