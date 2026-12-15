"""Single list of cron expressions (UTC, December/EST). Weekday names only:
Cloudflare numbers Sunday=1, so "1-5" would mean Sunday-Thursday."""

DOW = "MON-FRI"

# job -> (minute, hour); midday sits at :03 because GitHub delays top-of-hour runs
SCHEDULE = {
    "report": (30, 13),   # 19:00 IST
    "open": (40, 14),     # 09:40 ET
    "midday": (3, 17),    # 12:03 ET
    "exit": (30, 20),     # 15:30 ET
    "mark": (30, 21),     # 16:30 ET
    "inbox_pre_report": (15, 13),
}
INBOX_HOURLY = "7 * * * *"  # 24/7


def cron(minute: int, hour: int | str) -> str:
    return f"{minute} {hour} * * {DOW}"


def github_crons() -> list[str]:
    return [cron(m, h) for m, h in SCHEDULE.values()] + [INBOX_HOURLY]


def cloudflare_crons() -> list[str]:
    """Free plan allows 5 cron triggers per account: merge jobs sharing a minute."""
    by_minute: dict[int, list[int]] = {}
    for m, h in SCHEDULE.values():
        by_minute.setdefault(m, []).append(h)
    return [cron(m, ",".join(map(str, sorted(hs)))) for m, hs in by_minute.items()] + [INBOX_HOURLY]
