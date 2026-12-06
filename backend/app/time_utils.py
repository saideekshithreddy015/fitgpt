from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

INDIA_TZ = ZoneInfo("Asia/Kolkata")


def india_today() -> date:
    """Return the current calendar date in India, independent of server timezone."""
    return datetime.now(INDIA_TZ).date()


def india_day_utc_bounds(day: date) -> tuple[datetime, datetime]:
    """Return [start, end) for an IST calendar day as UTC-naive datetimes.

    Existing database timestamps are UTC-naive (datetime.utcnow), so these
    boundaries intentionally remain UTC-naive for backwards compatibility.
    """
    start_local = datetime.combine(day, time.min, tzinfo=INDIA_TZ)
    end_local = start_local + timedelta(days=1)
    start_utc = start_local.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end_local.astimezone(timezone.utc).replace(tzinfo=None)
    return start_utc, end_utc
