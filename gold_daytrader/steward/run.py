"""Orchestration du Data Steward."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from ..data.base import AdapterResult, build_adapter
from ..market_hours import PARIS
from ..schemas.common import RunStatus, SourceRef
from ..schemas.config import ProjectConfig
from ..schemas.data_quality import DataQualityReport, QualityCheck
from . import checks

BAR_FEEDS = {"xauusd_bars": True, "xauusd_bars_h1": False}  # flux -> critique ?
DAILY_FEEDS = ("us_rates", "gold_drivers")


@dataclass
class FeedOutcome:
    result: AdapterResult | None
    attempts: list[str] = field(default_factory=list)


def collect_feeds(cfg: ProjectConfig, as_of: datetime, lookback: timedelta | None = None) -> dict[str, FeedOutcome]:
    """Interroge chaque flux par ordre de priorité ; repli sur la source suivante si échec ou vide."""
    lookback = lookback or timedelta(days=cfg.settings.steward.bars_lookback_days + 3)
    out: dict[str, FeedOutcome] = {}
    for feed, entries in cfg.sources.feeds.items():
        outcome = FeedOutcome(result=None)
        for entry in sorted((e for e in entries if e.enabled), key=lambda e: e.priority):
            label = f"{entry.adapter}/{entry.provider}"
            lb = timedelta(days=float(entry.options["lookback_days"])) if "lookback_days" in entry.options else lookback
            try:
                res = build_adapter(entry, feed).get(as_of=as_of, start=as_of - lb)
            except Exception as e:  # réseau, format… : on enregistre et on passe au repli
                outcome.attempts.append(f"{label} : erreur {type(e).__name__}: {e}")
                continue
            outcome.attempts.append(f"{label} : {res.meta.status} ({res.meta.rows} lignes)")
            outcome.result = res
            if res.meta.status == "ok":
                break
        out[feed] = outcome
    return out


def _source_ref(res: AdapterResult, stale: bool) -> SourceRef:
    m = res.meta
    status = "not_found" if m.status in ("not_found", "not_available") or m.rows == 0 else ("stale" if stale else "ok")
    return SourceRef.model_validate(
        {
            "name": m.source,
            "timestamp": m.last_available_at if status != "not_found" else None,
            "proxy": m.proxy,
            "status": status,
        }
    )


def run_steward(
    cfg: ProjectConfig, as_of: datetime, feeds: dict[str, FeedOutcome], run_id: datetime | None = None
) -> DataQualityReport:
    th = cfg.settings.steward
    all_checks: list[QualityCheck] = []
    sources: list[SourceRef] = []

    for feed, outcome in feeds.items():
        res = outcome.result
        if feed in BAR_FEEDS:
            gran = "M5"
            for e in cfg.sources.feeds[feed]:
                gran = str(e.options.get("granularity", gran)) if res and e.adapter == res.meta.adapter else gran
            fc = checks.check_bars(feed, res, as_of, th, cfg.risk, granularity=gran, critical=BAR_FEEDS[feed])
        elif feed in DAILY_FEEDS:
            series = [s for e in cfg.sources.feeds[feed] for s in e.series]
            fc = checks.check_daily_series(feed, res, series, as_of, th)
        elif feed == "economic_calendar":
            fc = checks.check_calendar(feed, res, as_of)
        elif feed == "futures":
            fc = [checks.check_futures_basis(feed, res)]
        else:
            fc = (
                []
                if res and res.meta.rows
                else [QualityCheck(name="availability", feed=feed, status="warn", detail="aucune donnée")]
            )
        if len(outcome.attempts) > 1:
            fc.append(QualityCheck(name="fallback", feed=feed, status="warn", detail=" | ".join(outcome.attempts)))
        all_checks += fc
        if res is not None:
            stale = any(c.status in ("warn", "fail") and c.name.startswith("freshness") for c in fc)
            sources.append(_source_ref(res, stale))

    all_checks.append(checks.check_dst(as_of))
    statuses = {c.status for c in all_checks}
    status: RunStatus = "failed" if "fail" in statuses else "degraded" if "warn" in statuses else "ok"
    return DataQualityReport(run_id=run_id or as_of, as_of=as_of, status=status, checks=all_checks, sources=sources)


def write_outputs(report: DataQualityReport, runs_dir: Path | str = "runs") -> Path:
    """Écrit runs/<date Paris>/data_quality.json ; si 'failed', ajoute l'avis d'abstention."""
    day = report.as_of.astimezone(PARIS).date().isoformat()
    d = Path(runs_dir) / day
    d.mkdir(parents=True, exist_ok=True)
    path = d / "data_quality.json"
    path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    notice = d / "ABSTENTION.md"
    if not report.report_allowed:
        fails = [f"- **{c.feed} / {c.name}** : {c.detail}" for c in report.checks if c.status == "fail"]
        notice.write_text(
            f"# Abstention — {day}\n\nLe Data Steward a classé les données en `failed` "
            f"(as_of {report.as_of.astimezone(PARIS):%Y-%m-%d %H:%M} Paris). "
            "Aucun plan n'est produit.\n\n" + "\n".join(fails) + "\n",
            encoding="utf-8",
        )
    elif notice.exists():
        notice.unlink()
    return path
