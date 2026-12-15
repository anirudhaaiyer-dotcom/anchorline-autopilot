import re
from typing import NamedTuple

from .sources import strip_html
from .symbols import Co, names_hit


class UrlCheck(NamedTuple):
    status: int
    ok: bool            # status 200 AND symbol/company found in page or stored excerpt
    matched_in: str     # "page" | "excerpt" | ""


def mentions(text: str, co: Co) -> bool:
    return bool(re.search(rf"\b{re.escape(co.symbol)}\b", text)) or names_hit(text, co)


def check_url(http, url: str, co: Co, stored_excerpt: str = "") -> UrlCheck:
    """Buy-time check: the link must return 200 now and the company must appear in the
    fetched page or in the stored excerpt. Any fetch error means not ok."""
    try:
        r = http.get(url)
    except Exception:  # noqa: BLE001
        return UrlCheck(0, False, "")
    if r.status_code != 200:
        return UrlCheck(r.status_code, False, "")
    if mentions(strip_html(r.text), co):
        return UrlCheck(200, True, "page")
    if mentions(stored_excerpt, co):
        return UrlCheck(200, True, "excerpt")
    return UrlCheck(200, False, "")
