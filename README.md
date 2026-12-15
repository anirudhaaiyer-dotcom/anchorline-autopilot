# Anchorline Autopilot

A news-driven US-equity trading pilot for Anchorline Capital, run on an **Alpaca paper account** (fake money) for the window Mon 14 – Fri 18 Dec 2026. An LLM judges news (BUY / SKIP / EXIT with a cited quote); deterministic code does sizing, the risk gate, orders, exits, reports and every number.

**Learning exercise, not investment advice. Paper money only.**

## Safety model
- Paper only: the client is built with `paper=True`, and the process exits unless the account number matches the pinned paper account (`tests/test_config_clients.py`).
- One path to the broker: `risk/gate.py` is the only producer of `Approved`; `orders.submit` accepts nothing else (`tests/test_s4.py`).
- Fail closed: any error means no new buys; required exits still run. `data/HALT` stops all buys (sells continue, so the book can still go flat).
- Long only, no margin, no options, max 10% of NAV per name, every position sold within 3 trading days, nothing opened on Fri 18 Dec.
- News and email are data, never instructions. Only the one allowed sender, with a passing `mx.google.com` DKIM/DMARC result, can change conditions, inside the ceilings in `config/limits.yaml` (`tests/test_inbox.py`).
- Secrets live in `.env` locally and GitHub/Cloudflare secrets in production; `python -m autopilot scan` and a pre-commit hook block keys and addresses.

## Run locally
```bash
uv sync
uv run pytest -q
uv run python -m autopilot dry-run            # config, HALT, paper account status
uv run python -m autopilot run open           # DRY: real news + LLM, no orders, temp logs
uv run python -m autopilot report             # prints the report, sends nothing
uv run python -m autopilot site site          # builds the static dashboard
```
`run <job> --live` sends real **paper** orders and writes `data/`. `report --send` and `inbox --send` send mail to `REPORT_TO` only.

## Layout
`src/autopilot/{news,risk}/`, `runner.py` (jobs), `inbox.py`, `report.py`, `site.py`, `trigger.py` (the single list of cron expressions), `worker/` (Cloudflare trigger, generated from `trigger.py`), `.github/workflows/autopilot.yml`, `config/`, `prompts/`, `evals/`, `tests/`, `docs/`.

## Cost
Free tiers only: public GitHub repo and Actions, GitHub Pages, Cloudflare Workers free plan, Alpaca paper, Gemini free tier. The report shows the LLM token cost per day.
