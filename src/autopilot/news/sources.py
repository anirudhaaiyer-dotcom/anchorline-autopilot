import html
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import yaml
from pydantic import BaseModel

from .. import logs
from .items import Item, make_item
from .symbols import Co, match_symbols


class Source(BaseModel):
    id: str
    type: str                    # ticker_feed | feed
    url: str                     # ticker_feed: {symbol} is substituted
    tier: str                    # primary | secondary | macro
    trust_prior: float
    rate_limit_s: float = 0.5
    enabled: bool = True
    symbol: str | None = None    # feed owned by one company
    macro: bool = False          # keep items without a symbol
    rationale: str = ""
    tested_links: list[str] = []
    note: str = ""


def load_sources(path: str | Path = "config/sources.yaml") -> list[Source]:
    return [Source(**s) for s in yaml.safe_load(Path(path).read_text())["sources"]]


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse_feed(src: Source, xml: str, status: int, universe: dict[str, Co],
               hint: str | None = None, now: datetime | None = None) -> list[Item]:
    out = []
    for e in feedparser.parse(xml).entries:
        title, link = strip_html(e.get("title", "")), e.get("link", "")
        text = strip_html(e.get("summary", "") or e.get("description", ""))
        pub = (datetime(*e.published_parsed[:6], tzinfo=timezone.utc)
               if e.get("published_parsed") else None)
        syms = match_symbols(title, text, universe, hint=hint, hint_trusted=bool(src.symbol))
        if link and title and (syms or src.macro):
            out.append(make_item(src.id, link, title, text, pub, status, syms, now))
    return out


def collect(sources: list[Source], universe: dict[str, Co], http, limit: int | None = None) -> list[Item]:
    """Fetch every enabled source. A failing fetch is logged and skipped, never fatal."""
    items: list[Item] = []
    for src in (s for s in sources if s.enabled):
        targets = list(universe)[:limit] if src.type == "ticker_feed" else [src.symbol]
        for sym in targets:
            url = src.url.format(symbol=sym) if src.type == "ticker_feed" else src.url
            try:
                r = http.get(url)
                if r.status_code == 200:
                    items += parse_feed(src, r.text, r.status_code, universe, hint=sym)
                else:
                    logs.log("source_errors", source=src.id, url=url, status=r.status_code)
            except Exception as e:  # noqa: BLE001
                logs.log("source_errors", source=src.id, url=url, error=type(e).__name__)
            time.sleep(src.rate_limit_s)
    return items
