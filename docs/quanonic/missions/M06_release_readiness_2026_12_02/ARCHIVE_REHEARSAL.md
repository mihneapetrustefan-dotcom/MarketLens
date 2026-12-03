# M06 — Archive-aware shadow rehearsal (H)

Counts, table and column names only. Full outputs and logs stay outside the repository in
`_m06_realdata\20261201T231844Z\reports\H\`.

## 1. Setup

| Item | Value |
|---|---|
| Stages | **1, 2, 3, 10, 11, 12, 13 only** (owner decision O-M05-7a). Never 4 (network), 5, 6, 7, 8, 9, 14, 15 (protected-touching), 16 (publication), nor the gated 6b, 8b, 11b |
| Commands (as `pipeline.yml` on this branch) | 1 `backfill_article_entities.py --apply`; 2 `populate_events.py --apply --archive-dir <dir>`; 3 `fuse_events.py --apply`; 10 `generate_signals.py --apply`; 11 `measure_outcomes.py --apply --predictions`; 12 `attribute_errors.py --apply`; 13 `build_memory.py --apply`; each with `--db <copy>` |
| Code | `code_new` (`git archive d15421e` + the 22 M06 files overlaid; hashes in `code_new.overlay.json`); the M06 commit did not exist yet |
| Copies | **A** `H\A\shadow_A.db` with the archives; **B** `H\B\shadow_B.db` with an empty archive directory (the M05 setup); both SHA-256 = pristine `483b63d7…` before the runs |
| Archives (§3.5) | `git archive --format=zip -o <outside> d15421e -- data/archives` (committed content; the working-tree `data/` was never read). Listed before use: **35 files, all `data/archives/articles_YYYY-MM.jsonl.gz`, 24,532,677 B, months 2023-10 … 2026-09 (no 2023-11); no database; no protected-pattern name.** Read only by stage 2 of copy A; never opened, searched or printed by M06; deleted with the workspace |
| Gating | QB-001 as in `pipeline.yml` (3←2, 11←10, 12←11, 13←12); stage 10's input stage 9 is not rehearsed, so **stages 10–13 consume the predictions already stored in the published database** (5,241) |
| Environment | §3.7: key/token/secret, `IBKR_*`, `SMTP_*`, `GITHUB_*`, `GH_*`, `MARKETLENS_*`, `QUANT_*`, `PYTHON*` and provider variables removed; `HTTP(S)_PROXY`/`ALL_PROXY` = `http://127.0.0.1:9`; cwd = the code copy |
| Runner / comparison | stdlib helpers outside the repository (`shadow_h.py`, `compare_h.py`; SHA-256 in `CHECKPOINT.md`, deleted at the end). `compare_h.py` applies protection rule v2 in the SQL through the code copy's `src/safety/protected_content.py` (it only builds SQL text) and compares P, A, B by primary key; `autoresearch_protected_windows` excluded whole |

## 2. Stage results

All 14 runs exited 0 (A, B back to back per stage); no `data/` directory appeared in the code copy.

| Stage | A (archives) | B (no archives) |
|---|---|---|
| 2 Populate events | 135 event reports; **93 rows deleted with evidence: "source article missing from live and archive"**; archive: 35/35 files read, 54,497 archived articles, 19,672 duplicates ignored; 133 first-seen contents kept (`report-content-v1`); TD-35 run staged → confirmed | identical, except "archive: no file found" |
| 3 Fuse events | 135 reports processed | identical |
| 10–13 | 0 signals created (592 unchanged), 0 new measurements, attributions unchanged, memory rebuilt | identical |

## 3. Does stage 2's deletion of the 93 events disappear with the archives?

**No.** P→A and P→B remove the **same 93 events** (`same_set`, 0 only-A, 0 only-B) and the same cascade:

| Table | Rows P / A / B | P→A removed, added, changed | A vs B |
|---|---|---|---|
| `events` | 226 / 135 / 135 | 93, 2, 133 (`ingestion_time` NULL → value, TD-36) | 2 changed: run-time `created_at`/`detection_time` of the 2 new events |
| `article_event_links`, `event_evidence` | 226 / 135 / 135 | 93, 2, 0 | links: 2 run-time `created_at` |
| `event_participants` | 274 / 161 / 161 | 115, 2, 0 | 0 |
| `canonical_events` | 185 / 110 / 110 | 78, 3, 0 | 0 |
| `canonical_event_reports` / `_participants` | 226/135/135 · 231/136/136 | 94, 3, 0 · 98, 3, 0 | 0 |
| `fusion_review_cases` | 26 / 18 / 18 | 8, 0, 0 | 0 |
| `fusion_timeline` (frozen, D5) | 291 / 173 / 173 | 121, 3, 170 (`occurred_at`) | run-time `occurred_at` |

**Which deletions remain, and why.** All 93. The stage-2 log of copy A gives the reason for each: the source article
is in neither the live `articles` table nor the 35 archive files. The 93 events' sources were published
**2026-09-03 → 2026-10-02** (detected 2026-11-01 → 2026-11-29). This branch's archives end at `articles_2026-09`,
and `git ls-tree` shows that `main` (as last fetched, `85489e3`) holds **different blobs** for `articles_2025-12`,
`articles_2026-01` and `articles_2026-09`; a `2026-10` file may exist on today's `main` (`1f2525ce…`, not fetched).
The archives committed on this branch are older versions than the ones CI will use after a merge — consistent with,
but not proof of, the hypothesis that CI's archives hold these sources (owner question **O-M06-1**).

## 4. History preservation (M05 §4 recomputed, new code only)

| Pre-existing rows | A (archives) | B (no archives) |
|---|---|---|
| deleted | the 93-event cascade above | the same, row for row |
| overwritten history columns | `trading_experiences.created_at` 0 (table identical) · `events.created_at` / `detection_time` 0 · `article_event_links.created_at` 0 · `fusion_review_cases.created_at` 0 · `fusion_decisions.decided_at` 1 (the one decision whose canonical event changed, as in M05) · `research_features` identical (stage 7 not run) | identical |
| rebuilt derived snapshots | `fusion_timeline.occurred_at` 170, `memory_patterns` 803 (`created_at`; also `quality` 44, `notes_json` 111), `outcome_aggregates.computed_at` 3,769 | identical |
| new tables written by the new code | `article_entity_link_provenance` 3,971, `canonical_event_identity` 110, `canonical_event_corroboration` 110, `pipeline_runs`/`_staging`/`_consumption` 1 each | identical (other run id) |

**Verdict (VERIFIED on a real copy):** the M03 history guarantees hold with and without the archives, exactly as in
M05's new-code column. 62 tables are identical on all three databases; the 24 that differ do so only as above, plus
additive columns (`signals`, `predictions`, `trained_models`, `model_evaluations`, `outcome_measurements`) that the new
code's schema initialisers add (empty, not values).

Note: H ran before the review fixes, so `compare_h.py` applied the first version of rule v2; the final version only
excludes more experiment rows (review F5), and none of the 24 differing tables is an experiment table, so the
results above are unaffected.

## 5. What this rehearsal does NOT prove

* That CI's archives (on `main` at release time) contain the 93 sources: only the archives of commit `d15421e` were
  allowed (§3.5); `main` was not fetched.
* Anything about stages 4–9 and 14–16 (never run), the GitHub runners, the publication protocol, the clock or
  concurrency between workflows.
* That stages 10–13 behave the same on predictions of a `feature-policy-v2` model: they consumed only the stored
  (legacy) predictions; with stage 9 not run there were no new predictions to signal or measure.
* Any predictive or trading value.
