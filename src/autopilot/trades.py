from datetime import date

from . import logs
from .risk.days import days_between


def closed_trades() -> list[dict]:
    """Round trips from the fills log: a buy opens, sells close; one record per completed trade."""
    book, out = {}, []
    for f in logs.read("fills"):
        s = f["symbol"]
        if f["side"] == "buy":
            t = book.setdefault(s, dict(symbol=s, entry_date=f["date_et"], qty=0.0, cost=0.0, sold=0.0,
                                        proceeds=0.0, url=f["url"], reason=f["reason"]))
            t["qty"] += f["qty"]
            t["cost"] += f["qty"] * f["price"]
        elif s in book:
            t = book[s]
            t["sold"] += f["qty"]
            t["proceeds"] += f["qty"] * f["price"]
            t["exit_date"] = f["date_et"]
            if t["sold"] >= t["qty"] - 1e-6:
                ep, xp = t["cost"] / t["qty"], t["proceeds"] / t["sold"]
                out.append({"symbol": s, "entry_date": t["entry_date"], "exit_date": t["exit_date"],
                            "entry_price": ep, "exit_price": xp, "qty": t["qty"], "pnl_pct": (xp / ep - 1) * 100,
                            "days_held": days_between(date.fromisoformat(t["entry_date"]),
                                                      date.fromisoformat(t["exit_date"])),
                            "reason": t["reason"], "url": t["url"]})
                del book[s]
    return out
