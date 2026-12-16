"""Local end-to-end: the real runner, gate, orders, exits and logs against a fake broker, fake data
and a fake LLM. No network, no keys. Money never moves."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from autopilot import config, llm, logs, orders, runner, runtime
from autopilot.news import items
from autopilot.news.symbols import Co
from autopilot.risk import gate

ROOT = Path(__file__).resolve().parent.parent
PILOT = config.load_pilot(ROOT / "config/pilot.yaml")
UNI = {"XYZ": Co("XYZ", "XYZ Corp", ("XYZ",), "Technology")}
WED = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)       # 10:00 ET
NOW = [WED]
QUOTE = "raised full-year guidance"


class FakeBroker:
    def __init__(self, open_=True):
        self.open, self.pos, self.price, self.cash, self.sent, self.fills = open_, {}, 50.0, 100000.0, [], {}

    def get_clock(self):
        return SimpleNamespace(is_open=self.open)

    def get_account(self):
        eq = self.cash + sum(q * self.price for q in self.pos.values())
        return SimpleNamespace(equity=str(eq), cash=str(self.cash), last_equity="100000")

    def get_all_positions(self):
        return [SimpleNamespace(symbol=s, qty=str(q), current_price=str(self.price), market_value=str(q * self.price))
                for s, q in self.pos.items() if q > 1e-9]

    def get_orders(self, req=None):
        return []

    def get_order_by_client_id(self, coid):
        if any(r.client_order_id == coid for r in self.sent):
            return SimpleNamespace(id="x")
        raise type("NF", (Exception,), {"status_code": 404})()

    def submit_order(self, req):
        self.sent.append(req)
        side = getattr(req.side, "value", req.side)
        qty = float(req.notional) / self.price if req.notional else float(req.qty)
        self.pos[req.symbol] = self.pos.get(req.symbol, 0) + (qty if side == "buy" else -qty)
        self.cash += (-1 if side == "buy" else 1) * qty * self.price
        oid = f"o{len(self.sent)}"
        self.fills[oid] = qty
        return SimpleNamespace(id=oid, status=SimpleNamespace(value="accepted"))

    def get_order_by_id(self, oid):
        return SimpleNamespace(id=oid, status=SimpleNamespace(value="filled"), filled_qty=str(self.fills[oid]),
                               filled_avg_price=str(self.price))


class FakeData:
    def __init__(self, broker):
        self.b = broker

    def quote(self, sym):
        return gate.MarketQuote(self.b.price, 5e6, 0.1)

    def asset(self, sym):
        return gate.AssetInfo()

    def price_at(self, sym, when):
        return 50.0


class FakeHttp:
    def get(self, url):
        return SimpleNamespace(status_code=200, text=f"<html>XYZ Corp {QUOTE} today</html>")


def fake_llm(decision="BUY", boom=False):
    def gen(system, user, model, cfg, key):
        if boom:
            raise llm.Unreachable("down")
        sec_items = [ln for ln in user.splitlines() if ln.strip().startswith("[")]
        iid = json.loads(json.dumps(runner_state["item_id"]))
        out = {"decisions": [{"symbol": "XYZ", "decision": decision, "event_type": "guidance", "confidence": 0.9,
                              "reason": "raised guidance", "item_ids": [iid], "quote": QUOTE,
                              "priced_in_risk": "low"}], "injection_suspected_ids": []}
        return llm.Result(json.dumps(out), model, 700, 90)
    return gen


runner_state = {}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOPILOT_DATA_DIR", str(tmp_path / "data"))
    NOW[0] = WED

    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW[0].astimezone(tz) if tz else NOW[0]

    monkeypatch.setattr(orders, "datetime", FakeDT)
    it = items.make_item("google_news", "http://example.test/xyz", "XYZ Corp raised full-year guidance",
                         f"XYZ Corp {QUOTE} after strong demand", WED - timedelta(hours=2), 200, ["XYZ"], now=WED)
    runner_state["item_id"] = it.id
    monkeypatch.setattr(runner.news_sources, "collect", lambda *a, **k: [it])
    b = FakeBroker()
    env = runner.Env(pilot=PILOT, universe=UNI, sources=[SimpleNamespace(id="google_news", trust_prior=0.4)],
                     client=b, data=FakeData(b), http=FakeHttp(), generate=fake_llm(), key="k",
                     now=lambda: NOW[0], sleep=lambda s: None)
    return env, b


def go(env, job):
    return runner.run_job(job, env)


def test_open_buys_with_reason_and_url_logged(world):
    env, b = world
    s = go(env, "open")
    assert s["status"] == "ok" and len(s["buys"]) == 1 and len(b.sent) == 1
    o = b.sent[0]
    assert o.symbol == "XYZ" and o.client_order_id == "ap-2026-12-16-open-XYZ-buy"
    assert 0 < float(o.notional) <= 8000                              # 8% of NAV ceiling
    rows = [r for r in logs.read("orders") if r["status"] != "intent"]
    assert rows[0]["url"] == "http://example.test/xyz" and rows[0]["reason"]
    assert logs.read("fills")[0]["url"] and logs.read("entries")[0]["symbol"] == "XYZ"
    assert logs.read("run_summary")[-1]["run_id"] == "2026-12-16-open"


def test_rerun_same_job_submits_nothing(world):
    env, b = world
    go(env, "open")
    assert go(env, "open")["status"] == "already_ran" and len(b.sent) == 1


def test_halt_blocks_buys(world):
    env, b = world
    logs.data_dir().mkdir(parents=True, exist_ok=True)
    (logs.data_dir() / "HALT").write_text("")
    s = go(env, "open")
    assert b.sent == [] and s["buys"] == []


def test_market_closed_does_nothing(world):
    env, b = world
    b.open = False
    assert go(env, "open")["status"] == "skipped" and b.sent == []


@pytest.mark.parametrize("boom", [True])
def test_llm_down_fails_closed_no_buys(world, boom):
    env, b = world
    env.generate = fake_llm(boom=True)
    s = go(env, "open")
    assert b.sent == [] and s["status"] == "degraded"


def test_judge_skip_means_no_trade(world):
    env, b = world
    env.generate = fake_llm("SKIP")
    s = go(env, "open")
    assert b.sent == [] and s["status"] == "ok"


def test_unverified_link_blocks_buy(world):
    env, b = world
    env.http = SimpleNamespace(get=lambda url: SimpleNamespace(status_code=404, text=""))
    s = go(env, "open")
    assert b.sent == [] and "url_unverified" in logs.read("rejections")[-1]["codes"]


def test_reconcile_mismatch_blocks_buys(world):
    env, b = world
    b.pos["XYZ"] = 5.0                                                # broker holds shares our log never saw
    s = go(env, "open")
    assert s["buys"] == [] and "reconcile_mismatch" in s["errors"]
    assert [o for o in b.sent if getattr(o.side, "value", o.side) == "buy"] == []


def test_golden_wednesday_entry_flat_by_friday(world):
    env, b = world
    go(env, "open")                                                   # Wed buy
    assert b.pos["XYZ"] > 0
    NOW[0] = datetime(2026, 12, 17, 19, 30, tzinfo=timezone.utc)      # Thu 14:30 ET exit run: day 1, keep
    b.price = 51.0
    go(env, "exit")
    assert b.pos["XYZ"] > 0
    NOW[0] = datetime(2026, 12, 18, 19, 30, tzinfo=timezone.utc)      # Fri exit run: flatten
    b.price = 52.0
    s = go(env, "exit")
    assert b.pos.get("XYZ", 0) < 1e-6 and s["sells"][0]["reason"] == "friday_flatten"
    NOW[0] = datetime(2026, 12, 18, 21, 0, tzinfo=timezone.utc)
    go(env, "mark")
    t = logs.read("trades")
    assert len(t) == 1 and t[0]["days_held"] == 2 and t[0]["pnl_pct"] == pytest.approx(4.0, abs=0.01)
    assert logs.read("trust")[-1]["source"] == "google_news"
    assert logs.read("nav")


def test_no_new_buys_friday(world):
    env, b = world
    NOW[0] = datetime(2026, 12, 18, 14, 10, tzinfo=timezone.utc)
    go(env, "open")
    assert [o for o in b.sent if getattr(o.side, "value", o.side) == "buy"] == []


def test_no_margin_or_shorting_possible(world):
    env, b = world
    go(env, "open")
    assert all(float(getattr(o, "qty", 0) or 0) >= 0 for o in b.sent)
    assert sum(o.notional and float(o.notional) or 0 for o in b.sent) < 100000 * 0.9   # reserve kept


def test_order_job_logs_nav_snapshot_with_open_position(world):
    env, b = world
    go(env, "open")
    last = logs.read("nav")[-1]
    assert [p["symbol"] for p in last["positions"]] == ["XYZ"] and last["nav"] > 0


def test_every_judge_decision_is_logged_for_the_radar(world):
    env, b = world
    env.generate = fake_llm("SKIP")
    go(env, "open")
    rows = logs.read("decisions")
    assert rows and rows[0]["symbol"] == "XYZ" and rows[0]["decision"] == "SKIP" and rows[0]["sources"] == ["google_news"]


def test_a_source_that_keeps_misleading_is_muted_not_judged(world):
    from autopilot.news import trust
    env, b = world
    bad = trust.from_prior(0.4)
    for _ in range(4):
        bad = trust.update(bad, -0.05)
    logs.log("trust", source="google_news", alpha=bad.alpha, beta=bad.beta)
    s = go(env, "open")
    assert b.sent == [] and logs.read("decisions") == []
    assert logs.read("source_status")[-1]["restricted"] == ["google_news"] and s["status"] == "ok"


def test_restricted_needs_enough_outcomes_and_low_trust():
    from autopilot.news import trust
    b = trust.from_prior(0.4)
    assert not trust.restricted(b, 0.4)
    for _ in range(2):
        b = trust.update(b, -0.05)
    assert not trust.restricted(b, 0.4)          # only 2 outcomes
    b = trust.update(b, -0.05)
    assert trust.restricted(b, 0.4)               # 3 losses: mean 1.6/7 = 0.23
    for _ in range(4):
        b = trust.update(b, 0.05)
    assert not trust.restricted(b, 0.4)           # recovers once it leads to wins again


def _item(source, url, title):
    return items.make_item(source, url, title, "text", WED, 200, ["XYZ"], now=WED)


def test_allowlist_decides_by_real_publisher():
    from autopilot.news import publishers as P
    pub = P.load(Path(__file__).resolve().parents[1] / "config/publishers.yaml")
    ok = lambda i: P.allowed(i, pub, {"apple_ir"})  # noqa: E731
    g = lambda t: _item("google_news", "https://news.google.com/rss/articles/abc", t)  # noqa: E731
    assert ok(g("Oracle beats estimates - Reuters")) and ok(g("Oracle beats - The Wall Street Journal"))
    assert ok(g("Oracle beats - Barron's")) and ok(g("x - Yahoo Finance"))
    assert not ok(g("Oracle beats - GuruFocus")) and not ok(g("Oracle beats - TIKR.com")) and not ok(g("no suffix at all"))
    assert not ok(g("Reuters said so - Seeking Alpha"))                       # only the publisher suffix counts
    y = lambda u: _item("yahoo_finance", u, "t")  # noqa: E731
    assert ok(y("https://finance.yahoo.com/news/a")) and ok(y("https://uk.finance.yahoo.com/news/a"))
    assert ok(y("https://www.cnbc.com/2026/12/16/a.html")) and not ok(y("https://www.tikr.com/blog/a"))
    assert not ok(y("https://evilfinance.yahoo.com.attacker.test/a")) and not ok(y("https://notreuters.com/a"))
    assert ok(_item("apple_ir", "https://www.apple.com/newsroom/x", "Apple news"))   # trusted tier skips the check


def test_runner_drops_unlisted_publishers_and_logs_it(world):
    from autopilot.news import publishers as P
    env, b = world
    env.publishers = P.load(Path(__file__).resolve().parents[1] / "config/publishers.yaml")
    go(env, "open")                      # the fixture item has an example.test link: not on the list
    assert b.sent == [] and logs.read("decisions") == []
    r = logs.read("publisher_filter")[-1]
    assert r["kept"] == 0 and r["dropped"] == 1 and "example.test" in r["top_dropped"]
