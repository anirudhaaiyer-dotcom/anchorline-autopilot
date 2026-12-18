import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from autopilot import logs, runtime, trigger

ROOT = Path(__file__).resolve().parent.parent
FAKE_KEY = "PK" + "ABCDEFGHIJKLMNOPQR"  # built at runtime so the repo scan stays clean


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOPILOT_DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"


# hard rule 10
def test_redaction(monkeypatch):
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s3cr3t-value-123")
    monkeypatch.setenv("ALLOWED_SENDER", "boss@example.org")
    blob = str(logs.redact({"a": "x s3cr3t-value-123 y",
                            "b": [FAKE_KEY, "mail boss@example.org"]}))
    assert "s3cr3t-value-123" not in blob
    assert "boss@example.org" not in blob
    assert FAKE_KEY not in blob


def test_log_writes_redacted_jsonl(data, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gem-secret-abcdef")
    logs.log("events", msg="key gem-secret-abcdef")
    assert "gem-secret" not in (data / "events.jsonl").read_text()
    assert logs.read("events")[0]["msg"] == "key [REDACTED]"


def test_repo_has_no_keys_or_sender():
    skip = {".venv", ".git", "data", "__pycache__", ".pytest_cache"}
    sender = os.environ.get("ALLOWED_SENDER", "")
    for p in ROOT.rglob("*"):
        if p.is_dir() or skip & set(p.relative_to(ROOT).parts) or p.name in {".env", "uv.lock"}:
            continue
        try:
            text = p.read_text()
        except UnicodeDecodeError:
            continue
        assert not logs.KEY_SHAPES.search(text), f"key-shaped string in {p}"
        assert not sender or sender not in text, f"allowed sender in {p}"


# hard rule 13
def test_cron_weekday_names_and_cloudflare_cap():
    for c in trigger.github_crons() + trigger.cloudflare_crons():
        assert c in (trigger.INBOX_HOURLY, trigger.INBOX_FAST) or c.endswith(" * * MON-FRI")
        assert "1-5" not in c
    assert len(trigger.cloudflare_crons()) <= 5


def test_cron_times_match_schedule():
    cf = trigger.cloudflare_crons()
    assert "30 13,20,21 * * MON-FRI" in cf
    assert "40 14 * * MON-FRI" in cf
    assert "3 17 * * MON-FRI" in cf
    assert "15 13 * * MON-FRI" in cf
    assert len(set(trigger.github_crons())) == len(trigger.github_crons())


# hard rule 6 plumbing, HALT, market window
def test_run_id_uses_new_york_date():
    when = datetime.fromisoformat("2026-12-16T02:00:00+00:00")  # still the 15th in NY
    assert runtime.run_id("open", when) == "2026-12-15-open"
    with pytest.raises(ValueError):
        runtime.run_id("bogus")


def test_second_run_is_noop(data):
    assert runtime.start_run("2026-12-15-open") is True
    assert runtime.start_run("2026-12-15-open") is False
    assert len(logs.read("runs")) == 1


def test_halt_blocks_orders(data):
    open_client = SimpleNamespace(get_clock=lambda: SimpleNamespace(is_open=True))
    assert runtime.may_place_orders(open_client) == (True, "ok")
    data.mkdir(parents=True, exist_ok=True)
    (data / "HALT").write_text("")
    assert runtime.may_place_orders(open_client) == (False, "HALT")


def test_closed_or_broken_clock_blocks_orders(data):
    closed = SimpleNamespace(get_clock=lambda: SimpleNamespace(is_open=False))
    assert runtime.may_place_orders(closed) == (False, "market_closed")

    def boom():
        raise RuntimeError("down")
    assert runtime.may_place_orders(SimpleNamespace(get_clock=boom)) == (False, "market_closed")
