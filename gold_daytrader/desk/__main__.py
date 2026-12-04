"""Trading Desk (v1.2). Aucune de ces commandes ne passe d'ordre.

python -m gold_daytrader.desk labels   --run runs/<date>            # TESTÉ / NON TESTÉ (code)
python -m gold_daytrader.desk freeze   --run runs/<date> [--file plan_update_1.json --reason "..."]
python -m gold_daytrader.desk track    --run runs/<date> [--until ISO] [--final] [--sources yaml]
python -m gold_daytrader.desk decision --run runs/<date> --text "..." [--scenario S1]
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..data.base import build_adapter
from ..director.io import load_run
from ..journal.__main__ import default_until
from ..research.engine import load_catalog
from ..schemas.computed import VolatilityOutput
from ..schemas.config import load_config
from ..schemas.desk import ScenarioLabels
from ..schemas.plan import Plan
from . import decisions
from .freeze import freeze, latest, verify
from .labels import label_plan, load_stage1
from .tracker import track_plan


def _labels(run_dir: Path, plan: Plan) -> ScenarioLabels:
    lab = label_plan(plan, load_stage1(), load_catalog())
    (run_dir / "scenario_labels.json").write_text(lab.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return lab


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["labels", "freeze", "track", "decision"])
    p.add_argument("--run", required=True)
    p.add_argument("--file", default="plan.json")
    p.add_argument("--reason", default="plan du matin")
    p.add_argument("--until", default=None)
    p.add_argument("--final", action="store_true")
    p.add_argument("--config", default="config")
    p.add_argument("--sources", default=None)
    p.add_argument("--text", default=None)
    p.add_argument("--scenario", default=None)
    a = p.parse_args(argv)
    run_dir = Path(a.run)

    if a.cmd == "decision":
        if not a.text:
            p.error("--text est obligatoire")
        d = decisions.record(run_dir, a.text, a.scenario)
        print(f"Décision enregistrée à {d.recorded_at:%H:%M} UTC")
        return 0

    if a.cmd == "labels":
        lab = _labels(run_dir, Plan.model_validate_json((run_dir / a.file).read_text(encoding="utf-8")))
        for x in lab.labels:
            print(f"{x.scenario_id} : {x.label}")
        return 0

    if a.cmd == "freeze":
        fr = freeze(run_dir, a.file, a.reason)
        print(f"{fr.file} gelé (v{fr.version}) sha256 {fr.sha256[:12]}… à {fr.frozen_at:%H:%M:%S} UTC")
        return 0

    # track : suit la dernière version gelée
    errs = verify(run_dir)
    if errs:
        print("⛔ " + " ; ".join(errs))
        return 2
    last = latest(run_dir)
    if last is None:
        print("⛔ plan non gelé : lancer d'abord `freeze`")
        return 2
    rec = last
    plan = Plan.model_validate_json((run_dir / rec.file).read_text(encoding="utf-8"))
    lab = _labels(run_dir, plan)
    cfg = load_config(a.config, sources_path=a.sources)
    run = load_run(run_dir)
    until = datetime.fromisoformat(a.until) if a.until else min(default_until(plan.as_of), datetime.now(UTC))
    entry = next(e for e in sorted(cfg.sources.feeds["xauusd_bars"], key=lambda e: e.priority) if e.enabled)
    bars = build_adapter(entry, "xauusd_bars").get(as_of=until, start=plan.as_of - timedelta(minutes=5)).data
    vol = run.computed.get("volatility")
    atr15 = (
        next((x.value for x in vol.atr if x.timeframe == "15m"), None) if isinstance(vol, VolatilityOutput) else None
    )
    rep = track_plan(
        plan, bars, until, {x.scenario_id: x.label for x in lab.labels}, rec.file, rec.sha256, atr15, a.final
    )
    (run_dir / "tracking.json").write_text(rep.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(f"Suivi jusqu'à {rep.data_until} (plan {rec.file} v{rec.version})")
    for t in rep.scenarios:
        print(f"  {t.scenario_id} [{t.label}] {t.status} — confirmation {t.confirmation}")
    for e in rep.levels:
        print(f"  {e.time:%H:%M} UTC {e.kind} {e.level_label} {e.level_price}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
