from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from gold_daytrader.market_hours import (
    expected_bar_starts,
    last_open_instant,
    market_is_open,
    us_eu_dst_mismatch,
)


@pytest.mark.parametrize(
    ("ts", "is_open"),
    [
        ("2026-12-02T12:00:00+00:00", True),  # mercredi
        ("2026-12-02T22:30:00+00:00", False),  # 17:30 NY (hiver, UTC-5) : pause
        ("2026-12-02T23:00:00+00:00", True),  # 18:00 NY : réouverture
        ("2026-07-01T21:30:00+00:00", False),  # 17:30 NY (été, UTC-4) : pause
        ("2026-07-01T22:30:00+00:00", True),  # 18:30 NY été
        ("2026-12-04T21:59:00+00:00", True),  # vendredi 16:59 NY
        ("2026-12-04T22:00:00+00:00", False),  # vendredi 17:00 NY : clôture
        ("2026-12-05T12:00:00+00:00", False),  # samedi
        ("2026-12-06T22:59:00+00:00", False),  # dimanche 17:59 NY
        ("2026-12-06T23:00:00+00:00", True),  # dimanche 18:00 NY
    ],
)
def test_market_is_open(ts: str, is_open: bool) -> None:
    assert market_is_open(datetime.fromisoformat(ts)) is is_open


def test_naive_rejected() -> None:
    with pytest.raises(ValueError):
        market_is_open(datetime(2026, 12, 2, 12))


@pytest.mark.parametrize(
    ("ts", "mismatch"),
    [
        ("2026-03-15T12:00:00+00:00", True),  # US passé à l'heure d'été le 8 mars, UE le 29
        ("2026-04-15T12:00:00+00:00", False),
        ("2026-10-28T12:00:00+00:00", True),  # UE revenue le 25 oct., US le 1er nov.
        ("2026-12-02T12:00:00+00:00", False),
    ],
)
def test_dst_mismatch(ts: str, mismatch: bool) -> None:
    assert us_eu_dst_mismatch(datetime.fromisoformat(ts)) is mismatch


def test_expected_bars_skip_break_and_weekend() -> None:
    start = datetime(2026, 12, 4, 21, 0, tzinfo=UTC)  # vendredi 16:00 NY
    end = datetime(2026, 12, 7, 0, 0, tzinfo=UTC)  # dimanche 19:00 NY
    bars = expected_bar_starts(start, end, timedelta(minutes=5))
    assert bars[0] == start
    assert bars[11] == datetime(2026, 12, 4, 21, 55, tzinfo=UTC)  # dernière barre du vendredi
    assert bars[12] == datetime(2026, 12, 6, 23, 0, tzinfo=UTC)  # première du dimanche
    assert len(bars) == 12 + 12


def test_daily_break_has_no_expected_bars() -> None:
    start = datetime(2026, 12, 2, 21, 0, tzinfo=UTC)
    bars = expected_bar_starts(start, start + timedelta(hours=3), timedelta(minutes=5))
    assert len(bars) == 12 + 12  # 16:00-17:00 NY puis 18:00-19:00 NY


def test_last_open_instant_weekend() -> None:
    sat = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
    assert last_open_instant(sat) == datetime(2026, 12, 4, 21, 59, tzinfo=UTC)
