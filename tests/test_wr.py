from datetime import datetime, timezone
from pathlib import Path

import pytest

from autopilot import check, config, logs, report, review

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def tmpdata(monkeypatch, tmp_path):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("AUTOPILOT_DATA_DIR", str(tmp_path / "data"))


def test_check_is_at_most_10_lines_and_flags_duplicates():
    for _ in range(2):
        logs.log("runs", **{"ts": NOW.isoformat(), "run_id": "2026-12-16-open"})
    logs.log("orders", **{"ts": NOW.isoformat(), "status": "intent", "client_order_id": "ap-x"})
    out = check.lines(NOW, runs=[{"createdAt": "2026-12-16T11:00:00Z", "event": "workflow_dispatch", "conclusion": "success"},
                                 {"createdAt": "2026-12-16T11:10:00Z", "event": "schedule", "conclusion": "failure"}])
    assert len(out) <= 10
    assert "schedule=1" in out[0] and "workflow_dispatch=1" in out[0]
    assert "not green 1" in out[1] and "duplicate rows 1" in out[2] and "repeated client_order_id 0" in out[3]


def test_check_survives_empty_logs_and_gh_down():
    assert len(check.lines(NOW, runs=[])) >= 6


def test_review_has_trades_and_no_invented_numbers(tmp_path):
    pilot = config.load_pilot(ROOT / "config/pilot.yaml")
    logs.log("nav", **{"ts": "2026-12-16T20:00:00+00:00", "nav": 100000.0, "spy": 500.0, "positions": []})
    logs.log("nav", **{"ts": "2026-12-17T20:00:00+00:00", "nav": 98000.0, "spy": 510.0, "positions": []})
    txt = review.build(pilot)
    assert "-2.00%" in txt and "+2.00%" in txt and "Max drawdown on NAV marks: -2.00%" in txt
    assert "Completed trades: 0 of 20" in txt


def test_report_links_to_dashboard_only_when_url_is_set(monkeypatch):
    from autopilot import report
    pilot = config.load_pilot(ROOT / "config/pilot.yaml")
    monkeypatch.delenv("DASHBOARD_URL", raising=False)
    _, text, html = report.render(report.gather(pilot), "ok")
    assert "Full dashboard" not in text and "Open the full dashboard" not in html
    monkeypatch.setenv("DASHBOARD_URL", "https://example.test/pilot/")
    _, text, html = report.render(report.gather(pilot), "ok")
    assert "Full view (positions, reasons, sources): https://example.test/pilot/karthik/" in text and 'href="https://example.test/pilot/karthik/"' in html
    monkeypatch.setenv("REPORT_DASHBOARD_URL", "https://vercel.test/")
    _, text, html = report.render(report.gather(pilot), "ok")
    assert "https://vercel.test/karthik/" in text and 'href="https://vercel.test/karthik/"' in html
    assert "example.test" not in text and "example.test" not in html and "mirror" not in text


def test_number_guard_rejects_a_right_number_with_the_wrong_unit():
    d = {"sessions_left": 4, "need": 17, "n_closed": 0, "n_open": 3, "target": 20}
    assert report.number_guard("4 sessions left, 17 more trades, 0 of 20 trades completed.", d)
    assert not report.number_guard("4 sessions remaining toward the 20-session target.", d)
    assert not report.number_guard("We have 4 trading sessions left toward our target of 20.", d | {"sessions_left": 3})
    slim = {"n_closed": 0, "n_open": 3, "target": 20}   # what the model is actually given: no session or remaining-trade figures
    assert not report.number_guard("We hold 3 open positions, leaving 3 trading sessions left to reach our target of 20.", slim)
    assert report.number_guard("We hold 3 open positions and have completed 0 of 20 trades.", slim)
    assert not report.number_guard("Need 4 trades.", d)


def test_errors_show_only_each_jobs_latest_run_and_never_repeat():
    logs.log("runs", job="linkcheck", run_id="a", status="degraded", errors=["dashboard URL not 200"])
    logs.log("runs", job="linkcheck", run_id="b", status="degraded", errors=["dashboard URL not 200"])
    logs.log("linkcheck", failures=["dashboard URL not 200"])
    assert report.gather(config.load_pilot(ROOT / "config/pilot.yaml"))["errors"] == ["dashboard URL not 200"]
    logs.log("runs", job="linkcheck", run_id="c", status="ok", errors=[])
    logs.log("linkcheck", failures=[])
    assert report.gather(config.load_pilot(ROOT / "config/pilot.yaml"))["errors"] == []

