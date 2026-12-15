from datetime import date
from typing import NamedTuple

from ..config import Pilot
from .days import days_between


class Held(NamedTuple):
    symbol: str
    qty: float
    entry_date: date
    entry_price: float
    price: float
    url: str


class ExitDecision(NamedTuple):
    symbol: str
    qty: float
    reason: str


def decide_exits(held: list[Held], nav: float, today: date, job: str, pilot: Pilot,
                 judge_exits: frozenset = frozenset(), liquidate: bool = False) -> list[ExitDecision]:
    """Pure. First matching reason wins; full exits beat trims.
    job is 'open' | 'midday' | 'exit': planned and Friday exits happen at the 15:30 exit run."""
    ex, sz, out = pilot.exits, pilot.sizing, []
    for h in held:
        days = days_between(h.entry_date, today)
        pnl = (h.price / h.entry_price - 1) * 100
        nav_pct = h.qty * h.price / nav * 100
        if liquidate:
            reason = "liquidate"
        elif today > pilot.window.last_day or (today == pilot.window.last_day and job == "exit"):
            reason = "friday_flatten"
        elif days >= ex.max_hold_days:
            reason = "hold_limit"
        elif pnl <= -ex.stop_loss_pct:
            reason = "stop_loss"
        elif h.symbol in judge_exits:
            reason = "judge_exit"
        elif job == "exit" and days >= ex.default_hold_days:
            reason = "planned_exit"
        elif nav_pct > sz.trim_above_pct:
            out.append(ExitDecision(h.symbol, round(h.qty * (1 - sz.trim_to_pct / nav_pct), 9), "trim"))
            continue
        else:
            continue
        out.append(ExitDecision(h.symbol, h.qty, reason))
    return out
