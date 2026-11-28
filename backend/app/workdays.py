"""Working-day arithmetic. Factories here work Monday to Saturday; Sunday is off."""

from datetime import date, timedelta


def is_workday(d: date) -> bool:
    return d.weekday() != 6  # 6 = Sunday


def workdays_between(start: date, end: date) -> int:
    """Working days after `start` up to and including `end`. Negative if end is before start."""
    if end < start:
        return -workdays_between(end, start)
    return sum(1 for i in range(1, (end - start).days + 1) if is_workday(start + timedelta(days=i)))


def add_workdays(start: date, n: int) -> date:
    d = start
    while n > 0:
        d += timedelta(days=1)
        if is_workday(d):
            n -= 1
    return d
