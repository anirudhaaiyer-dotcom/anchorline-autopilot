from datetime import date

from . import logs
from .risk.exits import Held


def open_from_logs() -> dict[str, dict]:
    """Open positions per our own fills log: qty, entry date, entry url and reason."""
    book: dict[str, dict] = {}
    for f in logs.read("fills"):
        b = book.setdefault(f["symbol"], {"qty": 0.0})
        if f["side"] == "buy":
            if b["qty"] <= 1e-6:
                b.update(entry_date=date.fromisoformat(f["date_et"]), entry_price=f["price"],
                         url=f["url"], reason=f["reason"])
            b["qty"] += f["qty"]
        else:
            b["qty"] -= f["qty"]
    return {s: b for s, b in book.items() if b["qty"] > 1e-6}


def reconcile(client, tol: float = 1e-4) -> list[str]:
    """Compare broker positions with our log, open positions only. Non-empty = mismatch:
    the caller places no new buys and puts it at the top of the report."""
    ours = {s: b["qty"] for s, b in open_from_logs().items()}
    theirs = {p.symbol: float(p.qty) for p in client.get_all_positions()}
    out = [f"{s}: ours {ours.get(s, 0):.6f} broker {theirs.get(s, 0):.6f}"
           for s in sorted(set(ours) | set(theirs)) if abs(ours.get(s, 0) - theirs.get(s, 0)) > tol]
    if out:
        logs.log("reconcile_mismatch", rows=out)
    return out


def held_positions(client) -> list[Held]:
    """Live view for exits: broker price and qty joined with our entry data."""
    book = open_from_logs()
    return [Held(p.symbol, float(p.qty), book[p.symbol]["entry_date"], book[p.symbol]["entry_price"],
                 float(p.current_price), book[p.symbol]["url"])
            for p in client.get_all_positions() if p.symbol in book]
