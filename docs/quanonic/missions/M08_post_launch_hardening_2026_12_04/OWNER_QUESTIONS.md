# M08 — Owner questions

Anything not in the brief's decision table is **not approved**; each question below says what is needed, the options
and a recommendation. Nothing here has been decided or executed on the owner's behalf. Priority: HIGH / MEDIUM / LOW.

---

## O-M08-1 — HIGH PRIORITY: protected D20 content is publicly exposed on the live dashboard and in git history

**What (counts and locations only; no value was printed or viewed).** The A9.3 audit
(`python scripts/public_exposure_audit.py`, rule `public-exposure-v1`) of the published `docs/index.html` at `origin/main`
`a7a5cc7` found **4 NEVER-class hits** in the embedded dashboard data:

| JSON path | Pattern | Count | What it means |
|---|---|---|---|
| `D.experiments.listing[*][*]` | `protected_experiment_id` | 2 | rows of the experiments table belonging to the protected D20 study (its id appears in 2 rows; the rows also carry those experiments' result fields) |
| `D.impact.by_window[*][*]` | `protected_window_value` | 1 | an event-impact row for a protected window (d20/d60), i.e. aggregated returns at the protected horizon |
| `D.research.feature_coverage[*][*]` | `protected_predictor` | 1 | the coverage row of the protected predictor |

`docs/signals.html`: 0 hits. Template (code) part of the page: 0 hits.

**Where.** The live GitHub Pages site (served from `docs/` on `main`) and every commit of `docs/index.html` since the
first appearance.

**Since when (git metadata, first-parent history of `docs/index.html`, 442 versions bisected; scanner counts only).**

| Content | Last version without it | First version with it |
|---|---|---|
| protected window row + protected predictor row | `5e68dfc23e` (2026-08-30) | **`54406f74c2`, 2026-08-31T08:32:43Z** |
| protected experiment rows | `83193dd1a8` (2026-09-19) | **`cf102c304e`, 2026-09-20T07:30:12Z** |

**Fixed in M08 (implemented locally, TESTED on synthetic data, not deployed).** The generator can no longer emit this:
each collector excludes protected rows in its SQL (`exclusion_predicate`, protection rule v2), the research lab no
longer reads the protected-windows table, and the whole payload passes `sanitize_public_payload()` before it is
written (defence in depth); tests in `tests/safety/test_m08_dashboard_exposure.py`. The live page changes only when a
workflow regenerates it **after the merge**. As the brief requires, no published file was edited or deleted and no
history was rewritten.

**Second finding (A9.4.1, found while fixing the first).** More collectors read tables that the rule constrains, but
without its predicate:

- signals, outcomes, attribution, trading memory, research lab and challengers;
- the observation count, model promotions, backtests, execution, broker detail, operations, paper and trading loop.

Rows *linked* to the protected study carry **no protected marker** in their own values, for example:

- signals derived from a protected model, and their outcomes, attributions and experiences;
- memory patterns conditioned on a protected model or horizon;
- research and challenger rows of a protected experiment.

So the audit above **cannot count them** on the published page. Whether such rows are on the live page is
**NOT VERIFIED** either way. Checking needs the real database, through the read-only denylist path in Part B.

These collectors are fixed the same way: every query now carries the predicate (implemented locally, TESTED with
planted synthetic rows plus a structural guard, not deployed).

The same audit now also decodes JSON-encoded strings. Re-run on the published page, it found no hit beyond the 4
above. Decisions 1–3 below apply unchanged; for decision 3, assume these linked rows were visible too.

**Decisions needed (owner + architect):**

1. **Live page.** Options: (a) wait for the first scheduled run after the merge (`daily.yml` or `pipeline.yml`
   regenerates `docs/index.html`); (b) right after the merge, run *Actions → Rebuild Dashboard (All Phases) → Run workflow* (branch `main`) once
   (`rebuild_dashboard.yml`).
   **Recommendation: (b)**, so the live page is clean within minutes of the merge (it only rebuilds the page from the
   published database; it does not run the pipeline).
2. **Git history.** Options: (a) leave history as it is (the generator fix stops new exposure); (b) rewrite history
   of `docs/index.html` (e.g. `git filter-repo`) and force-push `main` — destructive, breaks every clone and open
   branch, needs ruleset changes, and cannot remove copies already fetched, cached or forked during three months of
   public exposure. **Recommendation: (a)**, and record the exposure in the register (done in M08).
3. **Research integrity of the protected study.** The protected D20 study's experiment rows (including their result
   fields) and the protected-horizon impact row have been publicly visible since 2026-08-31 / 2026-09-20. Whether the
   study can still be treated as blind (unseen) is a methodology decision. **Recommendation:** the architect treats the
   D20 protected test as *potentially seen* from 2026-08-31 and records that in the pre-registration notes before any
   future unblinding; no code change depends on this.

---

## O-M08-2 — MEDIUM: Security Guidance plugin reviewers could read protected files if credentials appear

**Finding (A1, `SECURITY_GUIDANCE_CHECK.md`).** The plugin's commit/push/Stop reviewers run an agent with
Read/Grep/Glob over the whole checkout, without this repository's `CLAUDE.md` rules, and send what they read to the
Anthropic API. **Today they are inactive** on this machine (no API credential and no signed-in `claude` CLI; verified
in the plugin log), so nothing is sent. They become active the day Claude Code gets an API key, or a `claude` CLI is
installed at `~/.local/bin/claude` and signed in. Then a review could open `research/protected_tests/ledger.jsonl`, the
`docs/QUANT_MODELS_V4_*` files or `docs/recovery/`.

**Options** (all are owner settings; M08 changes none):

- (a) Keep as is and re-check whenever credentials change.
- (b) Turn off only the LLM reviews, keeping the edit-time pattern warnings: add
  `"env": {"ENABLE_CODE_SECURITY_REVIEW": "0"}` to the Claude Code user settings file
  `%USERPROFILE%\.claude\settings.json` (all projects of this Windows user), then start a new session. A project-only
  alternative is `.claude\settings.local.json` in the checkout, but that path is **not** git-ignored in this
  repository today, so it could be committed by accident (not recommended without a `.gitignore` line). Expected
  effect (plugin code, `_llm_review_off`): the plugin log shows `LLM review disabled` instead of running a review.
- (c) Keep reviews but point them at a data-free copy: set `SG_AGENTIC_CONTEXT_DIR` to the CI-parity copy folder (must
  be rebuilt for every review; fragile).

**Recommendation: (b)** — the protected data rules are absolute and the reviewers cannot be told about them; the
pattern warnings (which stay on) are local only. Revisit when the plugin can honour an exclusion list.

---

## O-M08-3 — LOW: pin the transitive dependencies with a constraints file?

A4 pinned only numpy (brief A4.4). 22 transitive packages remain unpinned (`DEPENDENCY_AUDIT.md` §2); `idna` already
drifted between 2026-12-03 (3.20) and 2026-12-04 (3.21). **Options:** (a) leave them; (b) add a
`constraints.txt` generated from a green CI-parity venv (`pip freeze`), and change `tests.yml`'s install line to
`pip install -r requirements.txt -c constraints.txt` (a workflow change: owner approval needed); (c) pin them in
`requirements.txt`. **Recommendation: (b)**, refreshed deliberately (own commit, full CI parity), keeping `tzdata` and
`certifi` free to update.

---

## O-M08-4 — MEDIUM: running release step 10 (unique indexes)

A5 prepared the tooling, the rehearsal and `RUNBOOK_UNIQUE_INDEXES.md`; **nothing was run on a real database**
(D-M08-11). The step-10 design needs **no workflow change and no change to the publication process**: the owner
downloads the verified copy, applies the indexes locally and publishes the result with the existing
`db_publication.py publish` (identity `owner-index-migration`), exactly as the M06 plan describes. It does need:

- `gh` installed and signed in on the owner's machine (blocker B-1), with permission to upload release assets and push
  the `db-publication-ledger` branch (the ruleset blocks only force pushes and deletion);
- the two schedules paused for ~30 minutes (otherwise the publish may be rejected with exit 4 and must be redone).

**Decision needed:** when to run it. **Recommendation:** after M08 is merged and two scheduled pipeline runs have
been green on the new code; then follow the runbook on a day you can watch the next pipeline run.

---

## O-M08-5 — LOW: per-run counts in the run health summary (A8)

**Finding.** `scripts/run_health_summary.py` (A8) reads only files the workflows already write, as the brief requires.
Four of its allowlisted fields are printed by the stage scripts to their **step log only**, and no file records them.
They show `n/a (printed only in the stage … log; no file records it)`:

- events deleted and preserved (stage 2);
- feature revisions (stage 7);
- signal candidates, created, duplicates and suppressed (stage 10);
- predictions written this run (stage 9).

The summary can also not name the *parent* hash after a successful publish, because `publish` rewrites the state file
with the new pointer. The summary prints the child prefix and the asset name.

**Options:**

- (a) Keep `n/a`.
- (b) In a later mission, each of the four stage scripts also writes a small counts-only JSON (no ids, no values) to
  `$RUNNER_TEMP/run-metrics/<stage>.json` when it runs inside GitHub Actions, and the summary reads it. No workflow line
  changes, because `RUNNER_TEMP` is always set there. It needs tests per stage.
- (c) The same through a new `--metrics-out` flag, which is a workflow change.

**Recommendation: (b)**, in a mission that already touches those stages. Not done in M08: the brief limits A8 to the
summary step.

---

## O-M08-6 — MEDIUM: the two M04 report steps append their full Markdown to the public run summary

**Finding (code reading; the real run summaries were NOT VERIFIED, no run page was opened).** In `pipeline.yml` the
steps *Data-health report* and *Model monitoring report* `cat` their whole Markdown into `$GITHUB_STEP_SUMMARY`. In a
public repository, run summaries are visible to anyone. By construction (`scripts/data_health_report.py`
`to_markdown`), that Markdown can include:

- instrument and row ids in the orphan, price-gap, open-vintage and failed-fetch samples;
- the free-text `last_error` of failing news sources (up to 200 characters). An upstream error message could echo a
  request URL;
- the absolute runner path of the working copy;
- the model monitoring table: per-model accuracy figures and the names of drifted features.

Protected D20 rows are excluded in the SQL (rule v2). None of this is the protected study. It is still more than the
A8 allowlist permits.

**Options:**

- (a) Leave as is.
- (b) Replace the two `cat … >> "$GITHUB_STEP_SUMMARY"` lines with nothing. The A8 summary already shows the
  data-health headline counts, and the full reports stay in the run artifact. This is a workflow change.
- (c) Make the two reports' Markdown public-safe: counts only, no samples, no `last_error`, no path.

**Recommendation: (b) now plus (c) later.** Artifacts of a public repository are also downloadable by signed-in
users, so (c) is the lasting fix. Not changed in M08: the brief allows only the A8 step to be added.

---

## O-M08-7 — MEDIUM: public elements classified OWNER-ONLY (A9.2; not removed in M08, brief A9.4.2)

`docs/quanonic/dashboard/EXPOSURE_MANIFEST.md` classifies the elements below as OWNER-ONLY. Each is generated for the
public page today; the sections marked *empty today* only appear once their tables have rows.

| # | Element | Why OWNER-ONLY | Recommendation |
|---|---|---|---|
| 1 | Per-signal tables: `signals.recent` (page *Semnale*) and `docs/signals.html` | Directional calls on named instruments, with expected return, from EXPERIMENTAL models that do not beat the baselines | **Move to the owner view.** Keep counts and the evaluation cohorts public. |
| 2 | Per-instrument outcomes: `outcomes.recent`, `outcomes.by_instrument` | Realised returns of model calls per instrument | Move to the owner view. Keep the aggregates. |
| 3 | Per-subject diagnostics: `attribution.recent` / `review`, `memory.recent`, `memory.instrument_memory`, instrument-named `memory.top_patterns` | Per-signal and per-instrument detail | Move to the owner view. Keep the aggregates. |
| 4 | Per-company sentiment ratings: `current_recs`, `rec_index`, `legacy.recent` (*Recomandari*, company panels) | BUY/HOLD/SELL ratings on named companies. This is the original public product. | **Owner's call.** If they stay public, add a visible "research output, not investment advice" line on every view that shows them. |
| 5 | Person names and governance notes: `models.promotions[*].approved_by` / `reason`, `challengers.reviews[*].reviewer` / `reason`, `researchlab.cycles[*].actor`, operators in `operations` | Personal data | Replace names with roles (`owner`, `architect`, `agent`) on the public page. |
| 6 | Trading and capital sections, *empty today*: `portfolio`, `constraints`, `backtests`, `paper`, `execution`, `broker_detail`, `tradingloop`, `operations`, `portfolio_result`, `legacy.portfolio_history` | Capital, positions, limits, broker set-up | **Exclude from the public payload now, while they are empty.** It costs nothing today and prevents a future exposure the day a table gets rows. The owner view shows them. |
| 7 | Vendor market data: `market_data`, `price_history`, `risk_data` | Public-safe for exposure, but redistributing vendor prices may be restricted by the data providers' terms | Owner to confirm the providers' redistribution terms. No change proposed until then. |

The implementation follows in a later mission once you decide. It is a generator change plus the backward-compatibility
test, with no workflow change. Nothing was removed in M08.

---

## O-M08-8 — LOW: page weight and separate data files (A9.4.4)

**Measured** (`scripts/public_exposure_audit.py --sizes`, byte counts only), `docs/index.html` at `a7a5cc7`:

| Measure | Bytes |
|---|---|
| Raw | 800,412 |
| gzip-6 | 134,071 |
| Layout and code | 269,289 |
| Embedded data | 531,123 |

**Done in M08:**

- Compact JSON separators: on the published payload, the data goes from 531,123 to 496,848 bytes (−34,275, −6.5%).
- Projected raw page: about 764,000 bytes. The template of the current code is 267,087 bytes, and the M08 exclusions remove a few rows.
- The real figure will be measured on the first page built from real data (Part B, B6).
- Minifying the template would save at most about 20,000 bytes of indentation, at a real risk to the page's inline JavaScript. It was not done.

**The ≤ 350 KB target is reachable only with separate data files.** The page would embed only what the first view
needs: `meta`, `flow`, `health`, `events`, `impact`, `research`, `models`, `signals` aggregates, about 60,000 bytes,
which with the ~267,000-byte template gives about 330,000 bytes. The secondary sections would be fetched on demand from
`docs/data/<section>.json`:

| Section | Compact bytes |
|---|---|
| `price_history` | 98,000 |
| `current_recs` | 92,000 |
| `experiments` | 71,000 |
| `rec_index` | 62,000 |
| `universe` | 34,000 |
| `market_data` | 29,000 |
| `memory` | 26,000 |
| `outcomes` | 19,000 |
| `attribution` | 19,000 |

**This needs a workflow change**, so it is not done. `pipeline.yml` (*Commit the rebuilt dashboard*) and
`rebuild_dashboard.yml` commit **only** `docs/index.html`, so data files written beside it would never be published, and
the page would break. `daily.yml` and `archive_articles.yml` already commit `docs/`.

**Options:**

- (a) Keep a single file. If GitHub Pages sends it gzip-compressed (general Pages behaviour, NOT VERIFIED here), the transfer is about 134,000 bytes.
- (b) A later mission changes the two `git add docs/index.html` lines to `git add docs/index.html docs/data/`. The generator writes the core inline and the sections as files. The frontend loads a section when its view opens. The backward-compatibility test covers both layouts.

**Recommendation: (b)**, after O-M08-7 is decided, because the OWNER-ONLY moves shrink the page further. Until then,
(a) is acceptable.

---

## O-M08-9 — LOW: pooled aggregates on the public page follow rule v2 as it is

**Finding (A9.4.1).** Rule v2, from M05/M06 and owner-approved, removes a protected row wherever the row identifies
itself or its link: a protected label, window, horizon, experiment, model, prediction or signal. For aggregates it
removes:

- per-model cohorts of protected models;
- aggregates at a protected horizon.

It **keeps** the overall pools at other horizons. Examples are the overall 5-day outcome aggregate, hypothesis-family
statistics and memory snapshot counts. Those pools are computed upstream over all rows, so they may include rows of
signals that came from a protected model. M08 did not change the rule (§2.5: never weaken a guard; changing its meaning
is a decision).

**Options:**

- (a) Keep rule v2 as it is for the public page.
- (b) A later mission recomputes the public pools without protected-linked rows. That needs changes upstream (outcome,
  memory and research stages), not only in the dashboard.

**Recommendation: (a)** for now. A pooled number does not name or list a protected row. The
architect should confirm this when deciding O-M08-1 item 3 (whether the D20 study counts as seen).

---

## O-M08-10 — MEDIUM (blocks Part B diagnostics and B6): is `denylist-reader-v1` "the M05/M06 denylist harness"?

**Finding (A9.5).** Brief §2.1 allows opening the `_m08_realdata` copies only "through the M05/M06 denylist harness".
It also says: "If the harness does not exist or cannot enforce the denylist, STOP Part B diagnostics and report."
**No module of that name exists.** M05/M06 enforced the denylist through three separate pieces:

- the path guard (`src/safety/protected_paths.py`);
- SQLite `mode=ro`;
- protection rule v2 (`exclusion_predicate`) inside each report query.

For the owner view, M08 composes those pieces in one reader, `src/safety/denylist_reader.py` (`denylist-reader-v1`),
and adds two layers:

- an SQLite authorizer that denies reading a protected table or column, every write, ATTACH and every pragma except
  `table_info`;
- a refusal of any SQL that names a protected table.

It is TESTED on synthetic files only (`tests/safety/test_m08_owner_view.py`; a mutation of its predicate or of the
output guard makes the tests fail). It has never opened a real database.

**Options:**

- (a) Accept `denylist-reader-v1` as the harness for Part B diagnostics and the B6 owner-view build.
- (b) Do not accept it: Part B stops its diagnostics on `_m08_realdata` (as §2.1 requires), and B6 builds the owner
  view from the ledger, the run summaries and the progress file only (`--db` omitted).

**Recommendation: (a).** It is built only from the M05/M06 pieces, adds two denying layers, and fails closed. Until
the owner decides, Part B treats this as "harness not confirmed" and does not open `_m08_realdata`.

---

## O-M08-11 — LOW: the owner view and the §52 leakage guards (found by the A10 full run)

**Finding (TESTED).** The A10 CI-parity run failed three leakage guards:

- `tests.outcomes.test_leakage` (`test_no_earlier_pipeline_script_reads_the_outcome_tables`);
- `tests.attribution.test_engine_and_leakage` (`…_reads_the_attribution_tables`);
- `tests.memory.test_patterns_and_leakage` (`…_reads_the_memory_tables`).

Each guard scans `scripts/*.py` and fails when a script outside its own stage names the outcome, error-attribution or
memory tables. The only exceptions are two read-only reports (`data_health_report.py`, `version_comparison_report.py`),
held to a fixed read-only criterion (M03, M04). The new owner view named three of those tables in its row counts.

**What M08 did.** The guards were **not changed**. The owner view no longer counts the outcome, error-attribution or
memory tables, and no longer shows the outcome freshness timestamp. The rest of its data-health section is unchanged.
The full run was repeated (`PART_A_REPORT.md` §3).

**Options:**

- (a) Keep it as it is now: the owner view shows no outcome, attribution or memory figures.
- (b) Add `build_owner_dashboard.py` to the three guards' read-only lists, with a criterion of the same strength as
  the M03 one: it opens the database only through `DenylistReader` (path guard, `mode=ro`, `query_only`, authorizer)
  and contains no `apply=True`. This changes three guard tests, so it needs the owner's approval.

**Recommendation: (b), but only together with O-M08-7.** If the owner moves the per-instrument outcomes and the
per-subject diagnostics (O-M08-7 rows 2 and 3) to the owner view, (b) is needed anyway; decide both together in the
mission that implements O-M08-7. Until then, (a).
