from datetime import date
from app.time_utils import INDIA_TZ, india_day_utc_bounds


def test_ist_day_starts_at_previous_day_1830_utc():
    start, end = india_day_utc_bounds(date(2026, 12, 7))
    assert start.isoformat() == "2026-12-06T18:30:00"
    assert end.isoformat() == "2026-12-07T18:30:00"


def test_ist_day_is_exactly_24_hours():
    start, end = india_day_utc_bounds(date(2026, 12, 7))
    assert (end - start).total_seconds() == 86400


def test_india_timezone_is_configured():
    assert str(INDIA_TZ) == "Asia/Kolkata"
