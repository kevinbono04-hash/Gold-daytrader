"""Stockage SQLite append-only : événements (jamais modifiés ni supprimés) et compteur d'appels API."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  run_id TEXT, plan_file TEXT, scenario_id TEXT, kind TEXT, time TEXT, price REAL, detail TEXT,
  recorded_at TEXT, notified INTEGER DEFAULT 0,
  UNIQUE(run_id, plan_file, scenario_id, kind, time)
);
CREATE TABLE IF NOT EXISTS api_calls (day TEXT PRIMARY KEY, n INTEGER);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
"""


class Store:
    def __init__(self, path: Path | str) -> None:
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def add_event(
        self, run_id: str, plan_file: str, scenario_id: str, kind: str, time: datetime, price: float | None,
        detail: str, now: datetime,
    ) -> bool:  # fmt: skip
        """True si l'événement est nouveau (sinon déjà enregistré : rien n'est réécrit)."""
        cur = self.db.execute(
            "INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?,0)",
            (run_id, plan_file, scenario_id, kind, time.isoformat(), price, detail, now.isoformat()),
        )
        self.db.commit()
        return cur.rowcount == 1

    def events(self, run_id: str) -> list[tuple[str, str, str, str, float | None, str]]:
        rows = self.db.execute(
            "SELECT plan_file, scenario_id, kind, time, price, detail FROM events WHERE run_id=? ORDER BY time",
            (run_id,),
        )
        return list(rows)

    def count_call(self, day: str) -> int:
        self.db.execute(
            "INSERT INTO api_calls VALUES (?,1) ON CONFLICT(day) DO UPDATE SET n = n + 1", (day,)
        )  # fmt: skip
        self.db.commit()
        return self.calls(day)

    def calls(self, day: str) -> int:
        row = self.db.execute("SELECT n FROM api_calls WHERE day=?", (day,)).fetchone()
        return int(row[0]) if row else 0

    def get(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return str(row[0]) if row else None

    def put(self, key: str, value: str) -> None:
        self.db.execute(
            "INSERT INTO state VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value)
        )
        self.db.commit()
