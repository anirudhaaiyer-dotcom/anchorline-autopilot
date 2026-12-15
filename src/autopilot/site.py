"""Static dashboard: /karthik, /family/<id> (14), /anand. No JavaScript, no secrets, read-only.
Built only from data/*.jsonl and config/. Production would add authentication."""
from datetime import datetime
from pathlib import Path

from . import logs, report
from .config import Pilot
from .news import sources as news_sources

CSS = """
:root{color-scheme:light;--bg:#f7f7f5;--fg:#14171a;--mut:#4a5057;--line:#cfd3d6;--acc:#0b4f8a;--pos:#0a6b2d;--neg:#a11;--card:#fff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:#fff;padding:6px;z-index:9}
header,main,footer{max-width:1100px;margin:0 auto;padding:10px 14px}
header{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:baseline;border-bottom:2px solid var(--fg)}
header strong{font-size:17px}nav a{margin-right:14px}
a{color:var(--acc);touch-action:manipulation}a:hover{color:#06375f;background:#e6eef6}a:focus-visible,summary:focus-visible,[tabindex]:focus-visible{outline:3px solid #f90;outline-offset:2px}
h1,h2{text-wrap:balance}h1{font-size:22px;margin:14px 0 6px}h2{font-size:16px;margin:22px 0 6px;border-bottom:1px solid var(--line);padding-bottom:3px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:10px 0}
.kpi{background:var(--card);border:1px solid var(--line);padding:8px 10px}.kpi b{display:block;font-size:20px}
.kpi span{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.num{font-variant-numeric:tabular-nums;text-align:right}.pos{color:var(--pos)}.neg{color:var(--neg)}
.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line)}
table{border-collapse:collapse;width:100%;font-size:13.5px}caption{text-align:left;padding:6px 8px;color:var(--mut)}
td,.kpi b{font-variant-numeric:tabular-nums}td{overflow-wrap:anywhere}th,td{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{background:#eceeef;white-space:nowrap}
.warn{background:#fde8e8;border-left:4px solid var(--neg);padding:8px 10px;margin:10px 0}
.mut{color:var(--mut)}.sr{position:absolute;left:-9999px}footer{color:var(--mut);font-size:13px;border-top:1px solid var(--line);margin-top:24px}
svg{width:100%;height:auto;background:var(--card);border:1px solid var(--line)}
@media (max-width:600px){h1{font-size:19px}th,td{padding:4px 6px}}
"""

BASE = report.ENV.from_string("""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f7f7f5"><title>{{ title }} | Anchorline pilot</title>
<link rel="stylesheet" href="{{ root }}assets/style.css"></head><body>
<a class="skip" href="#main">Skip to content</a>
<header><strong translate="no">Anchorline Capital: Autopilot pilot</strong><nav aria-label="Views"><a href="{{ root }}karthik/">Karthik</a><a href="{{ root }}family/{{ fam1 }}/">Family view</a><a href="{{ root }}anand/">Anand</a></nav>
<span class="mut">Paper account, as of {{ d.asof }} UTC</span></header>
<main id="main">{% if d.halted %}<p class="warn" role="alert"><b>HALTED.</b> All orders are stopped.</p>{% endif %}{{ body|safe }}</main>
<footer>Learning exercise, not investment advice. Paper trading with fictional money; the 14 families are fictional. Public read-only view; production would add authentication.</footer></body></html>""")


def _cls(v):
    return "pos" if v and v > 0 else "neg" if v and v < 0 else ""


def _f(v, fmt="{:,.2f}", dash="n/a"):
    return dash if v is None else fmt.format(v)


def _chart(series) -> str:
    pts = [(i, n, s) for i, (_, n, s) in enumerate(series)]
    if len(pts) < 2:
        return '<p class="mut">NAV chart appears after the first two daily marks.</p>'
    n0 = pts[0][1]
    s0 = next((p[2] for p in pts if p[2]), None)
    nav = [(p[1] / n0 - 1) * 100 for p in pts]
    spy = [((p[2] / s0 - 1) * 100) if s0 and p[2] else None for p in pts]
    vals = nav + [v for v in spy if v is not None]
    lo, hi = min(vals + [0]), max(vals + [0])
    rng = (hi - lo) or 1

    def line(ys, color):
        c = [f"{20 + i * 560 / (len(ys) - 1):.1f},{150 - (y - lo) / rng * 130:.1f}" for i, y in enumerate(ys) if y is not None]
        return f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{" ".join(c)}"/>'
    return (f'<svg viewBox="0 0 600 170" role="img" aria-labelledby="ct cd"><title id="ct">NAV vs SPY</title>'
            f'<desc id="cd">Return since start in percent. NAV ends at {nav[-1]:.2f} percent.</desc>'
            f'{line(nav, "#0b4f8a")}{line([v for v in spy], "#8a5a00") if any(v is not None for v in spy) else ""}'
            f'<text x="24" y="14" font-size="11" fill="#0b4f8a">NAV {nav[-1]:+.2f}%</text>'
            f'<text x="160" y="14" font-size="11" fill="#8a5a00">SPY {(spy[-1] if spy[-1] is not None else 0):+.2f}%</text></svg>')


def _link(url: str, label="source") -> str:
    return (f'<a href="{report.ENV.from_string("{{u}}").render(u=url)}" target="_blank" rel="noopener noreferrer">'
            f'{label}<span class="sr"> (opens in new tab)</span></a>') if url else "none"


def _table(cap, heads, rows, empty="None yet.") -> str:
    if not rows:
        return f'<h2>{cap}</h2><p class="mut">{empty}</p>'
    th = "".join(f'<th scope="col">{h}</th>' for h in heads)
    return (f'<h2>{cap}</h2><div class="wrap" tabindex="0" role="region" aria-label="{cap}"><table><caption class="sr">{cap}</caption>'
            f'<thead><tr>{th}</tr></thead><tbody>{"".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)}</tbody></table></div>')


def _esc(s) -> str:
    return report.ENV.from_string("{{s}}").render(s=s)


def _kpis(items) -> str:
    return '<div class="kpis">' + "".join(f'<div class="kpi"><span>{k}</span><b class="{c}">{v}</b></div>' for k, v, c in items) + "</div>"


def karthik(d: dict, pilot: Pilot) -> str:
    entries = {(e["symbol"], e["date"]): e for e in d["entries"]}
    tr = {(t["symbol"], t["entry_date"]): t for t in d["trades"]}
    rows = []
    for (sym, dt), e in entries.items():
        t = tr.get((sym, dt))
        rows.append([dt, sym, f'{_f(e.get("pct_nav"))}%', _esc(e.get("reason", "")), f'<q>{_esc(e.get("quote", ""))}</q>',
                     _link(e.get("url", "")), _f(e.get("weight")), f'{t["pnl_pct"]:+.2f}% / {t["days_held"]}d' if t else "open"])
    cost = d["cost_today"]
    src = []
    for s in news_sources.load_sources():
        src.append([s.id, s.tier, "yes" if s.enabled else "no", _f(s.trust_prior), _f(d["trust"].get(s.id), dash="prior")])
    health = [[j, h["last"]["status"], h["last"]["ts"][:16], _f(h.get("last_ok_age_h"), "{} h")] for j, h in d["health"].items()]
    conds = [[c["ts"][:16], f'v{c["version"]}', _esc("; ".join(c.get("notes", [])) or "n/a")] for c in d["conditions"]]
    ic = d["inbox_counts"]
    return (f'<h1>Karthik: desk view</h1>{_kpis([("NAV", "$" + _f(d["nav"]), ""), ("Return", _f(d["total_ret_pct"], "{:+.2f}%"), _cls(d["total_ret_pct"])), ("SPY", _f(d["spy_ret_pct"], "{:+.2f}%"), _cls(d["spy_ret_pct"])), ("Completed", f"{d["n_closed"]} / {report.TARGET_TRADES}", ""), ("Open", str(d["n_open"]), ""), ("LLM cost today", "$" + _f(cost["usd"] if cost else 0, "{:.4f}"), "")])}'
            f'<h2>NAV vs SPY</h2>{_chart(d["nav_series"])}'
            + _table("Pace", ["Sessions left", "Entry sessions left", "Trades still needed", "Needed per entry session"],
                     [[d["sessions_left"], d["entry_sessions_left"], d["need"], _f(d["required_per_session"])]])
            + '<p class="mut">Pace never lowers the evidence bar; thresholds change only by owner decision.</p>'
            + _table("Trades", ["Entry", "Symbol", "Size", "Reason", "Evidence quote", "Link", "Trust weight", "Outcome"], rows, "No trades yet.")
            + _table("Open positions", ["Symbol", "% NAV", "Entry", "Day", "Forced exit"],
                     [[p["symbol"], p["pct_nav"], p["entry_date"], p["days_held"], p["forced_exit"]] for p in d["positions"]], "Flat.")
            + _table("Gate rejections", ["Time", "Symbol", "Side", "Reason codes"],
                     [[r["ts"][:16], r["symbol"], r.get("side", ""), ", ".join(r["codes"])] for r in d["rejections"]], "None.")
            + _table("Conditions timeline", ["Time", "Version", "Change"], conds, "Defaults in force.")
            + _table("Source registry", ["Source", "Tier", "Enabled", "Prior", "Current trust"], src)
            + _table("Email log", ["Applied", "Ignored (unverified)", "No change"], [[ic["applied"], ic["ignored"], ic["no_change"]]])
            + _table("Job health", ["Job", "Last status", "Last run (UTC)", "Last success age"], health, "No runs yet.")
            + f'<h2>Cost</h2><p>LLM total ${d["cost_total"]:.4f}. Infrastructure $0 on free tiers.</p>')


def family(d: dict, fam: dict) -> str:
    sh = fam["share"] / 100
    pnl = (d["nav"] - d["start_nav"]) * sh
    pos = [[p["symbol"], f'${p["value"] * sh:,.2f}', f'{p["pct_nav"]}%'] for p in d["positions"]]
    trades = [[t["symbol"], t["entry_date"], t["exit_date"], f'{t["pnl_pct"]:+.2f}%', f'${(t["qty"] * t["entry_price"]) * sh * (t["pnl_pct"] / 100):+,.2f}'] for t in d["trades"]]
    return (f'<h1>{_esc(fam["name"])}</h1><p class="mut">Fictional family. Share of the pilot: {fam["share"]:g}%. '
            f'Figures are this family\'s pro-rata share of the paper account.</p>'
            + _kpis([("Value today", f'${d["nav"] * sh:,.2f}', ""), ("Profit or loss since start", f"${pnl:+,.2f}", _cls(pnl)),
                     ("Pilot return", _f(d["total_ret_pct"], "{:+.2f}%"), _cls(d["total_ret_pct"])), ("Trades finished", str(d["n_closed"]), "")])
            + _table("What we hold now (your share)", ["Company", "Your value", "Share of the whole pilot"], pos, "Nothing: the pilot is in cash.")
            + _table("Finished trades", ["Company", "Bought", "Sold", "Result", "Your gain or loss"], trades, "No finished trades yet."))


def anand(d: dict) -> str:
    navrows = logs.read("nav")
    min_cash = min((r["cash"] for r in navrows), default=None)
    held = max([t["days_held"] for t in d["trades"]] + [p["days_held"] for p in d["positions"]] + [0])
    status = ("HALTED" if d["halted"] else (d["last_run"]["status"] + f' ({d["last_run"]["job"]}, {d["last_run"]["ts"][:16]} UTC)') if d["last_run"] else "waiting for the first run")
    rule = (f'Paper only. Largest position {d["largest_pct"]:.2f}% of NAV (limit 10%). Longest hold {held} days (limit 3). '
            f'{"No margin used" if (min_cash is None or min_cash >= 0) else "CASH WENT NEGATIVE"}. Long-only.')
    return (f'<h1>Anand: one screen</h1>{_kpis([("Equity", "$" + _f(d["nav"]), ""), ("Return", _f(d["total_ret_pct"], "{:+.2f}%"), _cls(d["total_ret_pct"])), ("SPY", _f(d["spy_ret_pct"], "{:+.2f}%"), _cls(d["spy_ret_pct"])), ("Completed trades", f"{d["n_closed"]} of {report.TARGET_TRADES}", ""), ("Win rate", _f(d["win_rate"], "{}%"), ""), ("Largest position", f"{d["largest_pct"]:.2f}% NAV", "")])}'
            f'<h2>Today</h2><p>{_esc(status)}</p><h2>Rule compliance</h2><p>{_esc(rule)}</p>'
            f'<h2>NAV vs SPY</h2>{_chart(d["nav_series"])}')


def build(pilot: Pilot, out: str | Path = "site", now: datetime | None = None) -> Path:
    d, fams, out = report.gather(pilot, now), report.load_families(), Path(out)
    pages = {"index.html": ("Overview", "", '<h1>Anchorline Autopilot pilot</h1><ul>'
             '<li><a href="karthik/">Karthik: desk view</a></li><li><a href="anand/">Anand: one screen</a></li></ul><h2>Client families</h2><ul>'
             + "".join(f'<li><a href="family/{f["id"]}/">{_esc(f["name"])}</a></li>' for f in fams) + "</ul>"),
             "karthik/index.html": ("Karthik", "../", karthik(d, pilot)), "anand/index.html": ("Anand", "../", anand(d))}
    for f in fams:
        pages[f"family/{f['id']}/index.html"] = (f["name"], "../../", family(d, f))
    for rel, (title, root, body) in pages.items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(BASE.render(title=title, root=root or "", body=body, d=d, fam1=fams[0]["id"]))
    (out / "assets").mkdir(exist_ok=True)
    (out / "assets/style.css").write_text(CSS)
    return out
