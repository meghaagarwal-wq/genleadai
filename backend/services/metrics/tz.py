"""Workspace-time-zone date helpers. Stored times are UTC; days/months are local."""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo, available_timezones


def valid_tz(name: str) -> bool:
    return name in available_timezones()


def local_date(record: dict, date_key: str, at_key: Optional[str], tz: str) -> Optional[str]:
    """Date-only fields are already business-local; UTC timestamps are converted."""
    if record.get(date_key):
        return str(record[date_key])[:10]
    if at_key and record.get(at_key):
        dt = datetime.fromisoformat(str(record[at_key]).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(ZoneInfo(tz)).date().isoformat()
    return None


def today_local(tz: str, now: Optional[datetime] = None) -> date:
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(tz)).date()


def month_period(day: date) -> dict:
    last = calendar.monthrange(day.year, day.month)[1]
    return {"from": day.replace(day=1).isoformat(), "to": day.isoformat(),
            "month_end": day.replace(day=last).isoformat(), "days_in_month": last, "days_elapsed": day.day}


def previous_month(day: date) -> date:
    return day.replace(day=1) - timedelta(days=1)


def in_period(d: Optional[str], period: dict) -> bool:
    return bool(d) and period["from"] <= d <= period["to"]


def weekday_name(iso: str, tz: str) -> str:
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return dt.astimezone(ZoneInfo(tz)).strftime("%A")
