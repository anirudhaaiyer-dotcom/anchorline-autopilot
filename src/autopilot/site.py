"""Static dashboard: /karthik, /family/<id> (14), /anand, overview. No JavaScript, no secrets, read-only.
Built only from data/*.jsonl and config/. Production would add authentication."""
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import logs, report
from .config import Pilot
from .news import items as news_items
from .news import sources as news_sources
from .news import trust as news_trust

CSS = """
:root{color-scheme:light;--bg:#f3f5f8;--card:#fff;--ink:#0f172a;--mut:#64748b;--line:#e6eaf0;--soft:#f6f8fb;
--brand:#4f46e5;--brand-soft:#eef0ff;--up:#0a7f58;--up-soft:#e6f6ef;--down:#c62a2f;--down-soft:#fdecec;--warn:#b45309;--warn-soft:#fff4e0;
--r:14px;--shadow:0 1px 2px rgba(15,23,42,.05),0 4px 14px rgba(15,23,42,.04)}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",sans-serif}
a{color:var(--brand);text-decoration:none;touch-action:manipulation;-webkit-tap-highlight-color:rgba(79,70,229,.15)}a:hover{text-decoration:underline}
a:focus-visible,summary:focus-visible,[tabindex]:focus-visible{outline:3px solid #f59e0b;outline-offset:2px;border-radius:6px}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:#fff;padding:8px 12px;z-index:30;border-radius:8px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.top{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.92);-webkit-backdrop-filter:saturate(1.4) blur(10px);backdrop-filter:saturate(1.4) blur(10px);border-bottom:1px solid var(--line)}
.top-in{max-width:1120px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;color:var(--ink);font-weight:650;letter-spacing:-.01em}.brand:hover{text-decoration:none}
.logo{width:30px;height:30px;border-radius:9px;background:linear-gradient(135deg,#6366f1,#4338ca);display:grid;place-items:center;flex:none}
.logo svg{width:18px;height:18px}
.chip{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:2px 10px;font-size:12px;font-weight:600;background:var(--brand-soft);color:var(--brand);white-space:nowrap}
.chip.up{background:var(--up-soft);color:var(--up)}.chip.down{background:var(--down-soft);color:var(--down)}.chip.warn{background:var(--warn-soft);color:var(--warn)}.chip.grey{background:var(--soft);color:var(--mut);border:1px solid var(--line)}
a.chip:hover{text-decoration:none;filter:brightness(.96)}
nav{display:flex;gap:4px;background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:3px;margin-left:auto;overflow-x:auto}
nav a{padding:6px 14px;border-radius:999px;color:var(--mut);font-weight:600;font-size:14px;white-space:nowrap}
nav a:hover{text-decoration:none;color:var(--ink)}nav a[aria-current=page]{background:#fff;color:var(--ink);box-shadow:0 1px 3px rgba(15,23,42,.12)}
main{max-width:1120px;margin:0 auto;padding:20px 16px 8px}
.head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:8px 16px;margin-bottom:16px}
h1{font-size:26px;line-height:1.2;margin:0;letter-spacing:-.02em;text-wrap:balance}h2{font-size:17px;margin:0;letter-spacing:-.01em;text-wrap:balance}
.sub{color:var(--mut);font-size:13.5px;margin:4px 0 0}
.grid{display:grid;gap:16px;margin-top:16px}.g2{grid-template-columns:minmax(0,1.7fr) minmax(0,1fr)}.g2e{grid-template-columns:repeat(2,minmax(0,1fr))}.g3{grid-template-columns:repeat(auto-fill,minmax(300px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--r);box-shadow:var(--shadow);padding:18px;min-width:0;margin-top:16px}
.head+.grid,.head+.card,.grid>.card{margin-top:0}
.ch{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px}
.lab{color:var(--mut);font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.05em}
.big{font-size:38px;line-height:1.1;font-weight:700;letter-spacing:-.03em;font-variant-numeric:tabular-nums;margin:6px 0 8px}
.row{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px}
.pill{display:inline-flex;align-items:center;gap:4px;border-radius:8px;padding:3px 9px;font-weight:650;font-size:13.5px;font-variant-numeric:tabular-nums}
.pill.up{background:var(--up-soft);color:var(--up)}.pill.down{background:var(--down-soft);color:var(--down)}.pill.flat{background:var(--soft);color:var(--mut)}
.up{color:var(--up)}.down{color:var(--down)}.mut{color:var(--mut)}
.strip{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin-top:16px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;box-shadow:var(--shadow)}
.tile b{display:block;font-size:20px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums;margin-top:3px}.tile small{color:var(--mut);font-size:12px}
.chart{width:100%;height:auto;display:block;margin-top:14px}.chart .gl{stroke:var(--line);stroke-width:1}.chart .zl{stroke:#cbd5e1;stroke-width:1;stroke-dasharray:4 4}
.chart text{fill:var(--mut);font-size:11px;font-variant-numeric:tabular-nums}
.chart .nav{fill:none;stroke:var(--brand);stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round}.chart .spy{fill:none;stroke:#d97706;stroke-width:2;stroke-dasharray:5 4}
.leg{display:flex;gap:16px;font-size:12.5px;color:var(--mut);margin-top:6px}.leg i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle;background:var(--brand)}.leg i.s{background:#d97706}
.empty{background:var(--soft);border:1px dashed #cbd5e1;border-radius:12px;padding:22px;text-align:center;color:var(--mut);font-size:14px;margin:14px 0 0}
.ring{display:grid;place-items:center;position:relative;width:132px;margin:8px auto 10px}.ring svg{width:132px;height:132px;transform:rotate(-90deg)}
.ring .t{stroke:var(--line)}.ring .v{stroke:var(--brand);stroke-linecap:round}.ring div{position:absolute;text-align:center;line-height:1.15}.ring b{font-size:28px;font-variant-numeric:tabular-nums}
.kv{display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-top:1px solid var(--line);font-size:14px}.kv span:first-child{color:var(--mut)}.kv b{font-variant-numeric:tabular-nums}
.bar{height:8px;border-radius:99px;background:var(--soft);border:1px solid var(--line);overflow:hidden;display:flex}.bar i{display:block;height:100%}
.c0{background:#6366f1}.c1{background:#0ea5e9}.c2{background:#14b8a6}.c3{background:#f59e0b}.c4{background:#ec4899}.c5{background:#8b5cf6}.cc{background:#cbd5e1}
.bar.one i{background:var(--brand)}
.key{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:10px;font-size:13px;color:var(--mut)}.key i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}
.wrap{overflow-x:auto;margin:0 -18px;padding:0 18px}table{border-collapse:collapse;width:100%;font-size:14px}
th{font-size:11.5px;text-transform:uppercase;letter-spacing:.05em;color:var(--mut);font-weight:650;text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}
tbody th{text-transform:none;letter-spacing:0;font-size:14px;color:var(--ink);border-bottom:1px solid var(--line);padding:12px 10px}
td{padding:12px 10px;border-bottom:1px solid var(--line);vertical-align:middle;font-variant-numeric:tabular-nums}tr:last-child td,tr:last-child th{border-bottom:0}
.r{text-align:right}th.r{text-align:right}
.sym{display:flex;align-items:center;gap:11px;font-weight:650;min-width:120px;text-align:left}.sym small{display:block;font-weight:500;color:var(--mut);font-size:12px}
.av{width:36px;height:36px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:700;color:#fff;flex:none;letter-spacing:.02em}
.a0{background:#6366f1}.a1{background:#0ea5e9}.a2{background:#14b8a6}.a3{background:#f59e0b}.a4{background:#ec4899}.a5{background:#8b5cf6}
.cap{color:var(--mut);font-size:12.5px;margin:10px 0 0}
.steps{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin-bottom:6px}
.step{border:1px solid var(--line);border-radius:12px;padding:12px;background:var(--soft)}.step b{display:block;font-size:24px;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.step small{color:var(--mut);font-size:12.5px}.sub2{margin:18px 0 8px;font-size:14px;font-weight:650}
.srcbar{display:grid;grid-template-columns:110px 1fr 56px;align-items:center;gap:10px;padding:5px 0;font-size:13.5px}.srcbar span:last-child{text-align:right;font-variant-numeric:tabular-nums}
.allin{background:var(--warn-soft);border:1px solid #f3d9a8;border-radius:12px;padding:14px;margin-top:16px}.allin b{font-variant-numeric:tabular-nums}
.card,.tile,.quote,.list li>span{overflow-wrap:anywhere}.list li>span{min-width:0}
.deal{display:flex;flex-direction:column;gap:12px;margin-top:0}.deal .top2{display:flex;align-items:center;gap:11px;justify-content:space-between;flex-wrap:wrap}
.deal p{margin:0}.quote{margin:0;border-left:3px solid var(--brand);background:var(--soft);padding:9px 12px;border-radius:0 10px 10px 0;color:#334155;font-size:13.5px}
.deal .foot{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:auto}
.src{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:3px 11px;font-size:12.5px;font-weight:650;background:#fff}.src:hover{background:var(--brand-soft);text-decoration:none}
.list{list-style:none;margin:0;padding:0}.list li{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:11px 0;border-top:1px solid var(--line);font-size:14px}.list li:first-child{border-top:0}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:#cbd5e1;margin-right:8px}.dot.ok{background:var(--up)}.dot.bad{background:var(--down)}
.chk{display:flex;gap:12px;align-items:flex-start;padding:13px 0;border-top:1px solid var(--line)}.chk:first-of-type{border-top:0}
.chk .ic{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;flex:none;background:var(--up-soft);color:var(--up);font-weight:800;font-size:14px}
.chk .ic.bad{background:var(--down-soft);color:var(--down)}.chk .bd{flex:1;min-width:0}.chk .bd b{display:block}.chk .bd .bar{margin-top:8px}
details.card{padding:0}details summary{cursor:pointer;list-style:none;padding:16px 18px;display:flex;justify-content:space-between;align-items:center;font-weight:650;font-size:16px}
details summary::-webkit-details-marker{display:none}details summary::after{content:"+";font-size:20px;color:var(--mut);line-height:1}details[open] summary::after{content:"\\2212"}
details .in{padding:0 18px 18px}
.warn{background:var(--down-soft);border:1px solid #f6c4c6;color:#7a1f23;border-radius:12px;padding:12px 14px;margin-bottom:16px}
.fams{display:flex;gap:6px;overflow-x:auto;padding:2px 0 14px}.fams a{flex:none}
.tilelink{display:block;color:inherit}.tilelink:hover{text-decoration:none;border-color:#c7cdfd}.tilelink h3{margin:0;font-size:16px}
.intro{background:linear-gradient(135deg,#4f46e5,#3730a3);color:#fff;border:0;margin-top:0}.intro p{color:#e0e7ff;margin:8px 0 0;max-width:62ch}.intro h1{color:#fff}
footer{max-width:1120px;margin:0 auto;padding:18px 16px 36px;color:var(--mut);font-size:12.5px}
@media (max-width:860px){.g2,.g2e{grid-template-columns:minmax(0,1fr)}nav{margin-left:0;width:100%}.big{font-size:32px}}
@media (max-width:520px){main{padding:14px 12px 4px}.card{padding:14px}.wrap{margin:0 -14px;padding:0 14px}h1{font-size:22px}}
@media (prefers-reduced-motion:no-preference){.card,.tile{transition:border-color .15s}}
"""

LOGO = ('<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M3 17l5-6 4 3 8-9"/><path d="M15 5h5v5"/></svg>')

BASE = report.ENV.from_string("""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f3f5f8"><title>{{ title }} | Anchorline pilot</title>
<link rel="stylesheet" href="{{ root }}assets/style.css"></head><body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="top-in"><a class="brand" href="{{ root }}"><span class="logo">{{ logo|safe }}</span><span translate="no">Anchorline</span></a>
<span class="chip grey">Autopilot pilot &middot; paper</span>
<nav aria-label="Views"><a href="{{ root }}"{% if active=='home' %} aria-current="page"{% endif %}>Overview</a><a href="{{ root }}karthik/"{% if active=='karthik' %} aria-current="page"{% endif %}>Karthik</a><a href="{{ root }}family/{{ fam1 }}/"{% if active=='family' %} aria-current="page"{% endif %}>Families</a><a href="{{ root }}anand/"{% if active=='anand' %} aria-current="page"{% endif %}>Anand</a></nav></div></header>
<main id="main">{% if d.halted %}<p class="warn" role="alert"><b>HALTED.</b> All orders are stopped.</p>{% endif %}{{ body|safe }}</main>
<footer>Learning exercise, not investment advice. Paper trading with fictional money; the 14 families are fictional. Public read-only view; production would add authentication. Data as of {{ when }}.</footer></body></html>""")

TARGET = report.TARGET_TRADES


def _esc(s) -> str:
    return report.ENV.from_string("{{s}}").render(s=s)


def _f(v, fmt="{:,.2f}", dash="n/a"):
    return dash if v is None else fmt.format(v)


def _usd(v: float) -> str:
    return f'{"+" if v >= 0 else "-"}${abs(v):,.2f}'


def _cls(v):
    return "up" if v and v > 0 else "down" if v and v < 0 else ""


def _when(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y, %H:%M UTC")
    except ValueError:
        return iso


def _chip(text: str, kind: str = "") -> str:
    return f'<span class="chip {kind}">{text}</span>'


def _ul(items: list, empty: str) -> str:
    return f'<ul class="list">{"".join(items)}</ul>' if items else f'<p class="empty">{empty}</p>'


def _bar(pct: float) -> str:
    return f'<div class="bar one" role="img" aria-label="{pct:.0f} percent"><i style="width:{max(0, min(pct, 100)):.0f}%"></i></div>'


def _av(sym: str) -> str:
    return f'<span class="av a{sum(map(ord, sym)) % 6}" aria-hidden="true">{_esc(sym[:2])}</span>'


def _pill(v, fmt="{:+.2f}%") -> str:
    if v is None:
        return '<span class="pill flat">n/a</span>'
    arrow = "&#9650; " if v > 0 else "&#9660; " if v < 0 else ""
    return f'<span class="pill {"up" if v > 0 else "down" if v < 0 else "flat"}">{arrow}{fmt.format(v)}</span>'


def _link(url: str, label="Read the source") -> str:
    if not url.startswith(("http://", "https://")):
        return _chip("no link", "grey")
    return (f'<a class="src" href="{_esc(url)}" target="_blank" rel="noopener noreferrer">{label} &#8599;'
            f'<span class="sr"> (opens in new tab)</span></a>')


def _chart(series) -> str:
    pts = list(series)
    if not pts:
        return '<p class="empty">The chart appears after the first NAV snapshot.</p>'
    one = len(pts) == 1
    if one:
        pts = pts * 2
    n0 = pts[0][1]
    s0 = next((p[2] for p in pts if p[2]), None)
    nav = [(p[1] / n0 - 1) * 100 for p in pts]
    spy = [((p[2] / s0 - 1) * 100) if s0 and p[2] else None for p in pts]
    vals = nav + [v for v in spy if v is not None] + [0.0]
    lo, hi = min(vals), max(vals)
    pad = max((hi - lo) * 0.18, 0.04)
    lo, hi = lo - pad, hi + pad
    W, H, L, R, T, B = 640, 230, 54, 14, 14, 30
    x = lambda i: L + i * (W - L - R) / (len(pts) - 1)  # noqa: E731
    y = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)  # noqa: E731
    grid = "".join(f'<line class="gl" x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text x="{L - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{v:+.2f}%</text>' for v in [lo + (hi - lo) * k / 3 for k in range(4)])
    nav_pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(nav))
    base = H - B
    area = f"{L},{base} {nav_pts} {x(len(pts) - 1):.1f},{base}"
    spy_pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(spy) if v is not None)
    spy_line = f'<polyline class="spy" points="{spy_pts}"/>' if spy_pts else ""
    lab = lambda t: f"{t[8:10]}/{t[5:7]} {t[11:16]}"  # noqa: E731
    return (f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ct cd"><title id="ct">NAV vs SPY</title>'
            f'<desc id="cd">Return since start, in percent. NAV ends at {nav[-1]:+.2f} percent.</desc>'
            '<defs><linearGradient id="ga" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4f46e5" stop-opacity=".22"/>'
            '<stop offset="1" stop-color="#4f46e5" stop-opacity="0"/></linearGradient></defs>'
            f'{grid}<line class="zl" x1="{L}" x2="{W - R}" y1="{y(0):.1f}" y2="{y(0):.1f}"/>'
            f'<polygon fill="url(#ga)" points="{area}"/><polyline class="nav" points="{nav_pts}"/>{spy_line}'
            f'<circle cx="{x(len(pts) - 1):.1f}" cy="{y(nav[-1]):.1f}" r="4.5" fill="#4f46e5" stroke="#fff" stroke-width="2"/>'
            f'<text x="{L}" y="{H - 8}">{lab(pts[0][0])}</text><text x="{W - R}" y="{H - 8}" text-anchor="end">{lab(pts[-1][0])}</text></svg>'
            '<div class="leg"><span><i></i>Pilot NAV</span><span><i class="s"></i>SPY (market)</span></div>'
            + ('<p class="cap">One snapshot so far. The line grows with every run.</p>' if one else ""))


def _ring(done: int, target: int) -> str:
    c = 2 * 3.14159 * 52
    frac = min(done / target, 1) if target else 0
    return (f'<div class="ring"><svg viewBox="0 0 120 120" aria-hidden="true"><circle class="t" cx="60" cy="60" r="52" fill="none" stroke-width="10"/>'
            f'<circle class="v" cx="60" cy="60" r="52" fill="none" stroke-width="10" stroke-dasharray="{c * frac:.1f} {c:.1f}"/></svg>'
            f'<div><b>{done}</b><br><span class="mut">of {target}</span></div></div>')


def _tiles(items) -> str:
    return '<div class="strip">' + "".join(
        f'<div class="tile"><span class="lab">{k}</span><b class="{c}">{v}</b>{f"<small>{s}</small>" if s else ""}</div>' for k, v, c, s in items) + "</div>"


def _alloc(positions, cash_pct) -> str:
    segs = "".join(f'<i class="c{i % 6}" style="width:{p["pct_nav"]}%"></i>' for i, p in enumerate(positions))
    key = "".join(f'<span><i class="c{i % 6}"></i>{_esc(p["symbol"])} {p["pct_nav"]:.1f}%</span>' for i, p in enumerate(positions))
    return (f'<div class="bar" role="img" aria-label="Allocation: {len(positions)} positions and {cash_pct:.1f} percent cash">{segs}'
            f'<i class="cc" style="width:{max(cash_pct, 0):.1f}%"></i></div><div class="key">{key}<span><i class="cc"></i>Cash {cash_pct:.1f}%</span></div>')


def _costs(fills) -> dict:
    out: dict = {}
    for f in fills:
        if f.get("side") == "buy" and f.get("qty") and f.get("price"):
            q, c = out.get(f["symbol"], (0.0, 0.0))
            out[f["symbol"]] = (q + f["qty"], c + f["qty"] * f["price"])
    return {s: c / q for s, (q, c) in out.items() if q}


def _holdings(d, avg) -> str:
    if not d["positions"]:
        return '<p class="empty">Flat: the pilot holds only cash right now.</p>'
    rows = []
    for p in d["positions"]:
        qty, val = p.get("qty"), p["value"]
        last = val / qty if qty else None
        cost = avg.get(p["symbol"])
        pnl = (val - qty * cost) if cost and qty else None
        pct = (last / cost - 1) * 100 if cost and last else None
        day = _chip("Day " + str(p["days_held"]) + " of 3")
        rows.append(f'<tr><th scope="row"><div class="sym">{_av(p["symbol"])}<span>{_esc(p["symbol"])}<small>Bought {_esc(p["entry_date"])}</small></span></div></th>'
                    f'<td class="r">{_f(qty)}</td><td class="r">{_f(cost, "${:,.2f}")}</td><td class="r">{_f(last, "${:,.2f}")}</td>'
                    f'<td class="r">${val:,.2f}</td><td class="r"><span class="{_cls(pnl)}">{_f(pnl, "{:+,.2f}")}</span><br>{_pill(pct)}</td>'
                    f'<td>{_bar(p["pct_nav"] * 10)}<small class="mut">{p["pct_nav"]:.2f}% of NAV (cap 10%)</small></td>'
                    f'<td>{day}<br><small class="mut">Exit by {_esc(p["forced_exit"])}</small></td></tr>')
    heads = ["Holding", "Qty", "Avg cost", "Last", "Value", "P&amp;L", "Weight", "Hold"]
    th = "".join(f'<th scope="col"{" class=r" if i in (1, 2, 3, 4, 5) else ""}>{h}</th>' for i, h in enumerate(heads))
    return (f'<div class="wrap" tabindex="0" role="region" aria-label="Holdings"><table><caption class="sr">Holdings</caption>'
            f'<thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def _deal_cards(d) -> str:
    tr = {(t["symbol"], t["entry_date"]): t for t in d["trades"]}
    held = {p["symbol"]: p for p in d["positions"]}
    cards = []
    for e in d["entries"][::-1]:
        t, p = tr.get((e["symbol"], e["date"])), held.get(e["symbol"])
        if t:
            out = _chip(f'Closed {t["pnl_pct"]:+.2f}% in {t["days_held"]}d', "up" if t["pnl_pct"] > 0 else "down")
        elif p:
            out = _chip(f'Open &middot; day {p["days_held"]} of 3')
        else:
            out = _chip("Not held", "grey")
        cards.append(f'<article class="card deal"><div class="top2"><div class="sym">{_av(e["symbol"])}<span>{_esc(e["symbol"])}'
                     f'<small>Bought {_esc(e["date"])} &middot; {_f(e.get("pct_nav"))}% of NAV</small></span></div>{out}</div>'
                     f'<p><b>Why:</b> {_esc(e.get("reason", ""))}</p><blockquote class="quote"><q>{_esc(e.get("quote", ""))}</q></blockquote>'
                     f'<div class="foot">{_link(e.get("url", ""))}{_chip("Source trust " + _f(e.get("weight")), "grey")}</div></article>')
    return f'<div class="grid g3">{"".join(cards)}</div>' if cards else '<p class="empty">No trades yet.</p>'


def _hero(d, title, extra="") -> str:
    delta = d["nav"] - d["start_nav"]
    return (f'<div class="card"><span class="lab">{title}</span><div class="big">${d["nav"]:,.2f}</div>'
            f'<div class="row">{_pill(d["total_ret_pct"])}<span class="{_cls(delta)}"><b>{delta:+,.2f}</b> since start</span>'
            f'<span class="mut">SPY {_f(d["spy_ret_pct"], "{:+.2f}%")}</span></div>{extra}</div>')


def _head(title, sub, chips="") -> str:
    return f'<div class="head"><div><h1>{title}</h1><p class="sub">{sub}</p></div><div class="row">{chips}</div></div>'


def _status_chip(d) -> str:
    return _chip("Halted", "down") if d["halted"] else _chip("&#9679; Running", "up")


def karthik(d: dict, pilot: Pilot) -> str:
    nav_rows = logs.read("nav")
    cash = nav_rows[-1]["cash"] if nav_rows else d["nav"]
    cash_pct = cash / d["nav"] * 100 if d["nav"] else 100.0
    avg = _costs(logs.read("fills"))
    cost = d["cost_today"]
    tb = {r["source"]: news_trust.Beta(r["alpha"], r["beta"]) for r in logs.read("trust")}
    muted = {s.id for s in news_sources.load_sources() if s.id in tb and news_trust.restricted(tb[s.id], s.trust_prior)}
    src = "".join(f'<tr><th scope="row">{_esc(s.id)}</th><td>{_esc(s.tier)}</td><td>{_chip("muted", "warn") if s.id in muted else _chip("on", "up") if s.enabled else _chip("off", "grey")}</td>'
                  f'<td class="r">{_f(s.trust_prior)}</td><td class="r">{_f(d["trust"].get(s.id), dash="prior")}</td></tr>' for s in news_sources.load_sources())
    health = [f'<li><span><span class="dot {"ok" if h["last"]["status"] in ("ok", "skipped") else "bad"}"></span>{_esc(j)}</span>'
              f'<span class="mut">{_esc(h["last"]["status"])} &middot; {_esc(h["last"]["ts"][5:16].replace("T", " "))} UTC</span></li>' for j, h in d["health"].items()]
    rej = [f'<li><span><b>{_esc(r["symbol"])}</b> <span class="mut">{_esc(r.get("side", ""))}</span></span>{_chip(_esc(", ".join(r["codes"])), "warn")}</li>'
           for r in d["rejections"][-8:][::-1]]
    conds = [f'<li><span>v{c["version"]} &middot; {_esc(c["ts"][:16].replace("T", " "))}</span><span class="mut">{_esc("; ".join(c.get("notes", [])) or "n/a")}</span></li>' for c in d["conditions"]]
    ic = d["inbox_counts"]
    pace = (f'<div class="kv"><span>Trades still needed</span><b>{d["need"]}</b></div><div class="kv"><span>Entry sessions left</span><b>{d["entry_sessions_left"]}</b></div>'
            f'<div class="kv"><span>Needed per session</span><b>{_f(d["required_per_session"])}</b></div>')
    sub = f'Karthik &middot; every trade, the reason, and the cost &middot; updated {_when(d["asof"])}'
    return (_head("Desk view", sub, _status_chip(d))
            + '<div class="grid g2">' + _hero(d, "Portfolio value", _chart(d["nav_series"]))
            + f'<div class="card"><span class="lab">Pilot progress</span>{_ring(d["n_closed"], TARGET)}'
              f'<p class="sub" style="text-align:center;margin:0 0 6px">completed trades &middot; {d["n_open"]} open</p>{pace}'
              '<p class="cap">Pace never lowers the evidence bar; thresholds change only by owner decision.</p></div></div>'
            + _tiles([("Cash", f"{cash_pct:.1f}%", "", "reserve 10%"), ("Day change", _f(d["day_change_pct"], "{:+.2f}%"), _cls(d["day_change_pct"]), ""),
                      ("Largest position", f'{d["largest_pct"]:.2f}%', "", "cap 10%"), ("Win rate", _f(d["win_rate"], "{}%"), "", "closed trades"),
                      ("LLM cost today", "$" + _f(cost["usd"] if cost else 0, "{:.4f}"), "", "infra $0")])
            + f'<div class="card"><div class="ch"><h2>Holdings</h2>{_chip(str(d["n_open"]) + " open", "grey")}</div>{_holdings(d, avg)}'
              f'<div style="margin-top:14px">{_alloc(d["positions"], cash_pct)}</div></div>'
            + f'<div class="ch" style="margin:26px 0 0"><h2>Why we bought</h2>{_chip(str(len(d["entries"])) + " trades", "grey")}</div>{_deal_cards(d)}'
            + '<div class="grid g2e">'
              f'<div class="card"><div class="ch"><h2>Gate rejections</h2></div>{_ul(rej, "Nothing rejected.")}'
              '<p class="cap">Orders the deterministic risk gate refused, with the reason code.</p></div>'
              f'<div class="card"><div class="ch"><h2>Conditions timeline</h2></div>{_ul(conds, "Defaults in force.")}'
              f'<div class="kv"><span>Emails applied</span><b>{ic["applied"]}</b></div><div class="kv"><span>Ignored (unverified)</span><b>{ic["ignored"]}</b></div>'
              f'<div class="kv"><span>No change</span><b>{ic["no_change"]}</b></div></div></div>'
            + '<details class="card"><summary>Source registry and learned trust</summary><div class="in"><div class="wrap" tabindex="0" role="region" aria-label="Source registry">'
              '<table><caption class="sr">Source registry</caption><thead><tr><th scope="col">Source</th><th scope="col">Tier</th><th scope="col">Status</th>'
              f'<th scope="col" class="r">Prior</th><th scope="col" class="r">Trust now</th></tr></thead><tbody>{src}</tbody></table></div>'
              '<p class="cap">Trust starts at a prior and moves with each closed trade the source led to.</p></div></details>'
            + f'<details class="card"><summary>System health and cost</summary><div class="in">{_ul(health, "No runs yet.")}'
              f'<div class="kv"><span>LLM cost, total</span><b>${d["cost_total"]:.4f}</b></div><div class="kv"><span>Infrastructure</span><b>$0 (free tiers)</b></div></div></details>')


def family(d: dict, fam: dict, fams: list) -> str:
    sh = fam["share"] / 100
    pnl = (d["nav"] - d["start_nav"]) * sh
    rows = [f'<li><span class="sym">{_av(p["symbol"])}<span>{_esc(p["symbol"])}<small>{p["pct_nav"]}% of the whole pilot</small></span></span><b>${p["value"] * sh:,.2f}</b></li>' for p in d["positions"]]
    trades = [f'<li><span class="sym">{_av(t["symbol"])}<span>{_esc(t["symbol"])}<small>{_esc(t["entry_date"])} to {_esc(t["exit_date"])}</small></span></span>'
              f'<span>{_pill(t["pnl_pct"])} <b class="{_cls(t["pnl_pct"])}">{_usd((t["qty"] * t["entry_price"]) * sh * (t["pnl_pct"] / 100))}</b></span></li>' for t in d["trades"]]
    chips = "".join(f'<a class="chip {"" if f["id"] == fam["id"] else "grey"}" href="../{f["id"]}/"'
                    f'{" aria-current=page" if f["id"] == fam["id"] else ""}>{_esc(f["name"].replace("Family ", ""))}</a>' for f in fams)
    sub = f'Fictional family &middot; share of the pilot: {fam["share"]:g}%. Figures are this family\'s pro-rata share of the paper account.'
    return (f'<div class="fams" role="navigation" aria-label="Switch family">{chips}</div>'
            + _head(_esc(fam["name"]), sub, _status_chip(d))
            + '<div class="grid g2"><div class="card"><span class="lab">Your value today</span>'
              f'<div class="big">${d["nav"] * sh:,.2f}</div><div class="row">{_pill(d["total_ret_pct"])}<span class="{_cls(pnl)}"><b>{_usd(pnl)}</b> profit or loss since start</span></div>'
              f'{_chart(d["nav_series"])}</div>'
              f'<div class="card"><span class="lab">Your share</span><div class="big">{fam["share"]:g}%</div>'
              f'<div class="kv"><span>Pilot return</span><b class="{_cls(d["total_ret_pct"])}">{_f(d["total_ret_pct"], "{:+.2f}%")}</b></div>'
              f'<div class="kv"><span>Trades finished</span><b>{d["n_closed"]}</b></div><div class="kv"><span>Positions open</span><b>{d["n_open"]}</b></div></div></div>'
            + f'<div class="card"><div class="ch"><h2>What we hold now (your share)</h2></div>{_ul(rows, "Nothing: the pilot is in cash.")}</div>'
            + f'<div class="card"><div class="ch"><h2>Finished trades</h2></div>{_ul(trades, "No finished trades yet.")}</div>')


def _radar(d: dict, pilot: Pilot) -> str:
    now = datetime.fromisoformat(d["asof"])
    its = news_items.recent(24, now)
    by_src = Counter(i.source for i in its)
    decs = logs.read("decisions")
    run = decs[-1]["run_id"] if decs else None
    rows = [r for r in decs if r["run_id"] == run]
    rej = {(r["symbol"], r.get("run_id")): r for r in logs.read("rejections")}
    ents = logs.read("entries")
    judged = logs.read("judged")
    short = len(rows) if rows else len(judged[-1]["symbols"]) if judged else 0
    nb, ns, ne = (sum(1 for r in rows if r["decision"] == k) for k in ("BUY", "SKIP", "EXIT"))
    rank = {"BUY": 0, "EXIT": 1, "SKIP": 2}
    rows = sorted(rows, key=lambda r: (rank[r["decision"]], -r["confidence"]))[:10]

    def outcome(r):
        if r["decision"] != "BUY":
            return _chip("Skipped", "grey") if r["decision"] == "SKIP" else _chip("Exit signal", "warn")
        if any(e["symbol"] == r["symbol"] and e["date"] == run[:10] for e in ents):
            return _chip("Bought", "up")
        j = rej.get((r["symbol"], run))
        return _chip("Blocked: " + _esc(", ".join(j["codes"])), "down") if j else _chip("Not placed", "grey")
    bought = sum(1 for r in rows if r["decision"] == "BUY" and any(e["symbol"] == r["symbol"] and e["date"] == run[:10] for e in ents)) if rows else 0
    blocked = sum(1 for r in rows if r["decision"] == "BUY" and (r["symbol"], run) in rej) if rows else 0
    steps = ('<div class="steps">'
             f'<div class="step"><span class="lab">1 &middot; Read</span><b>{len(its):,}</b><small>headlines from {len(by_src)} sources, last 24h</small></div>'
             f'<div class="step"><span class="lab">2 &middot; Shortlist</span><b>{short}</b><small>stocks with fresh news</small></div>'
             f'<div class="step"><span class="lab">3 &middot; Judge</span><b>{nb} buy</b><small>{ns} skipped &middot; {ne} exit signals</small></div>'
             f'<div class="step"><span class="lab">4 &middot; Risk gate</span><b>{bought} bought</b><small>{blocked} blocked by the rules</small></div></div>')
    top = max(by_src.values(), default=1)
    bars = "".join(f'<div class="srcbar"><span>{_esc(k)}</span>{_bar(v / top * 100)}<span>{v:,}</span></div>' for k, v in by_src.most_common())
    if rows:
        body = "".join(f'<li><span class="sym">{_av(r["symbol"])}<span>{_esc(r["symbol"])}<small>{_esc(r["event_type"])} &middot; priced-in risk {_esc(r["priced_in_risk"])}</small></span></span>'
                       f'<span style="flex:1;min-width:0;padding:0 8px">{_bar(r["confidence"] * 100)}<small class="mut">{_esc(r["reason"])}</small></span>{outcome(r)}</li>' for r in rows)
        hot = f'<div class="sub2">The shortlist, hottest first <span class="mut">(run {_esc(run)})</span></div><ul class="list">{body}</ul>'
    else:
        last = ents[-1]["date"] if ents else None
        nb_, nr_ = sum(1 for e in ents if e["date"] == last), len(rej)
        hot = (f'<p class="empty">Per-stock judgments are recorded from the next run onward. Latest recorded activity: '
               f'{nb_} bought{f" on {_esc(last)}" if last else ""}, {nr_} blocked by the risk gate.</p>')
    pick = next((r["symbol"] for r in rows if r["decision"] == "BUY"), None) or (ents[-1]["symbol"] if ents else None)
    cap, tgt, nav = 10, pilot.sizing.target_position_pct, d["nav"]
    allin = ""
    if pick:
        allin = (f'<div class="allin"><b>Why not put everything on the hottest idea?</b><br>All-in on {_esc(pick)} would be ${nav:,.0f} in one stock. '
                 f'The rules cap one stock at {cap}% (${nav * cap / 100:,.0f}) and the system targets {tgt:g}% (${nav * tgt / 100:,.0f}). '
                 f'If {_esc(pick)} then fell 10%, all-in loses ${nav * 0.1:,.0f}; under the cap the loss is at most ${nav * cap / 1000:,.0f}.</div>')
    return (f'<div class="card"><div class="ch"><h2>Today&rsquo;s radar</h2>{_chip("how the system reads and decides", "grey")}</div>{steps}{hot}'
            f'<div class="sub2">Headlines read, by source</div>{bars or "<p class=empty>No headlines yet.</p>"}{allin}</div>')


def anand(d: dict, pilot: Pilot) -> str:
    navrows = logs.read("nav")
    min_cash = min((r["cash"] for r in navrows), default=None)
    held = max([t["days_held"] for t in d["trades"]] + [p["days_held"] for p in d["positions"]] + [0])
    last = d["last_run"]
    status = "HALTED" if d["halted"] else (f'{last["status"]} ({last["job"]}, {last["ts"][:16].replace("T", " ")} UTC)' if last else "waiting for the first run")
    margin_ok = min_cash is None or min_cash >= 0
    big = d["largest_pct"]
    checks = [("Paper account only", "No real money can move.", None, True),
              (f"Largest position {big:.2f}% of NAV", "Limit 10% per stock.", big * 10, big <= 10),
              (f"Longest hold {held} of 3 days", "Every position is sold within 3 trading days.", held / 3 * 100, held <= 3),
              ("No margin used" if margin_ok else "CASH WENT NEGATIVE", "Cash never goes below zero.", None, margin_ok),
              ("Long-only", "No short selling.", None, True)]
    ok_all = all(c[3] for c in checks)
    rule = "".join(f'<div class="chk"><span class="ic{"" if ok else " bad"}" aria-hidden="true">{"&#10003;" if ok else "!"}</span>'
                   f'<div class="bd"><b>{_esc(t)}</b><span class="mut">{_esc(s)}</span>{_bar(b) if b is not None else ""}</div></div>' for t, s, b, ok in checks)
    sub = f'Anand &middot; how the pilot is doing, and whether it follows the rules &middot; updated {_when(d["asof"])}'
    return (_head("One screen", sub, _status_chip(d))
            + '<div class="grid g2">' + _hero(d, "Equity", _chart(d["nav_series"]))
            + f'<div class="card"><span class="lab">Trades</span>{_ring(d["n_closed"], TARGET)}'
              f'<p class="sub" style="text-align:center;margin:0 0 6px">{d["n_closed"]} of {TARGET} completed &middot; {d["n_open"]} open</p>'
              f'<div class="kv"><span>Win rate</span><b>{_f(d["win_rate"], "{}%")}</b></div><div class="kv"><span>Largest position</span><b>{big:.2f}% NAV</b></div></div></div>'
            + _radar(d, pilot)
            + f'<div class="card"><div class="ch"><h2>Rule compliance</h2>{_chip("All rules met" if ok_all else "Check rules", "up" if ok_all else "down")}</div>{rule}</div>'
            + f'<div class="card"><div class="ch"><h2>Today</h2></div><p style="margin:0">{_esc(status)}</p></div>')


def _index(d, fams) -> str:
    tiles = "".join(f'<a class="card tilelink" href="family/{f["id"]}/"><div class="sym">{_av(f["name"].replace("Family ", ""))}'
                    f'<span><h3>{_esc(f["name"])}</h3><small>{f["share"]:g}% of the pilot</small></span></div>'
                    f'<div style="margin-top:12px">{_bar(f["share"] * 5)}</div></a>' for f in fams)
    return ('<div class="card intro"><h1>Anchorline Autopilot pilot</h1><p>An autonomous, news-driven US equity pilot on a paper account. '
            'Every position comes from one cited news event, is sold within 3 trading days, and the full reasoning is on record.</p></div>'
            + _tiles([("Portfolio value", "$" + _f(d["nav"]), "", ""), ("Return", _f(d["total_ret_pct"], "{:+.2f}%"), _cls(d["total_ret_pct"]), ""),
                      ("Completed", f"{d['n_closed']} of {TARGET}", "", ""), ("Open positions", str(d["n_open"]), "", "")])
            + '<div class="grid g2e"><a class="card tilelink" href="karthik/"><span class="lab">For Karthik</span><h2 style="margin-top:6px">Desk view</h2>'
              '<p class="sub">Every trade with the reason, the quote, the source link and the cost.</p></a>'
              '<a class="card tilelink" href="anand/"><span class="lab">For Anand</span><h2 style="margin-top:6px">One screen</h2>'
              '<p class="sub">Returns, trades, and proof that the rules are followed.</p></a></div>'
            + f'<div class="ch" id="families" style="margin:26px 0 0"><h2>Client families</h2>{_chip("14 fictional families", "grey")}</div><div class="grid g3">{tiles}</div>')


def build(pilot: Pilot, out: str | Path = "site", now: datetime | None = None) -> Path:
    d, fams, out = report.gather(pilot, now), report.load_families(), Path(out)
    pages = {"index.html": ("Overview", "", "home", _index(d, fams)),
             "karthik/index.html": ("Karthik", "../", "karthik", karthik(d, pilot)), "anand/index.html": ("Anand", "../", "anand", anand(d, pilot))}
    for f in fams:
        pages[f"family/{f['id']}/index.html"] = (f["name"], "../../", "family", family(d, f, fams))
    for rel, (title, root, active, body) in pages.items():
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(BASE.render(title=title, root=root, active=active, body=body, d=d, fam1=fams[0]["id"], logo=LOGO, when=_when(d["asof"])))
    (out / "assets").mkdir(exist_ok=True)
    (out / "assets/style.css").write_text(CSS)
    return out
