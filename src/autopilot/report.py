"""Report and dashboard data. Built only from data/*.jsonl, so it works with the broker down.
Every number comes from code; LLM prose passes the number guard or falls back to a template."""
import csv
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from jinja2 import Environment

from . import logs, runtime
from .config import Pilot
from .risk.days import days_between

TARGET_TRADES = 20
ENV = Environment(autoescape=True, trim_blocks=True, lstrip_blocks=True)
TEXT_ENV = Environment(autoescape=False, trim_blocks=True, lstrip_blocks=True)   # plain text: never HTML-escape


def load_families(path: str | Path = "config/families.csv") -> list[dict]:
    rows = [{"id": r["id"], "name": r["name"], "share": float(r["share_pct"])}
            for r in csv.DictReader(open(path))]
    assert abs(sum(r["share"] for r in rows) - 100) < 1e-9 and len(rows) == 14, "family shares must be 14 and sum to 100"
    return rows


def _pct(a: float, b: float) -> float | None:
    return round((a / b - 1) * 100, 2) if b else None


def _age_h(ts: str, now: datetime) -> float:
    return round((now - datetime.fromisoformat(ts)).total_seconds() / 3600, 1)


def gather(pilot: Pilot, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(runtime.ET).date()
    nav_rows, trades, fills = logs.read("nav"), logs.read("trades"), logs.read("fills")
    entries, rej = logs.read("entries"), logs.read("rejections")
    start = pilot.account.start_nav
    nav = nav_rows[-1]["nav"] if nav_rows else start
    spy0 = next((r["spy"] for r in nav_rows if r.get("spy")), None)
    spy1 = next((r["spy"] for r in reversed(nav_rows) if r.get("spy")), None)
    prev = [r for r in nav_rows if r["ts"][:10] < now.date().isoformat()]
    wins = sum(1 for t in trades if t["pnl_pct"] > 0)
    days = [today + timedelta(days=i) for i in range(0, 8)]
    sessions = [d for d in days if d.weekday() < 5 and d <= pilot.window.last_day]
    entry_sessions = [d for d in sessions if d < pilot.window.no_entry_day]
    open_pos = nav_rows[-1]["positions"] if nav_rows else []
    by_entry = {e["symbol"]: e for e in entries}
    positions = []
    for p in open_pos:
        e = by_entry.get(p["symbol"], {})
        ed = date.fromisoformat(e["date"]) if e.get("date") else today
        forced = ed
        for _ in range(pilot.exits.max_hold_days):
            forced += timedelta(days=1)
            while forced.weekday() >= 5:
                forced += timedelta(days=1)
        forced = min(forced, pilot.window.last_day)
        positions.append({**p, "pct_nav": round(p["value"] / nav * 100, 2) if nav else 0, "entry_date": ed.isoformat(),
                          "days_held": days_between(ed, today), "forced_exit": forced.isoformat(),
                          "reason": e.get("reason", ""), "url": e.get("url", "")})
    last_day_fills = [f for f in fills if f["date_et"] == max((f["date_et"] for f in fills), default="")]
    open_trades = len(positions)
    need = max(0, TARGET_TRADES - len(trades) - open_trades)
    cost = logs.read("cost")
    runs = logs.read("run_summary")
    health = {}
    for r in runs:
        health.setdefault(r["job"], {})["last"] = r
        if r["status"] in ("ok", "skipped"):
            health[r["job"]]["last_ok_age_h"] = _age_h(r["ts"], now)
    conds = logs.read("conditions")
    inbox = logs.read("inbox")
    trust_latest = {}
    for r in logs.read("trust"):
        trust_latest[r["source"]] = round(r["alpha"] / (r["alpha"] + r["beta"]), 2)
    return {
        "asof": now.isoformat(timespec="minutes"), "today": today.isoformat(), "nav": round(nav, 2), "start_nav": start,
        "total_ret_pct": _pct(nav, start), "spy_ret_pct": _pct(spy1, spy0) if spy0 and spy1 else None,
        "day_change_pct": _pct(nav, prev[-1]["nav"]) if prev else 0.0, "nav_series": [(r["ts"][:16], r["nav"], r.get("spy")) for r in nav_rows],
        "trades": trades, "n_closed": len(trades), "win_rate": round(wins / len(trades) * 100) if trades else None,
        "n_open": open_trades, "positions": positions, "largest_pct": max((p["pct_nav"] for p in positions), default=0.0),
        "sessions_left": len(sessions), "entry_sessions_left": len(entry_sessions),
        "required_per_session": round(need / len(entry_sessions), 1) if entry_sessions else None, "need": need,
        "actions": last_day_fills, "entries": entries, "rejections": rej[-25:], "conditions": conds,
        "inbox_counts": {s: sum(1 for r in inbox if r.get("status") == s) for s in ("applied", "ignored", "no_change")},
        "ignored": [r for r in inbox if r.get("status") == "ignored"][-5:],
        "trust": trust_latest, "health": health, "cost_today": cost[-1] if cost else None,
        "cost_total": round(sum(c["usd"] for c in cost), 4), "errors": list(dict.fromkeys([e for r in {r.get("job"): r for r in runs}.values() for e in r.get("errors", [])] + (logs.read("linkcheck") or [{"failures": []}])[-1]["failures"])),
        "halted": runtime.halted(), "last_run": runs[-1] if runs else None,
        "notes": [r["note"] for r in runs[-3:] if r.get("note")],
        "reconcile": logs.read("reconcile_mismatch")[-1:] ,
        "dashboard_url": os.environ.get("DASHBOARD_URL", ""),
    }


# ---- number guard -------------------------------------------------------------------------
NUM = re.compile(r"-?\d[\d,]*\.?\d*")


def _leaves(o, out):
    if isinstance(o, bool):
        return
    if isinstance(o, (int, float)):
        out.add(float(o))
    elif isinstance(o, dict):
        [_leaves(v, out) for v in o.values()]
    elif isinstance(o, (list, tuple)):
        [_leaves(v, out) for v in o]
    elif isinstance(o, str):
        out.update(float(x.replace(",", "")) for x in NUM.findall(o) if x.replace(",", "").replace(".", "", 1).lstrip("-").isdigit())


UNIT = re.compile(r"(\d[\d,]*)[- ](session|trade)s?\b")


def _units_ok(text: str, data: dict) -> bool:
    """A figure next to 'session(s)' or 'trade(s)' must be the data's figure for that thing, not just any figure."""
    for n, unit in UNIT.findall(text):
        keys = ("sessions_left",) if unit == "session" else ("n_closed", "n_open", "need", "target")
        if float(n.replace(",", "")) not in {data[k] for k in keys if data.get(k) is not None}:
            return False
    return True


def number_guard(text: str, data: dict) -> bool:
    """True only if every figure in text appears in the day's data (any rounding to 0-2 places,
    sign ignored). A single miss means the caller uses the template."""
    if not _units_ok(text, data):
        return False
    allowed: set[float] = set()
    _leaves(data, allowed)
    allowed |= {round(a, d) for a in list(allowed) for d in (0, 1, 2)}
    for tok in NUM.findall(text):
        v = tok.replace(",", "").rstrip(".")
        if not v or v == "-":
            continue
        if abs(float(v)) not in {abs(a) for a in allowed}:
            return False
    return True


def template_summary(d: dict) -> str:
    sp = f", SPY {d['spy_ret_pct']:+.2f}%" if d["spy_ret_pct"] is not None else ""
    return (f"NAV ${d['nav']:,.2f}, {d['total_ret_pct']:+.2f}% since start{sp}. "
            f"{d['n_closed']} of {TARGET_TRADES} trades completed, {d['n_open']} open.")


def _plain(raw: str) -> str:
    """JSON mode may return a string, a list of sentences or an object of strings; flatten to text."""
    import json
    try:
        v = json.loads(raw)
    except ValueError:
        return raw.strip()
    if isinstance(v, str):
        return v.strip()
    vals = v if isinstance(v, list) else list(v.values()) if isinstance(v, dict) else []
    return " ".join(x.strip() for x in vals if isinstance(x, str))


def summary(d: dict, cfg, key: str, generate=None) -> str:
    """LLM prose behind the guard; template on any failure or miss."""
    if generate is None or not key:
        return template_summary(d)
    try:
        system = open("prompts/summary-v1.md").read()
        slim = {k: d[k] for k in ("nav", "total_ret_pct", "spy_ret_pct", "day_change_pct", "n_closed", "n_open", "win_rate",
                                  "sessions_left", "need")} | {"target": TARGET_TRADES}
        res = generate(system, str(slim), cfg.summary_model, cfg, key)
        logs.log("llm_calls", job="summary", prompt="summary-v1", model=res.model, tokens_in=res.tokens_in,
                 tokens_out=res.tokens_out, attempt=1)
        text = _plain(res.text)
        if text and number_guard(text, slim):
            return text
        logs.log("number_guard", status="rejected", text=res.text[:200])
    except Exception as e:  # noqa: BLE001
        logs.log("number_guard", status="error", error=type(e).__name__)
    return template_summary(d)


# ---- rendering ----------------------------------------------------------------------------
TEXT = TEXT_ENV.from_string("""{% if d.halted %}[HALTED] All orders stopped. Only the owner clears data/HALT.
{% endif %}{% if d.errors or d.reconcile %}ERRORS: {{ d.errors | join('; ') }}{% if d.reconcile %} reconcile mismatch{% endif %}
{% endif %}{{ summary }}
Sessions left {{ d.sessions_left }} (entry sessions {{ d.entry_sessions_left }}). Need {{ d.need }} more trades{% if d.required_per_session is not none %}: {{ d.required_per_session }} per entry session{% endif %}. Pace never lowers the evidence bar.

PREVIOUS SESSION
{% for a in d.actions %}{{ a.side|upper }} {{ a.symbol }} {{ '%.4f'|format(a.qty) }} @ {{ '%.2f'|format(a.price) }} | {{ a.reason }} | {{ a.url }}
{% else %}No trades.
{% endfor %}
OPEN POSITIONS
{% for p in d.positions %}{{ p.symbol }} {{ p.pct_nav }}% NAV, day {{ p.days_held }}, forced exit {{ p.forced_exit }}
{% else %}None.
{% endfor %}
{% if d.trades %}COMPLETED
{% for t in d.trades %}{{ t.symbol }} {{ '%+.2f'|format(t.pnl_pct) }}% over {{ t.days_held }}d
{% endfor %}{% endif %}
TODAY: {{ plan }}
CONDITIONS: {{ cond }}
{% if d.rejections %}REJECTIONS: {% for r in d.rejections[-5:] %}{{ r.symbol }} {{ r.codes|join(',') }}; {% endfor %}
{% endif %}{% if d.ignored %}UNVERIFIED EMAIL IGNORED: {% for r in d.ignored %}from {{ r.sender }} ({{ r.subject }}); {% endfor %}
{% endif %}COST: yesterday ${{ '%.4f'|format(d.cost_today.usd if d.cost_today else 0) }} LLM, infrastructure $0 (free tiers), cumulative ${{ '%.4f'|format(d.cost_total) }}
{% if d.dashboard_url %}Full dashboard: {{ d.dashboard_url }}karthik/
{% endif %}Learning exercise, not investment advice.
""")
HTML = ENV.from_string("""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<body style="font:15px/1.45 system-ui,sans-serif;max-width:640px;margin:0 auto;padding:12px;color:#111">
{% if d.halted %}<p style="background:#b00;color:#fff;padding:8px"><b>[HALTED]</b> All orders stopped.</p>{% endif %}
{% if d.errors or d.reconcile %}<p style="background:#fde;padding:8px"><b>Errors:</b> {{ d.errors | join('; ') }}{% if d.reconcile %} reconcile mismatch{% endif %}</p>{% endif %}
<h1 style="font-size:18px;margin:0 0 6px">Anchorline pilot, pre-open</h1><p>{{ summary }}</p>
<p>Sessions left {{ d.sessions_left }}. Need {{ d.need }} more trades{% if d.required_per_session is not none %} ({{ d.required_per_session }} per entry session){% endif %}.</p>
<h2 style="font-size:15px">Previous session</h2>
{% for a in d.actions %}<p><b>{{ a.side|upper }} {{ a.symbol }}</b> {{ '%.2f'|format(a.price) }}<br>{{ a.reason }}<br><a href="{{ a.url }}" target="_blank" rel="noopener noreferrer">source</a></p>{% else %}<p>No trades.</p>{% endfor %}
<h2 style="font-size:15px">Open positions</h2>
{% for p in d.positions %}<p>{{ p.symbol }} {{ p.pct_nav }}% NAV, day {{ p.days_held }}, forced exit {{ p.forced_exit }}</p>{% else %}<p>None.</p>{% endfor %}
<p><b>Today:</b> {{ plan }}</p><p><b>Conditions:</b> {{ cond }}</p>
{% if d.ignored %}<p><b>Unverified email ignored:</b> {% for r in d.ignored %}from {{ r.sender }} ({{ r.subject }}); {% endfor %}</p>{% endif %}
{% if d.dashboard_url %}<p><a href="{{ d.dashboard_url }}karthik/">Open the full dashboard</a></p>{% endif %}
<p style="color:#555;font-size:13px">Cost: LLM ${{ '%.4f'|format(d.cost_today.usd if d.cost_today else 0) }}, infrastructure $0, cumulative ${{ '%.4f'|format(d.cost_total) }}. Learning exercise, not investment advice.</p></body></html>""")


def conditions_line(d: dict) -> str:
    c = d["conditions"][-1] if d["conditions"] else None
    if not c:
        return "defaults (no email changes)."
    keep = {k: v for k, v in c.items() if k not in ("ts", "version", "source", "notes") and v not in (None, [], False)}
    return f"v{c['version']} {keep}" + (" | " + "; ".join(c.get("notes", [])) if c.get("notes") else "")


def plan_line(d: dict) -> str:
    if d["halted"]:
        return "No trade. Reason: HALT is set."
    if d["conditions"] and d["conditions"][-1].get("paused"):
        return "No trade. Reason: paused by Karthik."
    wd = date.fromisoformat(d["today"]).weekday()
    if wd >= 5:
        return "No trade. Reason: market closed (weekend)."
    from .trigger import SCHEDULE
    ist = lambda j: f"{(SCHEDULE[j][1] * 60 + SCHEDULE[j][0] + 330) % 1440 // 60:02d}:{(SCHEDULE[j][0] + 30) % 60:02d}"   # UTC cron to IST, from the one schedule list
    return f"Open {ist('open')} IST, midday {ist('midday')} IST, exit {ist('exit')} IST. No new entries on Fri 18 Dec."


def render(d: dict, summ: str) -> tuple[str, str, str]:
    subject = f"[Anchorline Pilot] {d['today']} pre-open report" + (" (degraded)" if d["errors"] else "")
    kw = dict(d=d, summary=summ, plan=plan_line(d), cond=conditions_line(d))
    return subject, TEXT.render(**kw), HTML.render(**kw)


def already_sent(today: str) -> bool:
    return any(r.get("date") == today for r in logs.read("reports"))


def run_report(pilot: Pilot, cfg, key: str, generate=None, send=None, now: datetime | None = None) -> dict:
    """Always builds (degraded if any stage failed); sends at most once per ET date; send=None logs only."""
    d = gather(pilot, now)
    if already_sent(d["today"]):
        return {"status": "already_sent"}
    subject, text, html = render(d, summary(d, cfg, key, generate))
    if send:
        send(subject, text, html)
        logs.log("reports", date=d["today"], subject=subject)
    return {"status": "sent" if send else "built", "subject": subject, "text": text}
