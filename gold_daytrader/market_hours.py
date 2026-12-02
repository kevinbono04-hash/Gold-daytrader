"""Heures d'ouverture du XAUUSD spot (OTC), définies en heure de New York.

Ouverture dimanche 18:00 → clôture vendredi 17:00 (America/New_York), pause quotidienne
17:00–18:00. Défini dans le fuseau de New York : les changements d'heure US sont gérés par
zoneinfo, et le décalage DST US/EU est détecté explicitement.
Les jours fériés (Thanksgiving, Noël…) ne sont pas modélisés : le Steward les voit comme des
trous et les signale.
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
LONDON = ZoneInfo("Europe/London")
PARIS = ZoneInfo("Europe/Paris")

DAILY_BREAK_START = time(17, 0)
DAILY_BREAK_END = time(18, 0)


def require_aware(ts: datetime, what: str = "datetime") -> datetime:
    if ts.tzinfo is None or ts.utcoffset() is None:
        raise ValueError(f"{what} doit avoir un fuseau horaire")
    return ts


def market_is_open(ts: datetime) -> bool:
    """Vrai si le XAUUSD spot cote à l'instant ts."""
    ny = require_aware(ts).astimezone(NEW_YORK)
    wd, t = ny.weekday(), ny.time()  # lundi = 0
    if wd == 5:  # samedi
        return False
    if wd == 6:  # dimanche : ouverture 18:00
        return t >= DAILY_BREAK_END
    if wd == 4 and t >= DAILY_BREAK_START:  # vendredi après 17:00
        return False
    return not (DAILY_BREAK_START <= t < DAILY_BREAK_END)


def in_daily_break(ts: datetime) -> bool:
    ny = require_aware(ts).astimezone(NEW_YORK)
    return DAILY_BREAK_START <= ny.time() < DAILY_BREAK_END


def expected_bar_starts(start: datetime, end: datetime, step: timedelta) -> list[datetime]:
    """Débuts de barres attendus (UTC) dans [start, end) pendant les heures d'ouverture.

    Une barre est attendue si le marché est ouvert à son début ET juste avant sa fin.
    """
    require_aware(start, "start")
    require_aware(end, "end")
    step_s = int(step.total_seconds())
    first = datetime.fromtimestamp(-(-int(start.timestamp()) // step_s) * step_s, tz=UTC)
    out: list[datetime] = []
    t = first
    while t + step <= end:
        if market_is_open(t) and market_is_open(t + step - timedelta(seconds=1)):
            out.append(t)
        t += step
    return out


def last_open_instant(as_of: datetime, max_lookback: timedelta = timedelta(days=4)) -> datetime | None:
    """Dernier instant (pas de 1 min) <= as_of où le marché était ouvert."""
    t = require_aware(as_of).astimezone(UTC).replace(second=0, microsecond=0)
    limit = t - max_lookback
    while t >= limit:
        if market_is_open(t):
            return t
        t -= timedelta(minutes=1)
    return None


def us_eu_dst_mismatch(ts: datetime) -> bool:
    """Vrai pendant les semaines où l'écart New York–Londres n'est pas de 5 h (DST décalé)."""
    require_aware(ts)
    ny_off = ts.astimezone(NEW_YORK).utcoffset()
    ldn_off = ts.astimezone(LONDON).utcoffset()
    assert ny_off is not None and ldn_off is not None
    return (ldn_off - ny_off) != timedelta(hours=5)
