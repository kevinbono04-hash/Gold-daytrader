"""Outils du Director sur un run construit à partir des fixtures réelles (01/12/2026 07:00 Paris)."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from gold_daytrader.compute.run import run_compute, write_computed
from gold_daytrader.director.io import Run, load_run
from gold_daytrader.director.matrix import build_matrix
from gold_daytrader.director.plan_check import check_plan
from gold_daytrader.director.validate import validate_agents
from gold_daytrader.report.render import write_report
from gold_daytrader.schemas import Plan, load_config
from gold_daytrader.schemas.config import ProjectConfig
from gold_daytrader.steward import collect_feeds, run_steward, write_outputs

from .conftest import ROOT

AS_OF = datetime.fromisoformat("2026-12-01T07:00:00+01:00")
TS = "2026-11-30T22:00:00+00:00"


@pytest.fixture(scope="module")
def cfg() -> ProjectConfig:
    return load_config(ROOT / "config", sources_path=ROOT / "tests" / "fixtures" / "sources.fixtures.yaml")


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory: pytest.TempPathFactory, cfg: ProjectConfig) -> Path:
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        feeds = collect_feeds(cfg, AS_OF)
        runs = tmp_path_factory.mktemp("runs")
        write_outputs(run_steward(cfg, AS_OF, feeds), runs)
        d = write_computed(run_compute(cfg, AS_OF, feeds), AS_OF, runs)
        return d.parent
    finally:
        os.chdir(cwd)


def _level(run: Run, lid: str) -> tuple[str, float]:
    ref = next(r for r in run.levels() if r.endswith(f"#{lid}"))
    return ref, run.levels()[ref][1].price


def _agent(name: str, prefix: str, findings: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {
        "agent": name,
        "run_id": AS_OF.isoformat(),
        "as_of": AS_OF.isoformat(),
        "status": "ok",
        "data_quality": {"sources": [], "missing": [], "warnings": []},
        "findings": findings,
        "summary": f"Synthèse {prefix}.",
        **extra,
    }


def _finding(fid: str, imp: str, data: list[str], strength: int = 2, ftype: str = "fact") -> dict[str, Any]:
    return {
        "id": fid,
        "statement": f"constat {fid}",
        "type": ftype,
        "xau_implication": imp,
        "strength": strength,
        "evidence": [{"source": data[0], "value": "x", "timestamp": TS}],
        "depends_on_data": data,
    }


def _write_agents(run: Run, overrides: dict[str, dict[str, Any]] | None = None) -> None:
    ref, price = _level(run, "pdh")
    agents = {
        "macro-event-risk": _agent("macro-event-risk", "MAC", [_finding("MAC-01", "bullish", ["FRED:DFII10"])]),
        "gold-drivers": _agent("gold-drivers", "GD", [_finding("GD-01", "bearish", ["https://www.gold.org/x"])]),
        "market-structure": _agent(
            "market-structure",
            "MS",
            [
                _finding("MS-01", "bearish", ["computed/structure.json"]),
                _finding("MS-02", "bullish", ["computed/liquidity.json"], 1),
            ],
            levels=[{"label": "PDH", "price": price, "source_ref": ref}],
        ),
        "order-flow": {**_agent("order-flow", "OF", []), "status": "degraded"},
    }
    agents.update(overrides or {})
    (run.dir / "agents").mkdir(exist_ok=True)
    for name, body in agents.items():
        (run.dir / "agents" / f"{name}.json").write_text(json.dumps(body, ensure_ascii=False))


def test_validate_ok(run_dir: Path, cfg: ProjectConfig) -> None:
    run = load_run(run_dir)
    _write_agents(run)
    res = validate_agents(run, cfg.settings)
    assert res.ok, res.errors


def test_validate_catches_wrong_price_and_missing_file(run_dir: Path, cfg: ProjectConfig) -> None:
    run = load_run(run_dir)
    ref, price = _level(run, "pdh")
    bad = _agent("market-structure", "MS", [], levels=[{"label": "PDH", "price": price + 5, "source_ref": ref}])
    _write_agents(run, {"market-structure": bad})
    (run.dir / "agents" / "order-flow.json").unlink()
    res = validate_agents(run, cfg.settings)
    assert any("≠" in e for e in res.errors["market-structure"])
    assert "order-flow" in res.errors


def test_validate_catches_invented_event_time(run_dir: Path, cfg: ProjectConfig) -> None:
    run = load_run(run_dir)
    cal = run.calendar()
    assert cal is not None and [e.name for e in cal.events] == []  # NFP du 04/12 hors fenêtre de 48 h au 01/12
    ev = {
        "time_paris": "2026-12-01T16:00:00+01:00",
        "name": "ISM Manufacturing",
        "tier": 2,
        "consensus": {"status": "not_found"},
        "previous": {"status": "not_found"},
        "revision": {"status": "not_found"},
        "scenarios": {"above": "a", "inline": "b", "below": "c"},
        "xau_volatility_risk": "medium",
        "blackout": {"start": "2026-12-01T15:55:00+01:00", "end": "2026-12-01T16:05:00+01:00"},
    }
    _write_agents(run, {"macro-event-risk": _agent("macro-event-risk", "MAC", [], events=[ev])})
    res = validate_agents(run, cfg.settings)
    assert res.ok and any("à vérifier" in w for w in res.warnings["macro-event-risk"])


def test_matrix_counts_shared_data_once(run_dir: Path, cfg: ProjectConfig) -> None:
    run = load_run(run_dir)
    _write_agents(run)
    res = validate_agents(run, cfg.settings)
    m = build_matrix(res.reports)
    g = {r.finding_id: r.group for r in m.rows}
    assert g["MS-01"] == g["MS-02"]  # mêmes bougies (computed/*) → un seul groupe
    assert len({g["MAC-01"], g["GD-01"], g["MS-01"]}) == 3
    assert m.independent_groups_by_direction["mixed"] == 1  # MS-01 baissier + MS-02 haussier
    assert m.independent_groups_by_direction["bullish"] == 1 and m.independent_groups_by_direction["bearish"] == 1
    assert any("contradictoires" in d for d in m.disagreements)


def _plan(run: Run, **kw: Any) -> dict[str, Any]:
    pdl, pdh, asia_l = _level(run, "pdl")[1], _level(run, "pdh")[1], _level(run, "asia_low")[1]
    base: dict[str, Any] = {
        "run_id": AS_OF.isoformat(),
        "as_of": AS_OF.isoformat(),
        "bias": "bullish",
        "confidence_pct": 40,
        "confidence_rationale": "test",
        "evidence_for": ["MAC-01"],
        "evidence_against": ["GD-01"],
        "scenarios": [
            {
                "id": "S1",
                "name": "bullish",
                "zone_of_interest": [pdl, pdl],
                "trigger": "t",
                "confirmation": "c",
                "invalidation": asia_l,
                "targets": [pdh],
            }
        ],
        "scalping_zones": [
            {"zone": [pdl, pdl], "required_confirmation": "c", "valid_window_paris": ["09:00", "11:00"]}
        ],
        "abstention": {"active": False, "reasons": []},
    }
    base.update(kw)
    return base


def test_check_plan_ok_and_errors(run_dir: Path, cfg: ProjectConfig) -> None:
    run = load_run(run_dir)
    _write_agents(run)
    reports = validate_agents(run, cfg.settings).reports
    plan, errors, _ = check_plan(json.dumps(_plan(run)), run, cfg.settings, reports)
    assert plan is not None and errors == []
    bad = _plan(run, evidence_for=["MAC-99"])
    bad["scenarios"][0]["targets"] = [_level(run, "pdh")[1] + 7.77]
    bad["scenarios"][0]["reward_risk"] = 2.0
    _, errors, _ = check_plan(json.dumps(bad), run, cfg.settings, reports)
    assert any("MAC-99" in e for e in errors)
    assert any("aucun niveau calculé" in e for e in errors)
    assert any("Risk Manager" in e for e in errors)


def test_report_written_and_mobile_friendly(run_dir: Path, cfg: ProjectConfig) -> None:
    run = load_run(run_dir)
    _write_agents(run)
    reports = validate_agents(run, cfg.settings).reports
    plan = Plan.model_validate(_plan(run))
    from gold_daytrader.risk import apply_to_plan, evaluate

    risk = evaluate(plan, run, cfg.risk)
    (run.dir / "risk_check.json").write_text(risk.model_dump_json())
    plan = apply_to_plan(plan, risk)
    _, errors, _ = check_plan(plan.model_dump_json(), run, cfg.settings, reports)
    assert errors == []  # R:R recopié par le code : accepté
    md, ht = write_report(run, plan, build_matrix(reports), reports, cfg, risk)
    text = md.read_text()
    for section in (
        "A. Direction du jour",
        "B. Agenda",
        "C. Niveaux à surveiller",
        "D. Scénarios",
        "E. Confrontation des agents",
    ):
        assert f"## {section}" in text
    assert "aucun ordre" in text and "élevé pour du scalping" in text and "PRIX DE RÉFÉRENCE" in text
    assert "Risque / lot" in text and "spread non vérifiable" in text
    (run.dir / "risk_check.json").unlink()
    page = ht.read_text()
    assert 'name="viewport"' in page and "prefers-color-scheme:dark" in page and "<script" not in page


def test_challenge_to_other_agent_found_when_validating_one_agent(run_dir: Path, cfg: ProjectConfig) -> None:
    run = load_run(run_dir)
    ch = {
        "target_agent": "market-structure",
        "finding_id": "MS-01",
        "argument": "a",
        "evidence": [{"source": "computed/structure.json", "timestamp": TS}],
    }
    _write_agents(run, {"contrarian": _agent("contrarian", "CTR", [], challenges=[ch])})
    res = validate_agents(run, cfg.settings, ["contrarian"])
    assert res.ok and not res.warnings.get("contrarian")


def test_load_run_ignores_non_compute_files(tmp_path: Path) -> None:
    import shutil

    from gold_daytrader.director.io import load_run

    src = Path("runs/5b/2026-03-04")
    dst = tmp_path / "run"
    shutil.copytree(src, dst)
    run = load_run(dst)
    assert "structure" in run.computed
    assert (dst / "computed" / "setup_stats.json").exists()


def test_report_v12_full_analysis(run_dir: Path, cfg: ProjectConfig) -> None:
    """Plan v1.2 : l'analyse complète reste le livrable ; étiquettes et suivi s'y ajoutent."""
    from gold_daytrader.desk.labels import label_plan, load_stage1
    from gold_daytrader.research.engine import load_catalog
    from gold_daytrader.schemas.desk import TrackingReport

    run = load_run(run_dir)
    _write_agents(run)
    reports = validate_agents(run, cfg.settings).reports
    pdl, pdh = _level(run, "pdl")[1], _level(run, "pdh")[1]
    raw = _plan(run, schema_version="1.2", confidence_pct=52)
    raw["scenarios"][0]["trigger_rule"] = {"kind": "close_above", "level": pdl, "timeframe": "15m"}
    raw["scenarios"][0]["related_setup"] = "va_rejection"
    raw["synthesis"] = {
        "direction": "Biais légèrement haussier.",
        "macro": "MACRO-TEXTE",
        "technical": "TECH-TEXTE",
        "dollar_rates": "TAUX-TEXTE",
        "events": "EVT-TEXTE",
        "intraday": "INTRADAY-TEXTE",
    }
    raw["key_levels"] = [{"price": pdh, "label": "PDH", "justification": "plus haut d'hier", "importance": "haute"}]
    raw["agent_disagreements"] = [
        {"topic": "taux", "positions": ["MAC-01 haussier", "GD-01 baissier"], "resolution": "non tranché"}
    ]
    raw["catalog_scenarios"] = [{"id": "S2", "setup_id": "va_rejection", "direction": "long"}]
    plan, errors, _ = check_plan(json.dumps(raw), run, cfg.settings, reports)
    assert plan is not None and errors == []
    lab = label_plan(
        plan, load_stage1(ROOT / "docs/phase5b/results/stage1.json"), load_catalog(ROOT / "config/setups_catalog.yaml")
    )
    (run.dir / "scenario_labels.json").write_text(lab.model_dump_json())
    trk = TrackingReport(
        run_id=plan.run_id, plan_file="plan.json", plan_sha256="0" * 64, data_until=None, final=False,
        scenarios=[], levels=[], notes=["SUIVI-NOTE"],
    )  # fmt: skip
    (run.dir / "tracking.json").write_text(trk.model_dump_json())
    try:
        md, _ = write_report(run, plan, build_matrix(reports), reports, cfg, None)
        text = md.read_text()
    finally:
        (run.dir / "scenario_labels.json").unlink()
        (run.dir / "tracking.json").unlink()
    for x in ("MACRO-TEXTE", "TECH-TEXTE", "TAUX-TEXTE", "EVT-TEXTE", "INTRADAY-TEXTE", "SUIVI-NOTE"):
        assert x in text
    for x in ("## Plan intraday", "Niveaux retenus", "plus haut d'hier", "Désaccord — taux", "NON TESTÉ", "TESTÉ"):
        assert x in text
    assert "ne s'appliquent pas tels quels" in text and "aucun avantage démontré" in text
