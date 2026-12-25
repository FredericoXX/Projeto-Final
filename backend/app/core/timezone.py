"""Data civil de uma instituição, segundo o seu fuso horário."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo, available_timezones

DEFAULT_TIMEZONE = "UTC"


def validate_timezone(value: str) -> str:
    if value not in available_timezones():
        msg = "timezone must be a valid IANA time zone name"
        raise ValueError(msg)
    return value


def local_date(timezone: str, now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(ZoneInfo(timezone)).date()
