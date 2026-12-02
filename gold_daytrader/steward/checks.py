"""Contrôles qualité. Chaque fonction renvoie une liste de QualityCheck ; aucune ne modifie les données."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from ..data.bars import granularity_delta
from ..data.base import AdapterResult
from ..market_hours import expected_bar_starts, last_open_instant, market_is_open, us_eu_dst_mismatch
from ..schemas.config import RiskConfig, StewardThresholds
from ..schemas.data_quality import QualityCheck


def _c(
    name: str, feed: str, status: str, detail: str, metric: float | None = None, threshold: float | None = None
) -> QualityCheck:
    return QualityCheck.model_validate(
        {"name": name, "feed": feed, "status": status, "detail": detail, "metric": metric, "threshold": threshold}
    )


def check_bars(
    feed: str,
    res: AdapterResult | None,
    as_of: datetime,
    th: StewardThresholds,
    risk: RiskConfig,
    granularity: str = "M5",
    critical: bool = True,
) -> list[QualityCheck]:
    bad = "fail" if critical else "warn"
    if res is None or res.meta.rows == 0:
        return [_c("availability", feed, bad, "aucune barre disponible à as_of")]
    df = res.data
    out: list[QualityCheck] = [_c("availability", feed, "ok", f"{len(df)} barres ({res.meta.source})")]
    step = granularity_delta(granularity)
    t = df["time"]

    # Horodatages : UTC, croissants, sans doublon
    if str(t.dt.tz) != "UTC":
        out.append(_c("timestamps", feed, "fail", f"fuseau {t.dt.tz} au lieu de UTC"))
    dupes = int(t.duplicated().sum())
    if dupes or not t.is_monotonic_increasing:
        out.append(
            _c("duplicates", feed, "fail", f"{dupes} doublon(s), ordre croissant={t.is_monotonic_increasing}", dupes)
        )
    else:
        out.append(_c("duplicates", feed, "ok", "aucun doublon, ordre croissant"))
    epoch_s = (t - pd.Timestamp(0, tz="UTC")).dt.total_seconds()  # indépendant de la résolution (ns/µs)
    misaligned = int((epoch_s % step.total_seconds() != 0).sum())
    if misaligned:
        out.append(
            _c("bar_alignment", feed, "warn", f"{misaligned} barre(s) non alignée(s) sur {granularity}", misaligned)
        )

    # Cohérence OHLC
    o, h, lo, c = df["open"], df["high"], df["low"], df["close"]
    incoherent = int(
        (
            (h < lo)
            | (h < o)
            | (h < c)
            | (lo > o)
            | (lo > c)
            | (lo <= 0)
            | df[["open", "high", "low", "close"]].isna().any(axis=1)
        ).sum()
    )
    out.append(
        _c("ohlc_sanity", feed, "fail" if incoherent else "ok", f"{incoherent} barre(s) incohérente(s)", incoherent)
    )

    # Fraîcheur
    last_avail = pd.Timestamp(df["available_at"].max()).to_pydatetime()
    ref = last_open_instant(as_of)
    if ref is None:
        out.append(_c("freshness", feed, bad, "marché fermé depuis plus de 4 jours ?"))
    else:
        ref_end = min(as_of, ref + timedelta(minutes=1))
        age_min = max(0.0, (ref_end - last_avail).total_seconds() / 60)
        open_now = market_is_open(as_of)
        lim = th.freshness_max_minutes + step.total_seconds() / 60  # une barre en cours ne compte pas
        status = "ok" if age_min <= lim else ("warn" if age_min <= 4 * lim else bad)
        ctx = "marché ouvert" if open_now else f"marché fermé, dernière cotation {ref:%Y-%m-%d %H:%M} UTC"
        out.append(_c("freshness", feed, status, f"retard {age_min:.0f} min ({ctx})", age_min, lim))

    # Trous pendant les heures d'ouverture
    window_start = as_of - timedelta(days=th.bars_lookback_days)
    expected = expected_bar_starts(window_start, min(as_of, last_avail + step), step)
    if expected:
        have = set(t.loc[t >= pd.Timestamp(window_start)].dt.to_pydatetime())
        missing = [e for e in expected if e not in have]
        pct = 100 * len(missing) / len(expected)
        longest = _longest_run(missing, step)
        status = (
            "fail"
            if pct > th.gap_fail_pct
            else "warn"
            if pct > th.gap_warn_pct or longest > th.max_gap_warn_minutes
            else "ok"
        )
        if status == "fail" and not critical:
            status = "warn"
        detail = f"{len(missing)}/{len(expected)} barres manquantes ({pct:.1f} %), plus long trou {longest:.0f} min"
        if missing:
            detail += f" (à partir de {_longest_start(missing, step):%Y-%m-%d %H:%M} UTC)"
        out.append(_c("gaps", feed, status, detail + " — jours fériés non modélisés", pct, th.gap_warn_pct))

    # Fuseau : des barres hors séance trahissent soit un décalage de fuseau, soit des
    # cotations indicatives du fournisseur. On teste les décalages horaires plausibles.
    times = list(t.dt.to_pydatetime())

    def _off(shift_h: int) -> int:
        return sum(1 for x in times if not market_is_open(x - timedelta(hours=shift_h)))

    off_hours = _off(0)
    if off_hours <= th.break_bars_warn:
        out.append(_c("tz_alignment", feed, "ok", f"{off_hours} barre(s) hors séance", off_hours, th.break_bars_warn))
    else:
        best = min(range(-3, 4), key=_off)
        if best != 0 and _off(best) <= th.break_bars_warn:
            detail = f"{off_hours} barre(s) hors séance ; décalage de fuseau probable de {best:+d} h"
        else:
            detail = f"{off_hours} barre(s) hors séance (cotations indicatives du fournisseur ?) — à retirer"
        out.append(_c("tz_alignment", feed, "warn", detail, off_hours, th.break_bars_warn))

    # Pics de prix
    diffs = c.diff().abs().dropna()
    med = float(diffs.median()) if len(diffs) else 0.0
    if med > 0:
        spike_mask = diffs > th.spike_factor * med
        n_spikes = int(spike_mask.sum())
        when = ", ".join(
            f"{pd.Timestamp(t[i]):%d/%m %H:%M} UTC (écart {float(diffs[i]):.2f})" for i in diffs[spike_mask].index[-5:]
        )
        out.append(
            _c(
                "spikes",
                feed,
                "warn" if n_spikes else "ok",
                f"{n_spikes} saut(s) de clôture > {th.spike_factor} × médiane ({med:.2f})"
                + (f" : {when}" if when else ""),
                n_spikes,
            )
        )

    # Spread
    sp = ((df["ask_close"] - df["bid_close"]) / risk.contract.tick_size).dropna()
    if sp.empty:
        out.append(_c("spread", feed, "skipped", "bid/ask non fournis par la source"))
    else:
        last_sp, med_sp = float(sp.iloc[-1]), float(sp.median())
        if (sp < 0).any():
            status, detail = "fail", f"{int((sp < 0).sum())} spread(s) négatif(s)"
        elif last_sp > risk.max_spread_points or med_sp > risk.max_spread_points:
            status, detail = "warn", f"spread dernier {last_sp:.0f} pts, médian {med_sp:.0f} pts"
        else:
            status, detail = "ok", f"spread dernier {last_sp:.0f} pts, médian {med_sp:.0f} pts"
        out.append(_c("spread", feed, status, detail, last_sp, risk.max_spread_points))
    return out


def _runs(missing: list[datetime], step: timedelta) -> list[tuple[datetime, int]]:
    runs: list[tuple[datetime, int]] = []
    for m in missing:
        if runs and m - (runs[-1][0] + step * runs[-1][1]) == timedelta(0):
            runs[-1] = (runs[-1][0], runs[-1][1] + 1)
        else:
            runs.append((m, 1))
    return runs


def _longest_run(missing: list[datetime], step: timedelta) -> float:
    runs = _runs(missing, step)
    return max((n for _, n in runs), default=0) * step.total_seconds() / 60


def _longest_start(missing: list[datetime], step: timedelta) -> datetime:
    return max(_runs(missing, step), key=lambda r: r[1])[0]


def check_dst(as_of: datetime) -> QualityCheck:
    if us_eu_dst_mismatch(as_of):
        return _c(
            "dst_offset",
            "sessions",
            "ok",
            "ATTENTION : changement d'heure US/EU décalé, sessions NY décalées d'1 h vs Paris",
        )
    return _c("dst_offset", "sessions", "ok", "pas de décalage DST US/EU")


def check_daily_series(
    feed: str, res: AdapterResult | None, series: list[str], as_of: datetime, th: StewardThresholds
) -> list[QualityCheck]:
    if res is None or res.meta.rows == 0:
        return [_c("availability", feed, "warn", "aucune donnée disponible")]
    out: list[QualityCheck] = []
    for s in series:
        sub = res.data.loc[res.data["series"] == s]
        if sub.empty:
            out.append(_c(f"freshness:{s}", feed, "warn", f"{s} : not_found"))
            continue
        last = pd.Timestamp(sub["date"].max()).to_pydatetime()
        age = (as_of - last).total_seconds() / 86400
        out.append(
            _c(
                f"freshness:{s}",
                feed,
                "warn" if age > th.daily_series_stale_days else "ok",
                f"{s} : dernière valeur {last:%Y-%m-%d} = {float(sub['value'].iloc[-1])}",
                round(age, 2),
                th.daily_series_stale_days,
            )
        )
    return out


def check_calendar(feed: str, res: AdapterResult | None, as_of: datetime) -> list[QualityCheck]:
    if res is None or res.meta.status == "not_found":
        return [_c("availability", feed, "warn", "calendrier manuel absent : événements = not_found")]
    df = res.data
    horizon = pd.Timestamp(as_of) + pd.Timedelta(hours=24)
    day = df.loc[(df["time"] >= pd.Timestamp(as_of)) & (df["time"] <= horizon)]
    nf = int(sum(1 for v in day["consensus"] if v.get("status") == "not_found"))
    return [
        _c(
            "upcoming_events",
            feed,
            "ok",
            f"{len(day)} événement(s) dans les 24 h dont {int((day['tier'] == 1).sum())} de rang 1 ; "
            f"{nf} consensus not_found",
            float(len(day)),
        )
    ]


def check_futures_basis(feed: str, res: AdapterResult | None) -> QualityCheck:
    if res is None or res.meta.status in ("not_available", "not_found") or res.meta.rows == 0:
        return _c("xau_vs_gc", feed, "skipped", "GC/MGC non disponible : écart XAUUSD vs GC non vérifié")
    return _c("xau_vs_gc", feed, "skipped", "comparaison GC à implémenter quand la source sera branchée")
