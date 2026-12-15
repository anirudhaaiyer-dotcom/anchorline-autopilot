import os
import sys

from . import config, runtime


def dry_run() -> int:
    """Read-only: prints config, HALT state and (if keys exist) paper account status."""
    config.load_env()
    pilot = config.load_pilot()
    s = pilot.sizing
    print(f"conditions: target {s.target_position_pct}% max {s.max_position_pct}% "
          f"open<={s.max_open_positions} entries/day<={s.max_new_entries_per_day} "
          f"reserve {s.cash_reserve_pct}% hold<={pilot.exits.max_hold_days}d")
    print(f"HALT: {'present' if runtime.halted() else 'absent'}")
    if not os.environ.get("ALPACA_API_KEY"):
        print("account: skipped (no Alpaca keys in env)")
        return 0
    from .clients import trading_client
    client = trading_client()  # exits if not the pinned paper account
    acct = client.get_account()
    print(f"account: paper ok, status {acct.status}, equity {acct.equity}, cash {acct.cash}")
    print(f"market open: {runtime.market_open(client)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["dry-run"]:
        return dry_run()
    print("usage: python -m autopilot dry-run")
    return 2
