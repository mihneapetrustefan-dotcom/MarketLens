# D20 protected study: blindness status

| Item | Value |
|---|---|
| Status | **Potentially seen since 2026-08-31.** It is no longer treated as blind |
| Decided | 2026-12-06, owner + architect (M08 Part B owner decision **P4**, answering O-M08-1 item 3) |
| Recorded by | M08 Part B |
| Applies to | the protected D20 study: its predictors, labels, windows (`d20`, `d60`), experiments, the protected predictor and every result derived from them |

## Why

From 2026-08-31 the public dashboard (`docs/index.html` on `main`, served by GitHub Pages) embedded rows of the
protected study. The dashboard generator never applied protection rule v2 (M08 A9.3, `OWNER_QUESTIONS.md` O-M08-1).
Anyone could have read those rows, so the study cannot be shown to be unseen.

## Evidence (counts and locations only; no value was printed or viewed)

| What | Where | Count | First published (git metadata of `docs/index.html`) |
|---|---|---|---|
| Rows of the protected experiments, with their result fields | `D.experiments.listing` in `docs/index.html` | 2 rows | `cf102c304e`, 2026-09-20T07:30:12Z |
| An event-impact row at a protected window | `D.impact.by_window` in `docs/index.html` | 1 row | `54406f74c2`, **2026-08-31T08:32:43Z** |
| The protected predictor's coverage row | `D.research.feature_coverage` in `docs/index.html` | 1 row | `54406f74c2`, 2026-08-31T08:32:43Z |
| Rows only *linked* to the protected study (for example signals from a protected model) | the same page | not countable on the page: they carry no marker | NOT VERIFIED; assumed visible |
| The protected predictor's coverage line (a percentage, not a value) | the stage 7 step log of every `pipeline.yml` run, public Actions logs | 1 line per run | in run 47634219165 (2026-12-06) and earlier runs; filtered from printed output by M08 P21 |

Counts from the M08 A9.3 audit (`scripts/public_exposure_audit.py`, rule `public-exposure-v1`) of `docs/index.html`
at `a7a5cc7`. The first-publication dates come from bisecting 442 first-parent versions of that file.

## What follows from it

1. **No confirmatory claim may rest on the D20 study.** Any result from it counts as exploratory: the data was
   potentially seen before any unblinding.
2. **Any future confirmatory test needs a new sealed holdout**, as planned for **M10** (`docs/quanonic/RESEARCH_PROGRESS.md`:
   *a new sealed 12-month holdout*). It must be defined and sealed before anyone looks at the data it covers.
3. **The protections stay.** Protection rule v2, the protected-path guards and the protected artifacts remain in
   force; this record changes no guard. `research/protected_tests/` and every protected artifact were not opened or
   touched in writing this record.
4. **History is not rewritten** (owner decision P3). The exposed rows stay in the git history of `docs/index.html`.
   From the first regeneration after the M08 merge, the live page no longer carries them (owner decision P2: run
   *Rebuild Dashboard (All Phases)* right after the merge).

## References

- `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/OWNER_QUESTIONS.md`: O-M08-1 and the Part B decision record
- `docs/TECHNICAL_DEBT_REGISTER.md`: the M08 Part B entry, *D20 study treated as potentially seen*
- `docs/quanonic/POINT_IN_TIME_METHODOLOGY.md`, `docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md`
