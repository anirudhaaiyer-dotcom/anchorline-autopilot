# Anchorline Autopilot: DESIGN.md (K0, 2026-12-15)

Status: K0 read-only check. No application code. Owner approval needed before S1.

## 1. Verified now (live probe, 2026-12-15 ~18:30 IST, generic UA)
| Source | Result | Verdict |
|---|---|---|
| Google News RSS per ticker `news.google.com/rss/search?q=AAPL+stock+when:1d` | 200, 90 KB | usable (secondary; links are redirects, URL check must follow them) |
| Yahoo Finance RSS `feeds.finance.yahoo.com/rss/2.0/headline?s=AAPL` | 200, 13 KB | usable (secondary) |
| Fed press releases `federalreserve.gov/feeds/press_all.xml` | 200 | usable (macro only, never a BUY alone) |
| Apple Newsroom `apple.com/newsroom/rss-feed.rss` | 200 | usable (IR example, primary) |
| NVIDIA IR `investor.nvidia.com/rss/pressrelease.aspx` | 200 | usable (IR example, primary) |
| BLS `bls.gov/feed/bls_latest.rss` | 403 | drop or find another URL |
| Treasury `home.treasury.gov/news/press-releases/rss` | 404 | drop or find another URL |
| SEC EDGAR current-filings atom | 403 without declared User-Agent | NOT tested properly: needs `SEC_USER_AGENT` from owner (I will not invent one) |
| Alpaca news `data.alpaca.markets/v1beta1/news` | 401 | needs key; free-plan access NOT verified |
| Alpaca clock `paper-api.alpaca.markets/v2/clock` | 401 | needs key |
| Finnhub company-news | 401 | needs free key (owner signup); free limits NOT verified |

## 2. From docs search (third-party where marked)
- Alpaca: free "Basic" market data = IEX only, no latest-15-minute historical queries, ~200 req/min (aggregator source, unverified scope). Paper account is free. News API free limits: not found.
- Gemini: limits are per project, daily reset midnight Pacific; exact per-model free RPD only visible in AI Studio; third-party tables conflict (20 to 1,500 RPD). Owner holds approved paid key, so quota risk is lower, but must read the limit in AI Studio at K0 and pick model names from config.
- Cloudflare cron: day-of-week 1=Sunday (docs). Free plan: 5 cron triggers per account; 10 ms CPU per invocation; 100k req/day; UTC only. Our need: about 5 jobs x 1 expression each, fits but is at the cap, so merge into few expressions or count the inbox job carefully.
- GitHub Actions: schedule is best-effort, can run minutes late, worst at top of the hour; UTC only. Dispatch delays happened (20 Jan 2026 incident). Free minutes for public repos: not confirmed in this search, check billing page. Our 14:40/17:00/20:30/21:30 slots are all clear of :00 except 17:00; move to 17:03.
- SEC: 10 req/s cap, declared User-Agent required. Current-events feed details not confirmed.

## 3. Conflicts with the brief or arithmetic (brief wins)
C1. Window already live. Open run today (Tue 15 Dec) is 20:10 IST; nothing is built. Mon and Tue are probably lost.
C2. 20 completed trades: with no Friday entries and Mon/Tue lost, only Wed and Thu entries remain. 20 needs about 10 per day; `max_new_entries_per_day` = 8, so the ceiling is 16. Owner decides: accept a miss on rule 6, or raise the cap (needs the gate and limits.yaml). Not auto-tuned.
C3. 12 open positions x 8% hard max = 96% of NAV vs 10% cash reserve. At the 4% target it is 48%, fine. Gate enforces cash reserve first.
C4. Two entry days also compress the 3-day exit: Thu entries still exit by Fri close; Wed entries by Fri.
C5. Mr Anand's "everything into the hottest" breaks rule 5; rules win, report says so in one line.
C6. Quiet-day vs 20-trade pressure: pace never lowers the evidence bar (decided in prompt).

## 4. Draft universe (needs approval)
Large-cap, liquid, price >= $5, avg volume >= 1M, common stock, no ETFs. Draft: about 60 to 100 S&P 100 names plus a few mid-caps with active IR RSS. Will be built from a public index list in S2 and filtered with Alpaca asset flags (tradable, fractionable) once keys exist. Not fixed yet.

## 5. Mailbox risk (hard rule 12)
If the bot Gmail is a shared or personal inbox, we read only UNSEEN mail FROM the allowed sender and never mark or touch anything else. Risk: a human opening Karthik's mail first marks it seen, and the bot misses it. Mitigation: dedicated bot account (recommended); else also search SEEN mail from that sender in the last 24 h and dedupe by Message-ID. Owner to confirm which.

## 6. Pre-mortem (ten ways to score zero), mitigation, status
1. Dead link: verify URL 200 plus content match at buy time; daily link check. [ ]
2. Bad key or non-paper account: pinned account number, startup assert. [ ]
3. Missed cron: Worker primary, GitHub backup +10 min, run_id idempotency, catch-up run while market open. [ ]
4. Provider outage: 4 attempts, fallback model, fail closed, exits still go. [ ]
5. Model answers SKIP on everything: eval on recent real news before go-live; documented fallback (newest verified item for the most material symbol, full gate). [ ]
6. Secret leak: redaction, repo and built-site scan test, secrets only in GitHub/Cloudflare secrets. [ ]
7. Stale dashboard: rebuild after every job, STALE banner at 26 h. [ ]
8. Bounced email: send only to REPORT_TO, log SMTP result, degraded report path. [ ]
9. Window-rule breach (3-day, Friday flat, 10%): gate plus golden tests per entry day. [ ]
10. Mailbox confusion: see section 5. [ ]

## 7. Needed from owner (never paste keys in chat; put in `.env` and GitHub secrets)
1. Alpaca PAPER key pair and account number in `.env`.
2. LLM provider and key (expected Gemini paid key), plus the per-model limits shown in AI Studio.
3. Bot Gmail address and app password; `REPORT_TO`; allowed sender address in env `ALLOWED_SENDER`; second same-domain test address for the inbox test.
4. GitHub repo name (public) and Pages on.
5. Cloudflare account (free).
6. `SEC_USER_AGENT` string you choose.
7. Optional: free Finnhub key.
8. Decisions: C2 (20-trade target vs 8/day cap), mailbox (section 5), universe draft.

## 8. Decisions
D1. Brief wins on any conflict. D2. Secondary sources (Google News, Yahoo) can only support a BUY with a second independent source or a primary source. D3. Alpaca news and Finnhub stay in sources.yaml only after a keyed test. D4. Dropped for now: BLS, Treasury (no working free feed found).

## 9. Not verified in K0
EDGAR feed (needs UA), Alpaca news and latency, Alpaca paper-order behaviour, Gemini quota and latency under load, Finnhub, GitHub free-minute quota for public repos, Cloudflare to workflow_dispatch call. Each becomes a check in S1 or S5 once keys exist.

## Decisions and status added during the build
- D5 (2026-12-15, owner): K0 approved. `max_new_entries_per_day` stays 8; the 20-trade target may be missed and the report states the shortfall.
- D6: HALT blocks buys only. Sells continue so the book can still reach flat by Friday (brief rule: everything sold by Friday's close).
- D7: Stops are checked at each run, not as broker-side orders (Alpaca does not support brackets on fractional orders). Window of exposure between runs is accepted.
- D8: Public logs hold masked sender addresses only (`a***@domain`); the report to REPORT_TO shows the same mask.
- D9: GitHub schedule is the backup trigger, 10 minutes after Cloudflare; `trigger.py` is the single source and `worker/` files are generated from it (tested).
- S8 status: workflow, Worker, wrangler config, link check and scan are built and tested locally. NOT deployed. NOT run live. Open: propose-model order, eval bar approval, live smoke test, accounts and secrets (docs/GOLIVE.md).

## Fix log (window)
- 2026-12-15 18:50Z, S6 eval found: the conditions prompt names no field list, so the model invented field names and every email would have been a silent no-op. Fix: `inbox._fields_note()` appends the field names from `limits.yaml` to the system prompt in code (prompt file stays verbatim). Also: list values sent as a JSON string or "A, B" are now accepted; the report_time_ist note no longer claims the schedule moved (it is fixed at 19:00 IST). Eval: `evals/conditions_cases.json`, 12 cases against `gemini-3.1-flash-lite`, 12/12 (first run 5/12 before the fix, 11/12 after the field list). Run: `uv run python evals/run_conditions.py`.
- 2026-12-15, S5 check: 3 live paper buys (ORCL, PFE, TSLA) match Alpaca order history exactly (ids, qty, price); no broker order missing from our log; rerun of `open` submitted nothing. Account is not flat yet: positions are held to the Thursday and Friday exits.
- 2026-12-15T18:51Z, S7 phone check found: the public pages showed NAV $100,000.00 and "Open 0" while the account held 3 positions, because NAV and open positions are read only from the `nav` log, which only the `mark` job wrote and `mark` had not run. Fix: `runner.snapshot_nav` now also runs at the end of every order job (open, midday, exit), guarded so a failure only marks the run degraded. Phone view (375 px): no sideways overflow, smallest text 12 px; tables scroll inside their own box.
- 2026-12-15 ~19:30Z, found: 13 of 14 public commits carried the owner's school email in author/committer (global git config). Fix: repo-local noreply identity, history rewritten and force-pushed. Not fixed: GitHub still serves the old SHAs; owner chose to leave it.
- 2026-12-16 04:10Z, found: `worker/wrangler.toml` had no `GITHUB_REPO`, so every dispatch would have called `repos/undefined/...`. Fix: `trigger.worker_files()` sets it and `workers_dev = false` (commit 3c1bf40). Cron schedules also needed a workers.dev subdomain on the account; registered a neutral one, then redeployed with 5 crons.
- 2026-12-16 04:20Z, added the W daily check (`python -m autopilot check`) and the R generator (`python -m autopilot review`), commit fcc8bf6. Read-only; no trading behaviour changed.
- 2026-12-17 ~16:30Z, found from a GitHub failure alert: the 16 Dec 17:03Z midday run bought BAC (order `ap-2026-12-16-midday-BAC-buy`, filled 17:07Z) but its scan step failed with "data/items.jsonl: email address" (a news article quoted an address in the cache-only news text), so the data commit was skipped and the BAC rows were lost. Effect: broker held BAC, our ledger did not, so every later trading job logged `reconcile_mismatch`, placed no buys (the 16 Dec 20:30Z exit and the 17 Dec 14:40Z open both degraded) and would never have exited BAC. Fix 1: `scan.py` skips the email rule for `items.jsonl`, which is never committed or published (secret and key-shape rules still apply to it); test added. Fix 2: BAC order, fill and entry rows rebuilt from the Alpaca order (id, qty, price, times) with `recovered: true`; the reason and quote were re-read from the cited article, not the original judge output, which is lost. Reconcile now matches. Not built: automatic recovery of a lost ledger row from broker history.
- 2026-12-18 ~16:30Z, found from a test email: Karthik's "5% limit per stock" email (arrived ~12:10Z) was applied at 13:07Z, a 57-minute lag, and the system confirmed it with one bare line ("max_position_pct: set to 5.") that did not say it was received. Changes: (1) the confirmation to REPORT_TO is now a formal letter built in code, subject "Re: <his subject>", stating receipt, the new conditions and the time in effect; (2) the Cloudflare Worker polls the inbox every 15 minutes (7, 22, 37, 52 past) instead of hourly, and the GitHub backup stays hourly; (3) so the faster poll cannot exhaust Vercel Hobby's 100 deployments a day, a poll republishes the dashboard only when an email was applied or needed no change, every other job still publishes; (4) the data commit retries 5 times and fails loudly instead of silently after 3, and `.gitattributes` merges the append-only data logs with the union driver so two jobs pushing at once cannot conflict. One-off: the 5% change was also confirmed by hand at 16:04Z with an email to the squad address. Not built: a start date for a condition (the 5% limit named Monday 21 Dec and was applied immediately) and trimming of holdings already above a new cap.

## Pre-mortem status, 2026-12-16 04:25Z (evidence only; [x] = observed working, [~] = partly, [ ] = not shown)
1. Dead link [~]: buy-time check and daily linkcheck exist; the 3 live trade links return 200 signed out. PFE link is a Google News redirect, content match not opened by hand.
2. Bad key or non-paper account [x]: dry-run read the pinned paper account; tests cover a non-paper account exiting.
3. Missed cron [ ]: Worker deployed with 5 crons and GH_TOKEN set, but no Worker dispatch observed yet. GitHub's own schedule has not fired once since it was armed (~7 h).
4. Provider outage [x]: `gemini-3.5-flash` ran out 4 attempts live and the fallback answered, in the eval and in a dry run.
5. All-SKIP model [~]: eval 6/6 on fixtures and live cases; the documented fallback is NOT built, by design pending owner decision.
6. Secret leak [~]: key audit clean in files, history and logs; scan runs in the workflow. Not clean: owner email in old commit headers (see fix log) and partial keys in session screenshots on this machine.
7. Stale dashboard [ ]: NAV snapshot fix is pushed but no cloud run has rebuilt the site since.
8. Bounced email [ ]: no bot mailbox or REPORT_TO secrets exist; send path never run.
9. Window-rule breach [~]: gate and golden tests pass for every entry day; no live exit has run yet. Positions opened 15 Dec are day 1 on 16 Dec.
10. Mailbox confusion [ ]: unresolved, no mailbox chosen.
