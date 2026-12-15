from datetime import datetime
from zoneinfo import ZoneInfo

from . import logs

ET = ZoneInfo("America/New_York")
JOBS = ("report", "open", "midday", "exit", "mark", "inbox", "linkcheck")


def halted() -> bool:
    return (logs.data_dir() / "HALT").exists()


def run_id(job: str, now: datetime | None = None) -> str:
    if job not in JOBS:
        raise ValueError(f"unknown job {job}")
    now = (now or datetime.now(ET)).astimezone(ET)
    return f"{now:%Y-%m-%d}-{job}"


def already_ran(rid: str) -> bool:
    return any(r.get("run_id") == rid for r in logs.read("runs"))


def start_run(rid: str) -> bool:
    """True if this run_id is new (and records it); False means do nothing."""
    if already_ran(rid):
        return False
    logs.log("runs", run_id=rid)
    return True


def market_open(client) -> bool:
    """Alpaca clock is the only authority; any error means closed (fail closed)."""
    try:
        return bool(client.get_clock().is_open)
    except Exception:
        return False


def may_place_orders(client, side: str = "buy") -> tuple[bool, str]:
    # HALT stops buys only: the brief still requires everything sold by Friday's close
    if halted() and side == "buy":
        return False, "HALT"
    if not market_open(client):
        return False, "market_closed"
    return True, "ok"
