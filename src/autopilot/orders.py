"""The only code that reaches the broker. Accepts gate-approved objects only; never retries a POST."""
import time
from datetime import datetime

from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import MarketOrderRequest

from . import logs, runtime
from .risk.gate import Approved, client_order_id

TERMINAL = {"filled", "canceled", "expired", "rejected"}


class OrderBlocked(Exception):
    """Order not sent (HALT, market closed, or could not verify idempotency). Fail closed."""


def _remote_exists(client, coid: str) -> bool:
    try:
        client.get_order_by_client_id(coid)
        return True
    except Exception as e:  # noqa: BLE001
        if getattr(e, "status_code", None) == 404:
            return False
        raise OrderBlocked("cannot verify client_order_id at broker") from e


def submit(client, a: Approved):
    if not isinstance(a, Approved):
        raise TypeError("orders.submit accepts only gate-approved orders")
    ok, why = runtime.may_place_orders(client, a.side)
    if not ok:
        raise OrderBlocked(why)
    coid = client_order_id(a.run_id, a.symbol, a.side)
    if any(r.get("client_order_id") == coid for r in logs.read("orders")) or _remote_exists(client, coid):
        return None   # second run: nothing submitted
    base = dict(client_order_id=coid, symbol=a.symbol, side=a.side, run_id=a.run_id,
                reason=a.reason, url=a.url, pct_nav=a.pct_nav, notional=a.notional, qty=a.qty)
    logs.log("orders", status="intent", **base)   # written before the POST: an unknown outcome is never resent
    req = MarketOrderRequest(
        symbol=a.symbol, side=OrderSide.BUY if a.side == "buy" else OrderSide.SELL,
        time_in_force=TimeInForce.DAY, client_order_id=coid,
        **({"notional": a.notional} if a.side == "buy" else {"qty": a.qty}))
    try:
        o = client.submit_order(req)
    except Exception as e:  # noqa: BLE001
        logs.log("orders", status="error", error=type(e).__name__, **base)
        raise
    logs.log("orders", status=str(getattr(o.status, "value", o.status)), order_id=str(o.id), **base)
    return o


def poll_fill(client, a: Approved, order, attempts: int = 6, wait: float = 10, sleep=time.sleep) -> str:
    """GET-poll until the order is terminal; log a fills row when filled. Returns last status."""
    status = ""
    for n in range(attempts):
        o = client.get_order_by_id(order.id)
        status = str(getattr(o.status, "value", o.status))
        if status in TERMINAL:
            break
        if n < attempts - 1:
            sleep(wait)
    if status == "filled":
        logs.log("fills", symbol=a.symbol, side=a.side, qty=float(o.filled_qty),
                 price=float(o.filled_avg_price), order_id=str(order.id), run_id=a.run_id,
                 reason=a.reason, url=a.url, date_et=datetime.now(runtime.ET).date().isoformat())
    return status
