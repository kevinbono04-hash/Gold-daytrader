"""GOLD DESK : l'export est en lecture seule, ne lit aucune bougie postérieure à `until`, échappe le HTML."""

from __future__ import annotations

import hashlib
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from gold_daytrader.export.__main__ import render_html
from gold_daytrader.export.build import build_desk

RUN = Path(__file__).resolve().parents[1] / "runs" / "2026-12-04"


def _digest(d: Path) -> dict[str, str]:
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file()}


def test_export_read_only_and_no_look_ahead(tmp_path: Path) -> None:
    run = tmp_path / "2026-12-04"
    shutil.copytree(RUN, run)
    before = _digest(run)
    t0 = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    bars = pd.DataFrame(
        [{"time": t0 + timedelta(minutes=5 * i), "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5} for i in range(4)]
    )
    desk = build_desk(run, bars, until=t0 + timedelta(minutes=10))
    assert _digest(run) == before
    assert [b[0] for b in desk["bars"]["data"]] == [
        t0.timestamp(),
        t0.timestamp() + 300,
    ]  # 12:00 et 12:05 closes à 12:10 ; 12:10 pas encore close
    assert desk["freeze"]["version"] is not None and desk["freeze"]["verify_errors"] == []
    assert {s["label"] for s in desk["plan"]["scenarios"]} == {"NON TESTÉ"}
    assert any(r["state"] == "non développé" for r in desk["roles"])
    html = render_html(desk | {"run_id": "</script><script>x()"})
    assert "</script><script>x()" not in html
