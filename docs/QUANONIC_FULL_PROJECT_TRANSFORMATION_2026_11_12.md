# QUANONIC — Full Project Transformation, 2026-11-12

**Repository:** MarketLens, branch `fix-historical-retention`, HEAD `f224abc5689ae8b99680c19d16064ca80726d767` (unchanged).
**Status:** local, uncommitted changes. Nothing was committed, pushed, deployed or run against a remote,
a broker, or a protected database.

**What this mission was.** A whole-project audit followed by fixes: seven read-only audits (ingestion and
intelligence, quantitative modelling, signals and portfolio, execution, the feedback loop, the data layer
and pipeline wiring, the adaptive layer), then verification of each reported defect against the code, a
fix, and regression tests. The audits were cut short by usage limits; what each did **not** examine is
listed in §F. Every defect fixed below was confirmed in the source by me, and most were reproduced
against the previous code before the fix.

**Result in one paragraph.** Ten confirmed defects were fixed, in priority order: one path that could
permanently lose archived articles, look-ahead in the features the models train on, outcome measurements
taken from the wrong date, two silent failures in the scheduled pipeline, a training split whose labels
overlapped the test period, duplicate live signals, a risk-approval hole in the paper execution CLI, and
three weaknesses in the database publication protocol. 71 new tests were added. The full suite result is
in §G. A further 30-odd confirmed or plausible defects were found and **not** fixed; they are listed in §F
and recorded in the technical debt register.

Evidence labels: **[CODE]** read in the current source; **[REPRO]** reproduced against the previous code;
**[TEST]** covered by a passing test; **[AUDIT]** reported by an audit agent and not independently
verified by me; **[NOT VERIFIED]**.

---

## A. What was discovered

The most important findings that were not in the technical debt register:

| # | Finding | Evidence | Fixed? |
|---|---|---|---|
| 1 | **Archived articles could be lost for good.** The daily workflow published the shrunken database first and pushed the archive files afterwards; a failed push left the published database without the rows and the only archive copy on a discarded runner. The archiver itself appended in place with no verification and re-archived the same rows after any failure. | [CODE] | yes (§C1) |
| 2 | **The scheduled feature stage has look-ahead.** A daily bar is stamped at the start of its session but carries the close and full-day volume. Features for an event reported during a session contained that day's close: the reaction to the event itself. This was diagnosed as TD-29 and corrected **only in the offline research database**; the scheduled pipeline kept the leak. | [CODE] [REPRO] | yes (§C2) |
| 3 | **Outcomes were measured from the wrong date.** One price cache per instrument was filled from the newest signal's date, so every older signal on that instrument was measured from weeks later, stored as final and never revisited. | [CODE] [REPRO] | yes (§C3) |
| 4 | **Fusion ignored its own error count.** A report the engine failed on was silently dropped, the canonical state without it was persisted, and the exit code was 0. | [CODE] | yes (§C4) |
| 5 | **Stage 6 deleted stage 7's features.** A failed feature stage left the table gutted, and training still ran on it. | [CODE] | yes (§C5) |
| 6 | **The training embargo is shorter than the label.** Six calendar days against a five-session label: training labels were measured from prices inside the test period. | [CODE] | yes (§C6) |
| 7 | **Several live signals per instrument.** A signal arriving after a newer one was stored active beside it. | [CODE] | yes (§C7) |
| 8 | **A risk decision about nothing approved anything** in the paper execution CLI. The same hole had been fixed in the IBKR CLI's copy of the function and missed in this one. | [CODE] | yes (§C8) |
| 9 | **Report child rows had no defined order.** Fusion reads `evidence[0]` and the first primary participant; the content hash sorts them and cannot see a reordering. A plain `ANALYZE` flips the order. | [CODE] [REPRO] | yes (§C9) |
| 10 | **The scheduled labels and event-study statistics have the same look-ahead as the features** (finding 2), and a "d1" label covers about two sessions. | [AUDIT], consistent with `src/impact/anchoring.py`'s own description | **no** — changes a label definition; owner decision (§F, §K) |
| 11 | **Signals average every historical model's predictions**, weighted by how often each model was retrained. | [AUDIT] | no (§F) |
| 12 | **The execution CLI's kill switch is in-memory only**, and its risk approval is not bound to side, quantity, age or single use. | [AUDIT] | partly (§C8); rest in §F |

**Capability status** (from the audits; "not examined" is stated, not guessed):

| Capability | Status | Evidence |
|---|---|---|
| News collection and legacy de-duplication | implemented, weakly verified; group size frozen at first sight | [AUDIT] |
| Canonical news ingestion (`src/news/*`) | implemented, **never run in production** (only `verify_phases.py` uses it) | [AUDIT] |
| Article archiving | was partial (not atomic, idempotent or verified); **now a verified hand-off** | [CODE] [TEST] |
| Event reports, T0/T1/T2 run ledger, manifest v2, fusion input gate | implemented and tested (TD-35 Stage 2) | [TEST] |
| Database publication (content-addressed assets, CAS pointer) | implemented and tested locally; GitHub behaviour **not verified** | [TEST] |
| Event studies and labels (stages 5–6) | implemented; legacy anchor with look-ahead | [AUDIT] |
| Features (stage 7) | implemented; **look-ahead removed in this mission** | [CODE] [TEST] |
| Training | single chronological split; label purge added in this mission; walk-forward code exists (`src/modeling/splits.py`) but is **not used** by scheduled training | [CODE] [AUDIT] |
| Calibration, drift monitoring | code exists; no scheduled caller found | [AUDIT] |
| Signals | implemented; one-active-signal rule now holds; other lifecycle defects open | [CODE] [TEST] |
| Portfolio, risk engine, backtest | **not examined** | — |
| Outcome measurement | implemented; three measurement defects fixed in this mission | [CODE] [TEST] |
| Attribution, memory | not examined (their tests pass on the corrected outcomes) | [TEST] |
| Experiments, autonomous research | scheduled loop ends at draft proposals, by design; engines not examined | [AUDIT] |
| Challengers, promotion | not in the scheduled pipeline; not examined | [AUDIT] |
| Execution, paper trading, IBKR adapter | only the execution CLI, safety and service were read | [AUDIT] |
| Adaptive layer (`src/adaptive`, 13k lines) | dormant: no workflow references it; **not audited** | [AUDIT] |

## B. What was changed

25 files: 14 code and workflow files, 2 existing test files, 9 new test files.

| File | Change |
|---|---|
| `scripts/archive_old_articles.py` | verified, idempotent, atomic archive hand-off; chunked delete in one transaction |
| `.github/workflows/daily.yml`, `archive_articles.yml` | archives are committed and pushed **before** the database is published; an archive conflict fails the step instead of `-X ours`; the later commit covers `docs/` only |
| `scripts/compute_features.py` | candles filtered by the TD-29 availability rule; entity event history excludes the event itself; input rules recorded on every row |
| `src/outcomes/measurement.py`, `src/outcomes/pipeline.py` | bars loaded per subject from its own cutoff; intraday horizon must elapse; "no candle yet" is pending; per-instrument data clock; read-only audit of suspect stored rows |
| `scripts/fuse_events.py` | refuses to persist when the engine reported any per-report error (exit 1) |
| `scripts/build_research_observations.py` | deletes only its own feature rows |
| `.github/workflows/pipeline.yml` | training runs only if the feature stage succeeded |
| `scripts/train_models.py` | purges training rows whose label resolves inside the test period |
| `src/signals/engine.py` | a signal that is out of date on arrival is recorded as superseded, never active |
| `scripts/run_execution.py` | an approved decision with no approved change authorises nothing |
| `src/data_access/event_repository.py` | explicit `ORDER BY` on the four child-row queries |
| `src/pipeline/db_publication.py` | push outcome decided from the remote; remote refusal distinguished from a lost race; durability follows the gate's run-selection rule |
| `tests/outcomes/test_pipeline.py`, `tests/scripts/test_compute_features.py` | fixtures made realistic (§C2, §C3); assertions unchanged |
| 9 new test files | 71 tests (§G) |

No schema was changed. No identity scheme, fingerprint, content-hash recipe, label definition or
`fusion_timeline` behaviour was changed. The feature **definitions** are unchanged; only the inputs
handed to them are (the same approach TD-29 took).

## C. What was fixed

### C1. Archived articles could be permanently lost

- **Root cause.** `daily.yml` and `archive_articles.yml` ran: archive (append to the month file, delete
  rows) → publish database → push archives. The archive push used `git merge -X ours` on conflict,
  which on a binary file keeps one side and drops the other side's archived articles. The archiver
  appended to the real file with no fsync or read-back, deleted all rows with one statement (one bind
  variable per id), and re-appended the same rows after any failure between write and delete.
- **Fix.** The archiver now builds each month file beside the real one (existing bytes verbatim plus one
  new gzip member), fsyncs it, reads it back, and moves it into place atomically. It skips rows already
  archived with identical content, keeps both versions if content differs, never appends to a month
  file it cannot read to the end (those rows stay live), and deletes only verified rows, in chunks of
  500 inside one transaction. The workflows push archives before publishing; if that push fails, the
  job stops and the database is not published.
- **Validation.** 12 tests [TEST]: crash during replace, failed read-back, truncated existing file,
  unserializable row, delete failure with rollback and clean recovery, 1,201 rows deleted in three
  statements, and the workflow step order.

### C2. Look-ahead in the scheduled feature stage

- **Root cause.** `FeatureContext.known_candles()` accepts a candle whose **stamp** is at or before the
  cutoff. A US daily bar is stamped at New York midnight but holds that session's close and volume.
  `src/marketdata/candle_availability.py` (rule `pit-availability-v1`) already encodes when each value
  becomes knowable, and `td29_td30_remediation.py` uses it for the research database. The scheduled
  stage never called it.
- **Fix.** `compute_features.py` now hands the engine only candles whose close was published by the
  cutoff, with volume withheld until extended hours end. A candle whose availability cannot be
  established (unknown venue, wrong stamp) is never known. Separately, the entity's event history now
  excludes the event being described, which had made `event.days_since_last` always 0 and capped
  `event.novelty_365d` at 0.5.
- **Validation.** 9 tests [TEST]. End to end: an event at 10:00 New York on a day whose bar doubles.
  The stored `market.return_1d` is the prior day's move; the previous rule would have stored about
  +100% as a "known" feature.
- **Consequence to plan for.** Feature values change for every observation whose event was reported
  during a session. Models retrain on the next pipeline run and their measured performance will
  probably fall, because part of the previous performance came from the leak. Instruments on venues
  with no verified close-time rule (anything that is not `us_and_intl-*`, `benchmark-spy` or
  `crypto-*`) now get no candle features. Earlier evaluation metrics should not be relied on.

### C3. Outcome measurement

- **Root causes.** (1) `bar_cache[(instrument, interval)]` was loaded with the first subject's cutoff;
  subjects arrive newest first. (2) An intraday outcome was complete as soon as two bars existed.
  (3) "No candle at or after the cutoff" was settled as `INSUFFICIENT_DATA` at once, although the price
  cache is refreshed less often than signals are produced. (4) The open/closed clock was the newest bar
  of any instrument.
- **Fix.** Bars are loaded per subject from its own cutoff. An intraday horizon must have elapsed in
  that instrument's own data, and a session that ends inside the window yields no return. "No candle
  yet" is `PENDING` until the data has moved past the cutoff. A per-instrument clock decides; the
  market-wide clock only decides when to give up on a silent series (10 days).
- **Validation.** 13 tests [TEST]. [REPRO] against the HEAD code: a signal with cutoff day 1 was
  measured from day 20 (return 0.00833 instead of 0.00990).
- **Existing stored rows are not rewritten.** Rows already settled under method `v1` may be wrong.
  `suspect_reference_gaps()` counts them without changing anything. Whether to re-measure, and under
  which method version, is an owner decision (§F).

### C4. Fusion fails closed on engine errors
`fuse_events.py` now stops before any write when `stats.errors > 0`, in a dry run or with `--apply`,
and exits 1. 3 tests [TEST]; canonical and fusion tables are byte-identical after the refusal.

### C5. Stage 6 no longer wipes other stages' features
`build_research_observations.py` deletes only rows with its own source, plus same-named rows it is about
to rewrite. `pipeline.yml` trains only if stage 7 succeeded. 3 tests [TEST].

### C6. Training labels no longer overlap the test period
After the chronological split, a training row is kept only if its label's stored end
(`research_labels.measured_at`) is before the first test cutoff. A row with no stored end falls back
to the longest plausible span of its `dN` horizon, or is dropped. `EMBARGO_DAYS` is unchanged. 7 tests
[TEST].

### C7. One active signal per strategy and instrument
`SignalEngine` now checks for a newer active signal before storing; a late arrival is stored as
superseded, pointing at the newer one, with its claim intact. 4 tests [TEST] across five arrival orders.

### C8. Risk approval in the paper execution CLI
`risk_verdict_for` in `run_execution.py` now refuses an approved decision that approved no change, as
`run_ibkr.py` already did. 4 tests [TEST], including one that runs both copies over every decision state and coverage
case and requires the same verdict. `run_ibkr.py` was not modified.

### C9. Explicit report hydration order
`EventRepository._hydrate` orders evidence, participants, instruments and sectors by primary key. That
is the order SQLite already returned without statistics, so no output changes. [REPRO]: after
`ANALYZE`, the old query returned evidence in insertion order. 4 tests [TEST].

### C10. Database publication protocol
- A push that was accepted and then built on by another writer is still a publication (previously
  reported as a failure).
- A push whose response was lost but which landed is accepted.
- A remote **refusal** of a fast-forward (permission, branch rule, hook) is reported as `push_refused`,
  exit 3, not as a lost compare-and-swap race. Tested with a real server-side hook on a local bare
  repository.
- Durability verification selects the run with the fusion gate's ordering rule and asserts nothing
  when the order is ambiguous.

12 tests [TEST]. These close review findings L-3 and L-4; L-1 is closed by C9.

## D. New capabilities

No new subsystem was built. The foundations the mission asked to build on (outcome correctness,
leak-free features, a clean train/test split) were not reliable, so they were repaired first. What is
new and connected to the real path:

| Capability | Connected to | Tested |
|---|---|---|
| Point-in-time candle availability in the scheduled feature stage | `pipeline.yml` stage 7 | 9 tests |
| Verified article archive hand-off | `daily.yml`, `archive_articles.yml` | 12 tests |
| Per-instrument data clock and a read-only audit of suspect outcome rows | `measure_outcomes.py` (stage 11) via `outcomes.pipeline.run` | 13 tests |
| Training-label purge | `train_models.py` (stage 8) | 7 tests |
| Push-outcome classification (`contains`, `push_refused`) | every workflow's publish step | 12 tests |

An autonomous-research framework was deliberately **not** started: its inputs (outcomes, attribution,
experiment proposals) inherit the measurement defects above, and the experiment and challenger engines
were not audited.

## E. What improved, with measurements

| Measure | Before | After |
|---|---|---|
| `market.return_1d` for an intraday event whose day bar doubles | ≈ +1.0 (the event-day close) | the prior day's return, < 0.05 [TEST] |
| Reference date of an older signal sharing an instrument with a newer one | the newer signal's date (day 20) [REPRO] | its own cutoff (day 1) [TEST] |
| Order of `evidence` after `ANALYZE` | insertion order [REPRO] | primary-key order [TEST] |
| Rows re-archived after a failed delete (600 rows) | 600 duplicated per rerun [CODE] | 0 [TEST] |
| Statements to delete 1,201 archived rows | 1, with 1,201 bind variables | 3 [TEST] |
| Active signals after arrival order (3, 1, 2) | 2 [CODE] | 1 [TEST] |
| Tests in the suite | 6,395 | 6,466 (OK (skipped=1)) |

No model-quality, runtime or memory benchmark was run. No claim of predictive improvement is made:
the feature fix is expected to **lower** measured performance by removing leaked information.

## F. What remains unresolved

**Technical defects found and not fixed** (all recorded in the register):

| Area | Defect | Evidence |
|---|---|---|
| Labels / event studies | scheduled stages 5–6 use the legacy anchor: `price_before` can be the event day's close; pre-event volatility and volume baselines include the event day; a `dN` window covers N+1 sessions | [AUDIT] |
| Modelling | baselines are scored on all rows, the model only on rows without missing features; the majority-class baseline is meaningless for regression | [AUDIT] |
| Modelling | scheduled training uses one 70/30 split; the walk-forward code is unused | [AUDIT] |
| Prices | a split after the first fetch leaves a mixed-basis series (`INSERT OR IGNORE`) | [AUDIT], plausible |
| Identity | a canonical id change orphans or duplicates studies and observations downstream | [AUDIT]; partly TD-20 |
| Signals | predictions from every historical model are averaged, per row not per model | [AUDIT] |
| Signals | `signal_id` and the identity hash use different version fields; `INSERT OR REPLACE` can then erase history | [AUDIT], latent |
| Signals | signals can be born stale; confidence ceiling may sit below the downstream floor; `--allow-small-sample` removes the caveat it claims to keep; save and supersede are separate commits | [AUDIT] |
| Outcomes | forecast error is computed against every horizon, not the forecast's own; model attribution reads contributions unordered; `--rescore` overwrites in place | [AUDIT] |
| Outcomes | rows already stored under method `v1` may be mis-measured (§C3) | [CODE] |
| Fusion | `fusion_contradictions` gains a copy of each contradiction every run; review cases are reset; `fusion_timeline` keeps one entry per triple and restamps them | [AUDIT] |
| Fusion | resolved contradictions still force a contradicted state; denial markers match bare substrings | [AUDIT], plausible |
| News | the daily canonical sync resets duplicate links once the group winner is archived; cross-source coverage is stored as "duplicates" | [AUDIT] |
| Execution CLI | kill switch is in-memory; risk approval not bound to side, quantity, age or single use; a fresh ledger per process; cancel finalised on acknowledgement; `--dry-run` still writes | [AUDIT] |
| Pipeline | the dashboard commit swallows a failed push (`|| true`) | [AUDIT] |
| Performance | N+1 query loops in populate, fuse and event-study stages; stage 6 rebuilds every study each run | [AUDIT] |

**Not examined at all:** `src/portfolio`, `src/backtest`, the risk engine, signal evaluation, the IBKR
adapter and whether it verifies a paper account, the trading loop, paper sessions, market-data capture,
attribution, memory, experiments, autonomous research, challengers, promotion, the adaptive layer,
entity resolution, event extraction, source credibility.

**Owner decisions:**
1. Adopt point-in-time labels (`pit-session-v1`) and the availability rule in the scheduled event-study
   stages. This changes what the production labels mean.
2. Re-measure stored outcomes under a new method version, or accept the `v1` rows as they are.
3. The feature fix lowers coverage for instruments on venues with no verified close-time rule; accept,
   or add verified rules for those venues.
4. Asset retention for database publication (TD-35 B-6).

**External prerequisites (unchanged):** TD-35 B-1 (branch protection), B-2 (GitHub runner verification),
B-3 (controlled adoption sequence). The new workflow step that pushes archives before publication is
also unverified on GitHub.

## G. Test and benchmark evidence

All commands were run from the repository root on the user's Windows PC against disposable
fixtures (temporary directories, in-memory SQLite, local bare git repositories).

**Focused runs during the work:**

| Command (`python -m unittest ...`) | Result |
|---|---|
| `tests.scripts.test_publication_hardening` | Ran 12 — OK |
| `tests.data_access.test_event_hydration_order` | Ran 4 — OK |
| `tests.scripts.test_archive_durability` | Ran 12 — OK |
| `discover -s tests/outcomes` (first run after the fix) | Ran 134 — FAILED (failures=1): the empty-cache premise test (§C3) |
| `discover -s tests/outcomes` (final, with the 13 new tests) | Ran 147 — OK |
| `discover -s tests/attribution`; `discover -s tests/memory` | Ran 134 — OK; Ran 92 — OK |
| `tests.scripts.test_pipeline_fail_closed tests.scripts.test_build_research_observations` | Ran 17 — OK |
| `tests.scripts.test_compute_features tests.scripts.test_compute_features_archive` (first run after the fix) | Ran 35 — FAILED (failures=1): synthetic fixture candles (§C2) |
| same, after the fixture was made realistic | Ran 35 — OK |
| `tests.scripts.test_feature_point_in_time` | Ran 9 — OK |
| `tests.scripts.test_training_label_purge tests.scripts.test_train_models` | Ran 37 — OK |
| `discover -s tests/signals` | Ran 133 — OK |
| `tests.scripts.test_run_execution_risk_verdict tests.scripts.test_run_ibkr_risk_verdict` | Ran 12 — OK |
| Scope B, B-4/B-5, Scope C, manifest v2, Stage 2, retention, archive-aware scanning, `tests.data_access` | Ran 284 — OK |

**New tests: 71** (publication hardening 12, hydration order 4, archive durability 12, outcome
correctness 13, pipeline fail-closed 6, feature point-in-time 9, training purge 7, supersession order 4,
execution risk verdict 4).

**Full suite:** `python -m unittest discover -s tests -t .`

- Ran 6466 tests in 2317.392s — OK (skipped=1), exit code 0 (wall time 39m5.816s)
- The previous full run (after B-4/B-5) was 6,395 OK (skipped=1).

**Reproductions against the previous code** (scripts outside the repository, in the session scratchpad):
- the HEAD outcome pipeline measuring an older signal from the newer signal's date;
- the previous unordered hydration query returning insertion order after `ANALYZE`.

**Not run or not verified:**
- no performance, memory or model-quality benchmark;
- no GitHub Actions run; the reordered workflow steps were only parsed and checked statically;
- no production, historical or protected database;
- the look-ahead, outcome and archive defects were reproduced on fixtures, not measured on production
  data, so how many production rows they affected is unknown.

## H. Architecture after the transformation

The architecture did not change shape; four of its contracts are now enforced where they were only
assumed:

```
ingest ──► archive ──► [archives pushed] ──► publish database        (was: publish, then push archives)
reports ─► fusion gate ─► fusion ─► [any engine error: nothing written]   (was: partial state, exit 0)
prices ──► availability rule ──► features ──► purge ──► train         (was: stamp filter; 6-day embargo)
signals ─► one active per (strategy, instrument)                      (was: order-dependent)
signal/prediction ─► outcome from ITS OWN cutoff, horizon elapsed     (was: newest subject's date)
```

Order intent, execution and broker boundaries were not changed. The invariants in the mission brief
(models do not submit orders; risk is a hard gate; order intent separate from execution; broker is the
authority for fills) were **not verified** end to end: only the execution CLI was read, and it has open
findings (§F).

## I. Technical debt register

`docs/TECHNICAL_DEBT_REGISTER.md` was updated append-only.

- before: 5,153 lines, sha256 `f2872ee993e18b46fcc3a21703858dce8cce41361feb7775ef593fd30ebf6813`;
- after: 5,258 lines, sha256 `69513fcb58ce2a6b008d8f3049e7a03ab18e59b0c8a51c510094c497629cc3d1`;
- the first 5,153 lines of the new file hash to the previous file's sha256, and the new file
  starts with the previous file's bytes: **verified**.

The appended entry records the ten resolved defects, the changed test premises, every newly discovered
and unresolved defect by area, the areas not audited, the architectural decisions, and the unchanged
external prerequisites. No TD identifier was created, renumbered or removed.

## J. Repository integrity

Checked at completion:

| Check | Result |
|---|---|
| Branch | `fix-historical-retention` (preserved) |
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` (preserved; no commit) |
| Stashes | 0 |
| Uncommitted paths | 135 at the start of this mission, 155 now |
| Pre-existing files | every file present at the start is still present; the only files whose content changed are the 16 listed in §B plus the register |
| Commit, push, merge, reset, stash, discard, branch switch | none |
| Deployment, workflow run, remote write, release-asset change | none |
| Protected database access (production, D20, T6B, T7, V4, run #19, historical, recovery) | none |
| Broker connection, order, paper or live trading session | none; `scripts/run_ibkr.py` was not modified |

**Disclosed:**
- Seven read-only audit agents were used for discovery. They were instructed not to modify files, use
  the network or open any database; the file-hash comparison above shows no change outside §B.
- Two workflow files and `pipeline.yml` were edited locally. They have not been run.

## K. Next highest-value opportunity

**Make the scheduled labels point-in-time correct, then re-baseline the models with walk-forward
evaluation.**

- **Why this one.** The features are now leak-free, but the labels and the event-study statistics the
  models are trained and scored against still use the legacy anchor (§F, first row). Until labels and
  features follow the same availability rule, no evaluation number from the scheduled pipeline can be
  trusted in either direction, and everything downstream (signals, outcomes, attribution, experiment
  proposals) inherits that.
- **What it takes.** The corrected definition already exists (`src/impact/session_labels.py`,
  `pit-session-v1`, used by the research database). The work is to use it in stages 5–6, switch
  scheduled training to the existing walk-forward splitter, score baselines on the same rows as the
  model, and re-measure outcomes under a new method version.
- **Authorization needed.** It redefines production labels and replaces stored label rows, so it needs
  an explicit owner decision, and it must respect the protected D20 experiment, whose registered
  predictor and label windows that code already withholds.
