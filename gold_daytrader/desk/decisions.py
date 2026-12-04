"""Journal des décisions manuelles de l'utilisateur (texte libre, horodaté). Aucune exécution."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from ..schemas.desk import ManualDecision

FILE = "decisions.jsonl"


def record(run_dir: Path, text: str, scenario_id: str | None = None, now: datetime | None = None) -> ManualDecision:
    d = ManualDecision(recorded_at=now or datetime.now(UTC), text=text, scenario_id=scenario_id)
    with (run_dir / FILE).open("a", encoding="utf-8") as f:
        f.write(d.model_dump_json() + "\n")
    return d


def load(run_dir: Path) -> list[ManualDecision]:
    p = run_dir / FILE
    if not p.exists():
        return []
    return [ManualDecision.model_validate_json(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
