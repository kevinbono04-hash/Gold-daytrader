"""Exporte les JSON Schema : python -m gold_daytrader.schemas.export [--check]."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from .agent_report import AgentReport
from .computed import COMPUTED_MODELS
from .data_quality import DataQualityReport
from .desk import (
    FreezeLog,
    LifecycleReport,
    ManualDecision,
    ManualPosition,
    ScenarioLabels,
    SignalCards,
    TrackingReport,
)
from .plan import Plan
from .risk_check import RiskCheckReport

OUT_DIR = Path(__file__).parent / "json"

MODELS: dict[str, type[BaseModel]] = {
    "agent_report": AgentReport,
    "plan": Plan,
    "data_quality": DataQualityReport,
    "risk_check": RiskCheckReport,
    "desk_scenario_labels": ScenarioLabels,
    "desk_freeze_log": FreezeLog,
    "desk_tracking": TrackingReport,
    "desk_signals": SignalCards,
    "desk_lifecycle": LifecycleReport,
    "desk_position": ManualPosition,
    "desk_manual_decision": ManualDecision,
    **{f"computed_{k}": v for k, v in COMPUTED_MODELS.items()},
}


def render(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    check = "--check" in (argv if argv is not None else sys.argv[1:])
    OUT_DIR.mkdir(exist_ok=True)
    stale: list[str] = []
    for name, model in MODELS.items():
        path = OUT_DIR / f"{name}.schema.json"
        content = render(model)
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(path.name)
        else:
            path.write_text(content, encoding="utf-8")
    if stale:
        print("JSON Schema périmés (relancer l'export) :", ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
