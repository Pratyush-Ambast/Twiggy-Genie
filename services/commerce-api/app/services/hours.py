"""Restaurant opening hours parser supporting overnight schedules (e.g. 18:00-02:00)."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def parse_open_hours(open_hours: str) -> tuple[time, time, bool]:
    parts = open_hours.strip().split("-")
    if len(parts) != 2:
        return time(10, 0), time(23, 0), False
    sh, sm = (int(x) for x in parts[0].strip().split(":"))
    eh, em = (int(x) for x in parts[1].strip().split(":"))
    start = time(sh, sm)
    end = time(eh, em)
    is_overnight = end < start
    return start, end, is_overnight


def is_within_hours(open_hours: str, at_time: datetime | None = None) -> bool:
    start, end, is_overnight = parse_open_hours(open_hours)
    now_ist = (at_time or datetime.now(IST)).astimezone(IST).time()
    if not is_overnight:
        return start <= now_ist <= end
    return now_ist >= start or now_ist <= end
