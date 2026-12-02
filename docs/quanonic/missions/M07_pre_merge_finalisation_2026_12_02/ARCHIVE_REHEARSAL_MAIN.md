# M07 — Archive-aware shadow rehearsal with `main`'s archives (H2, answers O-M06-1)

Counts, table and column names, and timestamps of ranges only. Full outputs and logs stay outside the repository in
`_m07_realdata\20261202T125410Z\reports\H2\`.

## 1. Setup

| Item | Value |
|---|---|
| Stages | **1, 2, 3, 10, 11, 12, 13 only** (O-M05-7a). Never 4, 5, 6, 7, 8, 9, 14, 15, 16, nor the gated 6b, 8b, 11b (`measure_outcomes.py --method-version v2`) |
| Commands | as `pipeline.yml` of commit A: 1 `backfill_article_entities.py --apply`; 2 `populate_events.py --apply --archive-dir <dir>`; 3 `fuse_events.py --apply`; 10 `generate_signals.py --apply`; 11 `measure_outcomes.py --apply --predictions`; 12 `attribute_errors.py --apply`; 13 `build_memory.py --apply`; each with `--db <copy>`; gating as QB-001 (3←2, 11←10, 12←11, 13←12) |
| Code | `code_A` = `git archive 03ccc38` (**merge commit A**, i.e. this branch's code with `main` integrated; no overlay) |
| Copies | from the pristine copy of `REAL_DATA_FOLLOWUP.md` (SHA-256 `3536544d…`): **A2** `H2\A2\shadow_A2.db` with `main`'s archives; **B2** `H2\B2\shadow_B2.db` with an empty archive directory; both SHA-256 = pristine before the runs |
| Archives (§3.5) | `git archive --format=zip -o <outside> origin/main -- data/archives` after the Phase 1 fetch (`origin/main` = `cc5bbcf`); listed before use: **36 files, all `data/archives/articles_YYYY-MM.jsonl.gz`, 26,455,765 B, months 2023-10 … 2026-10; no database; no protected-pattern name**. Read only by stage 2 of copy A2; never opened, searched or printed by M07; deleted with the workspace |
| Environment | §3.7: keys, tokens, secrets, `IBKR_*`, `SMTP_*`, `GITHUB_*`, `GH_*`, `MARKETLENS_*`, `QUANT_*`, `PYTHON*` removed; `HTTP(S)_PROXY`/`ALL_PROXY` = `http://127.0.0.1:9`; cwd = the code copy |
| Comparison | `compare_h2.py` (stdlib, outside the repository): pristine P vs A2 vs B2 by primary key, rule v2 in every SELECT (built by the code copy's `src/safety/protected_content.py`); `autoresearch_protected_windows` excluded whole |

## 2. Stage results

All 14 runs exited 0; no `data/` directory appeared in the code copy.

| Stage | A2 (`main`'s archives) | B2 (no archives) |
|---|---|---|
| 2 Populate events | 133 event reports; 226 pre-existing events; **retention: 95 kept — "source article is archived"; 0 deleted**; archive: 36/36 files, 62,339 archived articles, 19,672 duplicates ignored; first-seen: 131 kept, 2 new; run staged → confirmed | 133 event reports; **95 rows deleted with evidence: "source article missing from live and archive"**; "archive: no file found" |
| 3 Fuse events | exit 0 | exit 0 |
| 10–13 | exit 0; 0 new signals (592 unchanged), 0 new measurements, memory rebuilt | identical |

## 3. Do the deletions disappear with `main`'s archives? (O-M06-1)

**Yes. With `main`'s archives the first stage-2 run deletes NO event** (`removed_with_archives_A` = 0); without
archives it deletes 95. The 95 candidates are the events whose source article is no longer in the live table; their
sources were published **2026-09-03T09:13Z → 2026-10-02T17:30Z** (detected 2026-11-01 → 2026-11-29), months for which
`main` holds archives (`articles_2026-09`, now 1,865,294 B, and the new `articles_2026-10`, 117,241 B). Compared with
M06: M06 removed 93 events with this branch's older archives (sources 2026-09-03 → 2026-10-02T00:14Z); the 95 of B2
contain all 10 of M06's sampled ids; the 2 extra are newer events whose sources left the live window since M06.

| Table | Rows P / A2 / B2 | P→A2 removed, added, changed | P→B2 removed |
|---|---|---|---|
| `events` | 226 / 228 / 133 | **0**, 2, 131 (`ingestion_time` NULL → value, TD-36) | 95 |
| `article_event_links`, `event_evidence`, `canonical_event_reports` | 226 / 228 / 133 | 0, 2, 0 | 95 |
| `event_participants` | 274 / 276 / 159 | 0, 2, 0 | 117 |
| `canonical_events` | 185 / 187 / 108 | 0, 2, 0 | 79 |
| `canonical_event_participants` | 231 / 233 / 134 | 0, 2, 0 | 99 |
| `fusion_review_cases` | 26 / 26 / 17 | 0, 0, 0 | 9 |
| `fusion_decisions` | 1,738 / 1,740 / 1,740 | 0, 2, 0 | 0 |
| `fusion_timeline` (frozen, D5; rebuilt snapshot) | 291 / 293 / 171 | 0, 2, 291 (`occurred_at`) | 122 |

## 4. History preservation (M06 §4 recomputed on the new copy, merged code)

| Pre-existing rows | A2 (`main`'s archives) | B2 (no archives) |
|---|---|---|
| deleted | **none** | the 95-event cascade above (by design, with evidence) |
| overwritten history columns | `events.created_at` / `detection_time` 0 · `article_event_links.created_at` 0 · `fusion_decisions.decided_at` 0 · `fusion_review_cases.created_at` 0 · `trading_experiences` identical · `research_features` identical (stage 7 not run) | the same zeros |
| rebuilt derived snapshots | `fusion_timeline.occurred_at` 291, `memory_patterns` 803 (`created_at`; also `quality` 63, `notes_json` 130), `outcome_aggregates.computed_at` 3,769 | `fusion_timeline.occurred_at` 169, the same `memory_patterns` / `outcome_aggregates` |
| new tables written by the new code | `article_entity_link_provenance` 3,984, `canonical_event_identity` 187, `canonical_event_corroboration` 187, `pipeline_runs` / `_staging` / `_consumption` 1 each; `article_entities` +171 | `canonical_event_identity` / `_corroboration` 108; the rest identical (other run id) |
| additive columns | `signals` +2, `predictions` +2, `trained_models` +1, `model_evaluations` +1, `outcome_measurements` +12 (empty, added by the new schema initialisers) | identical |

**Verdict (VERIFIED on a real copy):** the M03 history guarantees hold with and without the archives; 62 tables are
identical on all three databases; with `main`'s archives the first stage-2 run removes nothing. A2 and B2 differ
only by the 95-event cascade and run-time clocks and ids.

**Consequence for the release plan:** the step-11 stop condition becomes "stage 2 reports **any** `randuri sterse cu
dovada` (rows deleted with evidence) > 0" — with `main`'s archives in CI the expected number is 0 (if production's
live window and archives move before the release, a small number may appear and must be read before continuing).

## 5. What this rehearsal does NOT prove

* That CI on the release day has the same archives: `main`'s bots keep rewriting `data/archives/` (the 2026-09 file
  grew 22-fold since `f224abc`); the rehearsal used `origin/main` as of `cc5bbcf`.
* Anything about stages 4–9 and 14–16 (never run), the GitHub runners, the ledger publication, clocks or concurrency
  between workflows.
* That stages 10–13 behave the same on predictions of a `feature-policy-v2` (`-fp2`) model: with stage 9 not run they
  consumed only the stored legacy predictions.
* Any predictive or trading value.
