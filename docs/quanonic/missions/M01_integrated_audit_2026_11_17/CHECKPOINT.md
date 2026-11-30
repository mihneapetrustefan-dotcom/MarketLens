# M01 — Integrated Reconciliation Audit: checkpoint log

Mission directory: `docs/quanonic/missions/M01_integrated_audit_2026_11_17/`.
Resume rule: a resumed session reads this file and the partial deliverables, then continues from the
first domain not marked DONE. Completed domains are not redone.

## Pre-flight baseline (2026-11-17)

| Check | Value |
|---|---|
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Current branch | `fix-historical-retention` (tracks `origin/fix-historical-retention`) |
| Local branches | 6: `backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7 (behind origin/main by 330 per the local tracking ref) |
| Stash count | 0 |
| Staged entries | 0 |
| `git status --porcelain` entries | 193 (190 from the migration + `README.md` modified, `CLAUDE.md` and `docs/quanonic/` from the 17 Nov documentation mission) |
| Files hashed (`-uall`, protected paths excluded) | 219 → [`baseline_hashes.txt`](baseline_hashes.txt) |
| Excluded from hashing | `docs/recovery/` (2 JSON files — recovery directory, metadata only), everything under `data/` and `research/protected_tests/` |
| Workflows | 27 in the working tree, 26 at HEAD (`git ls-tree`) |
| `monthly_backfill.yml` vs `migrate_phase1.yml` | identical SHA-256 `0e487291…db825a` — VERIFIED |

Protected-file metadata (size in bytes, last-write UTC; content never read):

| Path | Size | mtime |
|---|---|---|
| `data/marketlens.db` | 195997696 | 2026-09-11T08:21:56Z |
| `data/marketlens_corpus_v2.db` | 205807616 | 2026-10-04T16:55:40Z |
| `research/protected_tests/ledger.jsonl` | 633 | 2026-09-14T09:08:36Z |

`docs/recovery/` metadata: `TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` 1124132 B (2026-11-09),
`TD29_TD30_BUILD_REPORT_2026_11_10.json` 5307 B (2026-11-10).

Temporary analysis directory (outside the repository, to be deleted at the end): the session scratchpad
folder `m01/`.

## Progress

| Step | Status | Notes |
|---|---|---|
| Pre-flight | DONE | above |
| Source documents read | DONE (DOCS sweep) | TD register read in full by the DOCS sweep: 37 registered ids (TD-01..TD-36 + TD-02b); TD-37/38/39 proposals only; 42 untitled findings; 33 §F defects. Master handover has NO §5.14 (sections 1–10); §8–§9 used instead. Open-decision register has 12 B-* sections, not 13 (the 17 Nov validator counted the 'Other open items' block). | Read by the main agent: `CLAUDE.md`, `docs/quanonic/*` (author of the suite, 17 Nov), 12 Nov report §C–§F, TD-35 owner decisions (D1–D10, Q1–Q6), open-decision register. Full TD-register read delegated to the DOCS sweep. |
| Interruption | 2026-11-17 evening | All 10 sweeps stopped on an API usage limit before writing any findings; resumed 2026-11-18 from their saved transcripts (no domain restarted). `05_ACCEPTANCE_CRITERIA_PROPOSAL.md` was drafted before the interruption. |
| Domain sweeps launched | DONE (all 10 reported) | 10 parallel read-only sweeps (DOCS, A+L, B+C, D+E, F+G, H+I, J1, J2, K+M, N+tests), Section 3 included verbatim in every prompt; raw findings land in the session scratchpad `m01/findings/` and are re-verified by the main agent before entering the backlog. If interrupted, re-run only the sweeps whose domains below are not DONE. |
| A Architecture / workflows | DONE | A+L sweep: 26 raw items; AL-01 (stage gating) and AL-18/AL-19 (CI reads tracked ledger / downloads production DB then runs suite) re-verified by main agent. |
| B News / archive / provenance | DONE | B+C sweep: 28 raw items (16 confirmed). |
| C Entities / events | DONE | see B; BC-15 (primary participant by row order) re-verified by main agent. |
| D Fusion / canonical identity | DONE | D+E sweep: 28 raw items (13 confirmed, 8 plausible); DE-03/04/06 re-verified by main agent. |
| E Market data / price basis | DONE | see D (shared sweep); candle consumer table in raw findings. |
| F Labels / event studies | DONE | F+G sweep: 32 raw items (17 confirmed); FG-05 re-verified by main agent. |
| G Features / models / evaluation | DONE | see F; model-type parity table in raw findings. |
| H Predictions / signals | DONE | H+I sweep: 36 raw items (12 confirmed, 8 plausible, 9 resolved since report). |
| I Outcomes / attribution / adaptive | DONE | see H; HI-18 and HI-21 re-verified by main agent; no S0 path from research/adaptive layers to models, thresholds, risk or broker found. |
| J Portfolio → execution / IBKR / capture | DONE | J1: 25 raw items; J2: 32 raw items (4 S0). S0 items J1-01 and J2-01/02/03/06 re-verified by the main agent against code. |
| K Schema / migrations / transactions | DONE | K+M sweep: 28 raw items; KM-13 (default protected --db, dry run writes) and KM-24 re-verified. |
| L Publication / CI governance | DONE | see A (shared sweep). Static ledger-reading test count: 48 found by the sweep vs 61 reported earlier — to be reconciled with the N+tests sweep. |
| M Documentation alignment | DONE | see K; plus 5 documentation items from the DOCS sweep. |
| N Previously claimed fixes | DONE | N+tests sweep: 23 claims checked (C1–C10 + 13 Quant Engine claims): 15 implemented with test source, 5 opt-in, 1 plausible defect, 0 regressed, none committed at HEAD. Static test model re-derived: 228 modules / 6,639 tests; 0 hermetic misclassifications in 19+ spot checks. |
| Synthesis | DONE | 242 raw items parsed; every cited file/line range checked mechanically; 95/114 confirmed-defect quotes matched in source, the other 19 re-verified by hand (all held); 20 merge groups; 256 backlog rows (216 from sweeps + 40 added: 23 domain-N claims, 3 KM-28 sub-items, 5 documentation, 9 register leftovers). `01_MASTER_BACKLOG.csv/.md` WRITTEN with reconciliation appendices R1–R4. |
| Deliverables 00–07 | DONE | 00, 02, 03, 04, 06, 07 written 2026-11-18; 05 drafted 2026-11-17; raw sweep findings kept in `raw_findings/`. |
| Post-flight | DONE | HEAD, branch, branch list, stash 0, staged 0, porcelain (193, byte-identical listing), 219/219 hashes identical (`postflight_hashes.txt`), protected metadata unchanged; links 282/0 broken. Temporary scratch folder deleted. Mission COMPLETE WITH GAPS. |
