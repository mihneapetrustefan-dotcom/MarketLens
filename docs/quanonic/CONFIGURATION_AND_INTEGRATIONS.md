# Configuration and integrations

> Canonical catalogue of environment variables, repository variables and integrations.
> **Names only — never values.** Consumers were located by searching the source for each name
> (2026-11-17). Classes: **ordinary** (development configuration), **secret** (credential),
> **identifier** (personal/account data — treat as sensitive), **DANGEROUS** (execution permission —
> never set), **brake** (can only restrict).

## 1. Ordinary development configuration versus dangerous execution permissions

| Category | Variables | Rule |
|---|---|---|
| Ordinary | provider keys (optional locally), SMTP settings, IBKR connection settings, adaptive flags (all off), cost-governor prices | set only what a task needs, by hand, in your user environment |
| **DANGEROUS** | `MARKETLENS_ALLOW_REAL_ORDERS`, `IBKR_PAPER_ORDERING_ENABLED`, `IBKR_ENVIRONMENT=live` | **never set** — not in development, not in CI, not in a migration |
| Brake | `MARKETLENS_TRADING_MODE` | may only restrict the stored trading mode |

## 2. Market-data and financial-data providers

| Variable | Purpose | Required? | Consumer | Secret | Safe configuration | Risk |
|---|---|---|---|---|---|---|
| `POLYGON_API_KEY` | Polygon.io candles | required for price-cache stage 4; optional locally | `src/impact/polygon_connector.py`, `scripts/cache_price_candles.py` | yes | GitHub secret; local user env var | paid/limited quota; network access |
| `FINNHUB_API_KEY` | Finnhub company news | optional (collector no-ops) | `src/finnhub_news_collector.py` | yes | GitHub secret | quota |
| `ALPHA_VANTAGE_API_KEY` | Alpha Vantage `NEWS_SENTIMENT` | optional | `src/alpha_vantage_news_collector.py` | yes | GitHub secret | quota |
| `FRED_API_KEY` | FRED macro indicators | optional | `src/fred_connector.py` | yes | GitHub secret | quota |

## 3. Email (SMTP)

| Variable | Purpose | Required? | Consumer | Secret | Risk |
|---|---|---|---|---|---|
| `SMTP_HOST`, `SMTP_PORT` | mail server | optional | `src/email_notifier.py`, `test_email_setup.py` | no (configuration) | — |
| `SMTP_USERNAME` | mail account | optional | same | identifier | personal data |
| `SMTP_PASSWORD` | mail credential | optional | same | **yes** | credential leak |
| `ALERT_EMAIL_TO` | alert recipient | optional | same | identifier | personal data |

## 4. GitHub Actions

| Name | Kind | Purpose | Consumer |
|---|---|---|---|
| `GITHUB_TOKEN` | automatic secret | release download/upload, ledger push, dashboard commit | workflows, `scripts/db_publication.py` |
| `GITHUB_REPOSITORY` | set by Actions | repository for release operations | `scripts/db_publication.py` |
| `GITHUB_RUN_ID`, `GITHUB_RUN_ATTEMPT`, `GITHUB_WORKFLOW` | set by Actions | recorded in publication ledger entries | `src/pipeline/db_publication.py` |
| `GITHUB_SHA` | set by Actions | recorded in pipeline run ledger | `src/pipeline/run_ledger.py` |
| `QUANT_PIT_PATH` | **repository variable** (`vars.`) | enables opt-in steps 6b/8b/11b when `enabled` | `.github/workflows/pipeline.yml` — **OWNER DECISION; not set** |

## 5. Broker configuration (IBKR) — `src/execution/adapters/ibkr/config.py`

| Variable | Purpose | Class | Note |
|---|---|---|---|
| `IBKR_ENABLED` | turn the adapter on | ordinary | off by default |
| `IBKR_ENVIRONMENT` | declared environment | ordinary / **DANGEROUS if `live`** | `live` is refused ("Phase 15 is paper-first") |
| `IBKR_ACCOUNT_ID` | account to operate on | **identifier** | never commit or document a value |
| `IBKR_HOST`, `IBKR_PORT`, `IBKR_BASE_PATH` (`/v1/api` default) | gateway endpoint | ordinary | local gateway (`https://localhost:5000`) |
| `IBKR_VERIFY_TLS`, `IBKR_TIMEOUT_SECONDS`, `IBKR_RECONNECT_ENABLED`, `IBKR_MAX_RETRIES`, `IBKR_MAX_REQUESTS_PER_MINUTE` | transport behaviour | ordinary | |
| `IBKR_PAPER_ORDERING_ENABLED` | permit **paper** order submission | **DANGEROUS** | gate for paper orders; capture forces ordering off regardless |

## 6. Execution and trading

| Variable | Consumer | Behaviour |
|---|---|---|
| `MARKETLENS_ALLOW_REAL_ORDERS` | `src/execution/safety.py` | **read only to produce a loud refusal**; `allow_real_orders` is permanently `False`. Setting it changes nothing except an error. Never set it. |
| `MARKETLENS_TRADING_MODE` | `src/trading/mode.py` | brake: "an environment variable may only RESTRICT, never grant"; only a stored row with actor and reason grants `paper` |

## 7. Adaptive layer (shadow) — `src/adaptive/flags.py`, `src/adaptive/cost_governor.py`

* Master switch `MARKETLENS_ADAPTIVE_LAYER_ENABLED` and flags `MARKETLENS_ADAPTIVE_UNIVERSE_ENABLED`,
  `…_MARKET_DATA_ENABLED`, `…_COST_GOVERNOR_ENABLED`, `…_CAPITAL_ALLOCATION_ENABLED`,
  `…_POSITION_THESIS_ENABLED`, `…_DYNAMIC_EXIT_ENABLED`, `…_EVENT_REASSESSMENT_ENABLED`,
  `…_EXECUTION_FRESHNESS_GATE_ENABLED`. **Every flag is off, and off is the only state this phase
  has.** Do not enable them.
* Cost governor prices: `MARKETLENS_MDCOST_MONTHLY_BUDGET_USD`, `…_FIXED_MONTHLY_USD`,
  `…_PER_SNAPSHOT_USD`, `…_PER_REQUEST_USD`, `…_STREAMING_MARGINAL_USD`,
  `…_FREE_ALLOWANCE_USD` (contract only; inactive).

## 8. Research and test overrides

| Variable | Consumer | Purpose | Risk |
|---|---|---|---|
| `MARKETLENS_PROTECTED_LEDGER` | `scripts/validate_d20_reversal.py` | override the protected-ledger path | pointing it at the real ledger and running the validator could consume the D20 test |
| `MARKETLENS_T6B_DB`, `MARKETLENS_T7_DB` | `tests/research/test_t7_research_rebuild.py`, `test_t8_independent_verification.py` | point artifact tests at a copy of T6B/T7 | setting them makes those tests open protected artifacts — keep unset |
| `PYTHONPATH=src` | legacy modules, CI | import convention TD-10 | — |

## 9. Integrations summary

| Integration | Direction | Where configured | Status |
|---|---|---|---|
| GitHub Actions | runs pipelines | `.github/workflows/` | operational (committed versions) |
| GitHub Releases | database storage | release `db-latest` | operational (mutable asset); content-addressed protocol local only |
| GitHub Pages | public dashboard (`docs/index.html`) | repository settings (REPORTED in README) | not verified here |
| Email | alerts | SMTP secrets | optional |
| Polygon, Finnhub, Alpha Vantage, FRED, RSS, yfinance, Google News RSS | inbound data | §2, `src/sources.py` | see [DATA_PROVENANCE_AND_SOURCE_CATALOG.md](DATA_PROVENANCE_AND_SOURCE_CATALOG.md) |
| IBKR Client Portal Gateway | inbound data; paper orders behind gates | local gateway, §5 | local only; not running on this laptop |
| Windows Task Scheduler | capture | `deploy/windows/capture_task.ps1` | not registered on this laptop |

## 10. Safe configuration method

1. Never write a value into a tracked file (including `.env.example`, docs, reports or tests).
2. Use GitHub secrets for CI and per-user environment variables locally; enter values by hand.
3. Never echo variables in scripts or logs; workflows reference `${{ secrets.NAME }}` only.
4. When in doubt about a variable, leave it unset: every collector, adapter and flag defaults to off.
