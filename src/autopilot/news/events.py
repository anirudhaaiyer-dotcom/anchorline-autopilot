import re
from typing import NamedTuple

from .items import Item

STOP = {"the", "a", "an", "of", "to", "in", "for", "on", "and", "as", "at", "by", "with", "is", "its"}


class Event(NamedTuple):
    symbol: str
    item_ids: tuple[str, ...]
    sources: tuple[str, ...]
    title: str


def _tokens(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9$%.]+", title.lower()) if w not in STOP}


def _sim(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def group_events(items: list[Item], threshold: float = 0.5) -> list[Event]:
    """Greedy: items on one symbol with similar titles are the same event."""
    clusters: list[tuple[str, set[str], list[Item]]] = []
    for it in sorted(items, key=lambda i: i.published_at or i.fetched_at):
        for sym in it.symbols:
            tok = _tokens(it.title)
            for c_sym, c_tok, members in clusters:
                if c_sym == sym and _sim(tok, c_tok) >= threshold:
                    members.append(it)
                    c_tok |= tok
                    break
            else:
                clusters.append((sym, tok, [it]))
    return [Event(s, tuple(i.id for i in m), tuple(sorted({i.source for i in m})), m[0].title)
            for s, _, m in clusters]
