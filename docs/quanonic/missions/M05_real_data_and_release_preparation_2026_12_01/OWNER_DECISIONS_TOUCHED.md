# M05 — Owner decisions touched, named constants and open questions

## 1. Section 10 decisions applied (all approved in the brief)

| # | Decision | How it was applied |
|---|---|---|
| 1 | Scope = P4 + P5 + P6 + P7 + P8 | Phases 1–4; see `CLOSURE_MATRIX.md` |
| 2 | Read-only network only for the release download and SHA resolution | one HTTPS GET of `db-latest/marketlens.db` (+ two header requests for size/ETag); `git ls-remote` of `actions/checkout`, `actions/setup-python`, `actions/upload-artifact`. No other network use; `gh` is not installed and was not used; no fetch/pull/push of this repository |
| 3 | O-M04-1: pandas Application Control errors stay environmental | recorded as class (c); not observed in any M05 run |
| 4 | O-M04-2: the duplicate audit runs on the real copy | done; cause in `REAL_DATA_DIAGNOSTICS.md` §5 |
| 5 | O-M04-3: FK enforcement on news/registry connections stays OFF | no change |
| 6 | O-M04-4: keep `--incremental` in stage 5 | no change |
| 7 | O-M04-5: attribution identity key deferred to OG-4 | no change |
| 8 | O-M04-7: D20 window mirroring deferred | no change; `autoresearch_protected_windows` excluded whole from every M05 read |
| 9 | O-M04-8: the owner checks the SMTP secrets | precondition 2 of `RELEASE_AND_ROLLBACK_PLAN.md` |
| 10 | O-M04-9: QB-249 stays an in-place correction, revisions kept | no change; recorded as accepted in the register entry (see O-M05-5 for the real-data scale) |
| 11 | O-M04-10: pin the loop and the promotion to a label version | P8 |
| 12 | O-M04-11: stage-11 measurement waits for a successful chain | no change; recorded as accepted |
| 13 | A third local preservation commit, never pushed | `COMMIT_RECORD.md` |

## 2. Named constants introduced or changed (each is the owner's to change)

| Constant | Value | Where | Source of the value |
|---|---|---|---|
| `SELECTION_LABEL_NAME`, `SELECTION_LABEL_VERSION` | `d5.abnormal_return`, `v1` | `src/modeling/selection.py` | what `pipeline.yml` stages 8 and 9 train and score (no `--label`/`--label-version`: `train_models.DEFAULT_LABEL`, `dataset.LEGACY_LABEL_VERSION`, `predict.py` defaults); tested statically |
| `PROTECTED_CONTENT_VERSION` | `protected-content-exclusion-v1` | `src/safety/protected_content.py` | — |
| `EXCLUDED_WINDOWS`, `EXCLUDED_HORIZON_DAYS`, `EXCLUDED_FEATURES`, `EXCLUDED_LABEL_PREFIXES`, `PROTECTED_EXPERIMENT_MARKERS`, `PROTECTED_TABLE_MARKERS` | d20/20d/60d/d60; 20, 60; `market.return_60d`; `d20.`, `d60.`; `d20`, `protected`; `d20`, `d60`, `protected` | same | brief §3.4 and M04's report constants (tested equal) |
| `WINDOW_COLUMNS`, `HORIZON_DAYS_COLUMNS`, `FEATURE_COLUMNS` | the column names the rule looks for | same | the project schema |
| `REPORT_VERSION` | `data-health-v2`, `version-comparison-v2` | the two reports | the counts now exclude the protected study (a change of meaning) |
| `PROTECTED_EXPERIMENT_SQL` | + `name NOT LIKE '%protected%'` | `scripts/audit_duplicate_comparisons.py` | brief §3.4 |
| `PINNED_ACTIONS` | checkout `11d5960a…` (v4 = v4.4.0), setup-python `a26af69b…` (v5 = v5.6.0), upload-artifact `ea165f8d…` (v4 = v4.6.2) | `tests/safety/test_m05_action_pinning.py` and the 27 workflows | `git ls-remote https://github.com/actions/<name>.git refs/tags/<tag> refs/tags/<tag>^{}` on 2026-12-01 (lightweight tags) |
| `DEFERRED_ACTIONS` | empty | same | every tag resolved |
| `FROZEN_TRIGGERS` | 28 fingerprints | same | HEAD `50e0517` |

## 3. Open questions for the owner (evidence and options; nothing decided here)

| Id | Question | Evidence | Options |
|---|---|---|---|
| O-M05-1 | What to do about canonical-event references that no longer resolve? | 1,173 of 1,358 observations/event studies and 428 of 592 signals point at a `canonical_event_id` absent from `canonical_events` (185 rows) on the published database (`REAL_DATA_DIAGNOSTICS.md` F-R1) | (a) accept as historical (retention / identity history, TD-20) and document; (b) a future read-only diagnosis classifying the missing ids (legacy vs canonical scheme), no write; (c) a repair under OG-4 identity work |
| O-M05-2 | Accept that the first release turns "abstain on everything" into scored EXPERIMENTAL predictions? | in the rehearsal the old training code cannot fit (`insufficient data to fit`) while the new walk-forward model fits but does not beat its baselines (`SHADOW_COMPARISON.md` SD-5); signals stay duplicates in the rehearsal. Both models derive from the protected predictor (O-M05-10), and the link to the deployed July–August models' abstentions is a hypothesis (F-R4) | (a) accept (everything is labelled EXPERIMENTAL; no model is promoted); (b) first runs with `train=false`; (c) hold the release until a model passes the gate |
| O-M05-3 | Apply the two unique indexes (O-M03-4)? | both keys have 0 duplicate groups on the non-protected rows of the published database (protected rows are excluded, so they are not counted) | (a) keep readiness-only; (b) apply `migrate_unique_indexes.py` on a copy, then in a release |
| O-M05-4 | Remedy for QB-253? | 18 redundant never-run drafts from one template, one per recurring error type (`REAL_DATA_DIAGNOSTICS.md` §5) | (a) de-duplicate by comparison fingerprint at proposal time; (b) one draft per comparison listing every triggering error type; (c) leave (drafts are never run) |
| O-M05-5 | Accept QB-218's in-place change of stored v1 feature values at the real-data scale? | 17,574 values change (13,551 numerically, 3,989 → NULL, 34 NULL → value); the price features of ≈1,050 of 1,358 observations; `feature_version` stays `v1`; every prior value kept in `research_feature_revisions` (`SHADOW_COMPARISON.md` SD-4). O-M04-9 described only co-timed observations | (a) accept (leak closed; revisions kept); (b) require the corrected values as a separate feature version beside v1 before release (OG-1) |
| O-M05-6 | Keep `fusion_timeline.occurred_at`, `memory_patterns` and `outcome_aggregates` as rebuilt snapshots? | rewritten on every run by both codes (170 / 803 / 3,769 rows; SD-8); `fusion_timeline` is frozen by D5 | (a) keep (derived views); (b) make them append-only (lifting D5 for the timeline) |
| O-M05-7 | May a future rehearsal run stages that compute or read protected content (5, 6, 7, 8, 9, 14, 15) on disposable copies? | they compute d20 windows/labels or `market.return_60d`, or read the protected experiment (`SHADOW_COMPARISON.md` §1); incident I-2 | (a) never (current rule); (b) allow on disposable copies with protected content excluded from every comparison and output |
| O-M05-8 | May a future rehearsal include the git-tracked `data/archives/`? | without them stage 2 deleted 93 events on both sides (SD-1); §3.7 keeps `data/` out of code copies | (a) no (current rule); (b) allow `data/archives/` only, read-only, in the rehearsal workspace |
| O-M05-9 | When to bootstrap the publication ledger (B-3)? | M04's verification needs the ledger; today's published asset is mutable and only length/ETag-checked (`REAL_DATA_DIAGNOSTICS.md` §1) | per `RELEASE_AND_ROLLBACK_PLAN.md` §2–§3 |
| O-M05-10 | Do rows derived from models that consume `market.return_60d` count as protected? | the scheduled training uses every numeric feature, the protected predictor included (`src/modeling/dataset.py:268-284`), so every deployed and rehearsed d5 model, its predictions, outcomes, attributions and experiences derive from it; M04 and M05 reports treat them as ordinary rows (counts only) (review F1) | (a) no: only the predictor's own values, d20/d60 labels/windows and the protected experiment are protected (current practice); (b) yes: exclude models whose `feature_names_json` contains it (would exclude essentially every model) ; (c) remove the predictor from the scheduled feature policy (a methodology change, OG-1) |
| O-M05-11 | Must the `d5.*.anchor-v2` labels, and experiments that name d20 labels only inside `dataset_json` / `protocol_json`, be excluded as part of the protected study? | the protected experiment's readiness check ties anchor-v2 windows d5 and d20 to `market.return_60d` (`src/impact/label_readiness.py:77-79`); §3.4 names only `d20.`/`d60.` labels and experiments by id/name (review F9) | (a) no (current rule); (b) extend `protected_content.py` (a new rule version) |
| O-M05-12 | Confirm the two metadata-only header requests made around the download | one `HEAD` request before and one after the GET, for `Content-Length` and the ETag (no token, no body); §3.5 names "an HTTPS GET of the release asset" (review F10; `CHECKPOINT.md` I-3) | (a) confirm as part of the download mechanism; (b) record as outside the permission |
