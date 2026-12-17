# QUANONIC — Mission M10A2: Listing-evidence repair (class-aware security master)

> Copy of the mission prompt as issued on 2026-12-15, kept verbatim. It names no local user (it writes
> `%USERPROFILE%`), so nothing was replaced. Owner decisions taken after it was issued are in `OWNER_QUESTIONS.md`.

**Issued:** 2026-12-15 by the project architect, on behalf of the owner.
**Repository:** `mihneapetrustefan-dotcom/MarketLens` (PUBLIC). Technical identity stays **MarketLens**; never rename packages, paths or identifiers.
**Local checkout:** `%USERPROFILE%\Documents\marketlens\claude code` (write `<user>` in every committed document; never write the Windows user name).
**Mission ID:** `M10A2`. **Mission folder:** `docs/quanonic/missions/M10A2_listing_evidence_<YYYY_MM_DD>/` (date = the day Part A starts).
**Structure:** Part A (offline) → **Gate G1** (architect review, hard stop) → Part B (live sample re-verification, CI parity, independent review, push approval, PR).

Read this whole prompt before acting. Where this prompt and an earlier mission prompt disagree, this prompt wins, **except** that a safety rule always resolves to the stricter of the two.

---

## 0. Role, owner and stop conditions

- You are Claude Code, implementing on the owner's laptop (Windows 11, PowerShell). The owner is not deeply technical; the architect reviews your reports.
- You make **no owner decisions**. When a choice is not settled by this prompt, record it in `OWNER_QUESTIONS.md` with options, costs and your recommendation, and continue with work that does not depend on it. If the open choice blocks progress, stop at the next checkpoint and report.
- **Hard stops** (write `CHECKPOINT.md`, report, wait):
  1. Gate G1 at the end of Part A.
  2. Any need to touch protected data, a workflow, a secret, a setting, a release or an asset.
  3. Any change that would alter the raw-fact schema or meaning of the **backfill steps already allowed on `main`** (see §4.3).
  4. Any conflict between an accepted owner decision (§3) and the class-aware rules of this mission.
  5. A live vendor budget that would be exceeded.
  6. Before any `git push`: wait for the exact phrase `APPROVE M10A2 PUSH`.
- **Battery constraint.** The laptop runs on battery in daytime sessions of 6–7 hours and is never left plugged in unattended. Checkpoint at least after every work package and after every live-call batch, so that `Resume Mission M10A2 from CHECKPOINT.md under exactly the same rules.` (or `... Part B ...`) can continue cleanly after a shutdown.

## 1. Context (facts you may rely on)

- **M10A merged** in PR #8 (merge commit `a0b676ef62f2159dcda8e1b2d9d242512127f603`, 2026-12-15). It delivered `research-store-v2` (additive), `security-master-v2` from SEC listing forms, per-security `asof` bars v2, corporate actions v2, `delisting-return-v1`, `universe-v2`, the decision clock (SEC acceptance + 2 min, exchange calendar), entry variants A/B/C, `event-study-v2`, `backtest-v2`, `ibkr-tiered-v1`, the **holdout seal** (2025-12-01 → 2026-11-30), the pre-registration draft `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` (hash **not** recorded yet), the one-time unseal tool, the stage-gate evaluator, backfill v2 sources and a battery-session runbook.
- **The M10A mission records are uncommitted** in the local working tree (from the M10A branch). M10A2 commits them first (§5, A0).
- **Production:** `daily.yml` and `pipeline.yml` are green; the full `pipeline.yml` run 49126298819 (2026-12-13) made 51 Polygon requests with no 403 (D15 / O-M08-13 resolved). That run logged one instrument with a split-related price-base break whose stored series was not extended; this is recorded as **O-M10A2-1** for a later mission. **Out of scope here**; do not investigate it (it would require production data).
- **Q-M10A-15 (critical), established by the M10A live sample:**
  - Form 25, 25-NSE, 15-*, 8-A12B and CERT* forms carry **no class**; most concern notes or preferred shares.
  - The `dei-cover-v1` parser **misaligns multi-class covers**: JPM is cut into segments; XOM is never a member; AAPL and MSFT show NYSE; Sprint received SentinelOne's bars.
  - Junk symbols are accepted as links (`*`, U+FFFD replacement character).
  - `class-key-v1` splits META on par-value wording.
  - The Form 25 + 10-day rule is consistent.
  - The strict universe is empty before mid-2019 (the dei cover-tagging era); static-reference adds very little before 2019.
- Alpaca bars cover 99.2% of listed sessions of delisted names (EODHD not needed). Benzinga news via Alpaca starts 2026-04-29; the SEC acceptance time is the event clock.

## 2. Safety perimeter (binding; incorporates the M10A prompt §2)

The full §2 of the M10A mission prompt, as stored in the M10A mission folder (`docs/quanonic/missions/M10A_*/MISSION_PROMPT.md`), is incorporated by reference. Read it at A0. Where it and the list below differ, apply the stricter rule.

**2.1 Protected data — never open, read, query, hash, copy, grep, or use as fixtures:**
- `data/marketlens.db`, `data/marketlens_corpus_v2.db`;
- `research/protected_tests/`, `data/capture/`;
- the D20 labels and predictors, `exp-d20-reversal-anchor-v2-protected`, any `market.return_60d` values;
- the T6B, T7, V4 and run #19 artifacts, including `docs/QUANT_MODELS_V4_*`;
- snapshots and `docs/recovery/`.

No local `*.db`, `*.sqlite`, `*.sqlite3` may be opened except: synthetic test databases; the research store through its own reader/writer only; a read-only copy of a published asset through `denylist-reader-v2` only. Integrity checks use metadata only.

**2.2 Searches** only in `src/`, `scripts/`, `tests/`, `.github/`, `docs/quanonic/`. Always exclude `*t7*`, `*t8*`, `*v4_*`, `*_v4_*`, the protected baseline files, `tests/adaptive/` and the protected-touching test modules.

**2.3 Execution**
- Never run production stages 4–9, 14, 15, 16, 6b, 8b or 11b, nor anything that trains, predicts, trades, publishes, captures or touches IBKR.
- Never dispatch, re-run or cancel workflows. Never dispatch `evaluate_signals.yml`.
- No releases, no assets, no asset deletion, no ledger writes. No settings, secrets, variables or rulesets.
- Network: read-only `gh`, package indexes, public docs; vendor calls (SEC EDGAR, Alpaca) **only** inside the Part B budget in §8.2.
- **Never run the superseded M09 `alpaca-bars` step.** Never run any backfill step against the main research store (`_research_store\` outside `sample\`). The owner runs the real backfill separately.

**2.4 Secrets**
- Never print or set: `MARKETLENS_ALLOW_REAL_ORDERS`, `IBKR_PAPER_ORDERING_ENABLED`, `IBKR_ENABLED`, `QUANT_PIT_PATH`, `MARKETLENS_ALLOW_PROTECTED_TESTS`, `SMTP_*`, `ALERT_EMAIL_TO`.
- Never print or read into the conversation any key, the DB encryption key, or the SEC contact e-mail. Code may load them from `%USERPROFILE%\Documents\marketlens\_secrets\` at run time; you check those files **by metadata only** (exists, size). Account identifiers are written `[REDACTED]`.
- The repository is public: before any push, scan the **full commit range** for secrets, user paths, e-mail addresses other than the noreply address, account identifiers and research-store data.

**2.5 Methodology freezes**
- Do not touch `fusion_timeline`. Do not enable `QUANT_PIT_PATH`. Do not promote opt-in versions.
- Append-only records stay append-only.
- Never weaken any M02–M10A guard: `denylist-reader-v2`, `public-view-v1`, `stage-output-filter-v1`, the P7 criterion, the §52 leakage guards, protection rule v2, the research-store guards, `db-publication-v2` fail-closed, the **holdout seal**, the **pre-registration hash check**.
- The production pipeline never ingests research-store data. Research outputs stay **local only**: never committed, never published. Fixtures are synthetic or are minimal, hand-trimmed public SEC cover snippets (a few KB each, no research-store content).
- **Version discipline:** never change the semantics of a version id whose outputs already exist in any store (sample stores included). New behaviour gets a new id; old outputs are labelled superseded and **refused** by the new engines, exactly as `bars-v1-unscoped` is refused today. Record every old→new mapping in `CHANGE_MANIFEST.md`.

**2.6 Workflows:** no change to any file under `.github/`. None is approved for this mission.

**2.7 Git**
- Allowed: `git fetch`; a branch from `origin/main`; local commits; `git stash push -- <paths>` / `git stash pop` for A0 only; `git merge origin/main` (merge commit); after `APPROVE M10A2 PUSH`: `git push -u origin <branch>` and `gh pr create`.
- Forbidden: force, rebase, reset, `--no-verify`, amending pushed commits, tags, `core.autocrlf` changes, pushing to `main`, merging a PR, deleting branches.
- Before **every** commit: verify that the repository-level `user.email` is the GitHub noreply address and that the commit author/committer will use it (GH007 otherwise).
- Branch name: follow the pattern of previous mission branches (inspect `git branch -r`); default `quanonic/m10a2-listing-evidence`.

**2.8 CI parity (on the merged tree):** a data-free copy of `origin/main` merged with the branch; a fresh venv from `requirements.txt` + `constraints.txt`; the exact `tests.yml` test command plus the registry-collision check. The only accepted non-ok is the Windows capture-lock test `tests.capture.test_supervisor_25_9g…test_second_supervisor_is_refused`. Re-verify if `origin/main` moves.

## 3. Owner decisions in force (approved 2026-12-15, "da la toate")

| # | Decision | Effect in M10A2 |
|---|---|---|
| Q-M10A-15 | Fix listing evidence in M10A2 before the held backfill steps; scope as §6. Option (b) (fetching the Form 25 and 8-A12B documents) is decided **after** the full L1+L2 counts. | Implement §6; build the counting tool for (b) (WP8); do **not** implement (b). |
| Q-M10A-5 | Universe: **strict** is the primary family, effective development period stated **from 2019-07**; **static-reference** is a labelled secondary family. Not option (d). Confirmed after M10A2 evidence. | Family labels in the universe; evidence table (WP9); pre-registration draft records it as *provisional, to be confirmed at M10B start*. |
| Q-M10A-11 | Direction from the development-data sign, two-sided test counted as a variant. Short-sign types are evaluated on the **long/short (paper)** variant and marked *not tradeable with real money until a margin account exists*. | Pre-registration draft + stage-gate evaluator flag (WP10). |
| Q-M10A-16 | Conservative deflated-Sharpe trial count across **every** pre-registration hash. | Pre-registration draft + evaluator (WP10). |
| Q-M10A-9 | The 300-event minimum also applies to volatility hypotheses. | Pre-registration draft + evaluator (WP10). |
| Q-M10A-1, 2, 4, 7, 8, 10, 12, 13, 14, 17 | Accept Claude Code's M10A recommendations exactly as written in the M10A `OWNER_QUESTIONS.md` (summary: conservative exchange and TAF fees; keep L2; multi-class shared interval; filed-date EOD rule; the placebo rule; 4 positions at 25%; long/short secondary with borrow modelled before any short; a pointer line in the M09 runbook; keep the GitHub handle in records). | Apply each as recorded (WP10). **Special check:** if the accepted "multi-class shared interval" rule conflicts with the class-aware rules of §6, do **not** choose silently: implement the class-aware rule behind the conflict point, record the conflict in `OWNER_QUESTIONS.md` and raise it at G1. |

## 4. Objectives and non-goals

**4.1 Objective.** A point-in-time, class-aware security master and a universe that the M10A live sample can no longer break: one correct membership series per listed common-stock class, with the right exchange, the right symbol over time, no junk links, no cross-issuer bars, and closures only on evidence that applies to that class.

**4.2 Non-goals.** No real backfill. No option (b). No M10B study, no pre-registration hash, no unseal. No production pipeline change. No O-M10A2-1 work. No workflow change.

**4.3 Backfill compatibility (hard constraint).** The owner may run these steps on `main` **while M10A2 is in progress**: SEC 8-K `--source sec --from 2016-01-01`; listing forms `--steps index,submissions`; `alpaca-actions-v2`. M10A2 must keep their raw facts valid and reusable: do not change their table schemas, keys or meaning. New logic consumes those raw facts; it does not rewrite them. If a change is truly unavoidable, hard stop (§0) before making it.

## 5. Part A0 — pre-flight and records (before any code change)

1. Read: this prompt; the M10A `MISSION_PROMPT.md` §2; M10A `OWNER_QUESTIONS.md`, `00_MISSION_REPORT.md`, `PART_A_REPORT.md`; the research-store v2 docs, the battery-session backfill runbook, and the M10A data-quality report v2 (counts only).
2. `git status --porcelain`. Expected: only uncommitted files under the M10A mission folder (`docs/quanonic/missions/M10A_*/`). If anything else is modified or untracked (other than git-ignored paths), **stop and report**; do not stash it.
3. `git stash push -- <exactly those M10A record paths>`; `git fetch origin`; `git switch -c <branch> origin/main`; `git stash pop`. On any conflict: stop.
4. Review the M10A record rows for user paths, secrets and data; replace user paths with `<user>`. Noreply check. Commit: `M10A: post-merge mission records`.
5. Create the M10A2 mission folder with `CHECKPOINT.md`, `CHANGE_MANIFEST.md`, `BASELINE_HASHES.md` (hashes of the source files you will touch, metadata only), `OWNER_QUESTIONS.md`, `COMMIT_RECORD.md`, `evidence/`, and `MISSION_PROMPT.md` (this prompt, user paths replaced by `<user>`).
6. Create or verify the git-ignored `.venv`; install with `-r requirements.txt -c constraints.txt`. Confirm the `_secrets` files by metadata only.
7. Baseline: run the full `tests.yml` test command on the branch and record the result (counts, non-ok list).

## 6. Part A — work packages (offline; synthetic and fixture data only)

Locate existing code by searching only the allowed paths (§2.2). For each WP: implement, unit-test, update docs under `docs/quanonic/`, update `CHANGE_MANIFEST.md`, checkpoint.

### WP1 — `dei-cover-v2` (per-class cover parser)
- Extract, **per class**, the cover facts: class title (`dei:Security12bTitle`; also `dei:Security12gTitle` as non-exchange evidence), trading symbol (`dei:TradingSymbol`), exchange (`dei:SecurityExchangeName`), and `dei:NoTradingSymbolFlag`.
- **Alignment is by XBRL context**, never by position: the three facts of one class share the same context / the same member of the class-of-stock axis (`us-gaap:StatementClassOfStockAxis` or the filer's equivalent). A fact without a resolvable class context is aligned only when the cover has exactly one class; otherwise it is recorded as `unaligned` evidence and **never** creates membership.
- Sources in order: the filing's XBRL instance; **fallback** to inline XBRL (`ix:nonNumeric` with `contextRef`) in the primary document. Record which source was used.
- Each parsed row carries: CIK, accession, form, filing date, SEC acceptance time, `known_asof` (acceptance time), class title raw, symbol raw, exchange raw, alignment status, source, parser version.
- Fixtures must include: single class; multi-class with notes and preferred lines interleaved (JPM-like); two listed common classes (Alphabet-like, Berkshire-like); facts listed in a different order from their contexts (the v1 failure mode); missing symbol with `NoTradingSymbolFlag`; malformed or empty values.

### WP2 — `symbol-validity-v1`
- A pure, documented rule deciding whether a raw symbol may form a link. Accept the normal US listed forms (letters, optionally one class suffix with `.` or `-`, e.g. `BRK.B`, `BF-B`); normalize case and whitespace; one canonical internal form.
- Reject with a recorded reason: `*`, U+FFFD and any non-printable or non-ASCII character, empty, `N/A`/`NONE`/`-`, values longer than the rule allows, values containing spaces after normalization, and anything the rule cannot classify. Rejected rows stay as evidence, never as links.
- Whether a line is a common stock is decided by the **class title** (WP3), not by the symbol.

### WP3 — `class-key-v2`
- A stable key per (CIK, class), computed **only from cover facts knowable at the start of each segment** (point-in-time; no look-ahead).
- Normalize the class title: case, punctuation, whitespace, and **strip par-value and nominal-value wording** (e.g. "par value $0.000006 per share") so META's Class A common stock never splits on wording.
- Classify each class as `common` / `preferred_or_depositary` / `notes_or_debt` / `warrant_or_right` / `unit` / `other`, by a documented rule with fixtures. Only `common` can be a universe member; the rest are evidence.
- A **symbol change within the same (CIK, class-key)** (e.g. FB → META) is a rename: the link continues; it is never a cessation.

### WP4 — `security-master-v3` (class-aware segments)
- One segment = one listed common class of one issuer over a continuous interval, with the symbol and exchange **as of each date** (symbol and exchange histories inside the segment).
- **Opening** a segment: a cover listing of that common class (WP1–WP3). Static-reference evidence may open a segment only in the labelled secondary family.
- **Closing** a common-stock segment requires either:
  (a) **cessation of its own class**: a later fetched cover of the same issuer that no longer lists that class under any symbol, inside fetched coverage (WP5); or
  (b) an 8-K with Item 2.01 or 3.01 **and** no later cover listing that class.
- Form 25, 25-NSE, 15-*, CERT*, 8-A12B and similar forms are **evidence only**: they never close (or open) a common-stock segment on their own. Keep the Form 25 + 10-day timing rule as the **dating** rule when a Form 25 corroborates a closure established by (a) or (b).
- **Point-in-time and the seal:** every segment boundary records the evidence accession and its `known_asof`. The development-period master reads only filings accepted on or before 2025-11-30. A closure that could only be confirmed with sealed evidence is marked `closure_unconfirmed_sealed` and handled by a documented conservative rule (state it, test it, raise it at G1 if you are unsure). Re-use the existing seal enforcement; add seal tests for every new read path, including all date encodings (`2025-11-30`, `20251130`, datetime with time zone, epoch, and SEC accession-date forms).
- Exchanges come from the per-class cover (AAPL and MSFT must resolve to Nasdaq).
- **Symbol reuse across issuers** (Sprint `S` until its 2020 merger; SentinelOne `S` from 2021) can never join segments of different (CIK, class-key). Links are keyed by (CIK, class-key, segment), never by symbol alone.
- `security-master-v2` outputs are labelled superseded and refused by the new universe.

### WP5 — `cessation-coverage-v1`
- Build a coverage map per issuer from the fetched raw facts (index + submissions): which periods have fetched filings that could carry a cover.
- "Absence of a class" counts as cessation **only** inside fetched coverage. Gaps in coverage are recorded as `coverage_gap` and never close a segment.

### WP6 — bars scoping (`bars-window-v2` on top of the existing `asof` bars v2)
- Fetch window: from **90 calendar days before the first link** of a segment (enough for the 60-session liquidity median and pre-event volatility) to the segment end.
- **One series per (link, segment)**, stored with `asof`; a bar may never be attached to a different (CIK, class-key, segment).
- Re-use the existing Alpaca bars connector logic; add the scoping and its tests. Do not touch the M09 `alpaca-bars` step except to keep it refused.

### WP7 — `bar-validation-v2`, enforced by the universe
- Checks per series, each with a recorded reason: non-positive prices; zero-volume runs above a documented length; session coverage below a documented share of exchange sessions inside the segment; unexplained price discontinuities not matched by a corporate action (split ratios from corporate actions v2); a discontinuity at a segment boundary or link change (symbol-reuse signature); bars outside the segment window.
- The universe admits a security on a date only if its series passes; failures are counted per reason in the quality report.
- If the existing `universe-v2` already has persisted outputs in any store, the new behaviour is `universe-v3` (version discipline §2.5); state the mapping.

### WP8 — counts for option (b) (tool only; no fetching of Form 25 / 8-A12B documents)
- A read-only report over whatever L1 (index) and L2 (submissions) facts exist in a given store: counts of Form 25 / 25-NSE / 8-A12B filings by year, how many fall on issuers with a common-stock segment, how many segments lack a corroborating Form 25, and the **estimated SEC request count and battery-session time** for option (b) at ≤ 8 req/s.
- Run it on the sample store only in Part B; the owner runs it on the main store after the allowed backfill steps finish.

### WP9 — universe families and evidence
- Strict family (primary) and static-reference family (secondary), explicitly labelled in every output and report.
- An evidence table generator: members per month by family, the first month the strict family is non-empty, segments per issuer, closures by rule (a)/(b), `coverage_gap` and `closure_unconfirmed_sealed` counts, bar-validation failures by reason. Counts only; no prices, no identifiers beyond tickers of the regression set (§8.3) in committed documents.

### WP10 — decisions, pre-registration draft and runbook
- Update the pre-registration **draft** `M10B_STAGE_B_PREREG.md` with Q-M10A-5 (provisional), -9, -11, -16, marked "owner-approved 2026-12-15". **Do not compute or record its hash.**
- Stage-gate evaluator: 300-event minimum for volatility hypotheses; short-sign types evaluated on the long/short paper variant and flagged not real-money-tradeable; conservative deflated-Sharpe trial count across all pre-registration hashes. Version-bump if persisted outputs exist.
- Apply Q-M10A-1, 2, 4, 7, 8, 10, 12, 13, 14, 17 as recorded (cost model version bump if fees change; the M09 runbook pointer line; etc.).
- Update the battery-session backfill runbook: the held steps (cover L3 with `dei-cover-v2`, master builds v3, bars scoping, universe, subtype documents restricted to universe members on the decision date — `subtype-scope-v2`) become **runnable only after M10A2 is merged**; give exact commands, resume behaviour, expected request counts and session estimates; keep "never run M09 `alpaca-bars`".
- Update the local "Research (local)" owner-view section only if its inputs changed; it stays local.

## 7. Part A close — verification and Gate G1

1. Full test suite on the branch; then **CI parity on the merged tree** (§2.8). Record both.
2. Synthetic end-to-end run: a small synthetic store covering every regression pattern of §8.3 (multi-class cover, interleaved notes/preferred, junk symbols, par-wording variants, rename, symbol reuse, coverage gap, sealed-closure case) through cover → master v3 → bars scoping → validation → universe. Show before/after (v2 vs v3 logic) on that synthetic store.
3. Write `PART_A_REPORT.md`: what was built (with version ids), tests and parity results, the backfill-compatibility statement (§4.3: which raw-fact tables were read, confirmation that none changed), every open question, and the **exact Part B plan with request estimates**.
4. Local commits for Part A (noreply check each time). **No push.**
5. **STOP at G1.** Tell the owner: "Part A complete. Send PART_A_REPORT.md and the mission folder zip to the architect." Continue to Part B only after the owner pastes `APPROVE M10A2 PART B` (possibly with an addendum, which then becomes part of this prompt).

## 8. Part B — live sample re-verification, review, push

### 8.1 Store
Use a **new** sample store under `%USERPROFILE%\Documents\marketlens\_research_store\sample\` (name it `m10a2_sample`), never the main store. Re-use already-fetched M10A sample raw facts by copy only if the store tooling supports it read-only; otherwise fetch within budget.

### 8.2 Budget (hard caps; abort and checkpoint if reached)
- SEC EDGAR: ≤ 8 requests/s, ≤ **15,000** requests in total, contact header from the secrets file (never printed).
- Alpaca (paper keys, data endpoints only): ≤ **3,000** requests in total.
- No other vendors. Work in resumable batches; checkpoint after each batch.

### 8.3 Sample and regression set
The M10A sample issuer set, plus this regression set. The "expected" column is what the evidence should show; **verify it from the evidence**, never hard-code it into rules or tests that run on real data.

| Case | Expected outcome |
|---|---|
| JPM | One continuous common-stock segment in the development period, NYSE; its preferred/depositary and notes lines are evidence only, never members. |
| XOM | Member, NYSE. |
| AAPL, MSFT | Members, Nasdaq. |
| META (FB → META, 2022) | One Class A common segment; the symbol change is a rename, not a cessation; no split on par-value wording; Class B never a member. |
| Sprint Corp (`S`) and SentinelOne (`S`) | Separate (CIK, class-key) links; Sprint's segment ends around its 2020 merger; SentinelOne's starts at its 2021 listing; neither ever carries the other's bars. |
| Alphabet (GOOGL, GOOG) | Two listed common classes, two segments, Nasdaq. |
| Berkshire (BRK.A, BRK.B) | Two listed common classes, NYSE; dotted class symbols pass `symbol-validity-v1`. |
| Delisted names from the M09/M10A sample | Closures by rule (a)/(b), dated consistently with Form 25 + 10 days where a Form 25 exists; report the date differences. |
| Junk symbols seen in M10A (`*`, U+FFFD) | Rejected with reason; zero links. |

### 8.4 Outputs
- Before/after tables (M10A logic vs M10A2 logic) on the sample for: members per month by family, first non-empty strict month, segments per issuer, exchange per regression issuer, junk links, cross-issuer bar assignments, bar-validation failures by reason.
- WP8 (b)-counts on the sample store, with the extrapolated full-market estimate clearly labelled as an estimate.
- Everything stays local. Committed documents carry counts and regression-set tickers only.
- Record a pass/fail per regression case in `evidence/`. A failing case is a defect to fix (then re-verify), unless it is an evidence limitation, which you document with proof.

### 8.5 Sync, review, push
1. `git fetch`; if `origin/main` moved, `git merge origin/main` (merge commit) and redo CI parity.
2. **Independent read-only review** by a separate agent that has not seen the implementation reasoning: it reads the diff, this prompt and the evidence; it checks the seal on every new path (all date encodings), point-in-time correctness of class keys and closures, the symbol-reuse barrier, version discipline, §4.3 compatibility, the safety perimeter and secrets. Fix every confirmed defect, re-test, and record findings and fixes in `evidence/independent_review.md`.
3. Full-range public-repo scan (§2.4).
4. Write the **pre-push summary**: branch, commits (hash, message), files changed by area, test and parity results, review findings, scan result, open questions. Write `00_MISSION_REPORT.md` and `COMMIT_RECORD.md` (rows for the push itself stay uncommitted for M10B's A0).
5. **Stop and wait for `APPROVE M10A2 PUSH`.** Then push and `gh pr create` (title `Quanonic M10A2: class-aware listing evidence, security-master-v3, bar validation`; body = pre-push summary, no secrets, no user paths). Report the PR number and the CI status. Never merge.

## 9. Records and resumability

- Mission folder files: `CHECKPOINT.md`, `CHANGE_MANIFEST.md`, `BASELINE_HASHES.md`, `POSTFLIGHT_HASHES.md`, `OWNER_QUESTIONS.md`, `COMMIT_RECORD.md`, `PART_A_REPORT.md`, `00_MISSION_REPORT.md`, `evidence/`, `MISSION_PROMPT.md`.
- `CHECKPOINT.md` always states: current part and WP, last completed step, next step, live budget used so far, uncommitted paths, and the exact resume phrase.
- Resume phrases: `Resume Mission M10A2 from CHECKPOINT.md under exactly the same rules.` and `Resume Mission M10A2 Part B from CHECKPOINT.md under exactly the same rules.`

## 10. Final report format (`00_MISSION_REPORT.md`)

1. Summary in five lines.
2. What was built, with version ids and the old→new mapping.
3. Regression-set results (pass/fail with evidence pointers).
4. Before/after sample tables (counts).
5. Tests: suite and CI-parity results; the accepted non-ok only.
6. Independent review: findings and fixes.
7. What is verified vs. what remains unverified (be explicit: sample-level evidence does not prove full-market behaviour).
8. Option (b) counts and estimate; the decision is the owner's.
9. Updated backfill instructions for the held steps (runnable only after merge).
10. Open questions and carried items (including O-M10A2-1, untouched).
