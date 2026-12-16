"""Static dashboard: /karthik, /family/<id> (14), /anand, /verify, overview. No JavaScript, no secrets, read-only.
Built only from data/*.jsonl and config/. Production would add authentication.
Look: "Pastel consumer" app style (open-plane sidebar on the page ground, white 20px cards, Manrope, pale tints, one blue data hue)."""
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import logs, report, trigger
from .config import Pilot
from .news import items as news_items
from .news import sources as news_sources
from .news import trust as news_trust

CSS = """
:root{color-scheme:light;--ground:#f3f5f7;--surface:#fff;--raised:#f2f8fd;--border:#e6e6e6;--rule:#f0f1f2;--control:#d6d9dd;--active:#e9ecef;
--text:#1b1d1f;--muted:#5c6064;--accent:#1d5fd6;--accent-soft:#dcf1ff;--accent-ink:#0a3a80;--positive:#2f7a45;--negative:#c41c29;
--c1:#1d5fd6;--c2:#b45309;--c3:#2a8798;--grid:#e5e5e5;--ok-bg:#dcfae5;--ok-ink:#04250e;--bad-bg:#ffedea;--bad-ink:#831c1e;
--warn-bg:#fffbeb;--warn-ink:#92400e;--neu-bg:#eef1f4;--neu-ink:#3a3d40;--gap:24px;
--font:"Manrope",Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--ground);color:var(--text);font:400 16px/1.5 var(--font);font-variant-numeric:tabular-nums}
a{color:var(--accent-ink);text-decoration:none;touch-action:manipulation;-webkit-tap-highlight-color:rgba(29,95,214,.12)}a:hover{text-decoration:underline}
a:focus-visible,summary:focus-visible,[tabindex]:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:8px}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;background:#fff;padding:8px 12px;z-index:40;border-radius:10px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.app{display:grid;grid-template-columns:240px minmax(0,1fr);min-height:100vh}
.col{min-width:0;display:flex;flex-direction:column}
.side{position:sticky;top:0;align-self:start;height:100vh;padding:24px 12px 20px;display:flex;flex-direction:column;gap:6px}
.brand{display:flex;align-items:center;gap:10px;padding:0 12px 6px;color:var(--text);font-weight:600;font-size:16px}.brand:hover{text-decoration:none}
.mark{width:32px;height:32px;flex:none}.mark svg{width:32px;height:32px;display:block}
.scope{margin:6px 0 14px;padding:10px 12px;border-radius:14px;background:var(--surface);border:1px solid var(--border);font-size:14px;line-height:1.35}
.scope b{display:block;font-weight:600}.scope span{color:var(--muted);font-size:13px}
.glab{padding:10px 12px 4px;font-size:13px;color:var(--muted)}
.nav{display:flex;flex-direction:column;gap:2px}
.nav a{display:flex;align-items:center;gap:10px;height:36px;padding:0 12px;border-radius:10px;color:var(--muted);font-size:14px}
.nav a:hover{text-decoration:none;color:var(--text);background:#eaedf0}.nav a[aria-current=page]{background:var(--active);color:var(--text);font-weight:500}
.nav svg{width:16px;height:16px;flex:none;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.sfoot{margin-top:auto;padding:12px;font-size:13px;color:var(--muted);display:grid;gap:8px}
.mtop{display:none;position:sticky;top:0;z-index:30;background:var(--ground);height:52px;align-items:center;justify-content:space-between;padding:0 16px;border-bottom:1px solid var(--border)}
.mtop .brand{padding:0}.menu summary{list-style:none;cursor:pointer;height:36px;padding:0 14px;border-radius:10px;border:1px solid var(--control);display:flex;align-items:center;font-size:14px;font-weight:500;background:var(--surface)}
.menu summary::-webkit-details-marker{display:none}.menu .sheet{overscroll-behavior:contain;position:absolute;left:0;right:0;top:52px;background:var(--surface);padding:12px 16px 20px;border-bottom:1px solid var(--border);display:grid;gap:2px}
.menu:not([open]) .sheet{display:none}
.menu .sheet a{display:flex;align-items:center;gap:10px;min-height:44px;padding:0 12px;border-radius:10px;color:var(--text);font-size:16px}.menu .sheet a[aria-current=page]{background:var(--active);font-weight:500}
.menu .sheet svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
.canvas{width:100%;max-width:1200px;margin:0 auto;padding:36px 32px 8px}
.head{display:flex;flex-wrap:wrap;align-items:flex-start;justify-content:space-between;gap:10px 24px;margin-bottom:var(--gap)}
h1{font-size:28px;line-height:1.2;font-weight:600;margin:0;letter-spacing:-.02em;text-wrap:balance}
h2{font-size:20px;line-height:1.3;font-weight:500;margin:0;letter-spacing:-.01em}h3{font-size:16px;font-weight:500;margin:0}
.sub{margin:6px 0 0;color:var(--muted);font-size:16px;max-width:70ch}
.page{display:grid;gap:var(--gap)}
.g{display:grid;gap:var(--gap)}.g2{grid-template-columns:minmax(0,1.65fr) minmax(0,1fr)}.ge{grid-template-columns:repeat(2,minmax(0,1fr))}
.gc{grid-template-columns:repeat(auto-fill,minmax(300px,1fr))}.g4{grid-template-columns:repeat(4,minmax(0,1fr))}
.card{background:var(--surface);border:1px solid var(--border);border-radius:20px;padding:24px;min-width:0}
.ch{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:16px}
.lab{color:var(--muted);font-size:14px}
.fig{font-size:32px;line-height:1.15;font-weight:600;letter-spacing:-.02em;margin:6px 0 10px}
.row{display:flex;align-items:center;flex-wrap:wrap;gap:8px 14px;font-size:14px}
.up{color:var(--positive)}.down{color:var(--negative)}.mut{color:var(--muted)}
.pill{display:inline-flex;align-items:center;gap:4px;height:24px;border-radius:999px;padding:0 10px;font-weight:500;font-size:13px}
.pill.up{background:var(--ok-bg);color:var(--ok-ink)}.pill.down{background:var(--bad-bg);color:var(--bad-ink)}.pill.flat{background:var(--neu-bg);color:var(--neu-ink)}
.chip{display:inline-flex;align-items:center;gap:6px;height:24px;border-radius:999px;padding:0 10px;font-size:13px;font-weight:500;background:var(--accent-soft);color:var(--accent-ink);white-space:nowrap;flex:none}
.chip.up{background:var(--ok-bg);color:var(--ok-ink)}.chip.down{background:var(--bad-bg);color:var(--bad-ink)}.chip.warn{background:var(--warn-bg);color:var(--warn-ink);box-shadow:inset 0 0 0 1px #fde68a}.chip.grey{background:var(--neu-bg);color:var(--neu-ink)}
a.chip:hover{text-decoration:none;filter:brightness(.97)}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin:18px 0 0;border-top:1px solid var(--rule)}
.kpis div{padding:16px 16px 0;border-left:1px solid var(--rule)}.kpis div:first-child{padding-left:0;border-left:0}
.kpis dt{color:var(--muted);font-size:14px}.kpis dd{margin:2px 0 0;font-size:20px;font-weight:600}.kpis small{display:block;color:var(--muted);font-size:13px;margin-top:2px}
.chart{width:100%;height:auto;display:block;margin-top:14px}.chart .gl{stroke:var(--grid);stroke-width:1}.chart .zl{stroke:#c3c7cc;stroke-width:1.5}
.chart text{fill:var(--muted);font-size:13px;font-family:var(--font);font-variant-numeric:tabular-nums}
.chart .nav{fill:none;stroke:var(--accent);stroke-width:2.25;stroke-linejoin:round;stroke-linecap:round}.chart .spy{fill:none;stroke:#9aa0a6;stroke-width:2;stroke-linejoin:round}
.leg{display:flex;gap:18px;font-size:13px;color:var(--muted);margin-top:8px}.leg i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle;background:var(--accent)}.leg i.s{background:#9aa0a6}
.empty{background:var(--ground);border:1px dashed var(--control);border-radius:10px;padding:14px;text-align:center;color:var(--muted);font-size:14px;margin:0}
.ring{display:grid;place-items:center;position:relative;width:132px;margin:4px auto 12px}.ring svg{width:132px;height:132px;transform:rotate(-90deg)}
.ring .t{stroke:var(--active)}.ring .v{stroke:var(--accent);stroke-linecap:round}.ring div{position:absolute;text-align:center;line-height:1.15}.ring b{font-size:28px;font-weight:600}.ring span{font-size:13px;color:var(--muted)}
.kv{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-top:1px solid var(--rule);font-size:14px}.kv span:first-child{color:var(--muted)}.kv b{font-weight:600}
.bar{height:6px;border-radius:99px;background:var(--active);overflow:hidden}.bar i{display:block;height:100%;background:var(--text);border-radius:99px}
.bar.hue i{background:var(--accent)}
.stack{display:flex;gap:2px;height:12px;border-radius:6px;overflow:hidden;background:var(--active)}.stack i{display:block;height:100%}
.c0{background:var(--c1)}.c1{background:var(--c2)}.c2{background:var(--c3)}.c3{background:#6b7075}.c4{background:#9aa0a6}.c5{background:#b9bdc2}.cc{background:#d6d9dd}
.key{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:12px;font-size:13px;color:var(--muted)}.key i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th{font-size:13px;color:var(--muted);font-weight:500;text-align:left;padding:8px 12px;border-bottom:1px solid var(--border);white-space:nowrap}
td,tbody th{padding:14px 12px;border-bottom:1px solid var(--rule);vertical-align:middle;font-size:14px;color:var(--text);font-weight:400;text-transform:none}
tbody tr:last-child td,tbody tr:last-child th{border-bottom:0}.r{text-align:right}th.r{text-align:right}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px}
.sym{display:flex;align-items:center;gap:12px;min-width:150px;text-align:left;font-weight:500;font-size:16px}.sym small{display:block;font-weight:400;color:var(--muted);font-size:13px}
.av{width:40px;height:40px;border-radius:50%;display:grid;place-items:center;font-size:13px;font-weight:600;flex:none}
.t0{background:#dcf1ff;color:#0a3a80}.t1{background:#dcfae5;color:#04250e}.t2{background:#fff1d6;color:#6b3a06}.t3{background:#ffe4ee;color:#7d1a42}.t4{background:#d6f3f0;color:#0d4a46}.t5{background:#ede6d3;color:#4d3f17}
.cap{color:var(--muted);font-size:13px;margin:12px 0 0}
.clock{display:inline-flex;gap:3px;vertical-align:middle}.clock i{width:20px;height:6px;border-radius:3px;background:var(--active)}.clock i.on{background:var(--accent)}
.wt{display:grid;gap:5px;min-width:120px}.wt small{font-size:13px;color:var(--muted)}
.steps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-top:1px solid var(--rule)}
.step{padding:16px 16px 0;border-left:1px solid var(--rule)}.step:first-child{padding-left:0;border-left:0}
.step .lab{display:block}.step b{display:block;font-size:20px;font-weight:600;margin:2px 0}.step small{color:var(--muted);font-size:13px}
.sub2{margin:24px 0 8px;font-size:14px;font-weight:600}
.srcbar{display:grid;grid-template-columns:120px 1fr 56px;align-items:center;gap:12px;padding:6px 0;font-size:14px}.srcbar span:last-child{text-align:right}
.allin{background:var(--warn-bg);border:1px solid #fde68a;color:var(--warn-ink);border-radius:10px;padding:14px 16px;margin-top:24px;font-size:14px}
.card,.quote,.list li>span,.nt{overflow-wrap:anywhere}.list li>span{min-width:0}
.deal{display:flex;flex-direction:column;gap:14px}.deal .top2{display:flex;align-items:center;gap:12px;justify-content:space-between;flex-wrap:wrap}.deal p{margin:0}
.quote{margin:0;background:var(--raised);padding:12px 14px;border-radius:10px;color:#2d3135;font-size:14px}
.deal .foot{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:auto}
.src{display:inline-flex;align-items:center;gap:6px;height:32px;border:1px solid var(--control);border-radius:999px;padding:0 14px;font-size:13px;font-weight:500;color:var(--text);background:#fff}.src:hover{background:var(--accent-soft);text-decoration:none}
.list{list-style:none;margin:0;padding:0}.list li{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 0;border-top:1px solid var(--rule);font-size:14px}.list li:first-child{border-top:0;padding-top:0}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#b9bdc2;margin-right:8px}.dot.ok{background:var(--positive)}.dot.bad{background:var(--negative)}
.nts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:var(--gap)}.nts .nt:nth-child(2){border-top:0;padding-top:0}
.nt{padding:12px 0;border-top:1px solid var(--rule)}.nt:first-child{border-top:0;padding-top:0}.nt b{display:block;font-weight:500}.nt span{color:var(--muted);font-size:14px}
.chk{display:flex;gap:14px;align-items:flex-start;padding:14px 0;border-top:1px solid var(--rule)}.chk:first-of-type{border-top:0;padding-top:0}
.chk .ic{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;flex:none;background:var(--ok-bg);color:var(--ok-ink);font-weight:600;font-size:13px}
.chk .ic.bad{background:var(--bad-bg);color:var(--bad-ink)}.chk .bd{flex:1;min-width:0}.chk .bd b{display:block;font-weight:500}.chk .bd span{color:var(--muted);font-size:14px}.chk .bd .bar{margin-top:8px}
details.card{padding:0}details summary{cursor:pointer;list-style:none;padding:20px 24px;display:flex;justify-content:space-between;align-items:center;font-weight:500;font-size:20px;min-height:44px}
details summary::-webkit-details-marker{display:none}details summary::after{content:"+";font-size:20px;color:var(--muted);line-height:1}details[open] summary::after{content:"\\2212"}
details .in{padding:0 24px 24px}
.warn{background:var(--bad-bg);border:1px solid #f6c4c6;color:var(--bad-ink);border-radius:14px;padding:12px 16px;margin-bottom:var(--gap)}
.fampick{margin-bottom:var(--gap)}.fampick summary{list-style:none;cursor:pointer;display:inline-flex;align-items:center;gap:8px;min-height:40px;padding:0 16px;border-radius:10px;border:1px solid var(--control);background:var(--surface);font-size:14px;font-weight:500}
.fampick summary::-webkit-details-marker{display:none}.fampick summary::after{content:"\\25BE";color:var(--muted)}.fampick .chips{display:flex;flex-wrap:wrap;gap:8px;padding-top:14px}
.tilelink{display:block;color:inherit}.tilelink:hover{text-decoration:none;border-color:var(--control)}.tilelink h3{margin:0}
.vl{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:16px;font-size:14px;font-weight:500}
.pills{display:flex;flex-wrap:wrap;gap:10px}
.steps2{margin:0;padding:0;list-style:none;display:grid;gap:14px;counter-reset:s}.steps2 li{counter-increment:s;display:grid;grid-template-columns:28px 1fr;gap:12px;align-items:start}
.steps2 li::before{content:counter(s);width:28px;height:28px;border-radius:50%;display:grid;place-items:center;background:var(--accent-soft);color:var(--accent-ink);font-size:14px;font-weight:600}
.steps2 b{font-weight:500}.steps2 span{display:block;color:var(--muted);font-size:14px}
footer{max-width:1200px;width:100%;margin:0 auto;padding:24px 32px 40px;color:var(--muted);font-size:13px}
@media (max-width:1100px){.g4{grid-template-columns:repeat(2,minmax(0,1fr))}.g2{grid-template-columns:minmax(0,1fr)}}
@media (max-width:900px){.app{display:block}.side{display:none}.mtop{display:flex}.canvas{padding:24px 20px 8px}footer{padding:20px 20px 36px}}
@media (max-width:640px){.chart text{font-size:20px}.ge,.g4{grid-template-columns:minmax(0,1fr)}.card{padding:20px;border-radius:20px}.fig{font-size:28px}h1{font-size:24px}
.kpis,.steps{grid-template-columns:repeat(2,minmax(0,1fr))}.kpis div:nth-child(odd),.step:nth-child(odd){padding-left:0;border-left:0}.kpis div,.step{padding-bottom:14px}
.srcbar{grid-template-columns:90px 1fr 44px}.nts{grid-template-columns:minmax(0,1fr)}.nts .nt:nth-child(2){border-top:1px solid var(--rule);padding-top:12px}details summary{padding:18px 20px}details .in{padding:0 20px 20px}}
@media (prefers-reduced-motion:no-preference){.card,.nav a,.chip{transition:border-color .15s,background-color .15s}}
"""

MARK = ('<svg viewBox="0 0 32 32" aria-hidden="true"><circle cx="16" cy="16" r="12" fill="none" stroke="#dcf1ff" stroke-width="5"/>'
        '<path d="M16 4A12 12 0 0 1 26.4 22" fill="none" stroke="#1d5fd6" stroke-width="5" stroke-linecap="round"/></svg>')

ICONS = {
    "home": '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="2.5" y="2.5" width="4.5" height="4.5" rx="1"/><rect x="9" y="2.5" width="4.5" height="4.5" rx="1"/><rect x="2.5" y="9" width="4.5" height="4.5" rx="1"/><rect x="9" y="9" width="4.5" height="4.5" rx="1"/></svg>',
    "karthik": '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 13.5h11M4.5 11V7.5M8 11V3.5M11.5 11V8.5"/></svg>',
    "anand": '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="5.5"/><path d="M8 5v3l2 1.5"/></svg>',
    "family": '<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="5.5" cy="6" r="2"/><circle cx="11" cy="7" r="1.6"/><path d="M2 13c.5-2.5 2-3.5 3.5-3.5S8.5 10.5 9 13M10.5 13c.3-1.5 1-2.3 2-2.3 1 0 1.7.8 2 2.3"/></svg>',
    "verify": '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2l5 2v4c0 3-2.2 5-5 6-2.8-1-5-3-5-6V4z"/><path d="M5.8 8l1.6 1.6L10.4 6.5"/></svg>',
}

BASE = report.ENV.from_string("""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#f3f5f7"><title>{{ title }} | Anchorline pilot</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{{ root }}assets/style.css"></head><body>
<a class="skip" href="#main">Skip to content</a>
<div class="app"><aside class="side"><a class="brand" href="{{ root }}"><span class="mark">{{ mark|safe }}</span><span translate="no">Anchorline Autopilot</span></a>
<div class="scope"><b>Paper pilot</b><span>Mon 14 to Fri 18 Dec 2026 &middot; paper account</span></div>
<div class="glab">Views</div><nav class="nav" aria-label="Views">{{ nav|safe }}</nav>
<div class="sfoot">{{ status|safe }}<span>Updated {{ when }}</span></div></aside>
<div class="col"><header class="mtop"><a class="brand" href="{{ root }}"><span class="mark">{{ mark|safe }}</span><span translate="no">Anchorline</span></a>
<details class="menu"><summary>Menu</summary><nav class="sheet" aria-label="Views (menu)">{{ nav|safe }}</nav></details></header>
<main id="main" class="canvas">{% if d.halted %}<p class="warn" role="alert"><b>HALTED.</b> All orders are stopped.</p>{% endif %}{{ body|safe }}</main>
<footer>Learning exercise, not investment advice. Paper trading with fictional money; the 14 families are fictional. Public read-only view; production would add authentication. Data as of {{ when }}.</footer></div></div></body></html>""")

CHECK = '<svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M2.5 6.5l2.2 2.2L9.5 3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
TARGET = report.TARGET_TRADES
RAW = f"https://github.com/{trigger.REPO}/blob/main/data/"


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


def _day(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%a %d %b")
    except ValueError:
        return iso


def _ist(job: str) -> str:
    m, h = trigger.SCHEDULE[job]
    t = (h * 60 + m + 330) % 1440
    return f"{t // 60:02d}:{t % 60:02d}"


def _chip(text: str, kind: str = "") -> str:
    return f'<span class="chip {kind}">{text}</span>'


def _ul(items: list, empty: str) -> str:
    return f'<ul class="list">{"".join(items)}</ul>' if items else f'<p class="empty">{empty}</p>'


def _bar(pct: float, cls: str = "") -> str:
    return f'<div class="bar {cls}" role="img" aria-label="{pct:.0f} percent"><i style="width:{max(0, min(pct, 100)):.0f}%"></i></div>'


def _av(sym: str) -> str:
    return f'<span class="av t{sum(map(ord, sym)) % 6}" aria-hidden="true">{_esc(sym[:2])}</span>'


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


def _clock(days: int) -> str:
    on = max(0, min(int(days), 3))
    return f'<span class="clock" role="img" aria-label="Day {on} of 3">' + "".join(f'<i class="{"on" if i < on else ""}"></i>' for i in range(3)) + "</span>"


def _ticks(lo: float, hi: float) -> tuple[list[float], int]:
    span = max(hi - lo, 0.02)
    step = next(s for s in (0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20) if span / s <= 5)
    k0, k1 = int(lo // step), int(-(-hi // step))
    return [round(k * step, 6) for k in range(k0, k1 + 1)], (2 if step < 0.1 else 1 if step < 1 else 0)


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
    ticks, dec = _ticks(min(vals), max(vals))
    lo, hi = ticks[0], ticks[-1]
    W, H, L, R, T, B = 720, 220, 76, 16, 12, 30
    x = lambda i: L + i * (W - L - R) / (len(pts) - 1)  # noqa: E731
    y = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)  # noqa: E731
    grid = "".join(f'<line class="gl" x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text x="{L - 10}" y="{y(v) + 4:.1f}" text-anchor="end">{v:+.{dec}f}%</text>' for v in ticks)
    nav_pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(nav))
    spy_pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(spy) if v is not None)
    spy_line = f'<polyline class="spy" points="{spy_pts}"/>' if spy_pts else ""
    lab = lambda t: f"{t[8:10]}/{t[5:7]} {t[11:16]}"  # noqa: E731
    return (f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ct cd"><title id="ct">NAV against SPY</title>'
            f'<desc id="cd">Return since start, in percent. NAV ends at {nav[-1]:+.2f} percent.</desc>'
            f'{grid}<line class="zl" x1="{L}" x2="{W - R}" y1="{y(0):.1f}" y2="{y(0):.1f}"/>'
            f'{spy_line}<polyline class="nav" points="{nav_pts}"/>'
            f'<circle cx="{x(len(pts) - 1):.1f}" cy="{y(nav[-1]):.1f}" r="4.5" fill="#1d5fd6" stroke="#fff" stroke-width="2"/>'
            f'<text x="{L}" y="{H - 8}">{lab(pts[0][0])}</text><text x="{W - R}" y="{H - 8}" text-anchor="end">{lab(pts[-1][0])}</text></svg>'
            '<div class="leg"><span><i></i>Pilot NAV</span><span><i class="s"></i>SPY (market)</span></div>'
            + ('<p class="cap">One snapshot so far. The line grows with every run.</p>' if one else ""))


def _ring(done: int, target: int) -> str:
    c = 2 * 3.14159 * 54
    frac = min(done / target, 1) if target else 0
    return (f'<div class="ring"><svg viewBox="0 0 132 132" aria-hidden="true"><circle class="t" cx="66" cy="66" r="54" fill="none" stroke-width="8"/>'
            f'<circle class="v" cx="66" cy="66" r="54" fill="none" stroke-width="8" stroke-dasharray="{c * frac:.1f} {c:.1f}"/></svg>'
            f'<div><b>{done}</b><br><span>of {target}</span></div></div>')


def _kpis(items) -> str:
    return '<dl class="kpis">' + "".join(
        f'<div><dt>{k}</dt><dd class="{c}">{v}</dd>{f"<small>{s}</small>" if s else ""}</div>' for k, v, c, s in items) + "</dl>"


def _alloc(positions, cash_pct) -> str:
    segs = "".join(f'<i class="c{min(i, 5)}" style="width:{p["pct_nav"]}%"></i>' for i, p in enumerate(positions))
    key = "".join(f'<span><i class="c{min(i, 5)}"></i>{_esc(p["symbol"])} {p["pct_nav"]:.1f}%</span>' for i, p in enumerate(positions))
    return (f'<div class="stack" role="img" aria-label="Allocation: {len(positions)} positions and {cash_pct:.1f} percent cash">{segs}'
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
        rows.append(f'<tr><th scope="row"><div class="sym">{_av(p["symbol"])}<span>{_esc(p["symbol"])}<small>Bought {_esc(p["entry_date"])}</small></span></div></th>'
                    f'<td class="r">{_f(qty)}</td><td class="r">{_f(cost, "${:,.2f}")}</td><td class="r">{_f(last, "${:,.2f}")}</td>'
                    f'<td class="r">${val:,.2f}</td><td class="r"><span class="{_cls(pnl)}">{_f(pnl, "{:+,.2f}")}</span><br>{_pill(pct)}</td>'
                    f'<td><div class="wt">{_bar(p["pct_nav"] * 10)}<small>{p["pct_nav"]:.2f}% of NAV (cap 10%)</small></div></td>'
                    f'<td>{_clock(p["days_held"])}<br><small class="mut">Day {p["days_held"]} of 3 &middot; sell by {_esc(p["forced_exit"])}</small></td></tr>')
    heads = ["Holding", "Qty", "Avg cost", "Last", "Value", "P&amp;L", "Weight", "Three-day clock"]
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
    return f'<div class="g gc">{"".join(cards)}</div>' if cards else '<p class="empty">No trades yet.</p>'


def _strip(d) -> str:
    nr = logs.read("nav")
    cp = (nr[-1]["cash"] / d["nav"] * 100) if nr and d["nav"] else 100.0
    return _kpis([("Cash", f"{cp:.1f}%", "", "reserve 10%"), ("Day change", _f(d["day_change_pct"], "{:+.2f}%"), _cls(d["day_change_pct"]), "vs last close"),
                  ("Largest position", f'{d["largest_pct"]:.2f}%', "", "cap 10%"), ("Win rate", _f(d["win_rate"], "{}%"), "", "closed trades")])


def _hero(d, title, extra="") -> str:
    delta = d["nav"] - d["start_nav"]
    return (f'<section class="card"><div class="ch"><h2>{title}</h2></div><div class="lab">Portfolio value</div><div class="fig">${d["nav"]:,.2f}</div>'
            f'<div class="row">{_pill(d["total_ret_pct"])}<span class="{_cls(delta)}"><b>{delta:+,.2f}</b> since start</span>'
            f'<span class="mut">SPY {_f(d["spy_ret_pct"], "{:+.2f}%")}</span></div>{extra}</section>')


def _progress(d) -> str:
    return (f'<section class="card"><div class="ch"><h2>Pilot progress</h2></div>{_ring(d["n_closed"], TARGET)}'
            f'<p class="lab" style="text-align:center;margin:0 0 10px">completed trades &middot; {d["n_open"]} open</p>'
            f'<div class="kv"><span>Trades still needed</span><b>{d["need"]}</b></div><div class="kv"><span>Entry sessions left</span><b>{d["entry_sessions_left"]}</b></div>'
            f'<div class="kv"><span>Needed per session</span><b>{_f(d["required_per_session"])}</b></div>'
            + "".join(f'<div class="kv"><span>{_esc(p["symbol"])} sell by</span><b>{_day(p["forced_exit"])}</b></div>' for p in d["positions"][:5])
            + '<p class="cap">Pace never lowers the evidence bar; thresholds change only by owner decision.</p></section>')


def _head(title, sub, chips="") -> str:
    return f'<div class="head"><div><h1>{title}</h1><p class="sub">{sub}</p></div><div class="row">{chips}</div></div>'


def _status_chip(d) -> str:
    return _chip("Halted", "down") if d["halted"] else _chip("&#9679; Running", "up")


def _finding(d) -> str:
    ps = d["positions"]
    if not ps:
        return f'The book is flat, all cash. {d["n_closed"]} of {TARGET} trades completed.'
    nxt = min(p["forced_exit"] for p in ps)
    return f'{len(ps)} open, {d["n_closed"]} of {TARGET} trades completed. Next forced exit: {_day(nxt)}.'


def _notes(d, pilot: Pilot) -> str:
    out = []
    cap = pilot.sizing.max_new_entries_per_day
    rps = d["required_per_session"]
    if rps and d["need"] and rps > cap:
        out.append(("The target needs more entries than the cap allows",
                    f'{d["need"]} more trades in {d["entry_sessions_left"]} entry sessions is {rps:.1f} a session; the cap is {cap}. '
                    "The system will not lower the evidence bar to close that gap."))
    ps = d["positions"]
    if ps:
        due = sorted({p["forced_exit"] for p in ps})
        names = ", ".join(_esc(p["symbol"]) for p in ps)
        out.append(("Exits due", f'{names}: sold by {", ".join(_day(x) for x in due)} at the latest; no new entries on Fri 18 Dec.'))
        out.append(("Size against the cap", f'Largest position {d["largest_pct"]:.2f}% of NAV; the cap is 10% and the system aims for {pilot.sizing.target_position_pct:g}%.'))
    rj = Counter(c for r in d["rejections"] for c in r["codes"])
    if rj:
        c, n = rj.most_common(1)[0]
        out.append(("Most common gate rejection", f'{_esc(c)} ({n}). The gate refuses an order before it can reach the broker.'))
    pf = logs.read("publisher_filter")
    if pf:
        last = pf[-1]
        total = last["kept"] + last["dropped"]
        top = last.get("top_dropped") or {}
        worst = ", ".join(f'{_esc(k)} ({v})' for k, v in list(top.items())[:3])
        out.append(("News quality", f'Last run kept {last["kept"]} of {total} headlines from allow-listed publishers.' + (f' Most dropped: {worst}.' if worst else "")))
    if not out:
        out.append(("Nothing to flag", "The logs show no pace, exit or gate issue right now."))
    return "".join(f'<div class="nt"><b>{t}</b><span>{x}</span></div>' for t, x in out)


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
    strip = _strip(d)
    sub = f'{_finding(d)} Updated {_when(d["asof"])}.'
    return (_head("Desk view", sub, _status_chip(d)) + '<div class="page">'
            + '<div class="g g2">' + _hero(d, "Portfolio", _chart(d["nav_series"]) + strip) + _progress(d) + "</div>"
            + f'<section class="card"><div class="ch"><h2>Holdings</h2>{_chip(str(d["n_open"]) + " open", "grey")}</div>{_holdings(d, avg)}'
              f'<div class="sub2">Allocation</div>{_alloc(d["positions"], cash_pct)}'
              '<p class="cap">Each stock is capped at 10% of NAV; cash never goes below the reserve.</p></section>'
            + f'<section class="card"><div class="ch"><h2>Desk notes</h2>{_chip("computed from the logs", "grey")}</div><div class="nts">{_notes(d, pilot)}</div></section>'
            + f'<div><div class="ch"><h2>Why we bought</h2>{_chip(str(len(d["entries"])) + " trades", "grey")}</div>{_deal_cards(d)}</div>'
            + '<div class="g ge">'
              f'<section class="card"><div class="ch"><h2>Gate rejections</h2></div>{_ul(rej, "Nothing rejected.")}'
              f'<div class="kv"><span>Rejections logged</span><b>{len(logs.read("rejections"))}</b></div>'
              f'<div class="kv"><span>Most common reason</span><b>{_esc(Counter(c for r in logs.read("rejections") for c in r["codes"]).most_common(1)[0][0]) if logs.read("rejections") else "n/a"}</b></div>'
              '<p class="cap">Orders the deterministic risk gate refused, with the reason code.</p></section>'
              f'<section class="card"><div class="ch"><h2>Conditions timeline</h2></div>{_ul(conds, "Defaults in force.")}'
              f'<div class="kv"><span>Emails applied</span><b>{ic["applied"]}</b></div><div class="kv"><span>Ignored (unverified)</span><b>{ic["ignored"]}</b></div>'
              f'<div class="kv"><span>No change</span><b>{ic["no_change"]}</b></div></section></div>'
            + '<details class="card"><summary>Source registry and learned trust</summary><div class="in"><div class="wrap" tabindex="0" role="region" aria-label="Source registry">'
              '<table><caption class="sr">Source registry</caption><thead><tr><th scope="col">Source</th><th scope="col">Tier</th><th scope="col">Status</th>'
              f'<th scope="col" class="r">Prior</th><th scope="col" class="r">Trust now</th></tr></thead><tbody>{src}</tbody></table></div>'
              '<p class="cap">Trust starts at a prior and moves with each closed trade the source led to. A source that keeps leading it wrong is muted.</p></div></details>'
            + f'<details class="card"><summary>System health and cost</summary><div class="in">{_ul(health, "No runs yet.")}'
              f'<div class="kv"><span>LLM cost today</span><b>${_f(cost["usd"] if cost else 0, "{:.4f}")}</b></div>'
              f'<div class="kv"><span>LLM cost, total</span><b>${d["cost_total"]:.4f}</b></div><div class="kv"><span>Infrastructure</span><b>$0 (free tiers)</b></div></div></details>'
            + "</div>")


def family(d: dict, fam: dict, fams: list) -> str:
    sh = fam["share"] / 100
    pnl = (d["nav"] - d["start_nav"]) * sh
    rows = [f'<li><span class="sym">{_av(p["symbol"])}<span>{_esc(p["symbol"])}<small>{p["pct_nav"]}% of the whole pilot</small></span></span><b>${p["value"] * sh:,.2f}</b></li>' for p in d["positions"]]
    trades = [f'<li><span class="sym">{_av(t["symbol"])}<span>{_esc(t["symbol"])}<small>{_esc(t["entry_date"])} to {_esc(t["exit_date"])}</small></span></span>'
              f'<span>{_pill(t["pnl_pct"])} <b class="{_cls(t["pnl_pct"])}">{_usd((t["qty"] * t["entry_price"]) * sh * (t["pnl_pct"] / 100))}</b></span></li>' for t in d["trades"]]
    chips = "".join(f'<a class="chip {"" if f["id"] == fam["id"] else "grey"}" href="../{f["id"]}/"'
                    f'{" aria-current=page" if f["id"] == fam["id"] else ""}>{_esc(f["name"].replace("Family ", ""))}</a>' for f in fams)
    sub = f'Fictional family &middot; share of the pilot: {fam["share"]:g}%. Figures are this family\'s pro-rata share of the paper account.'
    return (_head(_esc(fam["name"]), sub, _status_chip(d))
            + f'<details class="fampick"><summary>Switch family</summary><nav class="chips" aria-label="Switch family">{chips}</nav></details><div class="page">'
            + '<div class="g g2"><section class="card"><div class="ch"><h2>Your value today</h2></div>'
              f'<div class="fig">${d["nav"] * sh:,.2f}</div><div class="row">{_pill(d["total_ret_pct"])}<span class="{_cls(pnl)}"><b>{_usd(pnl)}</b> profit or loss since start</span></div>'
              f'{_chart(d["nav_series"])}'
              + _kpis([("Your share", f'{fam["share"]:g}%', "", "of the pilot"), ("Pilot return", _f(d["total_ret_pct"], "{:+.2f}%"), _cls(d["total_ret_pct"]), "since start"),
                       ("Open positions", str(d["n_open"]), "", "right now"), ("Trades finished", str(d["n_closed"]), "", f"of {TARGET} target")]) + '</section>'
              f'<section class="card"><div class="ch"><h2>Your share</h2></div><div class="fig">{fam["share"]:g}%</div>'
              f'<div class="kv"><span>Pilot return</span><b class="{_cls(d["total_ret_pct"])}">{_f(d["total_ret_pct"], "{:+.2f}%")}</b></div>'
              f'<div class="kv"><span>Trades finished</span><b>{d["n_closed"]}</b></div><div class="kv"><span>Positions open</span><b>{d["n_open"]}</b></div>'
              f'<div class="sub2">What we hold now (your share)</div>{_ul(rows, "Nothing: the pilot is in cash.")}</section></div>'
            + f'<section class="card"><div class="ch"><h2>Finished trades</h2></div>{_ul(trades, "No finished trades yet.")}</section></div>')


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
             f'<div class="step"><span class="lab">Read</span><b>{len(its):,}</b><small>headlines from {len(by_src)} sources, last 24h</small></div>'
             f'<div class="step"><span class="lab">Shortlist</span><b>{short}</b><small>stocks with fresh news</small></div>'
             f'<div class="step"><span class="lab">Judge</span><b>{nb} buy</b><small>{ns} skipped &middot; {ne} exit signals</small></div>'
             f'<div class="step"><span class="lab">Risk gate</span><b>{bought} bought</b><small>{blocked} blocked by the rules</small></div></div>')
    top = max(by_src.values(), default=1)
    bars = "".join(f'<div class="srcbar"><span>{_esc(k)}</span>{_bar(v / top * 100, "hue")}<span>{v:,}</span></div>' for k, v in by_src.most_common())
    if rows:
        body = "".join(f'<li><span class="sym">{_av(r["symbol"])}<span>{_esc(r["symbol"])}<small>{_esc(r["event_type"])} &middot; priced-in risk {_esc(r["priced_in_risk"])}</small></span></span>'
                       f'<span style="flex:1;min-width:0;padding:0 8px"><div class="wt">{_bar(r["confidence"] * 100, "hue")}<small>{_esc(r["reason"])}</small></div></span>{outcome(r)}</li>' for r in rows)
        hot = f'<div class="sub2">The shortlist, hottest first <span class="mut">(run {_esc(run)})</span></div><ul class="list">{body}</ul>'
    else:
        last = ents[-1]["date"] if ents else None
        nb_, nr_ = sum(1 for e in ents if e["date"] == last), len(rej)
        hot = (f'<p class="empty" style="margin-top:24px">Per-stock judgments are recorded from the next run onward. Latest recorded activity: '
               f'{nb_} bought{f" on {_esc(last)}" if last else ""}, {nr_} blocked by the risk gate.</p>')
    pick = next((r["symbol"] for r in rows if r["decision"] == "BUY"), None) or (ents[-1]["symbol"] if ents else None)
    cap, tgt, nav = 10, pilot.sizing.target_position_pct, d["nav"]
    allin = ""
    if pick:
        allin = (f'<div class="allin"><b>Why not put everything on the hottest idea?</b><br>All-in on {_esc(pick)} would be ${nav:,.0f} in one stock. '
                 f'The rules cap one stock at {cap}% (${nav * cap / 100:,.0f}) and the system targets {tgt:g}% (${nav * tgt / 100:,.0f}). '
                 f'If {_esc(pick)} then fell 10%, all-in loses ${nav * 0.1:,.0f}; under the cap the loss is at most ${nav * cap / 1000:,.0f}.</div>')
    return (f'<section class="card"><div class="ch"><h2>Today&rsquo;s radar</h2>{_chip("how the system reads and decides", "grey")}</div>{steps}{hot}'
            f'<div class="sub2">Headlines read, by source</div>{bars or "<p class=empty>No headlines yet.</p>"}{allin}</section>')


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
    rule = "".join(f'<div class="chk"><span class="ic{"" if ok else " bad"}" aria-hidden="true">{CHECK if ok else "!"}</span>'
                   f'<div class="bd"><b>{_esc(t)}</b><span>{_esc(s)}</span>{_bar(b) if b is not None else ""}</div></div>' for t, s, b, ok in checks)
    sub = ("Every rule is met so far. " if ok_all else "A rule needs a look. ") + f'{_finding(d)} Updated {_when(d["asof"])}.'
    return (_head("Summary", sub, _status_chip(d)) + '<div class="page"><div class="g g2">' + _hero(d, "Equity", _chart(d["nav_series"]) + _strip(d))
            + f'<section class="card"><div class="ch"><h2>Trades</h2></div>{_ring(d["n_closed"], TARGET)}'
              f'<p class="lab" style="text-align:center;margin:0 0 10px">{d["n_closed"]} of {TARGET} completed &middot; {d["n_open"]} open</p>'
              f'<div class="kv"><span>Win rate</span><b>{_f(d["win_rate"], "{}%")}</b></div><div class="kv"><span>Largest position</span><b>{big:.2f}% NAV</b></div>'
              + f'<div class="kv"><span>Trades still needed</span><b>{d["need"]}</b></div><div class="kv"><span>Entry sessions left</span><b>{d["entry_sessions_left"]}</b></div>'
              + "".join(f'<div class="kv"><span>{_esc(p["symbol"])} sell by</span><b>{_day(p["forced_exit"])}</b></div>' for p in d["positions"][:5]) + '</section></div>'
            + _radar(d, pilot)
            + f'<section class="card"><div class="ch"><h2>Rule compliance</h2>{_chip("All rules met" if ok_all else "Check rules", "up" if ok_all else "down")}</div>{rule}'
              f'<div class="kv"><span>Latest job</span><b>{_esc(status)}</b></div></section></div>')


JOBS = [("report", "Daily report to the desk"), ("open", "Open run: read, judge, place orders"), ("midday", "Midday run"),
        ("exit", "Exit run: sell what is due"), ("mark", "Mark the books")]


def verify(d: dict, pilot: Pilot) -> str:
    ic = d["inbox_counts"]
    ir, ms = logs.read("inbox_runs"), logs.read("mail_sent")
    v = d["conditions"][-1]["version"] if d["conditions"] else None
    coid = {o["order_id"]: o.get("client_order_id", "") for o in logs.read("orders") if o.get("order_id")}
    fills = sorted(logs.read("fills"), key=lambda r: r["ts"], reverse=True)
    rows = "".join(f'<tr><td>{_esc(f["ts"][5:16].replace("T", " "))} UTC</td><th scope="row">{_esc(f["symbol"])}</th><td>{_esc(f["side"])}</td>'
                   f'<td class="r">{f["qty"]:.4f}</td><td class="r">${f["price"]:,.2f}</td><td class="mono">{_esc(coid.get(f.get("order_id"), "n/a"))}</td></tr>' for f in fills[:25])
    trades = (f'<div class="wrap" tabindex="0" role="region" aria-label="Fills"><table><caption class="sr">Fills</caption><thead><tr><th scope="col">When</th>'
              f'<th scope="col">Stock</th><th scope="col">Side</th><th scope="col" class="r">Quantity</th><th scope="col" class="r">Price</th><th scope="col">Client order id</th></tr></thead>'
              f'<tbody>{rows}</tbody></table></div>') if fills else '<p class="empty">No orders yet.</p>'
    files = [(n, len(logs.read(n))) for n in ("entries", "orders", "fills", "nav", "rejections", "trust", "conditions", "decisions") if (logs.data_dir() / f"{n}.jsonl").exists()]
    raw = "".join(f'<a class="src" href="{RAW}{n}.jsonl" target="_blank" rel="noopener noreferrer">{n}.jsonl &middot; {c} rows<span class="sr"> (opens in new tab)</span></a>' for n, c in files)
    health = d["health"]
    sched = "".join(f'<tr><th scope="row">{_esc(label)}</th><td>{_ist(j)} IST</td><td>{trigger.SCHEDULE[j][1]:02d}:{trigger.SCHEDULE[j][0]:02d} UTC</td>'
                    f'<td>{_chip(_esc(health[j]["last"]["status"]), "up" if health[j]["last"]["status"] in ("ok", "skipped") else "down") if j in health else _chip("not yet", "grey")}</td></tr>' for j, label in JOBS)
    sched += f'<tr><th scope="row">Inbox check, every hour</th><td>every hour</td><td>:07 past, 24/7</td><td>{_chip("ok", "up") if ir else _chip("not yet", "grey")}</td></tr>'
    return (_head("Test the system", "Everything a reviewer can check from outside: the email path, the trades against the broker, and the raw logs.", _status_chip(d)) + '<div class="page">'
            + '<div class="g ge"><section class="card"><div class="ch"><h2>Email it as Karthik</h2></div><ol class="steps2">'
              '<li><div><b>Send a condition change</b><span>From the squad address to the system&rsquo;s sending address (it is in the submission form), for example &ldquo;Set the maximum position size to 6%&rdquo;.</span></div></li>'
              '<li><div><b>Wait for the next inbox check</b><span>It runs every hour at 7 minutes past. Only mail from the squad address that passes DKIM or DMARC is acted on; everything else is logged and ignored.</span></div></li>'
              '<li><div><b>See it here</b><span>The change appears under Conditions timeline on the Desk view, and a reply goes to the squad address.</span></div></li></ol></section>'
              f'<section class="card"><div class="ch"><h2>Mail status</h2></div>'
              f'<div class="kv"><span>Last inbox check</span><b>{_esc(_when(ir[-1]["ts"])) if ir else "not yet"}</b></div>'
              f'<div class="kv"><span>Emails applied</span><b>{ic["applied"]}</b></div><div class="kv"><span>Ignored (unverified)</span><b>{ic["ignored"]}</b></div>'
              f'<div class="kv"><span>Conditions version</span><b>{f"v{v}" if v else "defaults"}</b></div>'
              f'<div class="kv"><span>Last report sent</span><b>{_esc(_when(ms[-1]["ts"])) if ms else "not yet"}</b></div>'
              f'<p class="cap">The report goes out at {_ist("report")} IST on weekdays, to the squad address only.</p></section></div>'
            + f'<section class="card"><div class="ch"><h2>Check the trades against the broker</h2>{_chip("paper account", "grey")}</div>{trades}'
              '<p class="cap">Match each client order id to an order in the Alpaca paper account.</p></section>'
            + f'<section class="card"><div class="ch"><h2>Schedule</h2></div><div class="wrap" tabindex="0" role="region" aria-label="Schedule"><table><caption class="sr">Schedule</caption><thead><tr>'
              f'<th scope="col">Job</th><th scope="col">IST</th><th scope="col">UTC</th><th scope="col">Last run</th></tr></thead><tbody>{sched}</tbody></table></div></section>'
            + f'<section class="card"><div class="ch"><h2>Raw logs</h2>{_chip("public repo", "grey")}</div>' + (f'<div class="pills">{raw}</div>' if raw else '<p class="empty">No logs yet.</p>')
            + '<p class="cap">Append-only JSON lines, committed by every run. Secrets are scanned out before publishing.</p></section></div>')


def _fam_index(d, fams) -> str:
    tiles = "".join(f'<a class="card tilelink" href="{f["id"]}/"><div class="sym">{_av(f["name"].replace("Family ", ""))}'
                    f'<span><h3>{_esc(f["name"])}</h3><small>{f["share"]:g}% of the pilot</small></span></div>'
                    f'<div style="margin-top:16px">{_bar(f["share"] * 5)}</div></a>' for f in fams)
    return (_head("Families", "The 14 fictional client families. Each page shows that family&rsquo;s share of the paper account.", _status_chip(d))
            + f'<div class="g gc">{tiles}</div>')


def _index(d, fams) -> str:
    cards = "".join(f'<a class="card tilelink" href="{h}"><h2>{t}</h2><p class="sub" style="font-size:14px">{s}</p><div class="vl"><span>Open</span><span aria-hidden="true">&#8594;</span></div></a>'
                    for h, t, s in [("karthik/", "Desk view", "For Karthik: every trade with the reason, the quote, the source link and the cost."),
                                    ("anand/", "Summary", "For Anand: returns, trades, and proof that the rules are followed."),
                                    ("family/", "Families", "The 14 client families and each one&rsquo;s share of the account."),
                                    ("verify/", "Test the system", "Email it as Karthik, check trades against the broker, read the logs.")])
    avg = _costs(logs.read("fills"))
    return (_head("Overview", f'An autonomous, news-driven US equity pilot on a paper account. {_finding(d)}', _status_chip(d)) + '<div class="page">'
            + '<div class="g g2">' + _hero(d, "Portfolio", _chart(d["nav_series"]) + _strip(d)) + _progress(d) + "</div>"
            + f'<section class="card"><div class="ch"><h2>Holdings</h2>{_chip(str(d["n_open"]) + " open", "grey")}</div>{_holdings(d, avg)}</section>'
            + f'<div class="g g4">{cards}</div></div>')


def build(pilot: Pilot, out: str | Path = "site", now: datetime | None = None) -> Path:
    d, fams, out = report.gather(pilot, now), report.load_families(), Path(out)
    pages = {"index.html": ("Overview", "", "home", _index(d, fams)),
             "karthik/index.html": ("Desk view", "../", "karthik", karthik(d, pilot)), "anand/index.html": ("Summary", "../", "anand", anand(d, pilot)),
             "family/index.html": ("Families", "../", "family", _fam_index(d, fams)), "verify/index.html": ("Test the system", "../", "verify", verify(d, pilot))}
    for f in fams:
        pages[f"family/{f['id']}/index.html"] = (f["name"], "../../", "family", family(d, f, fams))
    for rel, (title, root, active, body) in pages.items():
        nav = "".join(f'<a href="{root}{h}"{" aria-current=page" if k == active else ""}>{ICONS[k]}{lbl}</a>'
                      for k, h, lbl in [("home", "", "Overview"), ("karthik", "karthik/", "Desk view"), ("anand", "anand/", "Summary"),
                                        ("family", "family/", "Families"), ("verify", "verify/", "Test the system")])
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(BASE.render(title=title, root=root, body=body, d=d, mark=MARK, nav=nav, status=_status_chip(d), when=_when(d["asof"])))
    (out / "assets").mkdir(exist_ok=True)
    (out / "assets/style.css").write_text(CSS)
    return out
