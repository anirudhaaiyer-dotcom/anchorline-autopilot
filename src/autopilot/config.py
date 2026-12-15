import os
from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Account(_M):
    start_nav: float


class Window(_M):
    first_day: date
    last_day: date
    no_entry_day: date


class Sizing(_M):
    target_position_pct: float
    max_position_pct: float
    trim_above_pct: float
    trim_to_pct: float
    ceiling_pct: float
    max_open_positions: int
    max_new_entries_per_day: int
    cash_reserve_pct: float


class Exits(_M):
    max_hold_days: int
    default_hold_days: int
    stop_loss_pct: float
    review_gain_pct: float


class Risk(_M):
    min_price: float
    min_avg_volume: int
    news_max_age_hours: float
    chase_pct: float
    min_confidence: float
    max_per_theme: int
    reentry_cooldown_days: int
    day_drop_stop_pct: float
    window_drop_stop_pct: float
    drawdown_liquidate_pct: float


class Report(_M):
    time_ist: str
    stale_hours: int


class Llm(_M):
    """Model names come from config, never from memory. Empty = not configured yet."""
    propose_model: str = ""
    conditions_model: str = ""
    summary_model: str = ""
    fallback_model: str = ""
    attempts: int = 4
    waits: tuple[float, ...] = (5, 20, 60)
    timeout_s: float = 60
    job_budget_s: float = 900
    price_in_per_m: float = 0.0
    price_out_per_m: float = 0.0


class Pilot(_M):
    account: Account
    window: Window
    sizing: Sizing
    exits: Exits
    risk: Risk
    report: Report
    llm: Llm = Llm()


class Range(_M):
    min: float
    max: float


class Limits(_M):
    numeric: dict[str, Range]
    other: list[str]


def _yaml(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text())


def load_pilot(path: str | Path = "config/pilot.yaml") -> Pilot:
    p = Pilot(**_yaml(path))
    s = p.sizing
    assert s.max_position_pct <= s.ceiling_pct <= 10, "position ceiling above brief limit"
    assert p.exits.max_hold_days <= 3, "hold limit above brief limit"
    return p


def load_limits(path: str | Path = "config/limits.yaml") -> Limits:
    return Limits(**_yaml(path))


def load_env(path: str | Path = ".env") -> None:
    """Minimal .env reader; real environment wins."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))
