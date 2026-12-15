"""Pure scoring and sizing. The LLM never sizes; code does."""
from datetime import datetime, timedelta
from typing import NamedTuple

from .config import Sizing
from .news.trust import W_MIN


class Cand(NamedTuple):
    symbol: str
    confidence: float
    weight: float      # effective source trust, see eff_trust

    @property
    def score(self) -> float:
        return self.confidence * self.weight


def eff_trust(weights: list[float]) -> float:
    """Trust of the best cited source."""
    return max(weights) if weights else W_MIN


def news_fresh(published: datetime | None, now: datetime, max_hours: float, filing: bool = False) -> bool:
    """Unknown age fails; a filing not yet reflected in price may exceed the limit."""
    if filing:
        return True
    return published is not None and now - published <= timedelta(hours=max_hours)


def chase_blocked(price_at_news: float, price_now: float, chase_pct: float) -> bool:
    """True if price already rose more than chase_pct since publication (BUY direction)."""
    return price_at_news > 0 and round((price_now / price_at_news - 1) * 100, 6) > chase_pct  # round: 106/100 is 6.000000000000005


def rank(cands: list[Cand]) -> list[Cand]:
    return sorted(cands, key=lambda c: (-c.score, c.symbol))


def size_pct(confidence: float, weight: float, sz: Sizing) -> float:
    # shortcut: linear trust/confidence scaling around the 4% target; retune after real closed trades
    pct = sz.target_position_pct * (0.5 + weight) * min(1.0, confidence / 0.9)
    return round(min(pct, sz.max_position_pct), 2)
