<!-- M10A mission prompt as given by the owner on 2026-12-13 (local user paths would be replaced by <user>; none were found). -->

# QUANONIC — Mission 10A: Research framework (point-in-time security master, universe-v2, event study and backtest engines, sealed holdout, pre-registration)

**Mission ID:** M10A
**Branch to create:** `quanonic-m10a-research-framework`, from the current `origin/main`
**Delivery:** one pull request into `main`. **You never merge it.**

**Structure:**
- **Part A:** offline engineering. No vendor calls.
- **Gate G1:** architect review.
- **Part B:** small live samples (E14) and an end-to-end dry run on sample data. Then sync, review, push approval and PR.

**Not in M10A:** the research itself. Running the event-type tests on the full backfilled data is **M10B**, a later mission. **Nothing in M10A produces evidence of an edge.** Sample results are labelled `SAMPLE: NOT EVIDENCE`.

**Resume phrases:**
- `Resume Mission 10A from CHECKPOINT.md under exactly the same rules.`
- `Resume Mission 10A Part B from CHECKPOINT.md under exactly the same rules.` Use this one only after the owner passes G1.

---

## 0. Context

You are Claude Code in the owner's local checkout of **MarketLens**: Windows 11, PowerShell, checkout at `$env:USERPROFILE\Documents\marketlens\claude code`.

- **Remote:** `https://github.com/mihneapetrustefan-dotcom/MarketLens`. It is **PUBLIC**.
- **Product brand:** Quanonic. **Technical identity:** MarketLens. Never rename the repository, packages, paths or identifiers.
- **The owner is not deeply technical.** Every owner-run step needs exact commands, click paths and expected output.

### State at the start

**M09 is merged** (PR #7, merge commit `669d33c`). The **encrypted publication is VERIFIED in production**: `daily.yml` run 49090608372 logged `DOWNLOADED verified marketlens-….db.enc` and `PUBLISHED marketlens-….db.enc parent …`. `tests.yml` on the merge commit is green.

**The M09 research store design is in force** (`docs/quanonic/research/RESEARCH_STORE_DESIGN.md`):
- `research-store-v1`;
- `universe-v1`, which is labelled **not ready for research**;
- the SEC A2.1 connector;
- the Alpaca connectors;
- `scripts/research_backfill.py`.

**The full backfill has NOT been run.** The owner will run it in **daytime fragments**, on battery, with resume. The live sample from M09 Part B is in `_research_store\sample\research_sample.db`. The owner may start the **SEC 8-K step** (`--source sec`) **with the M09 code before M10A merges**. M10A must stay compatible with that data (§A1.4).

**The open M09 findings that M10A must fix:**

| Question | Finding |
|---|---|
| O-M09-13 | Survivorship: the vendor asset master lacks most delisted names. |
| O-M09-15 | Reused tickers: bars fetched without `asof` splice two companies, and the universe can attribute them to the current holder. |
| O-M09-16 | Spin-offs and mergers are not requested. |
| O-M09-18 | The CIK link uses the current ticker. |
| O-M09-17 | Universe membership storage. |
| O-M09-12 | The SEC submissions path, which could be used for incremental updates. |
| O-M09-14 | News exists only from 2026-04-29. The SEC acceptance time is the event clock for 2016–2026. |

**Models and data:**
- Every production model is EXPERIMENTAL. The production model does not beat the naive baselines.
- The protected D20 study is treated as **potentially seen since 2026-08-31**.

**The local checkout** is probably still on `quanonic-m09-data-expansion`, with **uncommitted M09 record rows** in the M09 mission folder's `CHECKPOINT.md` and `COMMIT_RECORD.md`. It might be on `main` instead. A0 handles both cases.

### Read first, before any change

1. The M09 mission folder (`docs/quanonic/missions/M09_data_expansion_2026_12_08/`): `00_MISSION_REPORT.md`, `OWNER_QUESTIONS.md`, `evidence/B1_LIVE_SAMPLE.md`, `evidence/B2_VERDICTS.md`, `evidence/A1_SIZING.md` and `RUNBOOK_RESEARCH_BACKFILL.md`.
2. `docs/quanonic/research/RESEARCH_STORE_DESIGN.md`, `docs/quanonic/methodology/D20_BLINDNESS_STATUS.md` and `docs/quanonic/RESEARCH_PROGRESS.md`.
3. The `src/research_store/` package and its tests, plus `scripts/research_backfill.py` and `scripts/research_data_quality.py`.
4. The safety modules in `src/safety/`.
5. The approved methodology rules:
   - §1 of this prompt;
   - the owner's earlier backtest-realism decisions, restated in §1.2.
6. Any earlier mission prompt or record that states safety rules. **If one is stricter than this prompt, the stricter rule wins.**

---

## 1. Owner decisions (binding)

### 1.1 M10A decisions

| # | Decision |
|---|---|
| E1 | Run M10A now: offline code, then small live samples. **M10B** runs the real tests after the backfill. |
| E2 | Build a **point-in-time security master `security-master-v2` from SEC data**: listing starts and ends, the reporting status, and ticker and exchange where SEC data carries them. Build **`universe-v2`** on top of it. It replaces `universe-v1` for research; v1 stays readable. |
| E3 | Request price bars **per security and per date** (vendor `asof` inside the security's own listing interval), so that a reused ticker never mixes two companies. **`universe-v2` enforces it.** |
| E4 | **Corporate actions v2** adds spin-offs and mergers (cash, stock, and stock and cash), plus every other action type the vendor documents that changes returns. |
| E5 | **Event types for stage B**, with their SEC 8-K items:<br>• earnings: 2.02, mainly the **volatility** target;<br>• management change: 5.02;<br>• M&A: 1.01, 2.01;<br>• bankruptcy and restructuring: 1.03, 2.05;<br>• restatement, non-reliance: 4.02. |
| E6 | **Text subtypes only for 5.02 and M&A** (1.01/2.01), from the filing's primary document, with documented rules. Examples: a CEO departure versus an appointment; acquirer, target or other party. Every other type uses item codes only. |
| E7 | **Entry variants:**<br>• **B**, the next regular-session open, on the full history with daily bars;<br>• **A**, 5 minutes after the decision;<br>• **C**, after the first 30 minutes of the session.<br>A and C use minute bars, fetched on demand **only for types that pass the first gate**, in M10B. M10A implements and tests all three. |
| E8 | **Decision time = SEC acceptance datetime + 2 minutes.** There is no trading outside the regular session, 09:30–16:00 US/Eastern, with DST and the exchange calendar applied. A decision outside the session enters in the next session, according to the variant. |
| E9 | **Sealed holdout: 2025-12-01 to 2026-11-30 (US/Eastern dates).**<br>• It is **blocked in code**.<br>• **The development period is 2016-01-01 to 2025-11-30.**<br>• Data after 2026-11-30 is not used in M10. |
| E10 | **Multiple testing:**<br>• Holm correction across the pre-registered primary family;<br>• the deflated Sharpe ratio for any strategy-level result;<br>• every variant tried is counted in a registry. |
| E11 | **Stop gate per event type, on the development period.** A direction hypothesis passes only if **all** of these hold:<br>• at least 300 events;<br>• the mean return net of costs is above zero, with a **Holm-adjusted p below 0.05**. Costs are IBKR Tiered commissions plus 0.1% slippage per side;<br>• it beats the random-entry placebo;<br>• the sign is the same in at least 60% of calendar years;<br>• it survives **2× slippage**.<br>A **volatility** hypothesis passes if it beats the naive historical-move baseline out of sample (walk-forward). The MAE improvement must have a 95% confidence interval above zero after the Holm adjustment. |
| E12 | **Kill rule:** if no type passes, M11 does not run. The owner gets a report, and the next direction is decided together. This rule is written in the pre-registration **before** any development run. |
| E13 | **Research outputs stay local only:** `_research_store\reports\` and an owner-view section. They are never published and never committed. **Only code, tests, the pre-registration and documentation are committed.** |
| E14 | **Part B live samples:** at most **1,000 SEC requests** and **500 Alpaca requests**. Hard caps. |
| E15 | Commit the carried M09 record rows first. |

### 1.2 Backtest realism and trading rules (owner-approved earlier; binding for the engines)

**Timing and costs:**
- Decision time is publication plus the processing delay (E8). Entry is at the first real price after the decision, according to the variant (E7).
- Commissions follow **IBKR Tiered** pricing, read from IBKR's public pricing page, with the date read recorded. Use a versioned cost model, `ibkr-tiered-v1`.
- Slippage is 0.1% per side, plus a 2× stress test.
- **Liquidity filter:**
  - the prior raw close is at least $5;
  - the median dollar volume over the prior 60 sessions is at least $5M;
  - a position is at most 1% of that median dollar volume.

**Data and testing:**
- The universe is survivorship-free (E2).
- The sealed holdout (E9) is opened **once**.
- Every variant tried is counted (E10).
- **Benchmarks:**
  - zero;
  - SPY buy-and-hold, as the S&P 500 proxy;
  - the random-entry placebo: matched entry count, matched calendar month and the same universe, with 1,000 draws.

**Portfolio simulation:**
- It runs at **portfolio level**, with the capital rules (`capital-rules-draft-v1`, parameters, not final):
  - normalized starting capital, a parameter defaulting to **USD 10,000**;
  - 3–4 concurrent positions;
  - a cap of 25–30% per position;
  - **1% risk per trade, sized by volatility**;
  - loss limits of **2% a day, 5% a week, 15% a month, and a full stop at −30%**.
- **Two variants:**
  - **long-only**, which is real phase 1, a cash account;
  - **long/short**, which is paper only.

**Exits:**
- at the hypothesis horizon;
- a wide stop based on the predicted volatility;
- safety exits:
  - a contrary new event for the same security;
  - **leaving before the next earnings release**.

  The historical 8-K 2.02 dates stand in for the scheduled earnings dates. This is a **named, bounded relaxation**: scheduled dates are usually announced weeks earlier. Record it in the pre-registration.
- **No take-profit and no trailing stop** in this stage.

**Process:** the kill criteria are fixed in advance (E12). Later, paper-trading results will be reconciled against the backtest; design the backtest output so that a fill-by-fill comparison is possible.

---

## 2. Absolute safety boundaries

### 2.1 Protected data
- **Never open, read, query, hash, copy, grep or use as fixtures:**
  - `data/marketlens.db`, `data/marketlens_corpus_v2.db`;
  - `research/protected_tests/`, `data/capture/`;
  - the D20 labels and predictors, `exp-d20-reversal-anchor-v2-protected`, and `market.return_60d` values;
  - the T6B, T7, V4 and run #19 artifacts, including `docs/QUANT_MODELS_V4_*`;
  - snapshots and `docs/recovery/`.
- Integrity checks use metadata only.
- **Never open any local `*.db`, `*.sqlite` or `*.sqlite3`,** with two exceptions:
  - (a) synthetic databases that tests create in temporary folders;
  - (b) the research store under `_research_store\`, which includes the M09 sample. It is opened **only** through the research-store reader and writer modules.
- **The production database is not needed in M10A.** Do not download a copy.

### 2.2 Searches
- Search only `src/`, `scripts/`, `tests/`, `.github/` and `docs/quanonic/`.
- Always exclude `*t7*`, `*t8*`, `*v4_*` and `*_v4_*`.
- Always exclude `src/modeling/first_baseline.py`, `v4_baseline.py` and `v4_feature_audit.py`.
- Always exclude `tests/adaptive/` and the protected-touching test modules named in the records.
- Feature names are built dynamically: never conclude anything from a literal search alone.

### 2.3 Forbidden execution
- Never run production stages 4–9, 14, 15, 16, 6b, 8b or 11b, nor anything that trains or predicts in production, trades, publishes, captures or touches IBKR. **No broker connection of any kind.**
- **Never dispatch, re-run or cancel any workflow.** Never dispatch `evaluate_signals.yml`.
- Never create releases or assets. Never write to `db-publication-ledger`. Never delete an asset.
- Never change rulesets, repository settings, secrets or variables.

**Network:**
- **Part A:** no call to SEC or Alpaca. Allowed: read-only `gh` (run lists and logs, `gh api` GET), the package indexes, and public documentation pages (SEC, Alpaca, IBKR pricing), read-only.
- **Part B:** the E14 sample calls only.

**Research runs:**
- **Never run the event study or the backtest on the full backfilled store.** That is M10B.
- In Part B, run them **only** on the sample store, **only** on development-period dates, with every output labelled `SAMPLE: NOT EVIDENCE`.

### 2.4 Secrets and personal data
- **Never set, print or read into the conversation:**
  - `MARKETLENS_ALLOW_REAL_ORDERS`, `IBKR_PAPER_ORDERING_ENABLED`, `IBKR_ENABLED`, `QUANT_PIT_PATH`, `MARKETLENS_ALLOW_PROTECTED_TESTS`;
  - `SMTP_*`, `ALERT_EMAIL_TO`;
  - any API key, the database encryption key, the SEC contact e-mail.
- **Local secret files**, in `$env:USERPROFILE\Documents\marketlens\_secrets\`: `alpaca.env`, `sec_contact.env`, `db_encryption.key`.
  - They are loaded by code at runtime and checked by **metadata only**.
  - You never open them with file tools, print them, log them or copy them.
  - Error messages name the variable, never the value.
- Account identifiers are written `[REDACTED]`.
- The repository is public: scan every commit range before any push.

### 2.5 Methodology freezes
- Do not touch `fusion_timeline`. Do not enable `QUANT_PIT_PATH`. Do not promote Outcome v2 or any opt-in version.
- Append-only records stay append-only, including `TECHNICAL_DEBT_REGISTER.md`.
- **Never weaken an M02–M09 guard.** This includes:
  - the path guard, `denylist-reader-v2`, `public-view-v1`, `stage-output-filter-v1` and the P7 criterion;
  - the §52 leakage guards and protection rule v2;
  - the research-store guards and the `db-publication-v2` fail-closed rules.
- **The production pipeline does not ingest any research-store data.** The research store remains local, unpublished and uncommitted (D2 of M09).
- **No workflow file changes in M10A.** None are needed. Any apparent need is an owner question.

### 2.6 Git
- **Allowed:**
  - `git fetch origin`;
  - the A0 procedure;
  - creating `quanonic-m10a-research-framework` from `origin/main`;
  - local commits on that branch;
  - `git merge origin/main` into it (a merge commit);
  - after the owner types exactly `APPROVE M10A PUSH`: `git push -u origin quanonic-m10a-research-framework` and `gh pr create`.
- **Never:** force, rebase, reset, `--no-verify`, amend on pushed commits, tags, `core.autocrlf` changes, touching other branches, merging a PR, or pushing to `main`.
- **Noreply check before every commit:** both author and committer are `…@users.noreply.github.com`.

### 2.7 CI parity (always on the merged tree)

Every claim that the tests pass must come from:
- a fresh virtual environment built from `requirements.txt` **and** `constraints.txt`, with the Python version that `tests.yml` uses;
- a **data-free copy of `origin/main` merged with the branch**, outside the repository (`_m10a_ci_parity\`);
- the exact `tests.yml` command (`PYTHONPATH=src`, `python -m unittest discover -s tests -t . -v`), plus the registry-collision check.

The only accepted non-ok is the known Windows capture-lock test. If `origin/main` moves before a commit or push, re-verify on the new merged tree.

**New dependencies** (for example `scipy` for statistics, or an exchange-calendar package) must be:
- justified in `CHANGE_MANIFEST.md`;
- pinned in `requirements.txt` and `constraints.txt`;
- covered by the import-coverage guard.

Prefer the standard library, plus `numpy` and `pandas`, which are already present, wherever that is reasonable.

### 2.8 Records

The mission folder is `docs/quanonic/missions/M10A_research_framework_<YYYY_MM_DD>/`. It holds:
- `CHECKPOINT.md`, `CHANGE_MANIFEST.md`, `BASELINE_HASHES.md`, `POSTFLIGHT_HASHES.md`, `OWNER_QUESTIONS.md`, `COMMIT_RECORD.md`;
- `PART_A_REPORT.md`, `00_MISSION_REPORT.md`;
- `evidence/`;
- `MISSION_PROMPT.md`, a copy of this prompt with every local user path replaced by `<user>`.

Committed documentation uses `$env:USERPROFILE` or `<user>`. Use the evidence tags VERIFIED, TESTED, REPORTED, FIXTURE, NOT VERIFIED and OWNER DECISION.

---

## PART A: offline engineering

### A0. Preflight
1. Record `git status`, the branch, `git log -1`, and the noreply check result.
2. **Expected uncommitted changes:** only rows in the M09 mission folder's `CHECKPOINT.md` and `COMMIT_RECORD.md`, plus the 5 never-staged protected untracked files. **Anything else: STOP.**
3. Snapshot the two M09 files to `$env:USERPROFILE\Documents\marketlens\_snapshots\M10A_preflight_<UTC>\`, with their SHA-256.
4. `git fetch origin`. Then `git switch -c quanonic-m10a-research-framework origin/main`. If git refuses, use the M08/M09 A0 stash procedure, limited to those two paths. **A stash-pop conflict means STOP.**
5. Commit the carried M09 rows alone: `M09 records: post-merge rows (carried into M10A)` (E15).
6. Create the mission folder and save `MISSION_PROMPT.md`. Write the baseline hashes. Run baseline CI parity (§2.7).

### A1. Research-store schema v2 (additive)
1. Create `research-store-v2` as an **additive** migration:
   - new tables only, plus new nullable columns where unavoidable;
   - every v1 table and row stays valid;
   - the migration is idempotent and tested on a v1 fixture store.
2. **New tables** (names may be refined; document them):
   - `rs_listing_events`: listing, delisting, registration termination, each with its source form and accession, `effective_date` and `knowable_at`;
   - `rs_security_master_v2`: the point-in-time listing intervals per security;
   - `rs_ticker_intervals_v2`: symbol, interval, source and confidence;
   - `rs_corporate_actions_v2`;
   - `rs_bars_daily_v2`: bars keyed by security id, with the `asof` used;
   - `rs_bars_minute`: on demand;
   - `rs_filing_documents`: subtype extraction results only, **no full text stored** beyond what the rules need; record the rule version and the matched fields;
   - `rs_universe_v2_members` and `rs_universe_v2_counts` (O-M09-17: members plus per-reason counts per session);
   - `rs_holdout_seal` and `rs_unseal_log`.
3. **Mark the M09 `rs_bars_daily` rows** fetched without a per-security `asof` as `bars-v1-unscoped`. **`event-study-v2` and `backtest-v2` must refuse them.** Test this.
4. **Compatibility.** SEC 8-K data written by the M09 connector (`--source sec`), including data written by an owner run that happens before M10A merges, stays valid and is **never re-fetched**. Test this on a fixture that mimics the M09 output.

### A2. Point-in-time security master from SEC (E2; O-M09-13, -18)
1. **Sources.** All of these are listed in the quarterly `master.idx` files that the M09 SEC step already fetches:

   | Form | Meaning |
   |---|---|
   | **8-A12B** | registration of a class on a national exchange: a listing start |
   | **25-NSE** and **25** | removal from listing: a delisting |
   | **15-12B / 15-12G / 15-15D** | termination of registration or of reporting |
   | 8-K **item 3.01** | delisting notice or transfer |

   **Ticker and exchange** come from the cover-page dei tags (`TradingSymbol`, `SecurityExchangeName`) of 10-K/10-Q filings, where they are tagged (generally 2019 onward).
2. **Cost design first.**
   - Write `docs/quanonic/research/SECURITY_MASTER_V2_DESIGN.md`. For each source it gives the exact endpoints, the request count per quarter and in total for 2016–2026, and what each source can and cannot establish.
   - Choose the cheapest path that meets the goals. Candidates include the per-filing header, the SEC submissions JSON (O-M09-12), and XBRL frames or companyfacts where they carry the dei facts.
   - **If the full build would exceed 250,000 SEC requests, put the options to the owner as a question.** Do not pick the expensive path silently.
3. **Ticker history.**
   - Combine three inputs:
     - the SEC-tagged tickers, which carry dates;
     - the vendor's `asof` symbol mapping inside known listing intervals;
     - name matching against SEC company names.
   - **Every link carries a confidence class:** `sec-tagged`, `vendor-asof`, `name-match` or `unresolved`.
   - **`universe-v2` excludes `name-match` and `unresolved` links by default.** The quality report counts them.
   - This replaces `sec-current-ticker-v1` (O-M09-18). v1 stays readable.
4. **Point-in-time.** Every fact uses `knowable_at`, which is the SEC acceptance time. Listing intervals are reconstructed **as of** any date T using only the rows knowable at T. Under `strict` the master is built from rows knowable at T, so it never reads the future. Static reference data is allowed only where it is labelled, as in `universe-v1`'s `static-reference` mode.
5. **Tests**, on synthetic and recorded fixtures:
   - listing, then delisting by acquisition;
   - delisting by bankruptcy;
   - a voluntary delisting with a Form 25;
   - a move between exchanges;
   - a rename;
   - **a ticker reused by a different company**;
   - a company that never had a tagged ticker;
   - point-in-time reconstruction with planted future rows.

### A3. Per-security bars and corporate actions v2 (E3, E4; O-M09-15, -16)
1. **Bars fetcher v2:**
   - one request series per security, with `asof` inside that security's listing interval, `adjustment=raw`, and the feed used in M09;
   - the response is **validated** against the security: the dates fall inside its interval, and the vendor's symbol mapping is consistent;
   - a mismatch is stored as a quality finding, never silently;
   - **minute bars** come from the same fetcher, on demand, for a list of (security, session) pairs.
2. **Corporate actions v2:** every documented action type that changes returns, including spin-offs, cash and stock mergers, name changes and worthless removals. Confirm the vendor's type names in its public documentation and record the URL and the date read.
3. **Adjusted returns** are derived on read, point-in-time: an action is applied only once it is knowable at T. **Delisting returns:**
   - use the last trade, plus the documented cash or stock consideration where a merger action provides it;
   - otherwise record the delisting return as **missing, with a reason**, never as zero;
   - document the rule (`delisting-return-v1`).
4. **Tests:**
   - the reused-ticker case;
   - a spin-off adjustment;
   - a cash merger delisting return;
   - a bankruptcy with no consideration, where the return is missing with a reason;
   - point-in-time application of actions.

### A4. `universe-v2` (E2, E3)
**Membership on date T** uses only data knowable at T−1 session:
- a point-in-time listing on an allowed exchange;
- a common stock: the exclusions from `universe-v1`, with uncertain types flagged and excluded;
- an allowed ticker-link confidence (§A2.3);
- the §1.2 liquidity filter, computed from **v2 bars only**.

**Storage:** members, plus per-reason exclusion counts per session (O-M09-17). Record the mode (`strict` or `static-reference`) on every row.

**Survivorship test:** on fixtures, a name that later delisted must be a member during its listed and qualifying life. Run the same check on the Part B sample (§B2).

### A5. Event definitions (E5, E6, E8)
1. **`event-types-m10-v1`** maps 8-K items to the five stage-B types (E5). Amendments (8-K/A) never create a new event: they link to the original. Several items in one filing are handled by a documented rule; for example, one event per (filing, type).
2. **Text subtypes (E6), for 5.02 and 1.01/2.01 only:**
   - fetch the filing's primary document, the main 8-K body, on demand;
   - extract with deterministic, versioned rules (`subtype-rules-v1`). Examples:
     - 5.02: departure versus appointment; CEO or CFO versus other officer versus director;
     - M&A: the role of the filer as acquirer, target or other, where stated;
   - store only the extracted fields and the matched rule ids, **not the document text**;
   - an unknown subtype stays `unclassified`;
   - tests run on recorded or synthetic document fixtures.
3. **Decision time (E8):** the acceptance datetime + 2 minutes, in US/Eastern, with DST.
   - **Use an exchange calendar** with holidays and early closes. Use a pinned package if one is needed (§2.7), otherwise a versioned holiday table with tests.
   - A decision outside the regular session maps to the next session, according to the variant.
4. **Clustering and confounds:**
   - define the "same security, overlapping event windows" rule;
   - define the contrary-event rule used by the safety exit;
   - flag events with other material 8-K items in the same filing;
   - document everything (`event-overlap-v1`).

### A6. `event-study-v2` (research engine)
1. **Targets:**
   - **Direction:** the abnormal return against **SPY**. Market-adjusted is primary. A market-model abnormal return is the robustness check, with beta estimated on sessions [−250, −30] before the event and at least 120 valid sessions.
   - **Horizons:** 1, 3, 5 and 10 sessions from entry.
   - **Volatility:** |AR| over the horizon, and the ratio of the post-event realized move to the pre-event realized volatility. The **naive baseline** is the point-in-time historical mean absolute move, for the same security where there is enough history and for the type cross-section otherwise.
2. **Entry variants A, B and C (E7)** are implemented exactly. Variant B uses daily bars. A and C use minute bars. Write a precise spec in `docs/quanonic/research/EVENT_STUDY_V2_SPEC.md`, with worked examples for:
   - pre-market events;
   - intraday events;
   - after-close events;
   - weekend and holiday events;
   - early-close days.
3. **Statistics:**
   - CAAR, plus the median, with **standard errors clustered by event date**;
   - BHAR for robustness;
   - the share of positive events;
   - per-year breakdown;
   - effect sizes with 95% confidence intervals.

   Every test registers its variant in the **variant registry** (E10).
4. **Holdout seal (E9).** Every reader path that returns prices, returns or outcomes for dates in 2025-12-01 → 2026-11-30 **refuses**, unless a valid unseal record exists for the exact pre-registration hash (§A8).
   - Feature and estimation windows **before** an event may read only pre-holdout data when the event is in the development period.
   - Development events whose horizon would cross into the holdout are **truncated or excluded**, according to a documented rule. They are never allowed to read holdout prices.
   - Test this with planted holdout rows.

### A7. `backtest-v2` (portfolio engine, §1.2)
1. **Event-driven and session-stepped:**
   - signals come from a pre-registered hypothesis;
   - sizing follows the capital rules;
   - fills at the variant's entry price, plus slippage;
   - the IBKR Tiered cost model;
   - the liquidity and participation caps;
   - all exits (§1.2), including the volatility-based wide stop and the safety exits;
   - the loss limits, which stop new entries and close positions where the rule says so, with every trigger logged.
2. **Variants:** long-only and long/short. Cash accounting uses **USD only**. The owner's EUR→USD conversion is out of scope; record it as a later note.
3. **Benchmarks** (§1.2), including the **random-entry placebo**: 1,000 draws, a matched entry count per calendar month, the same universe and the same sizing.
4. **Metrics:**
   - net return and CAGR;
   - volatility, Sharpe, the **deflated Sharpe ratio** (E10) and max drawdown;
   - turnover, hit rate, average win/loss, exposure, costs paid;
   - days blocked by the loss limits;
   - results with the 2× slippage stress.

   **Output design for later paper reconciliation:** one row per fill, with every input needed to recompute it.
5. **Tests** on synthetic markets with known answers:
   - zero edge gives roughly zero net minus costs;
   - an injected edge is detected;
   - the costs are exact on hand-computed cases;
   - each loss limit triggers;
   - no look-ahead, using planted future prices;
   - the holdout refusal.

### A8. Pre-registration and the gates (E9–E12)
1. **Write `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md`.** This file is committed and contains **no data**. It states:
   - the five types and their subtype rules;
   - the targets, horizons and entry variants;
   - the primary hypothesis family: **direction**, which is type × horizon with entry B, and **volatility**, which is type × horizon;
   - the secondary analyses, which are labelled exploratory;
   - the exact E11 thresholds and the E12 kill rule;
   - the holdout dates and the unseal procedure;
   - the named relaxations: `static-reference` where it is used, the historical 2.02 dates standing in for scheduled earnings, and the news window starting 2026-04-29;
   - the variant-counting rule.
2. **Its SHA-256 is recorded in the research store when M10B starts.** `event-study-v2` and `backtest-v2` refuse a development run if the pre-registration file's hash differs from the recorded one. A changed pre-registration means a new version and a new hash, and the variant registry counts it.
3. **Unseal tool, `scripts/research_unseal_holdout.py`:**
   - it requires the pre-registration hash and `--i-understand-this-is-one-time`;
   - it prints the consequences;
   - it appends one row to `rs_unseal_log`;
   - **a second unseal for the same hash is refused**;
   - tests cover it.

   **You never run it on a real store.** Unsealing is the owner's act in a later mission.
4. **Stop-gate evaluator, `scripts/research_stage_gate.py`:**
   - it computes the E11 criteria per pre-registered hypothesis from the event-study and backtest outputs, with the Holm adjustment over the registered family;
   - it writes a local verdict report: pass, fail and the reason for each criterion;
   - the E12 kill rule is printed when nothing passes.

### A9. Backfill v2 commands and the runbook update
1. **Extend `scripts/research_backfill.py`:**
   - `--source sec-listing-forms`;
   - `--source security-master-build`;
   - `--source alpaca-bars-v2`;
   - `--source alpaca-actions-v2`;
   - `--source sec-subtype-docs`, which is **only** for the E6 types and **only** after the 8-K step;
   - `--source universe-v2-build`.

   Every source has plan, resume and caps. The `--plan` output covers each new source.
2. **Update `RUNBOOK_RESEARCH_BACKFILL.md`:**
   - **Daytime-fragment operation:** the owner will not leave the laptop plugged in unattended or overnight. Write sessions of 6–7 hours on battery, with the exact Windows setting that keeps the laptop awake **on battery** during a session and how to restore it afterwards. Explain how to stop cleanly before the battery runs low, and how to resume.
   - **The order of steps after the M10A merge:**
     1. the SEC 8-K step, if it is not already done with the M09 code; that data is compatible;
     2. the listing forms;
     3. the security master;
     4. bars v2;
     5. actions v2;
     6. subtype documents;
     7. universe-v2;
     8. the quality report.
   - **Which M09 steps not to run:** the unscoped `alpaca-bars`, which is superseded.
   - The measured or estimated time and requests for each step.

### A10. Research data-quality report v2
Extend `research-data-quality-v1` into **v2**. It reports:
- survivorship coverage: delisted names per year, as members and as bars;
- ticker-link confidence counts;
- unresolved links;
- bar-validation mismatches;
- missing delisting returns, with their reasons;
- subtype coverage;
- event counts per type, per year and per entry variant, for the **development period only**. The holdout shows a count only, with no outcome.

**Output contains counts and rates only. It stays local.**

### A11. Owner-view section (E13)
Add a local-only owner-view section **"Research (local)"**. It shows:
- the backfill status;
- the quality-report headline counts;
- the stage-gate verdicts, once M10B produces them.

**Guards:** the public dashboard can never read it. Add tests, and extend the existing guards.

### A12. Part A close-out
1. Run CI parity on the merged tree (§2.7).
2. Update the records.
3. Run the pre-commit scan and the noreply check.
4. Make **one local commit**: `M10A Part A: security master v2, universe-v2, event-study-v2, backtest-v2, prereg and seal`.
5. Write `PART_A_REPORT.md`. **Do not push.**

### GATE G1: STOP

Set `CHECKPOINT.md` to `Part A complete. Waiting for gate G1 (architect review)`. End with a short summary that includes:
- the security-master cost design and its total request estimate;
- the list of new owner questions;
- a reminder that the full backfill and M10B are later steps.

**Do not start Part B without the exact Part B resume phrase.**

---

## PART B: samples, end-to-end dry run, sync, review and PR

### B0. Re-entry
- Confirm the branch and that the Part A commit is present.
- Check the secret files by metadata.
- Re-verify the hashes.
- `git fetch origin`, and record whether `origin/main` moved.

### B1. Live samples (E14; hard caps: SEC ≤ 1,000, Alpaca ≤ 500)
1. **Target:** a copy of the M09 sample store, `_research_store\sample\research_sample_m10a.db`. Leave the M09 sample untouched.
2. **SEC:** the listing forms (8-A12B, 25/25-NSE, 15-*) for the sample's CIKs and quarters. dei cover tags for a few 10-K/10-Q filings from 2019 or later. **About 20 primary documents** for the 5.02 and M&A subtype rules.
3. **Alpaca:**
   - bars v2 per security with `asof` for the M09 sample securities, **including the reused-ticker cases `S` and `SHLD`**;
   - corporate actions v2 for the sample;
   - minute bars for about 10 (security, session) pairs, to exercise variants A and C.
4. **Record** every request count and every error class.

### B2. Verifications on the sample
1. **Survivorship:** the delisted sample names are present in `security-master-v2` with correct intervals, and they are members of `universe-v2` while they qualify. Report the numbers against `universe-v1`.
2. **Reused tickers:** `S` and `SHLD` resolve to separate securities, with no bar spliced across them.
3. **Corporate actions v2:** spin-offs and mergers appear where expected. Delisting returns are computed or marked missing with a reason.
4. **Subtype rules on the ~20 documents:** report precision on a manually explainable basis. List each document with its extracted fields and why. Use no document text beyond short field values.
5. **Seal:** demonstrate the holdout refusal on real sample rows dated inside the holdout. Use a refusal count only, with no values.
6. **End-to-end dry run** on development-period sample events only: `event-study-v2`, then `backtest-v2` (long-only and long/short, all benchmarks), then `research_stage_gate.py`. **Every output is labelled `SAMPLE: NOT EVIDENCE`.** Report that the machinery runs end to end and how long it takes. **Make no claim about results.**
7. **Full-backfill plan v2:** `--plan` for every source, with the measured rates, the totals and the daytime-session count, for the runbook.

### B3. Sync, verification, review, push and PR
1. `git fetch`, then `git merge origin/main` (a merge commit). Generated `docs/` conflicts take `origin/main`'s version. **Any other conflict: STOP.**
2. Run CI parity on the merged tree, the Pages check, `actionlint`, and the full-range scan and noreply check.
3. **Independent read-only review.** A fresh reviewer with no edit tools checks:
   - no guard is weakened and no workflow changed;
   - the research store and every research output stay local and are never published or committed;
   - the production pipeline does not read research data;
   - the holdout seal cannot be bypassed by any reader path;
   - the pre-registration hash check is enforced;
   - no look-ahead in the engines (spot-check against the tests);
   - the costs and capital rules match §1.2;
   - no secret, e-mail, local path or licensed content in the range;
   - every claim in the report has evidence.

   Fix the confirmed findings with tests, then re-verify.
4. **Pre-push summary:** commits, diff stat, CI result, scans, the review verdict, and whether `origin/main` moved. Then wait for exactly `APPROVE M10A PUSH`.
5. Push and open the PR: `Quanonic M10A: point-in-time security master, universe-v2, event-study and backtest engines, sealed holdout`. **Never merge it.**
6. **The PR body checklist:**
   1. merge;
   2. the owner runs the backfill v2 steps in daytime sessions (`RUNBOOK_RESEARCH_BACKFILL.md`), then the USB backup;
   3. the data-quality report v2 goes to the architect;
   4. M10B is planned by the architect, and the pre-registration hash is recorded at its start.
7. Write `00_MISSION_REPORT.md`:
   - what was done;
   - the components and their versions;
   - what the tests prove and what remains unverified;
   - the sample verifications, with numbers;
   - the owner questions, with recommendations;
   - the next steps.

   Update `CHECKPOINT.md`.

---

## Stop conditions (halt and report)

- A protected path would have to be read.
- An unexpected uncommitted change, or a stash-pop conflict.
- Any request beyond the caps, or beyond the SEC rate of 8 requests per second.
- Repeated 403s.
- **Any reader path that returns holdout-period outcomes without a valid unseal.**
- Any research run attempted on the full store.
- A secret value in any output.
- Any change to a workflow file.
- A non-generated merge conflict.
- A noreply failure.
- A scan hit that is not a false positive.
- A test failure that cannot be fixed without weakening a guard.
- Any action that needs a forbidden git operation.
