# Go-live checklist (owner steps and gates)

Nothing here is done until ticked with evidence. Items marked OWNER need the owner's hands or an explicit yes.

## Before any deploy (local first)
- [x] `uv run pytest -q` green (local, fake broker, fake LLM)
- [x] `python -m autopilot run open` dry run against live news and the real LLM (no orders)
- [ ] OWNER: decide propose model order (`gemini-3.5-flash-lite` main, `gemini-3.5-flash` fallback) because the current main model is often unreachable
- [ ] OWNER: yes to the live paper smoke test (`run open --live`), then confirm: second run submits nothing, account flat afterwards

## Accounts and secrets (OWNER)
- [ ] GitHub repo created, **public**; Pages source set to "GitHub Actions"
- [ ] Repo secrets: ALPACA_API_KEY, ALPACA_SECRET_KEY, ALPACA_ACCOUNT_NUMBER, GEMINI_API_KEY, BOT_GMAIL_ADDRESS, BOT_GMAIL_APP_PASSWORD, REPORT_TO, ALLOWED_SENDER, SEC_USER_AGENT; repo variable DASHBOARD_URL
- [ ] Cloudflare: `wrangler secret put GH_TOKEN` (fine-grained token, Actions: write on this repo only), var GITHUB_REPO, `wrangler deploy` from `worker/` (needs an explicit yes)
- [ ] First workflow run by hand (`workflow_dispatch`, job `linkcheck`), then confirm the dashboard URL opens signed out
- [ ] Real email test: from the allowed sender, subject and body change one condition; acknowledgement arrives at REPORT_TO only
- [ ] Rotate the Alpaca and Gemini keys after the window (screenshots from key creation exist in the local session folder)

## Gates that must show evidence
- [ ] A real paper order id for a buy and a sell; fills in `data/fills.jsonl`
- [ ] Report email received at 19:00 IST on a quiet day
- [ ] Three dashboard views open signed out on a phone
- [ ] Friday 18 Dec exit run leaves the account flat
