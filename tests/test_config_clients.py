import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from pydantic import ValidationError

from autopilot import clients, config

ROOT = Path(__file__).resolve().parent.parent

PILOT = """
account: {start_nav: 100000}
window: {first_day: 2026-12-14, last_day: 2026-12-18, no_entry_day: 2026-12-18}
sizing: {target_position_pct: 4, max_position_pct: 8, trim_above_pct: 9.5, trim_to_pct: 8,
  ceiling_pct: 10, max_open_positions: 12, max_new_entries_per_day: 8, cash_reserve_pct: 10}
exits: {max_hold_days: 3, default_hold_days: 2, stop_loss_pct: 4, review_gain_pct: 6}
risk: {min_price: 5, min_avg_volume: 1000000, news_max_age_hours: 18, chase_pct: 6,
  min_confidence: 0.6, max_per_theme: 2, reentry_cooldown_days: 1, day_drop_stop_pct: 3,
  window_drop_stop_pct: 5, drawdown_liquidate_pct: 10}
report: {time_ist: "19:00", stale_hours: 26}
"""


def _pilot(tmp_path, mutate=None):
    d = yaml.safe_load(PILOT)
    if mutate:
        mutate(d)
    p = tmp_path / "p.yaml"
    p.write_text(yaml.safe_dump(d))
    return config.load_pilot(p)


# hard rule 1
def test_no_paper_false_in_src():
    src = "".join(p.read_text() for p in (ROOT / "src").rglob("*.py"))
    assert not re.search(r"paper\s*=\s*False", src)
    assert re.search(r"paper=True", src)


@pytest.mark.parametrize("number,expected", [
    ("AB123456", "AB123456"),
    ("PA111111", "PA999999"),
    ("PA111111", None),
    ("", "PA111111"),
])
def test_wrong_account_exits(number, expected):
    with pytest.raises(SystemExit):
        clients.assert_paper_account(SimpleNamespace(account_number=number), expected)


def test_pinned_paper_account_passes(capsys):
    clients.assert_paper_account(SimpleNamespace(account_number="PA111111"), "PA111111")
    assert "PA111111" not in capsys.readouterr().out


def test_missing_keys_exit(monkeypatch):
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        clients.trading_client()


def test_safehttp_has_no_post():
    assert not hasattr(clients.SafeHttp(), "post")


def test_inline_config_loads(tmp_path):
    assert _pilot(tmp_path).sizing.max_position_pct == 8


def test_config_rejects_unknown_field_and_ceiling_breach(tmp_path):
    with pytest.raises(ValidationError):
        _pilot(tmp_path, lambda d: d["sizing"].update(bogus=1))
    with pytest.raises(AssertionError):
        _pilot(tmp_path, lambda d: d["sizing"].update(max_position_pct=12, ceiling_pct=12))
    with pytest.raises(AssertionError):
        _pilot(tmp_path, lambda d: d["exits"].update(max_hold_days=4))


def test_shipped_config_within_brief():
    p = config.load_pilot(ROOT / "config/pilot.yaml")
    lim = config.load_limits(ROOT / "config/limits.yaml")
    assert p.sizing.ceiling_pct <= 10 and p.exits.max_hold_days <= 3
    assert lim.numeric["max_position_pct"].max <= 10
    assert lim.numeric["max_hold_days"].max <= 3
    assert lim.numeric["max_new_entries_per_day"].max == p.sizing.max_new_entries_per_day
