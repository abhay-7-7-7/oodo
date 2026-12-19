from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def get_business_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().business_timezone)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=get_business_tz()).astimezone(UTC)
    return dt.astimezone(UTC)


def to_business_tz(dt: datetime) -> datetime:
    return ensure_utc(dt).astimezone(get_business_tz())


def now_utc() -> datetime:
    return datetime.now(UTC)


def today_business() -> date:
    return now_utc().astimezone(get_business_tz()).date()


def business_day_bounds_utc(d: date) -> tuple[datetime, datetime]:
    tz = get_business_tz()
    start_local = datetime.combine(d, time(0, 0, 0), tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def is_within_business_window(start_utc: datetime, end_utc: datetime) -> bool:
    settings = get_settings()
    start_local = to_business_tz(start_utc)
    end_local = to_business_tz(end_utc)
    if start_local.date() != end_local.date():
        return False
    window_start = time(settings.business_day_start_hour, 0)
    window_end = time(settings.business_day_end_hour, 0)
    return start_local.time() >= window_start and end_local.time() <= window_end
