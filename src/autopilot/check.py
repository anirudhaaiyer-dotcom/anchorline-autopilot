"""Daily check (W): last 24h of logs plus Actions runs, at most 10 lines. Read-only."""
import json
import subprocess
from datetime import datetime, timedelta, timezone

from . import logs
from .trigger import REPO


def _runs(now: datetime) -> list[dict]:
    try:
        out = subprocess.run(
            ["gh", "run", "list", "--repo", REPO, "--limit", "40", "--json", "createdAt,event,status,conclusion"],
            capture_output=True, text=True, timeout=30, check=True).stdout
        cut = (now - timedelta(hours=24)).isoformat()[:19]
        return [r for r in json.loads(out) if r["createdAt"] >= cut]
    except Exception:
        return []


def lines(now: datetime | None = None, runs: list[dict] | None = None) -> list[str]:
    now = now or datetime.now(timezone.utc)
    cut = (now - timedelta(hours=24)).isoformat()
    recent = lambda name: [r for r in logs.read(name) if r.get("ts", "") >= cut]
    runs = _runs(now) if runs is None else runs
    # shortcut: "schedule" is GitHub's backup; "workflow_dispatch" is the Worker or a manual run, GitHub cannot tell them apart.
    by_event = {}
    for r in runs:
        by_event.setdefault(r["event"], []).append(r)
    out = ["triggers 24h: " + (", ".join(f"{e}={len(v)}" for e, v in sorted(by_event.items())) or "none")]
    bad = [r for r in runs if r.get("conclusion") not in (None, "", "success")]
    out.append(f"actions runs {len(runs)}, not green {len(bad)}")
    ids = [r["run_id"] for r in recent("runs")]
    dups = sorted({i for i in ids if ids.count(i) > 1})
    out.append(f"run_ids {len(ids)}, duplicate rows {len(dups)}" + (f": {dups}" if dups else ""))
    keys = [o["client_order_id"] for o in recent("orders") if o.get("status") == "intent"]
    out.append(f"orders sent {len(keys)}, repeated client_order_id {len(keys) - len(set(keys))}")
    out.append(f"rejections {len(recent('rejections'))}, source errors {len(recent('source_errors'))}")
    out.append(f"llm unreachable {len(recent('llm_unreachable'))}, invalid {len(recent('llm_invalid'))}")
    nav = logs.read("nav")
    out.append(f"last nav {nav[-1]['nav']:.2f} at {nav[-1]['ts'][:16]}, open {len(nav[-1].get('positions', []))}" if nav else "no nav rows yet")
    return out[:10]
