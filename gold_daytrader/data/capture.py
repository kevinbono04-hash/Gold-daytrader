"""Capture de fixtures RÉELLES (réseau) pour les tests hors ligne.

python -m gold_daytrader.data.capture fred --start 2026-09-01 --out tests/fixtures/fred
python -m gold_daytrader.data.capture bars --start 2026-11-23T00:00:00+00:00 --end 2026-11-28T00:00:00+00:00 \
    --out tests/fixtures/xauusd/twelvedata_XAUUSD_M5.csv

Les fichiers produits sont figés et versionnés ; les tests ne touchent jamais le réseau.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from .api_price_adapter import OandaPriceAdapter
from .base import DataAdapter
from .fred_adapter import FRED_CSV_URL
from .http import http_get
from .twelvedata_adapter import TwelveDataPriceAdapter

DEFAULT_SERIES = ["DGS2", "DGS10", "DFII10", "T10YIE", "GVZCLS"]


def capture_fred(series: list[str], start: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for s in series:
        body = http_get(f"{FRED_CSV_URL}?id={s}&cosd={start}", {})
        (out / f"{s}.csv").write_bytes(body)
        print(f"FRED {s} → {out / f'{s}.csv'}")
    (out / "CAPTURE.json").write_text(
        json.dumps(
            {"captured_at": datetime.now(UTC).isoformat(), "source": FRED_CSV_URL, "series": series, "start": start},
            indent=2,
        )
        + "\n"
    )


def capture_bars(provider: str, start: datetime, end: datetime, out: Path, granularity: str = "M5") -> None:
    adapter: DataAdapter = (
        TwelveDataPriceAdapter(granularity=granularity, request_pause_s=9.0)
        if provider == "twelvedata"
        else OandaPriceAdapter(granularity=granularity)
    )
    res = adapter.get(as_of=end, start=start)
    out.parent.mkdir(parents=True, exist_ok=True)
    df = res.data.drop(columns=["available_at"]).copy()
    df["time"] = df["time"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df.to_csv(out, index=False)  # .csv.gz → compressé automatiquement
    meta_path = out.parent / (out.name.split(".")[0] + ".capture.json")
    meta_path.write_text(res.meta.model_dump_json(indent=2) + "\n")
    print(f"{provider} {res.meta.rows} barres → {out}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="what", required=True)
    f = sub.add_parser("fred")
    f.add_argument("--series", nargs="*", default=DEFAULT_SERIES)
    f.add_argument("--start", required=True)
    f.add_argument("--out", type=Path, required=True)
    o = sub.add_parser("bars")
    o.add_argument("--provider", choices=["twelvedata", "oanda"], default="twelvedata")
    o.add_argument("--start", required=True)
    o.add_argument("--end", required=True)
    o.add_argument("--granularity", default="M5")
    o.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    if a.what == "fred":
        capture_fred(a.series, a.start, a.out)
    else:
        capture_bars(a.provider, datetime.fromisoformat(a.start), datetime.fromisoformat(a.end), a.out, a.granularity)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
