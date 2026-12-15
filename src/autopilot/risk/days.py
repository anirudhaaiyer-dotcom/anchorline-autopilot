from datetime import date, timedelta


def days_between(a: date, b: date) -> int:
    """Trading days after a up to and including b (entry day = day 0).
    shortcut: weekdays only, no exchange holidays; the pilot window (14-18 Dec 2026) has none."""
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        n += d.weekday() < 5
    return n
