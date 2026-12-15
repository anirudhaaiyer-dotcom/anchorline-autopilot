# Assessment map: contract line -> evidence

Status words are literal: DONE = code and test exist and pass locally; PENDING = needs a live run or an owner step. No Alpaca order id exists yet.

| # | Contract line | Evidence | Status |
|---|---|---|---|
| 1 | Paper account only | `clients.py` (`paper=True`, pinned account); `tests/test_config_clients.py` | DONE (live account check passes in `dry-run`) |
| 2 | Every position from one cited news event with a login-free link | `risk/gate.py` (`url_unverified`, `quote_not_verbatim`, `event_not_in_run`); `tests/test_s4.py`; buy-time `news/urlcheck.py` | DONE locally; link check on real articles PENDING (Google News links are redirects) |
| 3 | Sold within 3 trading days, flat by Fri 18 Dec close | `risk/exits.py`; `tests/test_s4.py::test_golden_flat_by_friday_exit_run`, `tests/test_e2e.py::test_golden_wednesday_entry_flat_by_friday` | DONE locally; live PENDING |
| 4 | Max 10% NAV per stock; no margin; no shorting | `config.py` asserts ceiling; gate `symbol_cap`/`cash`; sells only up to held qty (`oversell`); `tests/test_s4.py` | DONE locally. The paper account itself allows margin/shorting; code never uses it |
| 5 | 20 completed trades target | pace panel and report show completed vs 20 and the need per session | Target likely missed: 8 entries/day cap kept by owner decision (D5) |
| 6 | LLM only judges | `judge.py` schema validation, one retry then fail closed; `tests/test_s3.py`; eval 6/6 | DONE; eval pass bar 85% awaits owner approval |
| 7 | Karthik email changes conditions, nobody else | `inbox.py`; nine spoof cases in `tests/test_inbox.py` | DONE with fixtures; delivery from the real sender PENDING |
| 8 | Report 19:00 IST to Karthik only | `report.py`, `mailer.py` (no `to` argument); `tests/test_s7.py`, `tests/test_inbox.py` | DONE locally; real send PENDING |
| 9 | Three-view public dashboard, 14 families | `site.py`; `tests/test_s7.py` (17 pages, no script, no secrets) | DONE locally; hosting and phone check PENDING |
| 10 | Public repo and dashboard open signed out | `linkcheck.py`; workflow deploys Pages | PENDING (owner creates repo) |
| 11 | Fail closed, HALT, idempotent runs | `runtime.py`, `runner.py`, `orders.py`; `tests/test_e2e.py` | DONE locally |
| 12 | Secrets never public | `logs.py` redaction, `scan.py`, pre-commit hook; `tests/test_s8.py::test_repo_itself_scans_clean` | DONE |

Known gaps: SEC EDGAR is disabled until `SEC_USER_AGENT` is provided, so only AAPL and NVDA have primary-source feeds; SPY comparison needs two daily marks; the main LLM model is often unreachable and falls back.
