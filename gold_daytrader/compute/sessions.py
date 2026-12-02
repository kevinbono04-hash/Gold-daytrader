"""Sessions Asie / Londres / New York, journée de trading, niveaux de la veille et de la semaine.

Chaque session est définie dans SON fuseau (config/settings.yaml) : les changements d'heure
US/EU sont gérés par zoneinfo et le décalage temporaire US/EU est signalé.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

import pandas as pd

from ..market_hours import NEW_YORK, PARIS, us_eu_dst_mismatch
from ..schemas.computed import ComputedLevel, SessionWindow
from ..schemas.config import Settings


def trading_day(ts: datetime) -> date:
    """Journée de trading (17:00 NY → 17:00 NY), étiquetée par sa date de fin."""
    return (ts.astimezone(NEW_YORK) + timedelta(hours=7)).date()


def _hhmm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def session_windows(day_paris: date, settings: Settings) -> list[tuple[str, datetime, datetime]]:
    out: list[tuple[str, datetime, datetime]] = []
    for name, s in settings.sessions.items():
        tz = ZoneInfo(s.timezone)
        start = datetime.combine(day_paris, _hhmm(s.start), tz)
        end = datetime.combine(day_paris, _hhmm(s.end), tz)
        out.append((name, start.astimezone(ZoneInfo("UTC")), end.astimezone(ZoneInfo("UTC"))))
    return sorted(out, key=lambda x: x[1])


def compute_windows(bars_5m: pd.DataFrame, as_of: datetime, settings: Settings) -> list[SessionWindow]:
    day = as_of.astimezone(PARIS).date()
    out: list[SessionWindow] = []
    for name, start, end in session_windows(day, settings):
        state: Literal["done", "in_progress", "upcoming"] = (
            "upcoming" if as_of <= start else ("done" if as_of >= end else "in_progress")
        )
        hi = lo = None
        if state != "upcoming":
            sel = bars_5m.loc[
                (bars_5m["time"] >= pd.Timestamp(start)) & (bars_5m["available_at"] <= pd.Timestamp(min(end, as_of)))
            ]
            if not sel.empty:
                hi, lo = float(sel["high"].max()), float(sel["low"].min())
        out.append(
            SessionWindow(
                name=name,
                start=start,
                end=end,
                start_paris=start.astimezone(PARIS).strftime("%H:%M"),
                end_paris=end.astimezone(PARIS).strftime("%H:%M"),
                state=state,
                high=hi,
                low=lo,
            )
        )
    return out


def session_levels(windows: list[SessionWindow]) -> list[ComputedLevel]:
    levels: list[ComputedLevel] = []
    for w in windows:
        if w.high is None or w.low is None:
            continue
        suffix = " (en cours)" if w.state == "in_progress" else ""
        levels.append(
            ComputedLevel(id=f"{w.name}_high", price=w.high, kind="session_high", label=f"Plus haut {w.name}{suffix}")
        )
        levels.append(
            ComputedLevel(id=f"{w.name}_low", price=w.low, kind="session_low", label=f"Plus bas {w.name}{suffix}")
        )
    return levels


def _iso_week(end: pd.Timestamp) -> str:
    iso = (end - pd.Timedelta(seconds=1)).isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def daily_reference_levels(daily: pd.DataFrame, as_of: datetime) -> list[ComputedLevel]:
    """Veille (PDH/PDL/PDC), semaine précédente (PWH/PWL), ouverture du jour et de la semaine."""
    levels: list[ComputedLevel] = []
    done = daily.loc[daily["complete"]]
    if not done.empty:
        prev = done.iloc[-1]
        t = prev["end"].to_pydatetime()
        levels += [
            ComputedLevel(
                id="pdh",
                price=float(prev["high"]),
                kind="prev_day_high",
                timeframe="1D",
                time=t,
                label="Plus haut de la veille",
            ),
            ComputedLevel(
                id="pdl",
                price=float(prev["low"]),
                kind="prev_day_low",
                timeframe="1D",
                time=t,
                label="Plus bas de la veille",
            ),
            ComputedLevel(
                id="pdc",
                price=float(prev["close"]),
                kind="prev_day_close",
                timeframe="1D",
                time=t,
                label="Clôture de la veille",
            ),
        ]
    cur = daily.loc[~daily["complete"]]
    if not cur.empty:
        today = cur.iloc[-1]
        levels.append(
            ComputedLevel(
                id="day_open",
                price=float(today["open"]),
                kind="day_open",
                timeframe="1D",
                time=today["time"].to_pydatetime(),
                label="Ouverture du jour (17:00 NY)",
            )
        )
    # semaines : regroupement des journées de trading par semaine ISO de leur date de fin
    if not daily.empty:
        days = daily.copy()
        days["_week"] = [_iso_week(e) for e in daily["end"]]
        # semaine en cours = celle de la journée non terminée ;
        # le week-end, aucune (la semaine écoulée devient « précédente »)
        open_days = days.loc[~days["complete"]]
        this_week = open_days["_week"].iloc[-1] if not open_days.empty else None
        prev_weeks = days.loc[days["_week"] != this_week]
        cur_week = days.loc[days["_week"] == this_week]
        if not prev_weeks.empty:
            last = prev_weeks.loc[prev_weeks["_week"] == prev_weeks["_week"].iloc[-1]]
            if last["complete"].all():
                t = last["end"].iloc[-1].to_pydatetime()
                levels += [
                    ComputedLevel(
                        id="pwh",
                        price=float(last["high"].max()),
                        kind="prev_week_high",
                        timeframe="1D",
                        time=t,
                        label="Plus haut semaine précédente",
                    ),
                    ComputedLevel(
                        id="pwl",
                        price=float(last["low"].min()),
                        kind="prev_week_low",
                        timeframe="1D",
                        time=t,
                        label="Plus bas semaine précédente",
                    ),
                ]
        if not cur_week.empty:
            levels.append(
                ComputedLevel(
                    id="week_open",
                    price=float(cur_week["open"].iloc[0]),
                    kind="week_open",
                    timeframe="1D",
                    time=cur_week["time"].iloc[0].to_pydatetime(),
                    label="Ouverture de la semaine",
                )
            )
    return levels


def lbma_fixings_paris(day_paris: date, settings: Settings) -> dict[str, str]:
    out: dict[str, str] = {}
    for name, f in settings.lbma_fixings.items():
        dt = datetime.combine(day_paris, _hhmm(f.time), ZoneInfo(f.timezone))
        out[name] = dt.astimezone(PARIS).strftime("%H:%M")
    return out


def dst_mismatch(as_of: datetime) -> bool:
    return us_eu_dst_mismatch(as_of)
