"""Exécution complète figée (02/12/2026 10:36 Paris, données et agents réels) : doit rester valide."""

from __future__ import annotations

from gold_daytrader.director.io import load_run
from gold_daytrader.director.matrix import build_matrix
from gold_daytrader.director.plan_check import check_plan
from gold_daytrader.director.validate import validate_agents
from gold_daytrader.schemas import load_config

from .conftest import ROOT

RUN = ROOT / "docs" / "examples" / "run_2026-12-02"


def test_frozen_run_is_consistent() -> None:
    cfg = load_config(ROOT / "config")
    run = load_run(RUN)
    res = validate_agents(
        run, cfg.settings, ["macro-event-risk", "gold-drivers", "market-structure", "order-flow", "contrarian"]
    )
    assert res.ok, res.errors
    plan, errors, _ = check_plan((RUN / "plan.json").read_text(), run, cfg.settings, res.reports)
    assert plan is not None and errors == []
    assert plan.bias == "undecided" and any(s.name == "neutral" for s in plan.scenarios)
    m = build_matrix(res.reports)
    gvz = {r.finding_id: r.group for r in m.rows}
    assert gvz["GD-01"] == gvz["MAC-06"]  # même donnée GVZ chez deux agents → une seule preuve
    assert all(r.group == gvz["MS-01"] for r in m.rows if r.agent == "market-structure")
