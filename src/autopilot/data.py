"""Live market data on the free plan: IEX quotes, SIP daily bars older than 15 minutes."""
import re
from datetime import datetime, timedelta, timezone

from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockLatestQuoteRequest
from alpaca.data.timeframe import TimeFrame

from .risk.gate import AssetInfo, MarketQuote


class LiveData:
    def __init__(self, trading, key: str, secret: str):
        self.t, self.h, self._vol = trading, StockHistoricalDataClient(key, secret), {}

    def asset(self, sym: str) -> AssetInfo | None:
        try:
            a = self.t.get_asset(sym)
        except Exception:  # noqa: BLE001
            return None
        cls = getattr(a.asset_class, "value", a.asset_class)
        return AssetInfo(bool(a.tradable), bool(a.fractionable), str(cls),
                         bool(re.search(r"\b(ETF|ETN|Trust|Fund)\b", a.name or "")))

    def _avg_volume(self, sym: str) -> float:
        if sym not in self._vol:
            end = datetime.now(timezone.utc) - timedelta(days=2)   # free SIP history must be >15 min old
            bars = self.h.get_stock_bars(StockBarsRequest(
                symbol_or_symbols=sym, timeframe=TimeFrame.Day, start=end - timedelta(days=35),
                end=end, feed=DataFeed.SIP)).data.get(sym, [])
            v = [b.volume for b in bars][-20:]
            self._vol[sym] = sum(v) / len(v) if v else 0.0
        return self._vol[sym]

    def quote(self, sym: str) -> MarketQuote | None:
        # shortcut: IEX top of book only (free feed) and no halt detection; a halted name fails at the broker
        try:
            q = self.h.get_stock_latest_quote(StockLatestQuoteRequest(symbol_or_symbols=sym, feed=DataFeed.IEX))[sym]
            if not q.bid_price or not q.ask_price:
                return None
            mid = (q.bid_price + q.ask_price) / 2
            return MarketQuote(mid, self._avg_volume(sym), (q.ask_price - q.bid_price) / mid * 100, False)
        except Exception:  # noqa: BLE001
            return None

    def price_at(self, sym: str, when: datetime | None) -> float | None:
        """Open of the first minute bar at/after publication (overnight news maps to the next open); None = unknown, caller fails closed."""
        if when is None:
            return None
        try:
            bars = self.h.get_stock_bars(StockBarsRequest(
                symbol_or_symbols=sym, timeframe=TimeFrame.Minute, start=when,
                end=when + timedelta(hours=20), limit=1, feed=DataFeed.IEX)).data.get(sym, [])
            return float(bars[0].open) if bars else None
        except Exception:  # noqa: BLE001
            return None
