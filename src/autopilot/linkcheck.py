"""Daily link check: every cited news URL, the dashboard URL and the public repo must open signed out."""
import os

from . import logs


def cited_urls(limit: int = 40) -> list[str]:
    seen: dict[str, None] = {}
    for name in ("orders", "entries"):
        for r in logs.read(name):
            if r.get("url", "").startswith("http"):
                seen[r["url"]] = None
    return list(seen)[-limit:]


def run(http) -> list[str]:
    """Returns failure strings (also logged). The report prints them at the top."""
    bad = []
    for u in cited_urls():
        try:
            if http.get(u).status_code != 200:
                bad.append(f"news link not 200: {u[:80]}")
        except Exception:  # noqa: BLE001
            bad.append(f"news link unreachable: {u[:80]}")
    dash, repo = os.environ.get("DASHBOARD_URL", ""), os.environ.get("GITHUB_REPO", "")
    if dash:
        try:
            if http.get(dash).status_code != 200:
                bad.append("dashboard URL not 200")
        except Exception:  # noqa: BLE001
            bad.append("dashboard URL unreachable")
    if repo:
        try:   # unauthenticated API call: 200 only if the repo is public
            if http.get(f"https://api.github.com/repos/{repo}").status_code != 200:
                bad.append("repo not publicly readable")
        except Exception:  # noqa: BLE001
            bad.append("repo check unreachable")
    logs.log("linkcheck", failures=bad, checked=len(cited_urls()))
    return bad
