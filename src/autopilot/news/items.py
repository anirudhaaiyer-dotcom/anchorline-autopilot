import hashlib
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel

from .. import logs


class Item(BaseModel):
    id: str
    source: str
    url: str
    title: str
    published_at: datetime | None
    fetched_at: datetime
    http_status: int
    content_hash: str
    excerpt: str
    raw_text: str
    symbols: list[str] = []


def _h(s: str, n: int) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:n]


def make_item(source, url, title, text, published, status, symbols, now=None) -> Item:
    now = now or datetime.now(timezone.utc)
    return Item(
        id=_h(f"{source}|{url or title}", 16), source=source, url=url, title=title,
        published_at=published, fetched_at=now, http_status=status,
        content_hash=_h(f"{title}\n{text}", 16), excerpt=text[:400], raw_text=text,
        symbols=sorted(symbols),
    )


def save_new(items: list[Item]) -> list[Item]:
    """Append items not seen before (by id); returns the new ones."""
    seen = {r["id"] for r in logs.read("items")}
    new = []
    for i in items:
        if i.id not in seen:
            seen.add(i.id)
            new.append(i)
            logs.log("items", **i.model_dump(mode="json"))
    return new


def recent(hours: float, now: datetime | None = None) -> list[Item]:
    now = now or datetime.now(timezone.utc)
    cut = now - timedelta(hours=hours)
    out = [Item(**r) for r in logs.read("items")]
    return [i for i in out if i.fetched_at >= cut]
