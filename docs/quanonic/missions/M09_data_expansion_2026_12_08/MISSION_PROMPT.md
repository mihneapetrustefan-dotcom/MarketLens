# QUANONIC — Mission 09: Data expansion (research stage A) + encrypted publication + M08 carry-overs

**Mission ID:** M09
**Branch to create:** `quanonic-m09-data-expansion`, from the current `origin/main`
**Delivery:** one pull request into `main`. **You never merge it.**

**Structure:**

- **Part A:** offline engineering.
- **Gate G1:** the owner provides local keys and config.
- **Part B:** small live samples, verdicts, sync, review, PR.
- **Afterwards:** the full historical backfill is an owner-run step after the merge, following a runbook that this mission writes.

**Resume phrases:**

- `Resume Mission 09 from CHECKPOINT.md under exactly the same rules.` (interrupted work)
- `Resume Mission 09 Part B from CHECKPOINT.md under exactly the same rules.` (only after the owner passes G1)

---

## 0. Context

You are Claude Code in the owner's local checkout of **MarketLens**: Windows 11 and PowerShell, checkout at `$env:USERPROFILE\Documents\marketlens\claude code`.

- **Remote:** `https://github.com/mihneapetrustefan-dotcom/MarketLens`. It is **PUBLIC**.
- **Product brand:** Quanonic.
- **Technical identity:** MarketLens. Never rename the repository, packages, paths or identifiers.
- **The owner** is not deeply technical. Every owner-run step must have exact commands, click paths and expected output.

### State at the start

- M08 is complete and merged: PR #5 (`fb5a081`) and PR #6 (`2fe1ed0`). The public dashboard is the `public-view-v1` projection, with 0 NEVER-class hits on the live page.
- The protected D20 study is treated as **potentially seen since 2026-08-31** (`docs/quanonic/methodology/D20_BLINDNESS_STATUS.md`).
- The denylist harness is **`denylist-reader-v2`**.
- **First post-merge `daily.yml` run: VERIFIED green.**
  - It used the Node-24 pins.
  - The ledger publish and the pushes authenticated with the checkout v7 credential file.
  - The new dashboard generator produced a 429 KB page.
- `pipeline.yml` on the merged code has not run yet. The first runs are Wednesday 2026-12-09 (refresh) and Sunday 2026-12-13 (full).
- **The local checkout is on `quanonic-m08-hardening`.** It has **uncommitted** M08 record rows in the M08 mission folder's `CHECKPOINT.md` and `COMMIT_RECORD.md`. Local `main` is stale.
- **Outside the repository:** `_owner_view` (the owner's private dashboard; keep it) and `_m08_helpers` (leave it alone).
- **Models.** Every model is EXPERIMENTAL. `ridge_abnormal_return:v1-fp2` does not beat the naive baselines. Signals come from a model whose verdict is FAILED. There are only about 192 canonical events, which is why this mission exists.

### Read first, before any change

1. The M08 mission folder (`docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/`): `00_MISSION_REPORT.md`, `OWNER_QUESTIONS.md`, `evidence/POLYGON_DIAGNOSIS.md`, `POST_MERGE_WATCH.md`, `RUNBOOK_UNIQUE_INDEXES.md`.
2. `docs/quanonic/dashboard/EXPOSURE_MANIFEST.md`, `docs/quanonic/methodology/D20_BLINDNESS_STATUS.md` and `docs/quanonic/RESEARCH_PROGRESS.md`.
3. `src/pipeline/db_publication.py` and its tests, `src/safety/` (path guard, `denylist_reader`, `public_exposure`, `stage_output`), and the M03 append-only writer conventions.
4. `.github/workflows/*.yml`.
5. Any earlier mission prompt or record in `docs/quanonic/missions/` that states safety rules. **If one is stricter than this prompt, the stricter rule wins.**

---

## 1. Owner decisions (binding)

| # | Decision |
|---|---|
| D1 | Structure: Part A, then G1, then Part B. The full backfill is **owner-run after the merge**, via the runbook. |
| D2 | A **local research store** outside the repository, **never published** and never copied into the repository. It is backed up to the owner's USB drive. |
| D3 | The repository stays **public**. The **published production database is encrypted**: the asset is encrypted before upload and decrypted after download, with a key held in a GitHub secret and in a local owner backup. It must fail closed. (Option B: free.) |
| D4 | History starts at **2016-01-01**: Alpaca historical bars start in 2016. Use 2015 only if EODHD is chosen under D6. |
| D5 | **Universe:** US common stocks on NYSE, Nasdaq and NYSE American.<br>• Prior raw close ≥ $5.<br>• Prior 60-trading-day median dollar volume ≥ $5M.<br>• **Point-in-time, delisted names included.**<br>• Exclude ETFs/ETNs, funds, ADRs, preferreds, warrants, units, rights and SPAC units. |
| D6 | **Price source.** Part B measures Alpaca's coverage of delisted names on a sample. If coverage is **below 95%**, EODHD is recommended. EODHD is adopted only after the owner's explicit in-session confirmation and the owner's key file. Claude Code never signs up for anything. |
| D7 | **Benzinga news (via Alpaca).** Store the headline, summary, symbols, created and updated timestamps, author, URL, and the Benzinga id. **No full article body.** The reasons are licence and size. |
| D8 | **SEC EDGAR.** Ingest 8-K and 8-K/A filings, with their item codes mapped to event types by a versioned map. Use at most **8 requests per second**, globally, with a declared User-Agent. Historical earnings events come from 8-K **item 2.02**, with the acceptance timestamp. |
| D9 | The forward (scheduled) earnings calendar is **deferred to M12–M13**. |
| D10 | Alpaca keys, the SEC contact e-mail and the database encryption key live **only** in local files outside the repository (§2.4). They are never printed, never committed and never read into the conversation. |
| D11 | In Part B only, Claude Code may make **limited live calls** to SEC EDGAR and Alpaca, within the budgets in §B1. |
| D12 | **M08 carry-overs:**<br>• commit the M08 record rows;<br>• O-M08-14 (a): a new signal-evaluation version without protected horizons;<br>• O-M08-15 (a): a single writer for the feature `source`;<br>• P14: `constraints.txt` in every workflow install;<br>• P15: per-stage counts as JSON, read by the run summary;<br>• O-M08-6(c): public-safe report Markdown and artifacts;<br>• local user paths on `main` replaced where the file is not append-only;<br>• the no-op `reduce_database_size` step;<br>• review findings F11 and F12. |
| D13 | **Legacy pipeline** (broken RSS feeds, yfinance symbol mapping, the old recommendation backtest): **health reporting only, no fixes.** |
| D14 | **CI parity always runs on the merged tree**: `origin/main` merged with the branch, in a data-free copy. A branch-only run is never sufficient evidence. |
| D15 | O-M08-13 (Polygon `SPY` minute bars) is checked after the full `pipeline.yml` run of 2026-12-13. If bars are still missing, mark the coverage as insufficient with a named reason. No plan purchase. |

Anything not in this table is **not approved**. Record such questions in `OWNER_QUESTIONS.md` with a recommendation, and continue with whatever work does not depend on them.

---

## 2. Absolute safety boundaries

### 2.1 Protected data

Never open, read, query, hash, copy, grep or use as fixtures:

- `data/marketlens.db` and `data/marketlens_corpus_v2.db`;
- `research/protected_tests/` and `data/capture/`;
- the D20 labels and predictors, `exp-d20-reversal-anchor-v2-protected`, and `market.return_60d` values;
- the T6B, T7, V4 and run #19 artifacts, including `docs/QUANT_MODELS_V4_*`;
- snapshots and `docs/recovery/`.

Integrity checks use metadata only.

**Local database files.** Never open any local `*.db`, `*.sqlite` or `*.sqlite3`, **except**:

- **(a)** synthetic databases that tests create in temporary folders;
- **(b)** the research store under `_research_store\`, and only through its own reader and writer modules created in this mission (§A1);
- **(c)** a read-only copy of a published production asset placed in `_m09_realdata\` (Part B only, optional), opened **only** through `denylist-reader-v2`.

### 2.2 Searches

- Search only `src/`, `scripts/`, `tests/`, `.github/` and `docs/quanonic/`.
- Always exclude `*t7*`, `*t8*`, `*v4_*` and `*_v4_*`.
- Always exclude `src/modeling/first_baseline.py`, `v4_baseline.py` and `v4_feature_audit.py`.
- Always exclude `tests/adaptive/` and the protected-touching test modules listed in the records.
- Feature names are built dynamically. Never conclude anything from a literal search alone.

### 2.3 Forbidden execution

- Never run stages 4–9, 14, 15, 16, 6b, 8b or 11b, nor anything that trains, predicts, trades, publishes, captures or touches IBKR.
- **Never dispatch, re-run or cancel any workflow.** In particular, never dispatch `evaluate_signals.yml`.
- Never create releases or assets. Never write to `db-publication-ledger`. Never delete any release asset.
- Never change rulesets, repository settings, secrets or variables.
- The only live network calls allowed are:
  - read-only GitHub via `gh` (run lists and logs, `gh api` GET, release view/download for a copy under §2.1(c));
  - the package indexes, for virtual environments;
  - public vendor documentation pages (read-only web);
  - **in Part B only**, the D11 sample calls.
- **Part A makes no call to SEC or Alpaca.** Build the connectors against recorded or synthetic fixtures that follow the published API documentation.

### 2.4 Secrets and personal data

**Never set, print or read into the conversation:**

- `MARKETLENS_ALLOW_REAL_ORDERS`, `IBKR_PAPER_ORDERING_ENABLED`, `IBKR_ENABLED`, `QUANT_PIT_PATH`, `MARKETLENS_ALLOW_PROTECTED_TESTS`;
- `SMTP_*` and `ALERT_EMAIL_TO`;
- any API key, and the database encryption key;
- the SEC contact e-mail.

**Local secret files**, which the owner creates at G1. They live under `$env:USERPROFILE\Documents\marketlens\_secrets\`, outside the repository:

| File | Content |
|---|---|
| `alpaca.env` | `ALPACA_API_KEY_ID`, `ALPACA_API_SECRET_KEY` |
| `sec_contact.env` | `QUANONIC_SEC_CONTACT_EMAIL` |
| `db_encryption.key` | the encryption key, used only for local decryption tools |
| `eodhd.env` | only if D6 leads there |

Rules for these files:

- Code loads them at runtime.
- **You check them by metadata only** (exists, size > 0). You never open them with your file tools, never print them, never log them, never copy them.
- Error messages name the missing **variable**, never a value.
- Account identifiers are written `[REDACTED]`.
- The repository is public: scan every commit range before any push.

### 2.5 Methodology freezes

- Do not touch `fusion_timeline` (D5 of the earlier missions).
- Do not enable `QUANT_PIT_PATH`.
- Do not promote Outcome v2 or any opt-in version.
- `TECHNICAL_DEBT_REGISTER.md` and every other record marked append-only stay append-only.
- Never weaken an M02–M08 guard. That includes the path guard, `denylist-reader-v2`, `public-view-v1`, `stage-output-filter-v1`, the P7 criterion, the §52 leakage guards and protection rule v2.
- **The production pipeline does not ingest any M09 data.** The research store is separate. M10 will consume it.

### 2.6 Workflows

No trigger, schedule, concurrency group, permission or action pin may change. **Exactly these changes are allowed:**

1. `env:` lines that pass `DB_ENCRYPTION_KEY` (from `secrets.DB_ENCRYPTION_KEY`) to steps that download or publish the production database (§A8);
2. install lines changed to `pip install -r requirements.txt -c constraints.txt` (P14);
3. the `reduce_database_size` step change (§A9.7);
4. steps or arguments needed for P15 metrics, **only** if they cannot be done without a workflow change. Prefer `$RUNNER_TEMP`, which needs none.

Anything else is an owner question.

### 2.7 Git

**Allowed:**

- `git fetch origin`;
- creating `quanonic-m09-data-expansion` from `origin/main`;
- the A0 carry-over procedure;
- local commits on the M09 branch;
- `git merge origin/main` into it (a merge commit);
- after the owner types exactly `APPROVE M09 PUSH`: `git push -u origin quanonic-m09-data-expansion` and `gh pr create`.

**Never:** force, rebase, reset, `--no-verify`, `--amend` on pushed commits, tags, changes to `core.autocrlf`, touching `backup-before-redact` or other branches, merging a PR, or pushing to `main`.

Run the **noreply check** before every commit: author and committer must use `…@users.noreply.github.com`.

### 2.8 CI parity (D14)

Every claim that tests pass must come from:

- a fresh virtual environment built from `requirements.txt` **and `constraints.txt`**, with the `tests.yml` Python version;
- a **data-free copy of `origin/main` merged with the branch**, outside the repository (`_m09_ci_parity\`);
- the exact `tests.yml` command (`PYTHONPATH=src`, `python -m unittest discover -s tests -t . -v`), plus the registry-collision check.

The only accepted non-ok result is the known Windows capture-lock test (`tests.capture.test_supervisor_25_9g…test_second_supervisor_is_refused`). Also run the Pages build-risk check whenever `docs/` changes.

### 2.9 Resumability and records

Create the mission folder `docs/quanonic/missions/M09_data_expansion_<YYYY_MM_DD>/` with:

- `CHECKPOINT.md` and `CHANGE_MANIFEST.md`;
- `BASELINE_HASHES.md` and `POSTFLIGHT_HASHES.md`;
- `OWNER_QUESTIONS.md` and `COMMIT_RECORD.md`;
- `PART_A_REPORT.md` and `00_MISSION_REPORT.md`;
- an `evidence/` folder.

Save a copy of this prompt as `MISSION_PROMPT.md` in that folder, with every local user path replaced by `<user>`.

Committed documentation uses `$env:USERPROFILE` or `<user>`, never the real Windows user name. Use evidence tags: VERIFIED, TESTED, REPORTED, FIXTURE, NOT VERIFIED, OWNER DECISION.

---

## PART A: offline engineering

### A0. Preflight and branch start

1. Record `git status`, the branch, `git log -1` and the repository-level `user.email`. Show the e-mail only as a noreply check result.
2. **Expected uncommitted changes:** only the M08 mission folder's `CHECKPOINT.md` and `COMMIT_RECORD.md`, plus the 5 never-staged untracked protected files. **Anything else: STOP and report.**
3. Copy the two M08 files to `$env:USERPROFILE\Documents\marketlens\_snapshots\M09_preflight_<UTC>\` and verify their SHA-256.
4. Run `git fetch origin` and record the `origin/main` SHA.
5. Run `git switch -c quanonic-m09-data-expansion origin/main`.
   - If git refuses, use the M08 A0 procedure: `git stash push` with those two paths only, then switch, then `git stash pop`.
   - **A pop conflict: STOP**, with the snapshot intact.
6. Verify that the carried M08 rows are intact. Commit them alone as the first commit: `M08 records: post-merge rows (carried into M09)`.
7. Create the mission folder and save `MISSION_PROMPT.md`. Record the baseline hashes.
8. Run the baseline test suite under §2.8.

### A1. Research store (D2)

1. **Location:** `$env:USERPROFILE\Documents\marketlens\_research_store\`. The full store is `research.db`; Part B samples go in `sample\research_sample.db`.
2. **Never publish it.** Add guard tests that prove:
   - `db_publication.py` refuses any path under `_research_store` and any file whose schema carries the research-store marker;
   - the dashboard and the owner view never read the research store, except an optional **local-only** owner-view summary section that shows counts only;
   - `.gitignore` and the path guard prevent adding any research-store file to the repository.
3. **Schema** (versioned `research-store-v1`), written through new append-only writers that follow the M03 conventions:

   | Table | Content |
   |---|---|
   | `rs_securities` | CIK, name, security type, exchange, listing and delisting dates |
   | `rs_symbol_history` | symbol ↔ CIK ↔ vendor ids, valid from/to |
   | `rs_bars_daily` | raw OHLCV per vendor, with a `vintage` |
   | `rs_corporate_actions` | splits and dividends, ex/record/pay dates, ratio or amount |
   | `rs_filings_8k` | accession, CIK, form (8-K / 8-K/A), filed date, **acceptance datetime**, amended accession |
   | `rs_filing_items` | accession, item code, mapped event type, map version |
   | `rs_news_headlines` | per D7 |
   | `rs_earnings_events` | derived from item 2.02 |
   | `rs_universe_membership` | date, CIK, symbol, rule version, inputs used |
   | `rs_ingestion_runs` and `rs_ingestion_checkpoints` | ingestion bookkeeping |
   | `rs_data_quality` | quality results |

4. **Point-in-time.** Every fact row carries `source`, `fetched_at` and `knowable_at`:
   - for SEC: the acceptance datetime;
   - for news: `created_at`;
   - for bars: the close time of the bar's session, plus the vendor's publication lag documented in the store.

   Adjusted prices are **derived on read** from raw bars and corporate actions known at the query's as-of time. They are never stored as facts.
5. **Readers** expose `as_of(T)` queries that never return a row with `knowable_at > T`. Test this with planted future rows.
6. **Size estimate.** Document the expected size per source for the full backfill (2016 onward). Check the free disk space of the owner's drive by metadata.

### A2. SEC EDGAR connector (D8)

1. **Backfill path.** Use the quarterly `full-index` (`form.idx` / `master.idx`) for 2016Q1 onward to list 8-K and 8-K/A filings. Then, per filing, use the header (`.hdr.sgml` or the index-headers file) to get the **items** and the **acceptance datetime**. Prefer the fewest requests: document the request count per quarter.
2. **Symbology.** Use the SEC company tickers files and the per-CIK submissions JSON (`data.sec.gov/submissions/CIK##########.json`) for the current symbols and former names. Historical symbol ranges are reconciled with the price vendor in A5.
3. **Rate limit.** A **global token bucket at 8 requests per second**, shared by every SEC call in the process. Back off exponentially on 429 or 403, and stop the run after repeated 403s; the stop must be resumable from checkpoints.
4. **User-Agent.** `Quanonic research <QUANONIC_SEC_CONTACT_EMAIL>`, read from `sec_contact.env`. **Refuse to run if it is missing.** Never log it.
5. **Versioned item map `sec-8k-item-map-v1`.** It covers at least:

   | Item | Meaning |
   |---|---|
   | 1.01 | material agreement |
   | 1.02 | termination of agreement |
   | 1.03 | bankruptcy or receivership |
   | 2.01 | completed acquisition or disposition |
   | 2.02 | results of operations (earnings) |
   | 2.03 | direct financial obligation |
   | 2.05 | exit or restructuring costs |
   | 2.06 | material impairment |
   | 3.01 | delisting notice |
   | 3.02 | unregistered equity sales |
   | 4.01 | auditor change |
   | 4.02 | non-reliance (restatement) |
   | 5.01 | change in control |
   | 5.02 | officer or director change |
   | 5.03 | articles or bylaws |
   | 5.07 | shareholder vote |
   | 7.01 | Reg FD |
   | 8.01 | other events |
   | 9.01 | exhibits |

   Unknown codes are stored as `unmapped`, never guessed.
6. **Amendments.** An 8-K/A links to its original. Each keeps its own `knowable_at`. An amendment never back-dates the original.
7. **Real-time design only.** Polling the EDGAR current-filings feed: write a client with tests on recorded feed samples. **Not scheduled or run in M09.**
8. **Earnings events.** `rs_earnings_events` comes from item 2.02 filings. Record the acceptance datetime and whether it fell before the open, during the session or after the close (US/Eastern, with DST handled).
9. Tests use recorded or synthetic fixtures built from the documented formats. Cover the item parser, amendments, the rate limiter, the 403/429 handling, resume, and PIT.

### A3. Alpaca connectors (D7)

1. **News.** The historical REST endpoint (`/v1beta1/news`), with pagination, symbol and time filters, and `include_content=false`. Store per D7. Run a rate limiter at **≤ 150 requests per minute**; the free plan allows 200.
2. **Bars.** Daily bars with `adjustment=raw`. Use the `feed` parameter allowed by the free plan for historical data: document whether historical SIP is available on the free plan, and verify it in Part B.
3. **Assets and corporate actions.** The assets list, **including inactive assets**, for delisted discovery. The corporate-actions endpoint for splits and dividends. Confirm the endpoint names and the history depth from the public documentation, and record the URLs read.
4. **Real time, design only.** A WebSocket news client skeleton with tests on recorded frames. Not run, not scheduled.
5. **Keys** come from `alpaca.env`. Refuse to run if they are missing. Never log headers.
6. **A `PriceSource` interface.** Alpaca is the first implementation. EODHD must be addable later without changes to the callers. Do **not** implement EODHD in Part A.

### A4. Universe builder (D5)

Build a point-in-time universe rule, versioned `universe-v1`.

**Inputs:** `rs_securities`, `rs_symbol_history` and raw bars.

**Membership on date T** uses only data with `knowable_at ≤ T−1 session`:

- the security type is a common stock on an allowed exchange;
- the prior raw close is at least $5;
- the median dollar volume over the prior 60 sessions is at least $5M;
- names that later delisted are included for the dates on which they qualified.

**Security-type classification** combines the vendor asset attributes with SEC data. Uncertain cases are **flagged and excluded**, with a reason; they are never guessed.

**Tests** use synthetic securities that cover:

- a rename (`FB`→`META` style);
- ticker reuse by a different company;
- a delisting by acquisition;
- a delisting by bankruptcy;
- a reverse split crossing the $5 line;
- an ETF and an ADR, both excluded.

### A5. Backfill orchestrator and runbook (D1)

1. **Command:** `scripts/research_backfill.py`. It supports:
   - `--plan`: a dry-run estimate of requests, time and storage per source, with no calls;
   - `--sample <list>`;
   - `--source sec|alpaca-news|alpaca-bars|alpaca-actions`;
   - `--from` and `--to`;
   - `--resume`.
2. **Behaviour:**
   - idempotent, with checkpoints per source, symbol and period;
   - safe to interrupt at any moment;
   - rate limits per §A2/§A3;
   - every run recorded in `rs_ingestion_runs`;
   - logs with counts only: no secrets and no content bodies.
3. **Write `RUNBOOK_RESEARCH_BACKFILL.md`** for the owner:
   - prerequisites (the secret files and free disk space);
   - keeping the laptop awake (Windows power settings, exact clicks);
   - the exact commands in order, with the expected duration of each;
   - how to see progress, and how to resume after a stop;
   - what to do on 403 or 429;
   - the USB backup of `_research_store` afterwards;
   - what to send the architect at the end.

### A6. Research data-quality report (`research-data-quality-v1`)

The report runs **locally** and is never published. It covers:

- coverage per source and year;
- the delisted share of the universe per year;
- missing sessions and gaps;
- duplicates;
- PIT violations (`knowable_at` after the event time, or bars before listing);
- split or dividend consistency (raw jumps without a recorded action);
- symbol-mapping failures;
- the 8-K item distribution per year;
- headline coverage per symbol;
- the delay between SEC acceptance and the first Benzinga headline, for matched events.

The output is Markdown plus JSON in `_research_store\reports\`. **Counts and rates only.**

### A7. Integration boundary

- **No change** to the production stages or to the production database schema.
- A note `docs/quanonic/research/RESEARCH_STORE_DESIGN.md` explains the store, the PIT rules, the licensing boundary (D2, D3, D7) and how M10 will read it.

### A8. Encrypted publication of the production database (D3)

1. **Publication format `db-publication-v2`.**
   - Encrypt with **AES-256-GCM** through the `cryptography` package, added pinned to `requirements.txt` and to `constraints.txt`.
   - Use a random nonce per publish and a versioned header (magic, format version, key id).
   - Chunk the file if needed for memory. The authentication tag must cover the whole content.
2. **Key.** A 32-byte key from the GitHub secret `DB_ENCRYPTION_KEY` (base64) in the workflows, and from `_secrets\db_encryption.key` locally. The key id is a short hash prefix of the key, never the key itself.
3. **Ledger.** It records **both** the plaintext SHA-256 (content identity, the same meaning as today) and the ciphertext SHA-256 (download integrity), plus the format version. The asset name for v2 uses the plaintext hash with a `.db.enc` suffix.
4. **Download** checks, in order:
   - the ciphertext hash;
   - decryption, which authenticates the content;
   - the plaintext hash.

   Any failure stops the run, with nothing used.

   **Backward compatibility:** download must still accept the **latest v1 plaintext asset**, which is the parent of the first encrypted publish.
5. **Publish fails closed.** With no key, or a malformed key, publish **refuses**: it never uploads plaintext. The compare-and-swap semantics are unchanged.
6. **Workflows.** Only `env:` lines for the download and publish steps (§2.6). Inventory every workflow that downloads or publishes the database: `pipeline.yml`, `daily.yml`, `rebuild_dashboard.yml` and any other.
7. **Local tools.** The owner view builder, the M08 unique-index runbook (`RUNBOOK_UNIQUE_INDEXES.md`, which downloads and publishes) and any local download helper must handle v2 with the local key file. Update that runbook so that it works whether the latest asset is v1 or v2.
8. **Tests:**
   - the round trip;
   - a tampered ciphertext, a wrong key, a truncated file and a wrong header are all rejected;
   - a missing key at publish refuses, with no upload call;
   - downloading a v1 parent works;
   - the v1 → v2 chain transition;
   - the key never appears in logs or exceptions (captured output scanned);
   - the ledger records both hashes.
9. **Write `RUNBOOK_DB_ENCRYPTION_KEY.md`** for the owner. Doing it **before** the merge is mandatory, and the PR checklist will repeat it.
   - Generate the key on the owner's machine **without displaying it**. Use one PowerShell pipeline that writes the key file and sets the secret from that file with `gh secret set DB_ENCRYPTION_KEY --repo mihneapetrustefan-dotcom/MarketLens`. Give exact commands, and verify by metadata only.
   - Store a **second copy** on the USB drive and a third in a password manager if the owner has one. **Losing the key makes every encrypted database unreadable, and the pipeline cannot continue.**
   - How to check that the secret exists without revealing it: `gh secret list`.
10. **Old plaintext assets** stay published. Their deletion is an **owner question**: write a runbook proposal, but do not execute anything.

### A9. M08 carry-overs (D12)

1. **O-M08-14.**
   - Create a new signal-evaluation version, `signal-eval-v2`, beside v1. It never scores a protected horizon; the protected horizons come from the code's own protection definitions.
   - New evaluations use v2. Stored v1 rows stay untouched.
   - The v1 path refuses to score a protected horizon unless `MARKETLENS_ALLOW_PROTECTED_TESTS` is set, which you never set.
   - Add tests. `evaluate_signals.yml` stays undispatched.
2. **O-M08-15.** Exactly one stage owns the `source` of the affected `event.*` feature; the other stops rewriting it. Existing revision rows stay. Add a test that two simulated consecutive runs append **0** revision rows for unchanged values.
3. **P14.** Generate `constraints.txt` from a green CI-parity venv with `pip freeze`. Exclude the project itself, and leave `tzdata` and `certifi` unpinned, with a documented reason. Every workflow install line uses `-c constraints.txt` (§2.6). Add a static test that every install line uses it.
4. **P15.** The stages report counts to `$RUNNER_TEMP/run-metrics/<stage>.json`, **counts only**: events deleted and preserved, feature revisions, signal candidates, created, duplicates and suppressed, predictions written. `run_health_summary.py` reads them, so the `n/a` lines disappear. Test it with fixtures.
5. **O-M08-6(c) and F11.**
   - The data-health and model-monitoring report Markdown and the **uploaded artifacts** become public-safe: counts only, no samples, no `last_error` text, no absolute paths.
   - Inventory every script that the workflows run but that is not yet wrapped by `stage-output-filter-v1`, and wrap them.
   - Add tests.
6. **F12.** `render_page` refuses a payload that has not been projected by `public-view-v1`. Add a test.
7. **`reduce_database_size`.** In `daily.yml` the step refuses every run (no archive directory) and only runs `VACUUM`. Choose the change that keeps **data behaviour identical**; for example, remove the step, or make it an explicit, documented skip. Keep the M03 guard intact, and document the choice.
8. **Local user paths on `main`.** Replace the 7 occurrences with `<user>` or `$env:USERPROFILE`, **except in append-only records**. Leave those, and list them in the register.

### A10. Legacy pipeline health (D13)

Write `LEGACY_HEALTH.md` (report only), covering:

- the failing RSS sources and how often they fail;
- the yfinance symbols that never resolve (BVB tickers, crypto without `-USD`, `BRK.B`);
- the old recommendation backtest, which checks 0 recommendations;
- the missing optional keys (`FINNHUB_API_KEY`, `ALPHA_VANTAGE_API_KEY`).

**No code change.**

### A11. Part A close-out

1. Run CI parity on the merged tree (§2.8). Every test must pass, apart from the known Windows test.
2. Update `CHANGE_MANIFEST.md`, the hashes and `CHECKPOINT.md`.
3. Run the pre-commit scan for secrets, e-mails, local paths and protected names. Run the noreply check.
4. Make **one local commit**: `M09 Part A: research store, SEC/Alpaca connectors, universe, encrypted publication, M08 carry-overs`.
5. Write `PART_A_REPORT.md`.
6. **Do not push.**

### GATE G1: STOP HERE

Set `CHECKPOINT.md` to `Part A complete. Waiting for owner gate G1 (local secret files + architect review)`.

End with a short summary and the exact owner instructions for creating:

- `_secrets\alpaca.env`, with the Alpaca **paper** account API keys, edited in Notepad;
- `_secrets\sec_contact.env`.

Give the exact file format with placeholder values, explain how to verify them by metadata, and remind the owner never to paste keys into the chat. The encryption key runbook is for later, before the merge; it is not needed for Part B.

**Do not start Part B without the exact Part B resume phrase.**

---

## PART B: live samples, verdicts, sync, review and PR

### B0. Re-entry

1. Confirm the branch and that the Part A commit is present.
2. Confirm the secret files **by metadata only**.
3. Re-verify the hashes.

### B1. Live sample (D11)

All writes go to `_research_store\sample\research_sample.db`.

**Budgets (hard caps; stop when reached):**

| Source | Maximum requests |
|---|---|
| SEC | **2,000** |
| Alpaca | **1,500** |

**What to fetch:**

1. **SEC:** the full-index files for 2016Q1, 2021Q1 and 2026Q3. 8-K headers for the filings of the sample CIKs in those quarters.
2. **Sample securities**, about 30:
   - about 15 currently active large and mid caps;
   - **at least 8 delisted** names: acquired, bankrupt, and taken private;
   - 2 renamed tickers;
   - 1 ticker reused by a different company;
   - 2 reverse-split cases;
   - 2 exclusion controls: an ETF and an ADR.

   Choose them from public knowledge, and document why each was chosen.
3. **Alpaca:**
   - daily raw bars for the sample over 2016-01-01 → latest;
   - the assets list including inactive assets;
   - corporate actions for the sample;
   - headlines for the sample over two windows: one month in 2016 and one in 2026.

Record every request count and every error class.

### B2. Verdicts

1. **Price source (D6).**
   - Measure, per delisted sample name, whether Alpaca returns bars for its listed life: full, partial or none. Do the same for symbol continuity across renames.
   - **If coverage is below 95% of the delisted names' listed sessions, recommend EODHD.** Write an owner question with:
     - the measured gap;
     - EODHD's **current** price, read from its public pricing page, with the date read;
     - what changes.
   - **If the owner confirms EODHD in this session** (typing exactly `APPROVE EODHD`) and has created `_secrets\eodhd.env`:
     - implement the EODHD `PriceSource` adapter;
     - run the same sample, within a **500-request** cap;
     - compare.

     Otherwise record the verdict and continue.
2. **News coverage.** Headlines per sample symbol per window; the SEC-to-Benzinga delay for matched 8-K events.
3. **Point-in-time and quality.** Run `research-data-quality-v1` on the sample, and report the results.
4. **Universe.** Apply `universe-v1` to the sample. The exclusion controls must be excluded, and the delisted names included while they qualify.

### B3. Full-backfill plan

Run `research_backfill.py --plan` for the whole universe from 2016 onward, using the sample to calibrate. Report:

- requests, hours and storage per source;
- the disk space needed against the space available;
- the recommended run order.

Update `RUNBOOK_RESEARCH_BACKFILL.md` with these figures.

### B4. Optional real-data cross-check

Only if useful, and only via §2.1(c) and `denylist-reader-v2`: compare the sample's 8-K events and bars against the production database's canonical events and price cache on the overlapping period. Report counts and agreement rates only. Delete the copy afterwards.

### B5. Sync, verification, review, push and PR

1. Run `git fetch` and `git merge origin/main` (a merge commit). Generated `docs/index.html` and `docs/` data conflicts take `origin/main`'s version. **Any other conflict: STOP and report.**
2. Run CI parity on the merged tree (§2.8), the Pages check, `actionlint`, and the exposure audit on a locally built public page. That page is built **outside the repository** from synthetic fixtures, or from §2.1(c).
3. Run the secret and real-data scan over the **full** `origin/main..HEAD` range, plus the noreply check on every commit.
4. **Independent read-only review.** A fresh reviewer with no edit tools reads the diff, this prompt and the records. It checks:
   - no guard is weakened;
   - the workflow changes are exactly the §2.6 set;
   - publish can never upload plaintext;
   - the research store can never be published or committed;
   - the production pipeline does not ingest M09 data;
   - no secret, e-mail, local user path or licensed content is in the range;
   - every claim in the report has evidence.

   Fix the confirmed findings with tests, then re-run step 2.
5. **Pre-push summary.** Show the owner:
   - the commit list and the diff stat;
   - the scan results and the CI-parity result;
   - the review verdict;
   - whether `origin/main` has moved.

   Then wait for exactly `APPROVE M09 PUSH`.
6. Push, then open the PR with the title `Quanonic M09: research data store, SEC/Alpaca connectors, encrypted DB publication`. **Never merge it.**
7. The PR body must contain this **post-merge checklist, in this order:**
   1. **BEFORE merging:** create the encryption key and the GitHub secret, plus the USB backup, following `RUNBOOK_DB_ENCRYPTION_KEY.md`. Verify with `gh secret list`.
   2. Merge. Then watch the first `daily.yml` run: an encrypted publish (`.db.enc`), the ledger with both hashes, a green run.
   3. Watch the next `pipeline.yml` run: it downloads the encrypted asset.
   4. Run the full research backfill, following `RUNBOOK_RESEARCH_BACKFILL.md`, then back it up to USB.
   5. **Owner decision:** delete the old plaintext assets (proposal runbook only).
   6. The O-M08-13 check after a full `pipeline.yml` run (D15), and the M08 unique-index migration (updated runbook), if not already done.
8. Write `00_MISSION_REPORT.md`:
   - what was accomplished;
   - the components;
   - what the tests prove and what remains unverified;
   - the sample verdicts with numbers;
   - the owner questions with recommendations;
   - the post-merge checklist.

   Update `CHECKPOINT.md`.

---

## Stop conditions (halt the current part and report)

- A protected path would have to be read.
- An unexpected uncommitted change, or a stash-pop conflict.
- Any request that would exceed a budget or the SEC rate.
- Repeated 403s from a vendor.
- Any path by which plaintext could be published.
- A secret value appears in any output.
- A non-generated merge conflict.
- A noreply failure.
- A scan hit that is not a false positive.
- A test failure that you cannot fix without weakening a guard.
- Any action that would need a forbidden git operation or a workflow change outside §2.6.
