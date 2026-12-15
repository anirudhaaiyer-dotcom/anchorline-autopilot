import dataclasses as dc
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from alpaca.trading.enums import OrderSide
from alpaca.trading.requests import MarketOrderRequest

from autopilot import config, logs, orders, reconcile
from autopilot.news.symbols import Co
from autopilot.news.urlcheck import UrlCheck
from autopilot.risk import exits, gate
from autopilot.risk.days import days_between

ROOT = Path(__file__).resolve().parent.parent
PILOT = config.load_pilot(ROOT / "config/pilot.yaml")
NOW = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)   # Wed 10:00 ET
TODAY = date(2026, 12, 16)
RUN = "2026-12-16-open"
UNI = {"XYZ": Co("XYZ", "XYZ Corp", ("XYZ",), "Technology"),
       "ABC": Co("ABC", "ABC Inc", ("ABC",), "Financials"),
       "DEF": Co("DEF", "DEF Inc", ("DEF",), "Energy")}


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOPILOT_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


def make_ctx(**kw):
    base = dict(pilot=PILOT, universe=UNI, now=NOW, today=TODAY, run_id=RUN, nav=100000.0, cash=100000.0,
                assets={s: gate.AssetInfo() for s in UNI},
                quotes={s: gate.MarketQuote(50, 5e6, 0.1) for s in UNI}, run_item_ids={"i1", "i2", "i3"})
    return gate.Ctx(**{**base, **kw})


def make_prop(**kw):
    base = dict(symbol="XYZ", confidence=0.9, weight=0.76, event_type="guidance", reason="raised guidance",
                quote="raised full-year guidance", item_id="i1", url="http://example.test/a",
                item_text="XYZ Corp raised full-year guidance today", published_at=NOW - timedelta(hours=2),
                url_check=UrlCheck(200, True, "page"), price_at_news=50.0, event_key="ev1")
    return gate.Proposal(**{**base, **kw})


def C(**kw):
    return lambda c, p: (vars(c).update(kw) or c, p)


def P(**kw):
    return lambda c, p: (c, dc.replace(p, **kw))


def Q(**kw):
    return C(quotes={"XYZ": gate.MarketQuote(**{**dict(price=50, avg_volume=5e6, spread_pct=0.1), **kw})})


# one pass and one fail test per check, in the brief's order
FAILS = [
    ("not_paper", C(paper=False)),
    ("halt", C(halted=True)),
    ("market_closed", C(market_open=False)),
    ("order_id_used", C(used_order_ids={f"ap-{RUN}-XYZ-buy"})),
    ("not_in_universe", C(universe={})),
    ("not_common_stock", C(assets={"XYZ": gate.AssetInfo(is_etf=True)})),
    ("not_common_stock", C(assets={"XYZ": gate.AssetInfo(asset_class="crypto")})),
    ("not_tradable", C(assets={"XYZ": gate.AssetInfo(tradable=False)})),
    ("not_fractionable", C(assets={"XYZ": gate.AssetInfo(fractionable=False)})),
    ("no_quote", C(quotes={})),
    ("low_price", Q(price=4.9)),
    ("low_volume", Q(avg_volume=5e5)),
    ("wide_spread", Q(spread_pct=3.5)),
    ("trading_halted", Q(halted=True)),
    ("event_not_in_run", C(run_item_ids=set())),
    ("url_unverified", P(url_check=UrlCheck(200, False, ""))),
    ("url_unverified", P(url_check=UrlCheck(404, False, ""))),
    ("quote_not_verbatim", P(quote="guidance was cut sharply")),
    ("quote_not_verbatim", P(quote="")),
    ("stale_news", P(published_at=NOW - timedelta(hours=19))),
    ("stale_news", P(published_at=None)),
    ("chased", P(price_at_news=40.0)),
    ("paused", C(cond=gate.Conditions(paused=True))),
    ("symbol_blocked", C(cond=gate.Conditions(symbol_blocklist=frozenset({"XYZ"})))),
    ("sector_blocked", C(cond=gate.Conditions(sector_blocklist=frozenset({"Technology"})))),
    ("low_confidence", P(confidence=0.5)),
    ("no_entry_day", C(today=date(2026, 12, 18))),
    ("entries_cap", C(entries_today=8)),
    ("open_cap", C(positions={f"S{i}": 1000.0 for i in range(12)})),
    ("theme_concentration", C(event_counts={"ev1": 2})),
    ("theme_concentration", C(sector_counts={"Technology": 2})),
    ("duplicate", C(positions={"XYZ": 1000.0})),
    ("duplicate", C(pending_buys={"XYZ": 1000.0})),
    ("duplicate", C(last_exit={"XYZ": TODAY - timedelta(days=1)})),
    ("circuit_day", C(day_pnl_pct=-3.0)),
    ("circuit_window", C(window_pnl_pct=-5.0)),
    ("circuit_liquidate", C(window_pnl_pct=-10.0)),
]


@pytest.mark.parametrize("code,mut", FAILS, ids=[f"{c}-{i}" for i, (c, _) in enumerate(FAILS)])
def test_gate_rejects(code, mut):
    ctx, p = mut(make_ctx(), make_prop())
    r = gate.evaluate_buy(p, ctx)
    assert isinstance(r, gate.Rejected) and code in r.codes


def test_gate_passes_clean_proposal():
    a = gate.evaluate_buy(make_prop(), make_ctx())
    assert isinstance(a, gate.Approved) and a.side == "buy"
    assert 0 < a.pct_nav <= 8 and a.notional == pytest.approx(100000 * a.pct_nav / 100, abs=0.01)
    assert a.url == "http://example.test/a" and a.reason


def test_gate_boundaries_pass():
    ok = [Q(price=5.0), Q(avg_volume=1e6), Q(spread_pct=3.0), P(published_at=NOW - timedelta(hours=18)),
          P(price_at_news=50 / 1.06), P(confidence=0.6), C(entries_today=7), C(day_pnl_pct=-2.9),
          C(window_pnl_pct=-4.9), C(last_exit={"XYZ": date(2026, 12, 14)}), C(today=date(2026, 12, 17)),
          P(published_at=NOW - timedelta(hours=40), filing=True)]
    for mut in ok:
        ctx, p = mut(make_ctx(), make_prop())
        assert isinstance(gate.evaluate_buy(p, ctx), gate.Approved)


def test_all_failing_codes_reported():
    ctx, p = C(paper=False, halted=True)(make_ctx(), make_prop())
    assert {"not_paper", "halt"} <= set(gate.evaluate_buy(p, ctx).codes)


def test_approved_cannot_be_built_outside_gate():
    with pytest.raises(TypeError):
        gate.Approved("XYZ", "buy", 1000.0, None, 1.0, RUN, "r", "u")


def test_cap_never_exceeds_ceiling_even_if_conditions_loosened():
    ctx = make_ctx(cond=gate.Conditions(max_position_pct=50, target_position_pct=40))
    a = gate.evaluate_buy(make_prop(), ctx)
    assert a.pct_nav <= PILOT.sizing.ceiling_pct == 10


def test_symbol_cap_rejects_when_nothing_left():
    r = gate.evaluate_buy(make_prop(), make_ctx(cond=gate.Conditions(max_position_pct=0.3)))
    assert r.codes == ("symbol_cap",)


def test_cash_shrinks_then_rejects():
    a = gate.evaluate_buy(make_prop(), make_ctx(cash=12000.0))   # 10% reserve leaves $2,000
    assert a.notional == pytest.approx(2000.0, abs=0.01)
    assert gate.evaluate_buy(make_prop(), make_ctx(cash=10100.0)).codes == ("cash",)


def test_concurrent_buys_cannot_both_pass():
    ctx = make_ctx(cash=20000.0)
    got = []
    for sym, key in (("XYZ", "e1"), ("ABC", "e2"), ("DEF", "e3")):
        p = make_prop(symbol=sym, event_key=key)
        r = gate.evaluate_buy(p, ctx)
        got.append(r)
        if isinstance(r, gate.Approved):
            ctx.reserve(p, r)
    assert isinstance(got[0], gate.Approved) and isinstance(got[1], gate.Approved)
    assert got[1].notional < got[0].notional + 1 or got[1].notional <= 4960.01   # shrunk to what is left
    assert isinstance(got[2], gate.Rejected) and got[2].codes == ("cash",)
    assert sum(r.notional for r in got[:2]) <= 20000 - 10000 + 0.01


# sells
def sell(**kw):
    args = dict(symbol="XYZ", qty=10.0, held_qty=10.0, price=50.0, reason="planned_exit", url="http://u", ctx=make_ctx())
    return gate.approve_sell(**{**args, **kw})


def test_sell_passes_and_ignores_halt():
    a = sell(ctx=make_ctx(halted=True))
    assert isinstance(a, gate.Approved) and a.side == "sell" and a.qty == 10.0


@pytest.mark.parametrize("code,kw", [
    ("oversell", dict(qty=10.1)), ("bad_qty", dict(qty=0)), ("no_url", dict(url="")), ("no_reason", dict(reason=" ")),
    ("market_closed", dict(ctx=make_ctx(market_open=False))), ("not_paper", dict(ctx=make_ctx(paper=False))),
    ("order_id_used", dict(ctx=make_ctx(used_order_ids={f"ap-{RUN}-XYZ-sell"}))),
])
def test_sell_rejects(code, kw):
    r = sell(**kw)
    assert isinstance(r, gate.Rejected) and code in r.codes


# orders
class NotFound(Exception):
    status_code = 404


class FakeClient:
    def __init__(self, open=True, remote=(), verify_error=False, submit_error=False, statuses=("filled",)):
        self.open, self.remote, self.verify_error, self.submit_error = open, set(remote), verify_error, submit_error
        self.sent, self.statuses = [], list(statuses)

    def get_clock(self):
        return SimpleNamespace(is_open=self.open)

    def get_order_by_client_id(self, coid):
        if self.verify_error:
            raise RuntimeError("503")
        if coid in self.remote:
            return SimpleNamespace(id="x")
        raise NotFound()

    def submit_order(self, req):
        if self.submit_error:
            raise RuntimeError("boom")
        self.sent.append(req)
        return SimpleNamespace(id="oid1", status=SimpleNamespace(value="accepted"))

    def get_order_by_id(self, oid):
        s = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return SimpleNamespace(id=oid, status=SimpleNamespace(value=s), filled_qty="10", filled_avg_price="50.1")


def buy_approval(**kw):
    return gate.evaluate_buy(make_prop(**kw), make_ctx())


@pytest.mark.parametrize("bad", ["XYZ", {"symbol": "XYZ"}, make_prop(), None, 5])
def test_submit_refuses_anything_but_approved(data, bad):
    c = FakeClient()
    with pytest.raises(TypeError):
        orders.submit(c, bad)
    assert c.sent == []


def test_submit_rejected_object_is_refused(data):
    c = FakeClient()
    with pytest.raises(TypeError):
        orders.submit(c, gate.Rejected("XYZ", ("halt",)))
    assert c.sent == []


def test_buy_builds_notional_order_and_logs_reason_and_url(data):
    c, a = FakeClient(), buy_approval()
    orders.submit(c, a)
    req = c.sent[0]
    assert isinstance(req, MarketOrderRequest) and req.side == OrderSide.BUY
    assert req.notional == a.notional and req.client_order_id == f"ap-{RUN}-XYZ-buy"
    rows = logs.read("orders")
    assert [r["status"] for r in rows] == ["intent", "accepted"]
    assert all(r["reason"] and r["url"] == "http://example.test/a" for r in rows)   # hard rule 9


def test_second_run_submits_nothing_local_log(data):
    c, a = FakeClient(), buy_approval()
    assert orders.submit(c, a) is not None
    assert orders.submit(c, a) is None
    assert len(c.sent) == 1


def test_second_run_submits_nothing_broker_check(data):
    c, a = FakeClient(remote={f"ap-{RUN}-XYZ-buy"}), buy_approval()
    assert orders.submit(c, a) is None and c.sent == []


def test_unverifiable_client_order_id_fails_closed(data):
    c = FakeClient(verify_error=True)
    with pytest.raises(orders.OrderBlocked):
        orders.submit(c, buy_approval())
    assert c.sent == []


def test_market_closed_and_halt_block_buys_but_not_sells(data):
    with pytest.raises(orders.OrderBlocked):
        orders.submit(FakeClient(open=False), buy_approval())
    (data).mkdir(parents=True, exist_ok=True)
    (data / "HALT").write_text("")
    c = FakeClient()
    with pytest.raises(orders.OrderBlocked, match="HALT"):
        orders.submit(c, buy_approval())
    s = sell(ctx=make_ctx(run_id="2026-12-16-exit"))
    orders.submit(c, s)
    req = c.sent[0]
    assert req.side == OrderSide.SELL and req.qty == 10.0 and req.client_order_id.endswith("XYZ-sell")


def test_post_is_never_retried(data):
    c, a = FakeClient(submit_error=True), buy_approval()
    with pytest.raises(RuntimeError):
        orders.submit(c, a)
    assert orders.submit(c, a) is None      # intent row blocks a resend after an unknown outcome
    assert [r["status"] for r in logs.read("orders")] == ["intent", "error"]


def test_poll_fill_logs_fill_when_filled(data):
    c, a = FakeClient(statuses=("new", "partially_filled", "filled")), buy_approval()
    sleeps = []
    assert orders.poll_fill(c, a, SimpleNamespace(id="oid1"), sleep=sleeps.append) == "filled"
    f = logs.read("fills")[0]
    assert f["qty"] == 10 and f["price"] == 50.1 and f["url"] and f["reason"] and len(sleeps) == 2


def test_poll_fill_canceled_logs_no_fill(data):
    c, a = FakeClient(statuses=("canceled",)), buy_approval()
    assert orders.poll_fill(c, a, SimpleNamespace(id="o"), sleep=lambda s: None) == "canceled"
    assert logs.read("fills") == []


# reconcile (open positions only)
def fill(symbol, side, qty, d="2026-12-15", price=50.0):
    logs.log("fills", symbol=symbol, side=side, qty=qty, price=price, date_et=d, url="http://u", reason="r")


def broker(*pos):
    return SimpleNamespace(get_all_positions=lambda: [SimpleNamespace(symbol=s, qty=q, current_price=51.0) for s, q in pos])


def test_reconcile_match_and_closed_ignored(data):
    fill("XYZ", "buy", 10)
    fill("ABC", "buy", 5)
    fill("ABC", "sell", 5)                     # closed: broker holds none, no mismatch
    assert reconcile.reconcile(broker(("XYZ", "10"))) == []


@pytest.mark.parametrize("pos", [[("XYZ", "9")], [], [("XYZ", "10"), ("DEF", "3")]])
def test_reconcile_mismatch(data, pos):
    fill("XYZ", "buy", 10)
    out = reconcile.reconcile(broker(*pos))
    assert out and logs.read("reconcile_mismatch")


def test_held_positions_join(data):
    fill("XYZ", "buy", 10, d="2026-12-15")
    h = reconcile.held_positions(broker(("XYZ", "10")))[0]
    assert h.entry_date == date(2026, 12, 15) and h.qty == 10 and h.price == 51.0 and h.url == "http://u"


# exits
def held(entry, price=50.0, qty=10.0, entry_price=50.0, symbol="XYZ"):
    return exits.Held(symbol, qty, entry, entry_price, price, "http://u")


def ex(h, today, job, **kw):
    return exits.decide_exits([h], 100000.0, today, job, PILOT, **kw)


def test_days_between_counts_trading_days():
    assert days_between(date(2026, 12, 14), date(2026, 12, 14)) == 0
    assert days_between(date(2026, 12, 14), date(2026, 12, 17)) == 3
    assert days_between(date(2026, 12, 18), date(2026, 12, 21)) == 1     # over the weekend


def test_no_exit_on_entry_day_or_midday_before_plan():
    assert ex(held(TODAY), TODAY, "exit") == []
    assert ex(held(date(2026, 12, 14)), TODAY, "midday") == []          # day 2 but planned exits happen at 15:30


def test_planned_exit_at_exit_run_day_two():
    assert ex(held(date(2026, 12, 14)), TODAY, "exit")[0].reason == "planned_exit"


def test_hold_limit_any_job_on_day_three():
    d = ex(held(date(2026, 12, 14)), date(2026, 12, 17), "open")
    assert d[0].reason == "hold_limit" and d[0].qty == 10.0


def test_stop_loss_boundary():
    assert ex(held(TODAY, price=96.0, entry_price=100.0), TODAY, "midday")[0].reason == "stop_loss"
    assert ex(held(TODAY, price=96.1, entry_price=100.0), TODAY, "midday") == []


def test_judge_exit_and_liquidate():
    assert ex(held(TODAY), TODAY, "midday", judge_exits=frozenset({"XYZ"}))[0].reason == "judge_exit"
    assert ex(held(TODAY), TODAY, "open", liquidate=True)[0].reason == "liquidate"


def test_trim_sells_down_to_target():
    h = held(TODAY, qty=200.0, price=50.0, entry_price=50.0)           # $10,000 = 10% of NAV
    d = ex(h, TODAY, "midday")[0]
    assert d.reason == "trim" and (200 - d.qty) * 50 / 100000 * 100 == pytest.approx(8.0, abs=0.01)
    assert ex(held(TODAY, qty=189.0), TODAY, "midday") == []           # 9.45% is under the trigger


@pytest.mark.parametrize("entry", [date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 16), date(2026, 12, 17)])
def test_golden_flat_by_friday_exit_run(entry):
    """Entry Mon..Thu: simulate every job to Friday; position is gone by Friday's exit run, within 3 days."""
    open_ = True
    day = entry
    while open_ and day <= date(2026, 12, 18):
        if day.weekday() < 5:
            for job in ("open", "midday", "exit"):
                d = ex(held(entry), day, job)
                if d:
                    assert days_between(entry, day) <= 3
                    open_ = False
                    break
        day += timedelta(days=1)
    assert not open_, f"entry {entry} not flat by Friday exit run"


def test_golden_friday_entry_is_refused_and_any_leftover_is_flattened():
    ctx, p = C(today=date(2026, 12, 18))(make_ctx(), make_prop())
    assert "no_entry_day" in gate.evaluate_buy(p, ctx).codes
    assert ex(held(date(2026, 12, 18)), date(2026, 12, 18), "exit")[0].reason == "friday_flatten"
    assert ex(held(date(2026, 12, 17)), date(2026, 12, 18), "midday") == []


def test_flatten_after_window_any_job():
    assert ex(held(date(2026, 12, 18)), date(2026, 12, 21), "open")[0].reason == "friday_flatten"
