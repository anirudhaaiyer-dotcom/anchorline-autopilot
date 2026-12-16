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


JOBS = ("open", "midday", "exit", "mark", "report", "inbox", "linkcheck")


class DryClient:
    """Reads go to the real paper account; orders are swallowed. Nothing is ever submitted."""

    def __init__(self, real):
        self._real, self.would_send = real, []

    def __getattr__(self, name):
        return getattr(self._real, name)

    def submit_order(self, req):
        from types import SimpleNamespace
        self.would_send.append(req)
        return SimpleNamespace(id=f"dry-{len(self.would_send)}", status=SimpleNamespace(value="accepted"))

    def get_order_by_id(self, oid):
        from types import SimpleNamespace
        return SimpleNamespace(id=oid, status=SimpleNamespace(value="canceled"))

    def get_order_by_client_id(self, coid):
        raise type("NF", (Exception,), {"status_code": 404})()


def run(job: str, live: bool) -> int:
    """Default is dry: real news, real LLM, real account reads, no orders, logs in a temp dir.
    --live sends real PAPER orders and writes the real data dir."""
    import json
    import tempfile

    config.load_env()
    if not live:
        os.environ["AUTOPILOT_DATA_DIR"] = tempfile.mkdtemp(prefix="autopilot-dry-")
        print(f"DRY RUN: no orders sent; logs in {os.environ['AUTOPILOT_DATA_DIR']}")
    else:
        print("LIVE (paper account): orders will be sent")
    from .clients import SafeHttp, trading_client
    from .data import LiveData
    from .news import publishers, sources, symbols
    from .runner import Env, run_job

    real = trading_client()   # exits unless the pinned paper account
    client = real if live else DryClient(real)
    env = Env(pilot=config.load_pilot(), universe=symbols.load_universe(), sources=sources.load_sources(),
              client=client, data=LiveData(real, os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"]),
              http=SafeHttp(headers={"User-Agent": "Mozilla/5.0 (compatible; AnchorlinePilot/0.1)"}),
              key=os.environ.get("GEMINI_API_KEY", ""), limits=config.load_limits(), publishers=publishers.load())
    if live:
        from . import mailer
        env.mail_send = lambda subj, text, html=None: mailer.send(subj, text, html)
    out = run_job(job, env)
    print(json.dumps(out, default=str, indent=1))
    if not live:
        print(f"would have sent {len(client.would_send)} order(s)")
    return 1 if out["status"] == "degraded" else 0


def _llm():
    config.load_env()
    return config.load_pilot(), os.environ.get("GEMINI_API_KEY", "")


def inbox_cmd(files: list[str], send: bool) -> int:
    """No files: read UNSEEN mail over IMAP. With .eml files: process those locally (offline test).
    Acknowledgements are only sent with --send."""
    from pathlib import Path

    from . import inbox, llm, mailer
    pilot, key = _llm()
    ack = (lambda subj, text: mailer.send(subj, text)) if send else (lambda subj, text: print(f"[ack not sent] {subj}\n{text}"))
    src = (lambda allowed: ((f, Path(f).read_bytes()) for f in files)) if files else None
    print(inbox.run_inbox(pilot.llm, config.load_limits(), key, llm.generate, ack, src))
    return 0


def report_cmd(send: bool) -> int:
    from . import llm, mailer, report
    pilot, key = _llm()
    out = report.run_report(pilot, pilot.llm, key, llm.generate, (lambda s, t, h: mailer.send(s, t, h)) if send else None)
    print(out.get("text") or out["status"])
    return 0


def site_cmd(out: str) -> int:
    from . import site
    config.load_env()
    print(f"built {len(list(site.build(config.load_pilot(), out).rglob('*.html')))} pages in {out}")
    return 0


def scan_cmd(roots: list[str]) -> int:
    from . import scan
    config.load_env()
    hits = scan.scan(roots or ["data", "site"])
    print("\n".join(hits) if hits else "scan clean")
    return 1 if hits else 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["dry-run"]:
        return dry_run()
    if argv[:1] == ["news"]:
        return news(int(argv[1]) if len(argv) > 1 else None)
    if argv[:1] == ["run"] and len(argv) in (2, 3) and argv[1] in JOBS and argv[2:] in ([], ["--live"]):
        return run(argv[1], live=argv[2:] == ["--live"])
    if argv[:1] == ["inbox"]:
        return inbox_cmd([a for a in argv[1:] if not a.startswith("--")], "--send" in argv)
    if argv[:1] == ["report"]:
        return report_cmd("--send" in argv)
    if argv[:1] == ["gen-worker"]:
        from pathlib import Path

        from .trigger import worker_files
        for f, t in worker_files().items():
            Path(f).write_text(t)
        return 0
    if argv[:1] == ["job-for-cron"] and len(argv) == 2:
        from .trigger import job_for_cron
        print(job_for_cron(argv[1]) or "")
        return 0
    if argv[:1] == ["scan"]:
        return scan_cmd(argv[1:])
    if argv[:1] == ["check"]:
        from . import check
        print("\n".join(check.lines()))
        return 0
    if argv[:1] == ["review"]:
        from . import review
        print(review.write(config.load_pilot()))
        return 0
    if argv[:1] == ["site"]:
        return site_cmd(argv[1] if len(argv) > 1 else "site")
    print("usage: python -m autopilot dry-run | news [n] | run <open|midday|exit|mark|report|inbox|linkcheck> [--live] | inbox [x.eml ...] [--send] | report [--send] | site [dir] | scan [dir ...] | check | review")
    return 2
