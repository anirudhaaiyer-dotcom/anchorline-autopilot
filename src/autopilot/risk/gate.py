"""Deterministic risk gate. The ONLY producer of Approved, the only object orders.submit accepts.
Checks run in the brief's order; every rejection carries machine-readable reason codes."""
from dataclasses import dataclass, field
from datetime import date, datetime

from .. import scoring
from ..config import Pilot
from ..news.symbols import Co
from ..news.urlcheck import UrlCheck
from .days import days_between

_TOKEN = object()
MAX_SPREAD_PCT = 3.0     # shortcut: quotes are free-plan IEX top-of-book (thin), so 1% falsely rejected TSLA; owner approved 3% on 2026-12-15
MIN_ORDER_PCT = 0.5      # shortcut: a buy shrunk below 0.5% of NAV is rejected instead


@dataclass(frozen=True)
class Approved:
    symbol: str
    side: str                       # "buy" | "sell"
    notional: float | None          # buys: dollars
    qty: float | None               # sells: shares
    pct_nav: float
    run_id: str
    reason: str
    url: str
    item_id: str = ""
    _token: object = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        if self._token is not _TOKEN:
            raise TypeError("Approved can only be created by the risk gate")


@dataclass(frozen=True)
class Rejected:
    symbol: str
    codes: tuple[str, ...]


@dataclass(frozen=True)
class Conditions:
    paused: bool = False
    symbol_blocklist: frozenset = frozenset()
    sector_blocklist: frozenset = frozenset()
    min_confidence: float | None = None
    max_position_pct: float | None = None
    target_position_pct: float | None = None
    max_open_positions: int | None = None
    max_new_entries_per_day: int | None = None
    cash_reserve_pct: float | None = None


@dataclass(frozen=True)
class AssetInfo:
    tradable: bool = True
    fractionable: bool = True
    asset_class: str = "us_equity"
    is_etf: bool = False


@dataclass(frozen=True)
class MarketQuote:
    price: float
    avg_volume: float
    spread_pct: float
    halted: bool = False


@dataclass(frozen=True)
class Proposal:
    symbol: str
    confidence: float
    weight: float
    event_type: str
    reason: str
    quote: str
    item_id: str
    url: str
    item_text: str
    published_at: datetime | None
    url_check: UrlCheck
    price_at_news: float
    event_key: str
    filing: bool = False


@dataclass
class Ctx:
    pilot: Pilot
    universe: dict[str, Co]
    now: datetime
    today: date
    run_id: str
    nav: float
    cash: float
    cond: Conditions = Conditions()
    paper: bool = True
    halted: bool = False
    market_open: bool = True
    positions: dict[str, float] = field(default_factory=dict)       # symbol -> market value $
    pending_buys: dict[str, float] = field(default_factory=dict)    # symbol -> notional $
    used_order_ids: set[str] = field(default_factory=set)
    last_exit: dict[str, date] = field(default_factory=dict)
    event_counts: dict[str, int] = field(default_factory=dict)
    sector_counts: dict[str, int] = field(default_factory=dict)
    entries_today: int = 0
    day_pnl_pct: float = 0.0        # vs prior close
    window_pnl_pct: float = 0.0     # vs start NAV
    assets: dict[str, AssetInfo] = field(default_factory=dict)
    quotes: dict[str, MarketQuote] = field(default_factory=dict)
    run_item_ids: set[str] = field(default_factory=set)

    def reserve(self, p: Proposal, a: Approved) -> None:
        """Call after each approval so concurrent buys cannot both pass on the same cash/caps."""
        self.pending_buys[p.symbol] = self.pending_buys.get(p.symbol, 0) + (a.notional or 0)
        self.entries_today += 1
        self.event_counts[p.event_key] = self.event_counts.get(p.event_key, 0) + 1
        sec = self.universe[p.symbol].sector
        self.sector_counts[sec] = self.sector_counts.get(sec, 0) + 1


def client_order_id(run_id: str, symbol: str, side: str) -> str:
    return f"ap-{run_id}-{symbol}-{side}"


def _norm(s: str) -> str:
    return " ".join(s.split())


def _eff(ctx: Ctx) -> dict:
    s, c, r = ctx.pilot.sizing, ctx.cond, ctx.pilot.risk
    pick = lambda v, d: d if v is None else v  # noqa: E731
    return dict(
        max_pct=min(pick(c.max_position_pct, s.max_position_pct), s.ceiling_pct),
        target=pick(c.target_position_pct, s.target_position_pct),
        max_open=pick(c.max_open_positions, s.max_open_positions),
        max_entries=pick(c.max_new_entries_per_day, s.max_new_entries_per_day),
        reserve=pick(c.cash_reserve_pct, s.cash_reserve_pct),
        min_conf=pick(c.min_confidence, r.min_confidence),
    )


def evaluate_buy(p: Proposal, ctx: Ctx) -> Approved | Rejected:
    e, r, s, codes = _eff(ctx), ctx.pilot.risk, ctx.pilot.sizing, []
    bad = lambda code, cond: codes.append(code) if cond else None  # noqa: E731
    coid = client_order_id(ctx.run_id, p.symbol, "buy")
    co = ctx.universe.get(p.symbol)
    asset, q = ctx.assets.get(p.symbol), ctx.quotes.get(p.symbol)

    bad("not_paper", not ctx.paper)
    bad("halt", ctx.halted)
    bad("market_closed", not ctx.market_open)
    bad("order_id_used", coid in ctx.used_order_ids)
    bad("not_in_universe", co is None)
    bad("not_common_stock", asset is None or asset.asset_class != "us_equity" or asset.is_etf)
    bad("not_tradable", asset is None or not asset.tradable)
    bad("not_fractionable", asset is None or not asset.fractionable)
    bad("no_quote", q is None)
    if q is not None:
        bad("low_price", q.price < r.min_price)
        bad("low_volume", q.avg_volume < r.min_avg_volume)
        bad("wide_spread", q.spread_pct > MAX_SPREAD_PCT)
        bad("trading_halted", q.halted)
    bad("event_not_in_run", p.item_id not in ctx.run_item_ids)
    bad("url_unverified", not p.url_check.ok)
    bad("quote_not_verbatim", not p.quote.strip() or _norm(p.quote) not in _norm(p.item_text))
    bad("stale_news", not scoring.news_fresh(p.published_at, ctx.now, r.news_max_age_hours, p.filing))
    bad("chased", q is not None and scoring.chase_blocked(p.price_at_news, q.price, r.chase_pct))
    bad("paused", ctx.cond.paused)
    bad("symbol_blocked", p.symbol in ctx.cond.symbol_blocklist)
    bad("sector_blocked", co is not None and co.sector in ctx.cond.sector_blocklist)
    bad("low_confidence", p.confidence < e["min_conf"])
    bad("no_entry_day", ctx.today >= ctx.pilot.window.no_entry_day)
    bad("entries_cap", ctx.entries_today >= e["max_entries"])
    bad("open_cap", len(set(ctx.positions) | set(ctx.pending_buys)) >= e["max_open"])
    bad("theme_concentration",
        ctx.event_counts.get(p.event_key, 0) >= r.max_per_theme
        or (co is not None and ctx.sector_counts.get(co.sector, 0) >= r.max_per_theme))
    bad("duplicate", p.symbol in ctx.positions or p.symbol in ctx.pending_buys
        or (p.symbol in ctx.last_exit
            and days_between(ctx.last_exit[p.symbol], ctx.today) <= r.reentry_cooldown_days))
    bad("circuit_day", ctx.day_pnl_pct <= -r.day_drop_stop_pct)
    bad("circuit_window", ctx.window_pnl_pct <= -r.window_drop_stop_pct)
    bad("circuit_liquidate", ctx.window_pnl_pct <= -r.drawdown_liquidate_pct)
    if codes:
        return Rejected(p.symbol, tuple(codes))

    # sizing, symbol cap, cash: shrink where possible, reject when nothing sensible is left
    sz = s.model_copy(update={"target_position_pct": e["target"], "max_position_pct": e["max_pct"]})
    exposure = (ctx.positions.get(p.symbol, 0) + ctx.pending_buys.get(p.symbol, 0)) / ctx.nav * 100
    pct = min(scoring.size_pct(p.confidence, p.weight, sz), e["max_pct"] - exposure, s.ceiling_pct - exposure)
    if pct < MIN_ORDER_PCT:
        return Rejected(p.symbol, ("symbol_cap",))
    spare = ctx.cash - ctx.nav * e["reserve"] / 100 - sum(ctx.pending_buys.values())
    pct = min(pct, spare / ctx.nav * 100)
    if pct < MIN_ORDER_PCT:
        return Rejected(p.symbol, ("cash",))
    return Approved(p.symbol, "buy", round(ctx.nav * pct / 100, 2), None, round(pct, 2), ctx.run_id,
                    p.reason, p.url, p.item_id, _token=_TOKEN)


def approve_sell(symbol: str, qty: float, held_qty: float, price: float, reason: str, url: str,
                 ctx: Ctx) -> Approved | Rejected:
    """Exits: long-only (never sell more than held), paper, market open. HALT does not block a
    sell: the brief requires everything flat by Friday's close."""
    codes = []
    bad = lambda code, cond: codes.append(code) if cond else None  # noqa: E731
    bad("not_paper", not ctx.paper)
    bad("market_closed", not ctx.market_open)
    bad("order_id_used", client_order_id(ctx.run_id, symbol, "sell") in ctx.used_order_ids)
    bad("bad_qty", qty <= 0)
    bad("oversell", qty > held_qty + 1e-9)
    bad("no_reason", not reason.strip())
    bad("no_url", not url.strip())
    if codes:
        return Rejected(symbol, tuple(codes))
    return Approved(symbol, "sell", None, round(qty, 9), round(qty * price / ctx.nav * 100, 2), ctx.run_id,
                    reason, url, "", _token=_TOKEN)
