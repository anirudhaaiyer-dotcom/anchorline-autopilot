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


def news(limit: int | None = None) -> int:
    """Fetch every enabled source, store new items, print the last 24 h by source."""
    from collections import Counter

    from .clients import SafeHttp
    from .news import items, sources, symbols

    config.load_env()
    uni = symbols.load_universe()
    http = SafeHttp(headers={"User-Agent": "Mozilla/5.0 (compatible; AnchorlinePilot/0.1)"})
    got = sources.collect(sources.load_sources(), uni, http, limit)
    print(f"fetched {len(got)} mapped items, {len(items.save_new(got))} new")
    for src, n in sorted(Counter(i.source for i in items.recent(24)).items()):
        print(f"  {src}: {n}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["dry-run"]:
        return dry_run()
    if argv[:1] == ["news"]:
        return news(int(argv[1]) if len(argv) > 1 else None)
    print("usage: python -m autopilot dry-run | news [max_symbols]")
    return 2
