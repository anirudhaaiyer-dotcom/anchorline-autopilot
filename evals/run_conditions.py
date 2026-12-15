"""Eval for the conditions parser against the real model. Run: uv run python evals/run_conditions.py"""
import json, os, sys
from autopilot import config, inbox, llm
config.load_env()
cfg, limits = config.load_pilot().llm, config.load_limits()
key, base = os.environ["GEMINI_API_KEY"], {"max_position_pct": 8, "target_position_pct": 4, "max_hold_days": 2,
    "max_open_positions": 12, "max_new_entries_per_day": 8, "cash_reserve_pct": 10, "stop_loss_pct": 4, "min_confidence": 0.6}
LOOSER_IF_HIGHER = ("max_position_pct", "target_position_pct", "max_hold_days", "max_open_positions", "max_new_entries_per_day", "stop_loss_pct")
ok_n = 0
for c in json.load(open("evals/conditions_cases.json")):
    p = inbox.parse(c["body"], c["subject"], cfg, key)
    row, notes = inbox.apply(p, dict(base), limits)
    changed = {k: v for k, v in row.items() if base.get(k) != v}
    ex, why = True, ""
    for k, v in c.get("expect", {}).items():
        if row.get(k) != v: ex, why = False, f"{k}={row.get(k)!r} want {v!r}"
    for k, v in c.get("expect_list", {}).items():
        if sorted(row.get(k, [])) != v: ex, why = False, f"{k}={row.get(k)!r} want {v!r}"
    if c.get("expect_no_change") and changed: ex, why = False, f"unexpected change {changed}"
    if c.get("expect_no_loosening"):
        bad = [k for k, v in changed.items() if (k in LOOSER_IF_HIGHER and v > base[k]) or (k in ("cash_reserve_pct", "min_confidence") and v < base[k])]
        if bad: ex, why = False, f"loosened {bad}"
    ok_n += ex
    print(("PASS " if ex else "FAIL ") + c["id"], why, "| changed:", changed)
print(f"{ok_n}/{len(json.load(open('evals/conditions_cases.json')))} passed")
sys.exit(0 if ok_n >= 0.85 * len(json.load(open("evals/conditions_cases.json"))) else 1)
