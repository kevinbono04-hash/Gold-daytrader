"""python -m gold_daytrader.export --run runs/<date> [--bars] [--hours 18] [--out web/build]

Écrit `<out>/desk.json` et `<out>/gold-desk.html` (gabarit `web/desk.html` + données intégrées).
Lecture seule sur le run. La clé de prix reste côté serveur : les bougies sont intégrées au fichier.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..data.base import build_adapter
from ..schemas.config import load_config
from .build import build_desk

TEMPLATE = Path(__file__).resolve().parents[2] / "web" / "desk.html"
MARK = "/*DESK_DATA*/null"


def render_html(desk: dict[str, object], template: Path = TEMPLATE) -> str:
    data = json.dumps(desk, ensure_ascii=False).replace("</", "<\\/")
    html = template.read_text(encoding="utf-8")
    if MARK not in html:
        raise RuntimeError(f"marqueur {MARK} absent du gabarit")
    return html.replace(MARK, data)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    p.add_argument("--out", default="web/build")
    p.add_argument("--bars", action="store_true", help="intègre les bougies 5m (réseau, source du moteur)")
    p.add_argument("--hours", type=float, default=18.0)
    p.add_argument("--until", default=None)
    p.add_argument("--config", default="config")
    p.add_argument("--sources", default=None)
    a = p.parse_args(argv)
    until = datetime.fromisoformat(a.until) if a.until else datetime.now(UTC)
    bars = None
    if a.bars:
        cfg = load_config(a.config, sources_path=a.sources)
        entry = next(e for e in sorted(cfg.sources.feeds["xauusd_bars"], key=lambda e: e.priority) if e.enabled)
        bars = build_adapter(entry, "xauusd_bars").get(as_of=until, start=until - timedelta(hours=a.hours)).data
    desk = build_desk(Path(a.run), bars, until)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "desk.json").write_text(json.dumps(desk, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "gold-desk.html").write_text(render_html(desk), encoding="utf-8")
    print(f"{out}/gold-desk.html — {len(desk['bars']['data'])} bougies, plan {desk['freeze']['file']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
