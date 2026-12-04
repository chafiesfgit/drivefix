"""Free time slots of a mechanic for one day. Pure functions: easy to test, no database here.

Rules (docs/specs):
* opening hours come from the mechanic's profile ("sat-thu": "08:30-16:30"), default 08:00-17:00;
* Friday is closed (Algerian week) unless the profile lists the day;
* a slot is as long as the booked service; it must end before closing time;
* a slot never overlaps a PENDING / CONFIRMED / IN_PROGRESS booking;
* on today's date, slots already in the past are not offered.
"""
import re
from datetime import date as date_type

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]  # index = date.weekday()
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def to_min(value):
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def to_time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def valid_time(value):
    return isinstance(value, str) and bool(TIME_RE.match(value))


def _days_in(label):
    """'sat-thu' -> {sat, sun, mon, tue, wed, thu}; 'fri' -> {fri}; 'mon,wed' -> {mon, wed}. Unknown -> None."""
    label = label.strip().lower()
    result = set()
    for part in label.split(","):
        part = part.strip()
        if "-" in part:
            start, _, end = part.partition("-")
            if start not in DAYS or end not in DAYS:
                return None
            i = DAYS.index(start)
            while True:
                result.add(DAYS[i])
                if DAYS[i] == end:
                    break
                i = (i + 1) % 7
        elif part in DAYS:
            result.add(part)
        else:
            return None
    return result or None


def valid_working_hours(label, hours):
    """True for ('sat-thu', '08:00-17:00'): a known day range and an opening time before the closing time."""
    match = re.match(r"^(\d{2}:\d{2})-(\d{2}:\d{2})$", str(hours).strip())
    return bool(
        _days_in(str(label))
        and match
        and valid_time(match.group(1))
        and valid_time(match.group(2))
        and to_min(match.group(1)) < to_min(match.group(2))
    )


def opening_hours(working_hours, day, default_open, default_close):
    """(open_min, close_min) for that weekday name, or None when the garage is closed."""
    if isinstance(working_hours, dict):
        for label, hours in working_hours.items():
            days = _days_in(str(label))
            if days is None or day not in days:
                continue
            match = re.match(r"^(\d{2}:\d{2})-(\d{2}:\d{2})$", str(hours).strip())
            if match and valid_time(match.group(1)) and valid_time(match.group(2)):
                a, b = to_min(match.group(1)), to_min(match.group(2))
                if a < b:
                    return a, b
        if working_hours:
            # hours are listed but not for this day: either closed, or an unreadable label -> default week
            readable = [d for d in (_days_in(str(k)) for k in working_hours) if d]
            if readable:
                return None
    if day == "fri":
        return None
    return to_min(default_open), to_min(default_close)


def free_slots(day, working_hours, duration_min, busy, now_minutes=None, defaults=("08:00", "17:00")):
    """List of "HH:MM" start times.

    day            datetime.date of the requested day
    busy           list of (start_min, end_min) of the blocking bookings that day
    now_minutes    minutes since midnight when day == today (hide the past), else None
    """
    hours = opening_hours(working_hours, DAYS[day.weekday()], *defaults)
    if hours is None:
        return []
    opens, closes = hours
    step = max(15, duration_min)
    slots = []
    minute = opens
    while minute + step <= closes:
        past = now_minutes is not None and minute <= now_minutes
        clash = any(minute < end and minute + step > start for start, end in busy)
        if not past and not clash:
            slots.append(to_time(minute))
        minute += step
    return slots


def parse_day(value):
    try:
        return date_type.fromisoformat(value)
    except (TypeError, ValueError):
        return None
