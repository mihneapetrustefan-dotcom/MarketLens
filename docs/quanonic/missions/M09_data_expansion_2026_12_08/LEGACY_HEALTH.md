# M09 A10 — Legacy pipeline health (D13, report only)

**No code changed for this report** (D13). It covers the legacy daily pipeline (`run_daily.py`, run by
`daily.yml`). The research pipeline (`pipeline.yml`) is out of scope.

## Evidence

- **Run logs (VERIFIED, read-only `gh run view --log`).** The 10 most recent completed `daily.yml` runs, all
  scheduled and all `success`, from 2026-12-05 02:52 UTC to 2026-12-08 07:05 UTC. Run ids: 47470065014,
  47569934562, 47578597032, 47597484572, 47702174761, 47712594475, 47735922870, 47974277162, 47993034276,
  48007640700. The logs were saved outside the repository (`_m09_helpers\legacy_logs\`) and only counts were taken
  from them.
- **Code reading (VERIFIED).** `run_daily.py`, `src/rss_collector.py`, `src/sources.py`, `src/market_data.py`,
  `src/backtest_engine.py`, `src/recommendation_log.py`, `src/ticker_registry.py`.
- **No database was opened.** Anything that would need the production database is marked NOT VERIFIED.

## 1. Failing RSS sources

`src/sources.py` configures 13 RSS sources. Each run collected 233 to 237 articles from them.

| Source | Runs with a failure | Logged reason (same in every run) |
|---|---|---|
| Yahoo Finance | 10 / 10 | XML parse error: `mismatched tag` (line 53 of the response) |
| CoinDesk | 10 / 10 | XML parse error: `not well-formed (invalid token)` (line 2 of the response) |
| The other 11 sources | 0 / 10 | none |

The collector logs the failure and moves on, so the run still succeeds. Those two sources contribute no articles.
Cause NOT VERIFIED: both responses fail as XML, which fits a page that is not the feed (for example a consent or
block page).

## 2. yfinance symbols that never resolve

yfinance is called in two places, and they fail differently.

**a) Dashboard price history (`MarketData.get_price_history_batch`).** It goes through
`normalize_ticker_for_yfinance`: crypto gets `-USD`, and `bvb` is skipped. Four symbols fail in **10 / 10** runs
(`82/86` to `88/92` series fetched). The snapshots succeed in every run (`n/n`).

| Symbol queried | Registry category | Note (NOT VERIFIED) |
|---|---|---|
| `BRK.B` | stocks | Yahoo's own spelling may differ (dash rather than dot) |
| `COIN-USD` | crypto | which instrument the registry means by `COIN` is not checked |
| `MATIC-USD` | crypto | the token may be listed under another symbol now |
| `UNI-USD` | crypto | the pair may be listed under another symbol |

**b) The old recommendation backtest (`BacktestEngine.fetch_price_history`).** It queries the stored ticker **as
is**, with no `normalize_ticker_for_yfinance` (VERIFIED: `src/backtest_engine.py` calls `yf.Ticker(ticker)` directly).
yfinance logs "possibly delisted" for these symbols:

| Group | Symbols seen in the 10 runs | Why it cannot resolve |
|---|---|---|
| Crypto without `-USD` (registry `crypto`) | AAVE, ADA, AVAX, BNB, DOGE, INJ, MATIC, OP, SOL, UNI, XLM, XMR | the bare symbol is not the crypto pair (the reason `normalize_ticker_for_yfinance` exists) |
| BVB tickers (registry `bvb`) | AQ, BRD, BVB, FP, H2O, SFG, SNG, SNP, TGN, TLV | no exchange suffix; the normaliser would skip them |
| Stocks | BRK.B (6 / 10 runs), BMWYY (7 / 10), WBD (6 / 10) | BRK.B as above; BMWYY and WBD NOT VERIFIED (the requested window may hold no bars) |

A symbol appears only in runs whose due rows include it, so these counts vary by run.

## 3. The old recommendation backtest checks 0 recommendations

- `run_daily.py` printed `Backtest: 0 recommendation(s) checked, hit rate None` in **10 / 10** runs (VERIFIED).
- In 8 of the 10 runs the engine had rows due for a check: 39, 39, 103, 130, 159, 252, 295 and 420. That is
  **1,437 rows, and 0 were checked** (VERIFIED, `backtest_engine` log line `Backtest: 0/N recommendations checked`).
- **Every due row is consumed with no outcome** (VERIFIED by code reading). `run_daily.py`
  (`_persist_backtest_results`) calls `RecommendationLog.mark_checked(id, was_correct)` for **every** result, skipped
  ones included. A skipped row gets `checked_at` and `was_correct = NULL` (documented in `mark_checked`), and
  `load_actionable_due_for_check` only returns rows with `checked_at IS NULL`. So these rows are never retried. NOT
  VERIFIED how many rows of the legacy `recommendations` table are in that state (it would need the database).
- **Why stock rows are skipped too:** NOT VERIFIED. The per-row `skipped_reason` is not logged. Two causes are
  possible from the code: (i) the holding period used by the due query differs from the one used by
  `check_recommendation`, which then skips the row as "not fully elapsed"; (ii) no trading day on or after the exit
  date falls inside the fetched window (the fetch ends 4 days after the exit date), which gives "Could not find
  matching trading days". Telling them apart needs the `skipped_reason` values, from a disposable copy of the
  database or from a run that logs them.

## 4. Missing optional keys

| Variable | Runs reporting "not set" | Effect |
|---|---|---|
| `FINNHUB_API_KEY` | 10 / 10 | the Finnhub collector skips cleanly: no error and no articles from it |
| `ALPHA_VANTAGE_API_KEY` | 10 / 10 | the Alpha Vantage collector skips cleanly: no error and no articles from it |

Only the variable names come from the logs. No secret value was read or listed.

## 5. Also seen in the same logs (outside the four items)

- **The legacy alert e-mail is rejected by the mail server.** 7 of the 10 runs log `Failed to send alert email:
  authentication rejected by the server (535)`. The other 3 log no send attempt; why is NOT VERIFIED. No SMTP value
  was read. NOT VERIFIED whether `notify_workflow_failure.py`, which uses the same SMTP settings, is affected as well.

## Owner decisions (listed, not taken)

| # | Topic | Options |
|---|---|---|
| L1 | Yahoo Finance and CoinDesk feeds | leave them; replace the URLs; or remove the two sources |
| L2 | yfinance symbols in the price history | correct the registry spellings or mappings; or drop the 4 symbols from the dashboard history |
| L3 | yfinance symbols in the backtest | pass the stored ticker through `normalize_ticker_for_yfinance` (crypto `-USD`, `bvb` skipped) |
| L4 | Backtest rows consumed with no outcome | stop marking skipped rows as checked; or log `skipped_reason` first to find the cause. Either changes what the legacy track record means, so per the methodology rules it would be a new version, and the rows already consumed stay as they are |
| L5 | `FINNHUB_API_KEY`, `ALPHA_VANTAGE_API_KEY` | leave unset (current state) or add the secrets |
| L6 | SMTP rejection (535) | check the mail account and app password in the repository secrets (owner only) |

D13 keeps the legacy pipeline report-only in M09. None of these is changed here.
