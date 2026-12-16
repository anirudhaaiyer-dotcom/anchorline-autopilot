from datetime import datetime, timezone
from pathlib import Path

import pytest

from autopilot import check, config, logs, review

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
    assert "Full dashboard: https://example.test/pilot/karthik/" in text and 'href="https://example.test/pilot/karthik/"' in html
