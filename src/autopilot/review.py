"""Final review (R): writes docs/REVIEW.md from the logs. Every number comes from code."""
from pathlib import Path

from . import logs
from .config import Pilot
from .trades import closed_trades


def _dd(nav: list[float]) -> float:
    peak, worst = 0.0, 0.0
    for v in nav:
        peak = max(peak, v)
        worst = min(worst, (v / peak - 1) * 100 if peak else 0.0)
    return worst


def build(pilot: Pilot) -> str:
    start = pilot.account.start_nav
    rows = logs.read("nav")
    nav = rows[-1]["nav"] if rows else start
    spy = [r["spy"] for r in rows if r.get("spy")]
    spy_ret = f"{(spy[-1] / spy[0] - 1) * 100:+.2f}%" if len(spy) >= 2 else "n/a (needs two mark runs with SPY)"
    trades = closed_trades()
    wins = sum(1 for t in trades if t["pnl_pct"] > 0)
    out = ["# Review", "",
           f"- Return: {(nav / start - 1) * 100:+.2f}% (NAV {nav:,.2f} from {start:,.2f})",
           f"- SPY over the same marks: {spy_ret}",
           f"- Max drawdown on NAV marks: {_dd([r['nav'] for r in rows]):.2f}%",
           f"- Completed trades: {len(trades)} of 20 target; wins {wins}",
           "", "## Trades", "", "| Symbol | In | Out | Days | P&L % | Link |", "|---|---|---|---|---|---|"]
    out += [f"| {t['symbol']} | {t['entry_date']} | {t['exit_date']} | {t['days_held']} | {t['pnl_pct']:+.2f} | {t['url']} |" for t in trades]
    out += ["", "## Source trust (mean of Beta)", ""]
    latest = {}
    for r in logs.read("trust"):
        latest[r["source"]] = r["alpha"] / (r["alpha"] + r["beta"])
    out += [f"- {s}: {v:.2f}" for s, v in sorted(latest.items())] or ["- no updates yet"]
    out += ["", "## What worked, what did not", "", "TODO(owner): fill in after the window; code does not write opinions.", ""]
    return "\n".join(out)


def write(pilot: Pilot, path: str = "docs/REVIEW.md") -> str:
    Path(path).write_text(build(pilot))
    return path
