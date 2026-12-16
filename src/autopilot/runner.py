"""Job runner: ties news, judge, gate, orders and exits together. Any failure fails closed:
no new buys, required exits still go, everything logged."""
import time
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Callable

from alpaca.trading.enums import QueryOrderStatus
from alpaca.trading.requests import GetOrdersRequest

from . import judge, llm, logs, orders, reconcile, runtime, scoring, trades
from .config import Pilot
from .news import events, items, publishers, trust, urlcheck
from .news import sources as news_sources
from .news.symbols import Co
from .risk import exits, gate

K_SYMBOLS = 12          # symbols per judge call: keeps the prompt and the model wait bounded
ITEMS_PER_SYMBOL = 3
TRADING_JOBS = ("open", "midday", "exit")


@dataclass
class Env:
    pilot: Pilot
    universe: dict[str, Co]
    sources: list
    client: object
    data: object
    http: object
    generate: Callable = llm.generate
    key: str = ""
    limits: object = None
    publishers: dict | None = None         # allowlist from config/publishers.yaml; None = no filter (tests)
    mail_send: Callable | None = None      # (subject, text, html=None); None = log only
    mail_source: Callable | None = None    # IMAP fetch stand-in for tests
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    sleep: Callable = time.sleep


def _norm(s: str) -> str:
    return " ".join(s.split())


def trust_state(sources) -> dict[str, trust.Beta]:
    st = {s.id: trust.from_prior(s.trust_prior) for s in sources}
    for r in logs.read("trust"):
        st[r["source"]] = trust.Beta(r["alpha"], r["beta"])
    return st


def conditions() -> gate.Conditions:
    """Latest conditions row (written by the inbox job, already clamped to limits.yaml)."""
    rows = logs.read("conditions")
    if not rows:
        return gate.Conditions()
    r = rows[-1]
    keep = {k: r[k] for k in ("min_confidence", "max_position_pct", "target_position_pct", "max_open_positions",
                              "max_new_entries_per_day", "cash_reserve_pct") if r.get(k) is not None}
    return gate.Conditions(paused=bool(r.get("paused")), symbol_blocklist=frozenset(r.get("symbol_blocklist") or []),
                           sector_blocklist=frozenset(r.get("sector_blocklist") or []), **keep)


def effective_pilot(pilot: Pilot) -> Pilot:
    """Hold limit and stop loss can be tightened by email (already clamped to limits.yaml)."""
    r = logs.read("conditions")[-1] if logs.read("conditions") else {}
    up = {k: r[k] for k in ("max_hold_days", "stop_loss_pct") if r.get(k) is not None}
    return pilot.model_copy(update={"exits": pilot.exits.model_copy(update=up)}) if up else pilot


def build_ctx(env: Env, rid: str) -> gate.Ctx:
    now = env.now()
    today = now.astimezone(runtime.ET).date()
    acct, pos = env.client.get_account(), env.client.get_all_positions()
    nav, cash = float(acct.equity), float(acct.cash)
    pending = {}
    for o in env.client.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN)):
        if str(getattr(o.side, "value", o.side)) == "buy":
            pending[o.symbol] = pending.get(o.symbol, 0) + float(o.notional or 0)
    held = {p.symbol for p in pos}
    ents = logs.read("entries")
    ctx = gate.Ctx(
        pilot=env.pilot, universe=env.universe, now=now, today=today, run_id=rid, nav=nav, cash=cash,
        cond=conditions(), paper=True, halted=runtime.halted(), market_open=runtime.market_open(env.client),
        positions={p.symbol: float(p.market_value) for p in pos}, pending_buys=pending,
        used_order_ids={r["client_order_id"] for r in logs.read("orders")},
        entries_today=sum(1 for e in ents if e["date"] == today.isoformat()),
        day_pnl_pct=(nav / float(acct.last_equity) - 1) * 100,
        window_pnl_pct=(nav / env.pilot.account.start_nav - 1) * 100)
    for f in logs.read("fills"):
        if f["side"] == "sell":
            ctx.last_exit[f["symbol"]] = datetime.fromisoformat(f["date_et"]).date()
    for e in ents:
        if e["symbol"] in held:
            ctx.event_counts[e["event_key"]] = ctx.event_counts.get(e["event_key"], 0) + 1
            sec = env.universe[e["symbol"]].sector if e["symbol"] in env.universe else ""
            ctx.sector_counts[sec] = ctx.sector_counts.get(sec, 0) + 1
    return ctx


def judge_news(env: Env, ctx: gate.Ctx, held: set[str], st) -> tuple | None:
    """Fetch, store, pick unjudged fresh items, one judge call. None = nothing new to judge."""
    items.save_new(news_sources.collect(env.sources, env.universe, env.http))
    judged = {i for r in logs.read("judged") for i in r["ids"]}
    maxh = timedelta(hours=env.pilot.risk.news_max_age_hours)
    prior = {x.id: x.trust_prior for x in env.sources}
    muted = {k for k, v in st.items() if trust.restricted(v, prior.get(k, 0.5))}
    if muted:
        logs.log("source_status", run_id=ctx.run_id, restricted=sorted(muted))
    fresh = [i for i in items.recent(48, ctx.now) if i.symbols and i.id not in judged and i.symbols[0] in env.universe and i.source not in muted
             and ((i.published_at and ctx.now - i.published_at <= maxh) or i.source == "sec_edgar")]
    if env.publishers is not None:
        trusted = {x.id for x in env.sources if getattr(x, "tier", "") in publishers.TRUSTED_TIERS}
        kept = [i for i in fresh if publishers.allowed(i, env.publishers, trusted)]
        drop = Counter(publishers.publisher(i) or "?" for i in fresh if i not in kept)
        logs.log("publisher_filter", run_id=ctx.run_id, kept=len(kept), dropped=len(fresh) - len(kept),
                 top_dropped=dict(drop.most_common(8)))
        fresh = kept
    w = lambda i: trust.weight(st.get(i.source, trust.from_prior(0.5)))  # noqa: E731
    bysym: dict[str, list] = {}
    for i in sorted(fresh, key=lambda i: i.published_at or i.fetched_at, reverse=True):
        for s in i.symbols:
            if s in env.universe and len(bysym.setdefault(s, [])) < ITEMS_PER_SYMBOL:
                bysym[s].append(i)
    ranked = sorted(bysym, key=lambda s: (s not in held, -max(w(i) for i in bysym[s])))[:K_SYMBOLS]
    if not ranked:
        return None
    secs = []
    for s in ranked:
        q = env.data.quote(s)
        secs.append(judge.Section(symbol=s, name=env.universe[s].name, sector=env.universe[s].sector,
                                  held=s in held, price=q.price if q else None,
                                  trust={i.source: round(w(i), 2) for i in bysym[s]}, items=bysym[s]))
    notes = (logs.read("conditions")[-1].get("desk_notes") if logs.read("conditions") else "") or ""
    out = judge.judge(secs, f"Desk notes from the portfolio manager: {notes}" if notes else "no restrictions",
                      env.pilot.llm, env.key, env.generate)
    logs.log("judged", ids=[i.id for sec in secs for i in sec.items], symbols=ranked,
             injection=out.injection_suspected_ids)
    srcs = {sec.symbol: sorted({i.source for i in sec.items}) for sec in secs}
    for x in out.decisions:
        logs.log("decisions", run_id=ctx.run_id, symbol=x.symbol, decision=x.decision, event_type=x.event_type,
                 confidence=x.confidence, priced_in_risk=x.priced_in_risk, reason=x.reason, sources=srcs.get(x.symbol, []))
    return out, secs


def place_exits(env: Env, ctx: gate.Ctx, job: str, judge_exits: frozenset, s: dict) -> None:
    held = reconcile.held_positions(env.client)
    liquidate = ctx.window_pnl_pct <= -env.pilot.risk.drawdown_liquidate_pct
    for d in exits.decide_exits(held, ctx.nav, ctx.today, job, env.pilot, judge_exits, liquidate):
        h = next(x for x in held if x.symbol == d.symbol)
        a = gate.approve_sell(d.symbol, d.qty, h.qty, h.price, d.reason, h.url, ctx)
        if isinstance(a, gate.Rejected):
            logs.log("rejections", run_id=ctx.run_id, symbol=d.symbol, side="sell", codes=list(a.codes))
            continue
        o = orders.submit(env.client, a)
        if o is not None:
            orders.poll_fill(env.client, a, o, sleep=env.sleep)
            s["sells"].append({"symbol": d.symbol, "qty": d.qty, "reason": d.reason})
    if liquidate:
        (logs.data_dir() / "HALT").write_text("drawdown limit reached; all positions sold\n")
        s["errors"].append("drawdown_halt")


def place_buys(env: Env, ctx: gate.Ctx, out, secs, st, s: dict) -> None:
    all_items = [i for sec in secs for i in sec.items]
    ekey = {}
    for ev in events.group_events(all_items):
        for iid in ev.item_ids:
            ekey.setdefault(iid, ev.item_ids[0])
    ctx.run_item_ids = {i.id for i in all_items}
    by = {sec.symbol: sec for sec in secs}
    props = []
    for d in (x for x in out.decisions if x.decision == "BUY"):
        its = [i for i in by[d.symbol].items if i.id in d.item_ids]
        it = next((i for i in its if _norm(d.quote) in _norm(i.title + " " + i.raw_text)), its[0])
        q = env.data.quote(d.symbol)
        ctx.quotes[d.symbol], a_info = q, env.data.asset(d.symbol)
        if q is None or a_info is None:
            logs.log("rejections", run_id=ctx.run_id, symbol=d.symbol, side="buy", codes=["no_market_data"])
            continue
        ctx.assets[d.symbol] = a_info
        at_news = env.data.price_at(d.symbol, it.published_at)
        if at_news is None:      # cannot test the chase rule: fail closed
            logs.log("rejections", run_id=ctx.run_id, symbol=d.symbol, side="buy", codes=["no_price_at_news"])
            continue
        w = scoring.eff_trust([trust.weight(st.get(i.source, trust.from_prior(0.5))) for i in its])
        props.append(gate.Proposal(
            d.symbol, d.confidence, w, d.event_type, d.reason, d.quote, it.id, it.url, it.title + "\n" + it.raw_text,
            it.published_at, urlcheck.check_url(env.http, it.url, env.universe[d.symbol], it.excerpt),
            at_news, ekey.get(it.id, it.id), it.source == "sec_edgar"))
    cands = {c.symbol: p for c in scoring.rank([scoring.Cand(p.symbol, p.confidence, p.weight) for p in props])
             for p in props if p.symbol == c.symbol}
    for p in cands.values():
        a = gate.evaluate_buy(p, ctx)
        if isinstance(a, gate.Rejected):
            logs.log("rejections", run_id=ctx.run_id, symbol=p.symbol, side="buy", codes=list(a.codes))
            s["rejections"].append({"symbol": p.symbol, "codes": list(a.codes)})
            continue
        ctx.reserve(p, a)
        o = orders.submit(env.client, a)
        if o is not None:
            orders.poll_fill(env.client, a, o, sleep=env.sleep)
            logs.log("entries", symbol=p.symbol, item_id=p.item_id, event_key=p.event_key,
                     date=ctx.today.isoformat(), weight=round(p.weight, 3), confidence=p.confidence,
                     quote=p.quote, reason=p.reason, url=p.url, pct_nav=a.pct_nav, sources=sorted({i.source for i in by[p.symbol].items if i.id in
                                                                [x for x in out.decisions if x.symbol == p.symbol][0].item_ids}))
            s["buys"].append({"symbol": p.symbol, "pct_nav": a.pct_nav, "url": p.url})


def settle_open_orders(env: Env, s: dict) -> None:
    """Poll orders we sent that have no fill row yet (exit job)."""
    filled = {f["order_id"] for f in logs.read("fills")}
    for r in logs.read("orders"):
        if r.get("order_id") and r["order_id"] not in filled and r["status"] != "filled":
            ns = type("A", (), {k: r[k] for k in ("symbol", "side", "run_id", "reason", "url")})
            orders.poll_fill(env.client, ns, type("O", (), {"id": r["order_id"]}), attempts=1, sleep=env.sleep)


def snapshot_nav(env: Env) -> None:
    """The dashboard and report read NAV and open positions only from this log."""
    acct, pos = env.client.get_account(), env.client.get_all_positions()
    spy = env.data.quote("SPY")
    logs.log("nav", nav=float(acct.equity), cash=float(acct.cash), spy=spy.price if spy else None,
             positions=[{"symbol": p.symbol, "qty": float(p.qty), "value": float(p.market_value)} for p in pos])


def mark(env: Env, s: dict) -> None:
    snapshot_nav(env)
    done = {(t["symbol"], t["entry_date"]) for t in logs.read("trades")}
    ents = logs.read("entries")
    st = trust_state(env.sources)
    for t in trades.closed_trades():
        if (t["symbol"], t["entry_date"]) in done:
            continue
        logs.log("trades", **t)
        e = [x for x in ents if x["symbol"] == t["symbol"] and x["date"] <= t["entry_date"]]
        for src in (e[-1]["sources"] if e else []):
            b = trust.update(st[src], t["pnl_pct"] / 100)     # SPY comparison not wired yet (allowed: "where available")
            st[src] = b
            logs.log("trust", source=src, alpha=b.alpha, beta=b.beta)
        s["trades_closed"] = s.get("trades_closed", 0) + 1
    tok = [r for r in logs.read("llm_calls") if r["ts"][:10] == env.now().date().isoformat()]
    p = env.pilot.llm
    logs.log("cost", date=env.now().date().isoformat(), tokens_in=sum(r["tokens_in"] for r in tok),
             tokens_out=sum(r["tokens_out"] for r in tok),
             usd=sum(r["tokens_in"] * p.price_in_per_m + r["tokens_out"] * p.price_out_per_m for r in tok) / 1e6)


def run_job(job: str, env: Env) -> dict:
    rid = runtime.run_id(job, env.now())
    env = replace(env, pilot=effective_pilot(env.pilot))
    s = {"run_id": rid, "job": job, "status": "ok", "errors": [], "buys": [], "sells": [], "rejections": [], "note": ""}
    if job != "inbox" and not runtime.start_run(rid):
        return {**s, "status": "already_ran"}

    def step(name, fn):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            s["errors"].append(f"{name}: {type(e).__name__}")
            logs.log("errors", run_id=rid, step=name, error=type(e).__name__, detail=str(e)[:200])

    if job == "inbox":     # hourly: idempotent by Message-ID, not by run_id
        from . import inbox, mailer
        send = env.mail_send
        out = step("inbox", lambda: inbox.run_inbox(env.pilot.llm, env.limits, env.key, env.generate,
                                                    (lambda subj, text: send(subj, text)) if send else None, env.mail_source))
        s["note"] = str(out or "")
    elif job == "report":
        from . import report
        out = step("report", lambda: report.run_report(env.pilot, env.pilot.llm, env.key, env.generate, env.mail_send, env.now()))
        s["note"] = (out or {}).get("status", "")
    elif job == "linkcheck":
        from . import linkcheck
        s["errors"] += step("linkcheck", lambda: linkcheck.run(env.http)) or []
    elif job == "mark":
        step("mark", lambda: mark(env, s))
    elif job in TRADING_JOBS:
        ctx = step("context", lambda: build_ctx(env, rid))
        if ctx is None:
            s["status"] = "degraded"
        elif not ctx.market_open:
            s.update(status="skipped", note="market closed")
        else:
            mism = step("reconcile", lambda: reconcile.reconcile(env.client))
            if mism:
                s["errors"].append("reconcile_mismatch")
            held = {h.symbol for h in (step("held", lambda: reconcile.held_positions(env.client)) or [])}
            st = trust_state(env.sources)
            res = None
            if job != "exit" and not s["errors"] and not ctx.halted:
                res = step("judge", lambda: judge_news(env, ctx, held, st))
            judge_exits = frozenset(d.symbol for d in res[0].decisions if d.decision == "EXIT") if res else frozenset()
            step("exits", lambda: place_exits(env, ctx, job, judge_exits, s))
            if job == "exit":
                step("settle", lambda: settle_open_orders(env, s))
            if res and not s["errors"] and not ctx.halted:
                step("buys", lambda: place_buys(env, ctx, res[0], res[1], st, s))
            if not s["buys"] and not s["errors"]:
                s["note"] = "no trade" + ("" if res else ": no new news to judge")
            step("nav", lambda: snapshot_nav(env))      # keep the public pages current after any order job
    else:
        s.update(status="skipped", note=f"job {job} not implemented yet")
    if s["errors"]:
        s["status"] = "degraded"
    logs.log("run_summary", **s)
    return s
