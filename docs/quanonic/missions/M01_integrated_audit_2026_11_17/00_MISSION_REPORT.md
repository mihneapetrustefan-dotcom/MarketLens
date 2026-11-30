# M01 — Integrated reconciliation audit: mission report

> **Status: COMPLETE WITH GAPS.** The gaps are listed in §6. All 14 domains (A–N) were covered statically. Nothing was
> executed, tested or validated at runtime, and nothing was committed. The repository is byte-identical to the pre-flight
> baseline, apart from this new directory.
>
> Dates: started 2026-11-17, interrupted twice by API usage limits, completed 2026-11-18. Branch
> `fix-historical-retention`, HEAD `f224abc5689ae8b99680c19d16064ca80726d767`.

## 1. Executive summary

- **Size of the backlog.** 256 deduplicated items.
  - 106 confirmed defects, 55 plausible defects, 10 blocked by a decision.
  - 45 implemented with test source present (tests not run), 16 opt-in, 15 resolved since an earlier report, 8 absent, 1 protected.
  - By severity: **10 S0**, 39 S1, 98 S2, 74 S3, 35 status rows.
- **The safety perimeter is the first priority.** The ten S0 items fall into three groups:
  - **Order path:** a durable kill switch that the execution CLIs never read (QB-155); risk approval bound only to the instrument (QB-156); a `--dry-run` that still sends an order (QB-157); "paper" being a label the broker never confirms (QB-159); and a loop intake fallback that can double a paper position (QB-137).
  - **Protected data:** 36 scripts default to the protected database, and dry runs write (QB-194). Test guards open protected files whenever they exist (QB-216). The README tells readers to run unsafe steps (QB-210).
  - **CI:** the committed CI reads the git-tracked D20 ledger on every push and pull request (QB-202). `verify_phases.yml` downloads the production database and then runs the suite (QB-013).
  - None of these is a real-money path. The real-money refusal holds at the label level (QB-151), but QB-159 shows that the label is not checked against the broker session.
- **The research path.** The scheduled pipeline still trains on legacy labels with known look-ahead (QB-084, QB-071…QB-075). The point-in-time contracts exist and are opt-in (owner decision B-PIT). Measurement inputs also need repair, independent of any decision: event-type substrings (QB-034), primary participant by row order (QB-033), mixed price bases (QB-060), failed fetches counted as coverage (QB-061), and memory/attribution version pooling and as-of leaks (QB-121, QB-122).
- **The history-loss pattern.** One root cause, writers that replace or reset instead of appending (RC-01), sits behind 25 items across fusion, research tables, outcomes, attribution, memory and execution stores.
- **Previously claimed fixes.**
  - 23 claims were checked (C1–C10 and 13 Quant Engine claims): 15 are implemented with matching test source, 5 are opt-in, and 1 has a plausible residual defect. None has regressed and none is absent.
  - **None is committed at HEAD, so none is deployed.**
  - The committed workflows still publish with `--clobber` (QB-004).
- **Decisions.** The owner register has 30 rows: the 12 B-* decisions (earlier documents said 13; corrected, QB-243), Q1–Q6, the TD-35 authorization conflict, and 11 new decisions found by M01. No decision was taken.
- **The plan.** Five decision-independent work packages, WP-1 to WP-5, plus seven owner-gated packages, OG-1 to OG-7. WP-1 (safety perimeter) blocks nothing on a decision except its runtime verification (B-TEST) and the choice of CI ledger fixture (D-NEW-CI-LEDGER).

## 2. Scope coverage

Depth levels:
- **Traced:** entry point → modules → tables, with line ranges read.
- **Read:** the relevant modules were read in full or in large parts.
- **Sampled:** representative files read; the rest searched.

| Domain | Depth reached | Key files read (non-exhaustive; full lists in `raw_findings/`) |
|---|---|---|
| A Architecture, pipeline, workflows | traced | all 27 workflows; `pipeline.yml`, `daily.yml`, `tests.yml`, `verify_phases.yml`; HEAD versions via `git show` |
| B News, archive, provenance | traced | `run_daily.py`, collectors, `scripts/archive_old_articles.py`, `src/data_access/article_archive.py`, `scripts/migrate_news_to_canonical.py`, `src/domain/news_models.py`, `src/news/*` |
| C Entities, events | traced | `scripts/populate_events.py`, `src/events/extractor.py`, `taxonomy.py`, `retention.py`, `src/data_access/event_repository.py`, entity resolver, credibility |
| D Fusion, canonical identity | traced | `scripts/fuse_events.py`, `src/fusion/*`, `src/events/identity.py`, `src/pipeline/fusion_input_gate.py`, `src/data_access/fusion_schema.py` |
| E Market data | traced | `scripts/cache_price_candles.py`, `src/marketdata/*`, `src/impact/polygon_connector.py`, every candle consumer (table in `raw_findings/SWEEP_D_E.md`) |
| F Labels, event studies | traced | `src/impact/engine.py`, `pit_study.py`, `session_labels.py`, `scripts/build_event_studies.py`, `build_research_observations.py`, `build_pit_labels.py` |
| G Features, models | traced | `scripts/compute_features.py`, `train_models.py`, `predict.py`, `src/modeling/*` (engine, walk_forward, evaluation, dataset, selection, inference, promotion), `src/features/engine.py` |
| H Signals | traced | `src/signals/*`, `scripts/generate_signals.py`, `src/data_access/signal_repository.py` |
| I Outcomes, attribution, adaptive | read | `src/outcomes/*`, `src/attribution/*`, `src/memory/*`, `src/experiments/*`, `src/challengers/*`, autoresearch, adaptive layer |
| J Portfolio → execution, IBKR, capture | traced (maximum rigour) | `src/trading/*` (loop 1–1522 in full), `src/execution/*` incl. the IBKR adapter, gateway, config, intake, orchestrator; `src/portfolio/*`; `src/backtest/*`; `src/paper/*`; `scripts/run_ibkr.py`, `run_execution.py`, `run_operations.py`, `run_trading_loop.py`; capture modules |
| K Schema, migrations | read | every `CREATE TABLE` site (227 declarations in 44 files); `INSERT OR REPLACE`/`IGNORE` inventory; FK and PRAGMA inventory; migration sites |
| L Publication, CI | traced | `scripts/db_publication.py`, `src/pipeline/*`, TD-35 Stage 2 reports, CI workflows, ledger-reading tests |
| M Documentation | sampled | root README, `docs/quanonic/*`, 17 Nov mission report contradictions, runbooks |
| N Claimed fixes | traced | 12 Nov §C (C1–C10), 13 Nov Quant Engine report, the test sources named in them |
| Source documents | read in full | `CLAUDE.md`, `docs/quanonic/*`; TD register (5,316 lines, in full, by the document sweep); 12 and 13 Nov reports; TD-35/36/20 docs (status sections; T2–T9 summarised from the register); handover files outside the repository (§8–§9; no §5.14) |

**Notable files not read, with reasons.**
- Every protected file and artifact: forbidden. This includes the databases, the ledger, `data/capture/`, the T6B/T7/V4/run #19 artifacts and `docs/recovery/`, for which metadata only was recorded.
- The TD-20 T2–T9 and QUANT_MODELS reports beyond their register summaries (time).
- `src/backtest_engine.py` and `src/portfolio_simulator.py`, the legacy modules used by `run_daily.py` (QB-153).
- A few execution, paper and capture modules that were searched but not read line by line (listed in `raw_findings/SWEEP_J2.md`).

## 3. Method

1. **Pre-flight** (§4), then 10 parallel read-only sweeps: documents/TD register, A+L, B+C, D+E, F+G, H+I, J1, J2, K+M, and N plus test classification. Section 3 of the mission brief was included verbatim in every sweep prompt.
2. **Mechanical evidence check.** A stdlib parser, run with `python -I`, checked every cited file and line range of all 242 raw findings and matched each quoted code span against the cited source. Protected paths were never opened.
   - 95 of 114 confirmed-defect quotes matched the source.
   - The other 19 were re-read by hand by the main agent, and all held.
   - The S0 items and a sample of the S1 items (QB-001, QB-033, QB-046, QB-047, QB-075, QB-120, QB-122, QB-137, QB-142, QB-155–QB-159) were re-read by hand.
   - Each backlog row's evidence field states which check applied.
3. **Deduplication and synthesis.** 20 merge groups. Every original reference is kept as `raw:<id>` in `source_refs`. Root causes, severities, statuses and work packages were assigned by the main agent.
4. **Additions.** 40 rows were added: the 23 domain-N claims, 3 KM-28 sub-items, 5 documentation items, and 9 register leftovers (four of them re-verified in code: QB-248, QB-249; QB-250 and the others are REPORTED).
5. **Reconciliation.** Appendices R1–R4 of `01_MASTER_BACKLOG.md` map every TD id, every 12 Nov §F row, every handover §8/§9 row and every untitled register finding to a QB id or to "closed — evidence".

**Interruptions.** The sweeps stopped twice on API usage limits. They were resumed from their saved transcripts, and no domain was restarted (see `CHECKPOINT.md`).

## 4. Integrity: pre-flight and post-flight

| Check | Pre-flight (2026-11-17) | Post-flight (2026-11-18) | Result |
|---|---|---|---|
| HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` | same | **unchanged** |
| Current branch | `fix-historical-retention` | same | **unchanged** |
| Branch list (`git branch --list -vv`) | 6 branches (see `CHECKPOINT.md`) | same 6, same tips | **unchanged** |
| Stash count | 0 | 0 | **unchanged** |
| Staged entries | 0 | 0 | **unchanged** |
| `git status --porcelain` | 193 entries | 193 entries, byte-identical listing | **unchanged** |
| Files hashed (SHA-256, protected paths excluded) | 219 → `baseline_hashes.txt` | 219 → `postflight_hashes.txt` | **all byte-identical** (`diff` empty) |
| `data/marketlens.db` (metadata only) | 195997696 B, 2026-09-11T08:21:56Z | same | **unchanged** |
| `data/marketlens_corpus_v2.db` (metadata only) | 205807616 B, 2026-10-04T16:55:40Z | same | **unchanged** |
| `research/protected_tests/ledger.jsonl` (metadata only) | 633 B, 2026-09-14T09:08:36Z | same | **unchanged** |
| `docs/recovery/` (metadata only) | 2 files, 1124132 B and 5307 B | same | **unchanged** |
| Workflows | 27 in the working tree, 26 at HEAD | same | **unchanged** |
| New paths | — | only inside `docs/quanonic/missions/M01_integrated_audit_2026_11_17/` (final `-uall` listing: 221 entries outside this directory, identical to the baseline, plus 22 new files inside it) | **as required** |
| Temporary analysis directory outside the repository | — | deleted at the end of the mission (the scratchpad `m01/` folder) | see the final chat report |

No check failed.

**Link and path validation of the deliverables** (static script over files `00`–`07` and `CHECKPOINT.md`):
- 282 relative links and anchors: **0 broken**.
- 80 repository paths cited in backticks: 77 exist. The other 3 are modules that the blueprint proposes to create (`src/safety/protected_paths.py`, `src/execution/safety_factory.py`, `src/data_access/connection.py`), and they are marked as new.
- Paths inside the backlog evidence were checked earlier by the parser (cited line ranges exist in every row it could resolve).

## 5. Deliverables

| File | Content |
|---|---|
| [`00_MISSION_REPORT.md`](00_MISSION_REPORT.md) | this report |
| [`01_MASTER_BACKLOG.md`](01_MASTER_BACKLOG.md) / [`01_MASTER_BACKLOG.csv`](01_MASTER_BACKLOG.csv) | 256 items with all required columns; reconciliation appendices R1–R4 |
| [`02_CURRENT_STATE_MATRIX.md`](02_CURRENT_STATE_MATRIX.md) | subsystems and contracts × implemented / committed / scheduled / opt-in / tests / documented / gated / unverified |
| [`03_ROOT_CAUSES_AND_DEPENDENCIES.md`](03_ROOT_CAUSES_AND_DEPENDENCIES.md) | 17 root causes; lineage diagram; item and package dependencies; consumers affected by PIT adoption, outcome v2 and re-basing |
| [`04_OWNER_DECISION_REGISTER.md`](04_OWNER_DECISION_REGISTER.md) | 30 open decisions in one table; D1–D10 as constraints |
| [`05_ACCEPTANCE_CRITERIA_PROPOSAL.md`](05_ACCEPTANCE_CRITERIA_PROPOSAL.md) | proposed definition of done, **not approved**, with no profitability target |
| [`06_REMEDIATION_BLUEPRINT.md`](06_REMEDIATION_BLUEPRINT.md) | WP-1…WP-5 and OG-1…OG-7, with files, design, migrations, tests, docs, risks and verification |
| [`07_VERIFICATION_CONSTRAINTS.md`](07_VERIFICATION_CONSTRAINTS.md) | static test classification; CI and ledger; verification options V1–V5 |
| [`CHECKPOINT.md`](CHECKPOINT.md) | progress log |
| `baseline_hashes.txt`, `postflight_hashes.txt` | integrity evidence |
| `raw_findings/SWEEP_*.md` (10 files) | the sweeps' raw findings, kept for implementers: gate inventory, dry-run write inventories, candle consumer table, chain trace, INSERT-OR-REPLACE inventory, model parity table. They are raw: the backlog supersedes their statuses and severities. Scanned for personal data and account-identifier patterns: none found. |

## 6. Limitations and what could not be verified

- **No runtime evidence.**
  - No test, script, workflow or project import was run, and nothing was validated at runtime.
  - `IMPLEMENTED-TESTED-STATIC` means only that test source exists.
  - The 6,639-test count is static. The last full-suite results (6,466 and 6,639 OK) are REPORTED from the source laptop.
- **No data.** Every protected or production database was out of scope, so:
  - no row count, coverage, orphan count or affected-row figure exists;
  - the production effect of every S1 defect is unknown;
  - population impacts in `03` are reasoned from code logic only.
- **No GitHub state.** No network was used. Branch protection, runner behaviour (B-2), release assets, workflow run history and logs (including whether CI logs ever printed ledger content) are all NOT VERIFIED.
- **No broker.** IBKR response shapes, account-type fields, billing and session competition were not checked against a live system. In particular, the design of QB-159 must be confirmed against IBKR's documented response format.
- **Partial manual re-verification.** Every confirmed defect passed either the mechanical quote match or a manual re-read. But for most S2 and S3 items the quoted line was checked, not every step of the failure scenario. PLAUSIBLE rows are explicitly unproven.
- **Counts that disagree.**
  - Ledger-reading tests: 61 (static model, classes confirmed) vs 48 (independent direct-read count); 61 is used.
  - FK clauses: 7 executable `REFERENCES` clauses vs the "9" in the 17 Nov documentation; corrected in QB-187.
  - Open decisions: 12, not 13; corrected in QB-243.
- **Handover §5.14 does not exist.** The reconciliation used §8–§9 (QB-247; decision D-NEW-HANDOVER).
- **Not read in full:** the TD-20 T2–T9 reports, the QUANT_MODELS reports, the legacy `src/backtest_engine.py` and `src/portfolio_simulator.py`, and a few execution/capture modules listed in `raw_findings/SWEEP_J2.md`.
- **Process note.** One sweep's file search fallback listed file *names* under `.venv/` (third-party test files; no content of protected data). No protected path was opened by any sweep.

## 7. Temporary analysis scripts (outside the repository; deleted at the end)

All were stdlib-only, run with `python -I`, and never imported project code or opened protected paths:
- `hash_status.py`: SHA-256 of `git status -uall` entries, excluding protected paths;
- `parse_findings.py`: parses the raw findings and checks cited lines and quotes against non-protected source;
- `build_backlog.py`: merges, overrides and maps root causes and work packages;
- `backlog.py`: writes the CSV and renders the Markdown.

The sweeps' own helper scripts, for the N+tests and K+M sweeps, were deleted by those sweeps.
