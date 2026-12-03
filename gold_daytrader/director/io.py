"""Lecture d'un dossier de run."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..schemas.agent_report import AgentReport
from ..schemas.computed import COMPUTED_MODELS, CalendarOutput, ComputedBase, ComputedLevel
from ..schemas.data_quality import DataQualityReport


@dataclass
class Run:
    dir: Path
    dq: DataQualityReport
    computed: dict[str, ComputedBase]

    @property
    def as_of(self) -> datetime:
        return self.dq.as_of

    def levels(self) -> dict[str, tuple[str, ComputedLevel]]:
        """id complet 'computed/<module>.json#<id>' → (module, niveau)."""
        return {f"computed/{m}.json#{lv.id}": (m, lv) for m, out in self.computed.items() for lv in out.levels}

    def calendar(self) -> CalendarOutput | None:
        c = self.computed.get("calendar")
        return c if isinstance(c, CalendarOutput) else None

    def agent_path(self, name: str) -> Path:
        return self.dir / "agents" / f"{name}.json"

    def load_agent(self, name: str) -> AgentReport:
        return AgentReport.model_validate_json(self.agent_path(name).read_text(encoding="utf-8"))


def load_run(run_dir: Path | str) -> Run:
    d = Path(run_dir)
    dq = DataQualityReport.model_validate_json((d / "data_quality.json").read_text(encoding="utf-8"))
    computed: dict[str, ComputedBase] = {}
    for p in sorted((d / "computed").glob("*.json")):
        raw = json.loads(p.read_text(encoding="utf-8"))
        if "module" not in raw:  # ex. setup_stats.json (labo) : pas une sortie du compute engine
            continue
        computed[raw["module"]] = COMPUTED_MODELS[raw["module"]].model_validate(raw)
    return Run(dir=d, dq=dq, computed=computed)
