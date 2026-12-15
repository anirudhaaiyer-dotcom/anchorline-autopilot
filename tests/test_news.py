from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from autopilot import logs
from autopilot.news import events, items, sources, symbols, trust, urlcheck

UNI = {
    "AAPL": symbols.Co("AAPL", "Apple Inc.", ("Apple",), "Technology"),
    "NVDA": symbols.Co("NVDA", "NVIDIA Corporation", ("NVIDIA", "Nvidia"), "Technology"),
    "MSFT": symbols.Co("MSFT", "Microsoft Corporation", ("Microsoft",), "Technology"),
    "AMD": symbols.Co("AMD", "AMD", ("AMD",), "Technology"),
}
NOW = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOPILOT_DATA_DIR", str(tmp_path / "data"))


def feed(*entries):
    body = "".join(
        f"<item><title>{t}</title><link>{u}</link><description>{d}</description>"
        f"<pubDate>Tue, 15 Dec 2026 13:00:00 GMT</pubDate></item>" for t, u, d in entries)
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'


def src(**kw):
    base = dict(id="t", type="ticker_feed", url="http://x/{symbol}", tier="secondary", trust_prior=0.4)
    return sources.Source(**{**base, **kw})


# symbol mapping
def test_exchange_prefix_maps_symbol():
    assert symbols.match_symbols("Apple (NASDAQ: AAPL) raises guidance", "", UNI) == ["AAPL"]


def test_headline_name_alone_is_not_enough():
    assert symbols.match_symbols("Apple orchard yields fall", "", UNI) == []


def test_ticker_feed_needs_company_name_in_title():
    assert symbols.match_symbols("Apple wins contract", "", UNI, hint="AAPL") == ["AAPL"]
    # wrong-company match: feed for AMD returns a story that never names AMD
    assert symbols.match_symbols("Chipmaker rallies on demand", "", UNI, hint="AMD") == []


def test_owned_feed_is_trusted_without_name():
    assert symbols.match_symbols("iPhone sales jump", "", UNI, hint="AAPL", hint_trusted=True) == ["AAPL"]


def test_index_list_story_is_dropped():
    t = "S&P 500 changes: (NASDAQ: AAPL) (NASDAQ: NVDA) (NASDAQ: MSFT) (NASDAQ: AMD) join list"
    assert symbols.match_symbols(t, "", UNI) == []
    assert symbols.match_symbols("Apple stock in S&P 500 rally", "", UNI, hint="AAPL") == []


# feed parsing, store, dedupe
def test_parse_feed_keeps_only_mapped_items():
    xml = feed(("Apple raises guidance", "http://a/1", "Apple said"), ("Weather today", "http://a/2", "rain"))
    got = sources.parse_feed(src(), xml, 200, UNI, hint="AAPL", now=NOW)
    assert [i.url for i in got] == ["http://a/1"]
    i = got[0]
    assert i.symbols == ["AAPL"] and i.http_status == 200 and i.published_at and len(i.content_hash) == 16


def test_macro_feed_keeps_unmapped(data):
    xml = feed(("Fed holds rates", "http://f/1", "FOMC statement"))
    assert len(sources.parse_feed(src(type="feed", macro=True), xml, 200, UNI, now=NOW)) == 1
    assert sources.parse_feed(src(type="feed"), xml, 200, UNI, now=NOW) == []


def test_store_dedupes_and_survives_rolloff(data):
    a = items.make_item("s", "http://a/1", "Apple raises guidance", "t", None, 200, ["AAPL"], NOW)
    b = items.make_item("s", "http://a/1", "Apple raises guidance", "t", None, 200, ["AAPL"], NOW)
    assert len(items.save_new([a, b])) == 1
    assert items.save_new([a]) == []
    assert [i.id for i in items.recent(24, NOW)] == [a.id]


def test_recent_window(data):
    old = items.make_item("s", "http://a/old", "Old", "t", None, 200, ["AAPL"], NOW - timedelta(hours=30))
    items.save_new([old])
    assert items.recent(24, NOW) == [] and len(items.recent(48, NOW)) == 1


# events
def test_group_events_same_story_two_sources():
    def mk(s, u, t):
        return items.make_item(s, u, t, "", NOW, 200, ["AAPL"], NOW)
    ev = events.group_events([
        mk("google_news", "u1", "Apple raises full-year guidance after strong quarter"),
        mk("yahoo_finance", "u2", "Apple raises full-year guidance after quarter"),
        mk("google_news", "u3", "Apple unveils new retail store design"),
    ])
    assert len(ev) == 2
    assert next(e for e in ev if len(e.item_ids) == 2).sources == ("google_news", "yahoo_finance")


# collect: a failing source never aborts the run
def test_collect_survives_errors(data, monkeypatch):
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)

    class Http:
        def get(self, url):
            if "bad" in url:
                raise RuntimeError("boom")
            if "gone" in url:
                return SimpleNamespace(status_code=404, text="")
            return SimpleNamespace(status_code=200, text=feed(("Apple wins contract", "http://a/9", "x")))
    srcs = [src(id="bad", url="http://bad/{symbol}"), src(id="gone", url="http://gone/{symbol}"),
            src(id="ok", url="http://ok/{symbol}")]
    got = sources.collect(srcs, {"AAPL": UNI["AAPL"]}, Http())
    assert [i.source for i in got] == ["ok"]
    assert {r["source"] for r in logs.read("source_errors")} == {"bad", "gone"}


# URL check
class FakeHttp:
    def __init__(self, status=200, text="", exc=False):
        self.r, self.exc = SimpleNamespace(status_code=status, text=text), exc

    def get(self, url):
        if self.exc:
            raise RuntimeError("down")
        return self.r


def test_urlcheck_page_match():
    assert urlcheck.check_url(FakeHttp(text="<p>Apple reported</p>"), "u", UNI["AAPL"]) == (200, True, "page")


def test_urlcheck_excerpt_fallback_and_miss():
    assert urlcheck.check_url(FakeHttp(text="login"), "u", UNI["AAPL"], "Apple said") == (200, True, "excerpt")
    assert urlcheck.check_url(FakeHttp(text="login"), "u", UNI["AAPL"], "nothing") == (200, False, "")


def test_urlcheck_bad_status_and_error():
    assert urlcheck.check_url(FakeHttp(status=404, text="Apple"), "u", UNI["AAPL"]).ok is False
    assert urlcheck.check_url(FakeHttp(exc=True), "u", UNI["AAPL"]).ok is False


# trust
def test_prior_maps_to_weight_range():
    b = trust.from_prior(0.5)
    assert 0.2 <= trust.weight(b) <= 1.0 and trust.weight(b) == pytest.approx(0.6)
    assert trust.weight(trust.Beta(0, 1e-9)) == pytest.approx(0.2, abs=1e-3)


def test_one_loss_never_zeroes_a_source():
    b = trust.update(trust.from_prior(0.7), -0.05)
    assert 0.2 < trust.weight(b) < trust.weight(trust.from_prior(0.7))


def test_win_needs_hurdle_and_spy():
    b = trust.from_prior(0.5)
    assert trust.update(b, 0.02).alpha == b.alpha + 1
    assert trust.update(b, 0.001).beta == b.beta + 1
    assert trust.update(b, 0.02, spy_return=0.03).beta == b.beta + 1
    assert trust.update(b, 0.02, spy_return=0.01).alpha == b.alpha + 1


def test_repeated_losses_lower_weight_but_floor_holds():
    b = trust.from_prior(0.5)
    ws = []
    for _ in range(50):
        b = trust.update(b, -0.02)
        ws.append(trust.weight(b))
    assert ws == sorted(ws, reverse=True) and ws[-1] >= 0.2
    assert trust.needs_second_source(b)
