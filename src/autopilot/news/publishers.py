"""Publisher allowlist for aggregator items. Google: " - Name" title suffix. Others: link domain."""
import re
from pathlib import Path
from urllib.parse import urlparse

import yaml

TRUSTED_TIERS = ("primary", "macro")   # company IR, SEC, Fed: allowed without a publisher check


def load(path: str | Path = "config/publishers.yaml") -> dict:
    d = yaml.safe_load(Path(path).read_text())
    return {"names": {_n(x) for x in d["names"]}, "domains": [x.lower() for x in d["domains"]]}


def _n(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def publisher(item) -> str:
    """Best guess of the real publisher: link domain, or the Google title suffix."""
    host = (urlparse(item.url).hostname or "").lower()
    if host and host != "news.google.com":
        return host
    m = re.search(r"\s[-–—|]\s([^-–—|]{2,60})$", item.title or "")
    return m.group(1).strip() if m else ""


def allowed(item, pub: dict, trusted_sources: set[str]) -> bool:
    if item.source in trusted_sources:
        return True
    p = publisher(item)
    if not p:
        return False
    if "." in p and " " not in p:     # a hostname
        return any(p == d or p.endswith("." + d) for d in pub["domains"])
    return _n(p) in pub["names"]
