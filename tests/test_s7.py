import re
from datetime import datetime, timezone
from pathlib import Path

import pytest
from test_e2e import NOW, go, world  # noqa: F401  (fixtures: fake broker, data, LLM)

from autopilot import config, llm, logs, report, site

ROOT = Path(__file__).resolve().parent.parent
PILOT = config.load_pilot(ROOT / "config/pilot.yaml")
CFG = PILOT.llm
DAY = datetime(2026, 12, 18, 21, 0, tzinfo=timezone.utc)


def golden(world):
    env, b = world
    go(env, "open")
    NOW[0] = datetime(2026, 12, 18, 19, 30, tzinfo=timezone.utc)
    b.price = 52.0
    go(env, "exit")
    NOW[0] = DAY
    go(env, "mark")
    return env, b


@pytest.fixture(autouse=True)
def cwd(monkeypatch, tmp_path):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("AUTOPILOT_DATA_DIR", str(tmp_path / "data"))    # never touch the real data/


# --- number guard ---
DATA = {"nav": 100123.45, "total_ret_pct": 0.12, "n_closed": 3, "win_rate": 67}


@pytest.mark.parametrize("text,ok", [
    ("NAV is $100,123.45, up 0.12% with 3 trades closed.", True),
    ("Win rate 67%, NAV 100123.", True),
    ("Return was 5.5%.", False),
    ("NAV $100,124.45.", False),
    ("Seven trades closed, none open.", True),
])
def test_number_guard(text, ok):
    assert report.number_guard(text, DATA) is ok


def test_summary_uses_llm_only_when_numbers_check_out(world):
    d = {"nav": 100123.45, "total_ret_pct": 0.12, "spy_ret_pct": None, "day_change_pct": 0.0, "n_closed": 3, "n_open": 0,
         "win_rate": 67, "sessions_left": 3, "need": 17}
    good = lambda *a: llm.Result("NAV 100123.45, return 0.12%, 3 trades closed.", "m", 5, 5)  # noqa: E731
    bad = lambda *a: llm.Result("NAV is up 9.9% today.", "m", 5, 5)  # noqa: E731
    assert "0.12%" in report.summary(d, CFG, "k", good) and "9.9" not in report.summary(d, CFG, "k", bad)
    assert report.summary(d, CFG, "k", bad).startswith("NAV $")
    assert report.summary(d, CFG, "", good).startswith("NAV $")          # no key: template
    boom = lambda *a: (_ for _ in ()).throw(RuntimeError("x"))  # noqa: E731
    assert report.summary(d, CFG, "k", boom).startswith("NAV $")


# --- report ---
def test_quiet_day_report_says_why_and_dedupes(world):
    sent = []
    out = report.run_report(PILOT, CFG, "", send=lambda s, t, h: sent.append((s, t, h)), now=DAY)
    subj, text, html = sent[0]
    assert out["status"] == "sent" and subj == "[Anchorline Pilot] 2026-12-18 pre-open report"
    assert "No new positions were opened" in text and "No new entries on Fri 18 Dec" in text and "not investment advice" in text
    assert "<!doctype html>" in html
    assert report.run_report(PILOT, CFG, "", send=lambda *a: sent.append(a), now=DAY)["status"] == "already_sent"
    assert len(sent) == 1


def test_degraded_report_puts_errors_first(world):
    env, b = world
    env.generate = lambda *a: (_ for _ in ()).throw(llm.Unreachable("down"))
    go(env, "open")
    out = report.run_report(PILOT, CFG, "", now=DAY)
    assert "(degraded)" in out["subject"] and out["text"].startswith("ATTENTION:")


def test_report_after_a_trade_has_reason_link_and_trade(world):
    golden(world)
    out = report.run_report(PILOT, CFG, "", now=DAY)
    t = out["text"]
    assert "COMPLETED" in t and "XYZ" in t and "+4.00%" in t and "1 of 20 trades completed" in t
    d = report.gather(PILOT, DAY)
    assert d["n_closed"] == 1 and d["need"] == 19 and d["win_rate"] == 100


def test_report_builds_with_no_broker_and_no_keys(world):
    golden(world)
    assert report.gather(PILOT, DAY)["nav"] > 0          # reads logs only


def test_families_validated(tmp_path):
    p = tmp_path / "f.csv"
    p.write_text("id,name,share_pct\na,A,50\nb,B,40\n")
    with pytest.raises(AssertionError):
        report.load_families(p)
    fams = report.load_families(ROOT / "config/families.csv")
    assert len(fams) == 14 and sum(f["share"] for f in fams) == 100


# --- dashboard ---
def test_site_pages_and_content(world, tmp_path, monkeypatch):
    monkeypatch.setenv("ALPACA_SECRET_KEY", "SECRETVALUE1234567890")
    monkeypatch.setenv("GEMINI_API_KEY", "GEMKEYVALUE1234567890")
    golden(world)
    out = site.build(PILOT, tmp_path / "site", DAY)
    pages = list(out.rglob("*.html"))
    assert len(pages) == 5 + 14   # overview, desk view, summary, families, test page, plus 14 family pages
    k = (out / "karthik/index.html").read_text()
    assert "raised guidance" in k and "raised full-year guidance" in k and "Gate rejections" in k and "Source registry" in k
    a = (out / "anand/index.html").read_text()
    assert "Rule compliance" in a and "No margin used" in a and "1 of 20" in a
    fam = report.load_families()[0]
    f = (out / f"family/{fam['id']}/index.html").read_text()
    d = report.gather(PILOT, DAY)
    assert f"${d['nav'] * fam['share'] / 100:,.2f}" in f and "Fictional family" in f


def test_site_hygiene(world, tmp_path, monkeypatch):
    monkeypatch.setenv("ALPACA_SECRET_KEY", "SECRETVALUE1234567890")
    monkeypatch.setenv("GEMINI_API_KEY", "GEMKEYVALUE1234567890")
    monkeypatch.setenv("REPORT_TO", "desk@corp.test")
    golden(world)
    out = site.build(PILOT, tmp_path / "site", DAY)
    blob = ""
    for p in out.rglob("*"):
        if p.is_file():
            t = p.read_text()
            blob += t
            if p.suffix == ".html":
                assert "<script" not in t.lower() and 'lang="en"' in t and 'id="main"' in t and "not investment advice" in t
                for m in re.finditer(r'<a [^>]*href="https?://[^"]*"[^>]*>', t):
                    assert 'rel="noopener noreferrer"' in m.group(0) and 'target="_blank"' in m.group(0)
    for secret in ("SECRETVALUE1234567890", "GEMKEYVALUE1234567890", "desk@corp.test"):
        assert secret not in blob
    assert not re.search(r"\b(PK|AK)[A-Z0-9]{16,}\b|AIza[0-9A-Za-z_-]{30,}", blob)


def test_site_escapes_untrusted_text(world, tmp_path):
    golden(world)
    logs.log("entries", symbol="EVIL", date="2026-12-16", reason="<script>alert(1)</script>", quote="<img onerror=x>",
             url="javascript:alert(1)", weight=0.5, pct_nav=1.0)
    t = (site.build(PILOT, tmp_path / "s", DAY) / "karthik/index.html").read_text()
    assert "<script>alert" not in t and "&lt;script&gt;" in t and "<img onerror" not in t


def test_summary_flattens_json_mode_output():
    d = {"nav": 100000.0, "total_ret_pct": 0.0, "spy_ret_pct": None, "day_change_pct": 0.0, "n_closed": 0, "n_open": 0,
         "win_rate": None, "sessions_left": 4, "need": 20}
    gen = lambda *a: llm.Result('["NAV 100000.0, total return 0.0 percent.", "0 of 20 trades completed."]', "m", 5, 5)  # noqa: E731
    out = report.summary(d, CFG, "k", gen)
    assert out == "NAV 100000.0, total return 0.0 percent. 0 of 20 trades completed." and "[" not in out


def test_plain_text_report_is_not_html_escaped(world):
    golden(world)
    logs.log("rejections", run_id="r", symbol="A&B", side="buy", codes=["x"])
    t = report.run_report(PILOT, CFG, "", now=DAY)["text"]
    assert "&#" not in t and "&amp;" not in t and "A&B" in t


def test_anand_radar_with_no_judgments_yet(tmp_path):
    a = (site.build(PILOT, tmp_path / "s0", DAY) / "anand/index.html").read_text()
    assert "radar" in a and "Per-stock judgments are recorded from the next run" in a and "0 bought" in a


def test_anand_radar_ranks_and_escapes_judgments(world, tmp_path):
    golden(world)
    logs.log("decisions", run_id="2026-12-16-open", symbol="EVIL", decision="BUY", event_type="earnings", confidence=0.9,
             priced_in_risk="low", reason="<script>alert(1)</script> big beat", sources=["google_news"])
    logs.log("decisions", run_id="2026-12-16-open", symbol="SKP", decision="SKIP", event_type="other", confidence=0.2,
             priced_in_risk="high", reason="old news", sources=["yahoo_finance"])
    logs.log("rejections", run_id="2026-12-16-open", symbol="EVIL", side="buy", codes=["wide_spread"])
    a = (site.build(PILOT, tmp_path / "s2", DAY) / "anand/index.html").read_text()
    assert "The shortlist, hottest first" in a and "Blocked: wide_spread" in a and "Skipped" in a
    assert "<script>alert" not in a and "&lt;script&gt;" in a and "Why not put everything on the hottest idea?" in a
    assert a.index("EVIL") < a.index("SKP")                      # BUY ranks above SKIP


def test_karthik_marks_a_muted_source(world, tmp_path):
    from autopilot.news import trust
    golden(world)
    b = trust.from_prior(0.4)
    for _ in range(4):
        b = trust.update(b, -0.05)
    logs.log("trust", source="google_news", alpha=b.alpha, beta=b.beta)
    k = (site.build(PILOT, tmp_path / "s", DAY) / "karthik/index.html").read_text()
    assert "muted" in k


def test_report_shows_only_last_sessions_rejections_and_never_the_inbox_count(world):
    golden(world)
    logs.log("rejections", run_id="2026-12-15-open", symbol="OLD", side="buy", codes=["wide_spread"])
    logs.log("rejections", run_id="2026-12-16-open", symbol="NEW", side="buy", codes=["low_volume"])
    for i in range(7):
        logs.log("inbox", status="ignored", msg_id=f"m{i}", reason="sender_mismatch")
    _, text, html = report.render(report.gather(PILOT, DAY), "summary")
    assert "NEW: refused by the risk gate (low_volume)" in text and "OLD" not in text and "(2026-12-16)" in text
    assert "unverified senders" not in text and "unverified senders" not in html and "Emails not acted on" not in html


def test_completed_trades_come_from_fills_not_from_the_mark_log(world):
    # 17 Dec: PFE was sold on 16 Dec but the dashboard said "0 of 20 completed" because only `mark` wrote the trades log
    from autopilot import logs, report
    row = dict(symbol="PFE", qty=10.0, order_id="o", run_id="r", reason="r", url="https://x.test/a")
    logs.log("fills", side="buy", price=10.0, date_et="2026-12-15", **row)
    logs.log("fills", side="sell", price=9.0, date_et="2026-12-16", **row)
    d = report.gather(PILOT, DAY)
    assert d["n_closed"] == 1 and d["trades"][0]["symbol"] == "PFE" and d["trades"][0]["pnl_pct"] < 0
