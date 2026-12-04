"""Worker de surveillance (étape C) : hors ligne, bougies figées, notifications capturées."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from gold_daytrader.watch.notify import Notifier
from gold_daytrader.watch.store import Store
from gold_daytrader.watch.worker import cycle, market_open

ROOT = Path(__file__).resolve().parents[1]
BARS = pd.read_csv(ROOT / "tests/fixtures/desk/xauusd_m5_2026-12-04_post_nfp.csv", parse_dates=["time"])
NOW = datetime(2026, 12, 4, 17, 15, 30, tzinfo=UTC)


def _setup(tmp_path: Path) -> tuple[Path, Store, Notifier, list[dict[str, object]]]:
    runs = tmp_path / "runs"
    shutil.copytree(ROOT / "runs/2026-12-04", runs / "2026-12-04", ignore=shutil.ignore_patterns("positions.jsonl"))
    sent: list[dict[str, object]] = []
    notifier = Notifier(topic="test", sender=lambda url, body, h: sent.append(json.loads(body)))
    return runs, Store(tmp_path / "w.sqlite"), notifier, sent


def _fetch(bars: pd.DataFrame = BARS):  # type: ignore[no-untyped-def]
    return lambda start, now: bars.loc[pd.to_datetime(bars["time"], utc=True) + timedelta(minutes=5) <= now]


def test_events_recorded_once_and_notified(tmp_path: Path) -> None:
    runs, store, notif, sent = _setup(tmp_path)
    r = cycle(NOW, runs, store, _fetch(), notif)
    assert r.polled and ("S1", "tp2") in r.new_events and ("S2", "invalide") in r.new_events
    assert len(sent) == len(r.new_events) and all("pas un ordre" in str(m["message"]) for m in sent)
    r2 = cycle(NOW + timedelta(minutes=2), runs, store, _fetch(), notif)
    assert r2.new_events == [] and len(sent) == len(r.new_events)  # rien n'est renvoyé ni réécrit
    assert r2.reason == "tous les scénarios sont terminés"  # plus d'appel API inutile


def test_budget_cap(tmp_path: Path) -> None:
    runs, store, notif, _ = _setup(tmp_path)
    early = datetime(2026, 12, 4, 14, 0, 30, tzinfo=UTC)
    for i in range(2):
        assert cycle(early + timedelta(minutes=2 * i), runs, store, _fetch(), notif, cap=2).polled
    r = cycle(early + timedelta(minutes=4), runs, store, _fetch(), notif, cap=2)
    assert not r.polled and "budget" in r.reason and store.calls("2026-12-04") == 2


def test_stale_data_alert_once(tmp_path: Path) -> None:
    runs, store, notif, _sent = _setup(tmp_path)
    old = BARS.loc[pd.to_datetime(BARS["time"], utc=True) < datetime(2026, 12, 4, 14, 0, tzinfo=UTC)]
    now = datetime(2026, 12, 4, 14, 30, tzinfo=UTC)
    r = cycle(now, runs, store, _fetch(old), notif)
    assert ("-", "donnees_perimees") in r.new_events
    r2 = cycle(now + timedelta(minutes=2), runs, store, _fetch(old), notif)
    assert ("-", "donnees_perimees") not in r2.new_events
    assert "tp1" not in [k for _, k in r.new_events + r2.new_events]  # aucune bougie récente : rien de nouveau


def test_market_closed_and_no_plan_and_tampered(tmp_path: Path) -> None:
    runs, store, notif, _ = _setup(tmp_path)
    assert not market_open(datetime(2026, 12, 5, 12, 0, tzinfo=UTC))  # samedi
    assert (
        cycle(datetime(2026, 12, 7, 9, 0, tzinfo=UTC), runs, store, _fetch(), notif).reason
        == "aucun plan gelé aujourd'hui"
    )
    p = runs / "2026-12-04" / "plan_update_1.json"
    p.write_text(p.read_text().replace("3712.50371", "3712.6"))
    assert "refusé" in cycle(NOW, runs, store, _fetch(), notif).reason


def test_macro_reminder_without_api_call(tmp_path: Path) -> None:
    runs, store, notif, sent = _setup(tmp_path)
    r = cycle(datetime(2026, 12, 4, 13, 20, tzinfo=UTC), runs, store, _fetch(BARS.iloc[:0]), notif, cap=0)
    assert ("-", "macro") in r.new_events and not r.polled and "NFP" in str(sent[0]["title"])
