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
INBOX_HOURLY = "7 * * * *"  # 24/7, GitHub backup
INBOX_MINUTES = (7, 22, 37, 52)   # Cloudflare polls the mailbox every 15 minutes, 24/7: Karthik's change lands within ~15 min
INBOX_FAST = "7,22,37,52 * * * *"


def cron(minute: int, hour: int | str) -> str:
    return f"{minute} {hour} * * {DOW}"


BACKUP_DELAY_MIN = 10   # GitHub schedule is the backup: same jobs 10 minutes after Cloudflare (run_id makes it harmless)


def github_crons() -> list[str]:
    return [cron(m + BACKUP_DELAY_MIN, h) for m, h in SCHEDULE.values()] + [INBOX_HOURLY]


def _job(name: str) -> str:
    return "inbox" if name.startswith("inbox") else name


def job_for_cron(expr: str) -> str | None:
    """Job for a GitHub backup cron string (used by the workflow); None if unknown."""
    if expr == INBOX_HOURLY:
        return "inbox"
    for name, (m, h) in SCHEDULE.items():
        if expr == cron(m + BACKUP_DELAY_MIN, h):
            return _job(name)
    return None


REPO = "anirudhaaiyer-dotcom/anchorline-autopilot"


def worker_files() -> dict[str, str]:
    """Generated so the Worker can never drift from this file."""
    import json
    sched = {f"{m}:{h}": _job(n) for n, (m, h) in SCHEDULE.items()} | {"inbox_minutes": list(INBOX_MINUTES)}
    # workers_dev = false: cron-only Worker, no public workers.dev URL. GITHUB_REPO is a public repo name, not a secret.
    toml = ('name = "anchorline-autopilot-trigger"\nmain = "index.js"\ncompatibility_date = "2026-01-01"\nworkers_dev = false\n\n'
            f'[vars]\nGITHUB_REPO = "{REPO}"\n\n'
            "[triggers]\ncrons = [" + ", ".join(json.dumps(c) for c in cloudflare_crons()) + "]\n")
    return {"worker/schedule.json": json.dumps(sched, indent=1) + "\n", "worker/wrangler.toml": toml}


def cloudflare_crons() -> list[str]:
    """Free plan allows 5 cron triggers per account: merge jobs sharing a minute."""
    by_minute: dict[int, list[int]] = {}
    for m, h in SCHEDULE.values():
        by_minute.setdefault(m, []).append(h)
    return [cron(m, ",".join(map(str, sorted(hs)))) for m, hs in by_minute.items()] + [INBOX_FAST]
