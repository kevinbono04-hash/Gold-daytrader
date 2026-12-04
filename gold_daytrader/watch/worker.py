"""Un cycle de surveillance : budget API → bougies → cycle de vie v1.3 → nouveaux événements → notifications.

Budget Twelve Data (plan gratuit Basic : 800 appels/jour, 8/minute), mesuré et documenté dans
docs/gold-desk/worker.md : 1 appel par cycle, cycles seulement quand un scénario est actif.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from ..desk.freeze import latest, verify
from ..desk.lifecycle import TERMINAL, run_plan
from ..schemas.computed import CalendarOutput
from ..schemas.plan import Plan
from .notify import Notifier, message
from .store import Store

PARIS = ZoneInfo("Europe/Paris")
DAILY_CAP = 600  # appels/jour pour le worker : 800 − ~40 du calcul du matin − marge de sécurité ≥ 20 %
STALE_AFTER = timedelta(minutes=10)
SOURCE = "Twelve Data XAU/USD 5m (spot OTC, quasi temps réel, sans bid/ask)"
FetchBars = Callable[[datetime, datetime], pd.DataFrame]


@dataclass
class CycleResult:
    polled: bool
    reason: str
    new_events: list[tuple[str, str]] = field(default_factory=list)
    calls_today: int = 0


def market_open(now: datetime) -> bool:
    """Or spot : du dimanche 23:00 au vendredi 22:00 (UTC, approximatif), pause quotidienne 22:00–23:00 UTC."""
    wd, h = now.weekday(), now.hour
    if wd == 5 or (wd == 6 and h < 23) or (wd == 4 and h >= 22):
        return False
    return h != 22


def cycle(now: datetime, runs_root: Path, store: Store, fetch: FetchBars, notifier: Notifier,
          cap: int = DAILY_CAP) -> CycleResult:  # fmt: skip
    run_dir = runs_root / now.astimezone(PARIS).date().isoformat()
    rec = latest(run_dir) if run_dir.exists() else None
    if rec is None:
        return CycleResult(False, "aucun plan gelé aujourd'hui")
    if verify(run_dir):
        return CycleResult(False, "plan modifié après gel : suivi refusé")
    plan = Plan.model_validate_json((run_dir / rec.file).read_text(encoding="utf-8"))
    run_id = plan.run_id.isoformat()
    new: list[tuple[str, str]] = []
    _macro(run_dir, run_id, rec.file, now, store, notifier, new)

    prev = store.get(f"status:{run_id}:{rec.file}")
    if prev == "terminé":
        return CycleResult(False, "tous les scénarios sont terminés", new)
    if not market_open(now):
        return CycleResult(False, "marché fermé", new)
    day = now.date().isoformat()
    if store.calls(day) >= cap:
        return CycleResult(False, f"budget API du jour atteint ({cap})", new, store.calls(day))
    calls = store.count_call(day)
    bars = fetch(plan.as_of - timedelta(minutes=5), now)
    last_close = (pd.to_datetime(bars["time"], utc=True).max() + timedelta(minutes=5)) if not bars.empty else None
    stale = last_close is None or now - last_close.to_pydatetime() > STALE_AFTER
    was_stale = store.get("stale") == "1"
    if stale != was_stale:
        kind = "donnees_perimees" if stale else "donnees_retablies"
        detail = f"dernière bougie close : {last_close:%H:%M} UTC" if last_close is not None else "aucune bougie"
        if store.add_event(run_id, rec.file, "-", kind, now, None, detail, now):
            new.append(("-", kind))
            notifier.send(f"XAUUSD : {kind.replace('_', ' ')}", detail + f" · source {SOURCE}", kind)
        store.put("stale", "1" if stale else "0")
    # les règles n'utilisent que des bougies closes : une donnée périmée ne peut pas créer de confirmation
    life = run_plan(plan, bars, now, rec.file, rec.sha256)
    (run_dir / "lifecycle.json").write_text(life.model_dump_json(indent=2) + "\n", encoding="utf-8")
    for sc in life.scenarios:
        for e in sc.events:
            if store.add_event(run_id, rec.file, sc.scenario_id, e.kind, e.time, e.price, e.detail, now):
                new.append((sc.scenario_id, e.kind))
                notifier.send(*message(sc.scenario_id, e.kind, e.price, e.time, sc.status, SOURCE), e.kind)
    done = all(sc.status in TERMINAL or sc.status == f"TP{len(s.targets)} ATTEINT"
               for sc, s in zip(life.scenarios, [x for x in plan.scenarios if x.trigger_rule], strict=True))  # fmt: skip
    if done and life.scenarios:
        store.put(f"status:{run_id}:{rec.file}", "terminé")
    return CycleResult(True, "suivi", new, calls)


def _macro(run_dir: Path, run_id: str, plan_file: str, now: datetime, store: Store, notifier: Notifier,
           new: list[tuple[str, str]]) -> None:  # fmt: skip
    """Rappel des publications de rang 1, au début de leur blackout (sans appel API)."""
    p = run_dir / "computed" / "calendar.json"
    if not p.exists():
        return
    cal = CalendarOutput.model_validate_json(p.read_text(encoding="utf-8"))
    for ev in cal.events:
        if not (ev.tier == 1 and ev.blackout_start and ev.blackout_start <= now <= ev.time_utc):
            continue
        if not store.add_event(run_id, plan_file, "-", "macro", ev.time_utc, None, ev.name, now):
            continue
        new.append(("-", "macro"))
        until = f" (jusqu'à {ev.blackout_end.astimezone(PARIS):%H:%M})" if ev.blackout_end else ""
        body = f"Publication à {ev.time_utc.astimezone(PARIS):%H:%M} Paris : ne pas entrer pendant le blackout{until}."
        notifier.send(f"XAUUSD : {ev.name}", body, "macro")
