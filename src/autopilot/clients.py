import hmac
import os
import time

import httpx
from alpaca.trading.client import TradingClient


def assert_paper_account(account, expected_number: str | None) -> None:
    """Exit unless the account is a paper account AND is the pinned one.
    Compared as booleans; the account number is never printed."""
    number = str(getattr(account, "account_number", "") or "")
    pinned = bool(expected_number) and hmac.compare_digest(number, expected_number)
    if not (number.startswith("PA") and pinned):
        raise SystemExit("account check failed: not the pinned paper account")


def trading_client() -> TradingClient:
    key, secret = os.environ.get("ALPACA_API_KEY"), os.environ.get("ALPACA_SECRET_KEY")
    if not key or not secret:
        raise SystemExit("Alpaca keys not set")
    client = TradingClient(key, secret, paper=True)
    assert_paper_account(client.get_account(), os.environ.get("ALPACA_ACCOUNT_NUMBER"))
    return client


class SafeHttp:
    """Short-lived connections, explicit timeouts, GET retries only.
    There is deliberately no post(): orders go through the Alpaca SDK, never retried."""

    def __init__(self, timeout: float = 20.0, attempts: int = 3, headers: dict | None = None):
        self._h = {"Connection": "close", **(headers or {})}
        self._t = httpx.Timeout(timeout, connect=10.0)
        self._n = attempts

    def get(self, url: str, **kw) -> httpx.Response:
        last: Exception | None = None
        for i in range(self._n):
            try:
                with httpx.Client(headers=self._h, timeout=self._t, follow_redirects=True) as c:
                    r = c.get(url, **kw)
                if r.status_code < 500:
                    return r
                last = RuntimeError(f"HTTP {r.status_code}")
            except httpx.HTTPError as e:
                last = e
            time.sleep(min(2 ** i, 5))
        raise last  # type: ignore[misc]
