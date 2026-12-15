import csv
import re
from pathlib import Path
from typing import NamedTuple


class Co(NamedTuple):
    symbol: str
    name: str
    aliases: tuple[str, ...]
    sector: str


EXCH = re.compile(r"\b(?:NASDAQ|NYSE(?: American)?|AMEX|NYSEARCA)\s*:\s*([A-Z]{1,5})\b")
INDEX = re.compile(r"S&P ?500|Nasdaq[- ]?100|Dow Jones|Russell ?\d+|index (?:funds?|list|changes?)|top \d+ stocks", re.I)


def load_universe(path: str | Path = "config/universe.csv") -> dict[str, Co]:
    with open(path, newline="") as f:
        return {r["symbol"]: Co(r["symbol"], r["name"], tuple(r["aliases"].split("|")), r["sector"])
                for r in csv.DictReader(f)}


def names_hit(text: str, co: Co) -> bool:
    return any(re.search(rf"\b{re.escape(a)}\b", text) for a in co.aliases)


def match_symbols(title: str, text: str, universe: dict[str, Co],
                  hint: str | None = None, hint_trusted: bool = False) -> list[str]:
    """Symbols only from an exchange-prefixed mention or source metadata (the hint).
    A feed queried by ticker is not enough on its own: the company name must be in the
    title, unless the feed itself is the company's (hint_trusted). Index-list stories
    count only exchange-prefixed mentions, and are dropped when they list many names."""
    found = {s for s in EXCH.findall(f"{title}\n{text}") if s in universe}
    idx = bool(INDEX.search(title))
    if hint in universe and not idx and (hint_trusted or names_hit(title, universe[hint])):
        found.add(hint)
    if idx and len(found) > 3:
        return []
    return sorted(found)
