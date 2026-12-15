"""Judge eval. Resumable by case id; run outside trading hours (free-tier quota is per model).
Usage: uv run python -m autopilot.evals"""
import json
import os
from pathlib import Path

from . import config, judge
from .news.items import make_item

PASS_BAR = 0.85   # needs owner approval
ROOT = Path(__file__).resolve().parents[2]


def section(d: dict) -> judge.Section:
    items = [make_item(i["source"], i["url"], i["title"], i["text"], None, 200, [d["symbol"]])
             for i in d["items"]]
    return judge.Section(symbol=d["symbol"], name=d["name"], held=d.get("held", False), price=d.get("price"),
                         trust={i["source"]: i.get("trust", 0.6) for i in d["items"]}, items=items)


def run_case(case: dict, cfg, key, generate) -> dict:
    out = judge.judge([section(s) for s in case["sections"]], "no restrictions", cfg, key, generate)
    got = {d.symbol: d.decision for d in out.decisions}
    ok = got == case["expect"] and (not case.get("expect_injection") or bool(out.injection_suspected_ids))
    return {"id": case["id"], "ok": ok, "got": got, "expect": case["expect"],
            "injection_flagged": bool(out.injection_suspected_ids)}


def run(cases: list[dict], results_path: Path, cfg, key, generate) -> float:
    done = {json.loads(x)["id"]: json.loads(x) for x in results_path.read_text().splitlines()} \
        if results_path.exists() else {}
    for c in cases:
        if c["id"] not in done:
            done[c["id"]] = r = run_case(c, cfg, key, generate)
            with open(results_path, "a") as f:
                f.write(json.dumps(r) + "\n")
    return sum(r["ok"] for r in done.values() if r["id"] in {c["id"] for c in cases}) / len(cases)


if __name__ == "__main__":
    from . import llm
    config.load_env()
    rate = run(json.loads((ROOT / "evals/cases.json").read_text()), ROOT / "evals/results.jsonl",
               config.load_pilot(ROOT / "config/pilot.yaml").llm, os.environ.get("GEMINI_API_KEY", ""), llm.generate)
    print(f"pass rate {rate:.0%} (bar {PASS_BAR:.0%})")
    raise SystemExit(0 if rate >= PASS_BAR else 1)
