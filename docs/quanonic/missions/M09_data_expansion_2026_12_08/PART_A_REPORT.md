# M09 — Part A report

| Item | Value |
|---|---|
| Date | 2026-12-09 (work started 2026-12-08) |
| Branch | `quanonic-m09-data-expansion` (from `origin/main` `3887c45`) |
| Part A commit | `f462a73` `M09 Part A: research store, SEC/Alpaca connectors, universe, encrypted publication, M08 carry-overs` (local only; 138 files) |
| Pushed | **no** (mission prompt A11.6). No pull request |
| Deployed | **nothing** |
| Status | Part A complete. Waiting for owner gate G1 (local secret files + architect review) |

Evidence tags: VERIFIED, TESTED, REPORTED, FIXTURE, NOT VERIFIED, OWNER DECISION. Details per path are in
`CHANGE_MANIFEST.md`; the commit checks are in `COMMIT_RECORD.md`; the owner questions are in `OWNER_QUESTIONS.md`.
This report, the Part A section of `COMMIT_RECORD.md` and the G1 rows of `CHECKPOINT.md` were written after the
commit because they record its id. They are uncommitted until the next commit.

## 1. Summary

- **Research store (`research-store-v1`)**, local only and never published: an append-only writer, a read-only reader
  with `as_of`, and guards that keep it out of the repository, the release assets and the production pipeline. TESTED.
- **SEC EDGAR and Alpaca connectors**, the **universe builder (`universe-v1`)**, the **backfill command** and the
  **data-quality report (`research-data-quality-v1`)**. Every test uses recorded or synthetic fixtures. **Part A made no
  call to SEC or Alpaca**, so nothing is known yet about the real vendor responses (FIXTURE; Part B measures them).
- **Encrypted publication (`db-publication-v2`)**: AES-256-GCM `.db.enc` assets. The publish refuses without a valid
  key and never uploads plaintext. `DB_ENCRYPTION_KEY` is passed to the 44 steps that download or publish the database.
  TESTED. **Not usable before O-M09-2 is decided** (the download runs before `pip install`), and the key must exist as a
  repository secret before the merge (`RUNBOOK_DB_ENCRYPTION_KEY.md`).
- **M08 carry-overs (D12)**: `signal-eval-v2` (O-M08-14), `feature-source-owner-v1` (O-M08-15), the dependency freeze
  (`constraints.txt`, P14), counts-only run metrics (`run-metrics-v1`, P15), counts-only public reports
  (`public-report-v1`) and output filtering for every workflow script (F11), the `render_page` guard (F12), the explicit
  skip of the `daily.yml` reduce step, and the redaction of 7 local user paths. TESTED.
- **Legacy pipeline health (D13)**: report only (`LEGACY_HEALTH.md`), with owner decisions L1–L6. VERIFIED from 10 run
  logs and code reading.
- **CI parity on the merged tree** (`origin/main` `8ba69b9` + the staged change set): **7,454 tests, 1 non-ok (the known
  Windows capture-lock test, the only accepted one), 155 skipped; registry collisions exit 0.** VERIFIED.

## 2. Status by item

| Item | Result | Evidence |
|---|---|---|
| A0 preflight, branch, carried M08 rows | Branch from `origin/main` `3887c45`; the 2 M08 rows committed alone as `387026f`; baseline CI parity 7,233 tests, 1 non-ok (the known Windows test) | VERIFIED |
| A1 research store | `src/research_store/` schema, location, writer (append-only), reader (`as_of`), local secrets, rate limit, HTTP; the 14 `rs_*` tables declared in `table_owners.py`; `.gitignore` block; size estimate 17.4 GB against 814.6 GB free | TESTED (108 in `tests/research_store/`; guards 13; owners 19); size VERIFIED by metadata |
| A2 SEC EDGAR | `master.idx` and SGML header parsers, the earnings-event rule, the ≤ 8 requests/s limiter (D8), 403/429 back-off, the request budget | FIXTURE (no SEC call) |
| A3 Alpaca | bars and headline news (D7: headlines only), the stream client, the price-source rule | FIXTURE (no Alpaca call); vendor documentation read 2026-12-08 |
| A4 universe | `universe-v1` with `static-reference` and `strict` modes | TESTED on synthetic cases; the mode is O-M09-1 |
| A5 backfill command | `scripts/research_backfill.py` (plan, status, sources, resume, caps, exit codes); `RUNBOOK_RESEARCH_BACKFILL.md` | TESTED (15); never run against a vendor |
| A6 data quality | `research-data-quality-v1` (counts and rates only) | TESTED (17) |
| A7 integration boundary | `docs/quanonic/research/RESEARCH_STORE_DESIGN.md`; the production pipeline ingests no M09 data | TESTED (the guards in A1) |
| A8 encrypted publication | `db-publication-v2`; 25 workflow files, 44 `env:` lines (§2.6 item 1); the key runbook; the plaintext-asset proposal (O-M09-4) | TESTED (37 new + the 8 adapted tests); workflow diff VERIFIED (0 unexplained lines) |
| A9.1 O-M08-14 | `signal-eval-v2` is the default; v1 rows untouched | TESTED |
| A9.2 O-M08-15 | `feature-source-owner-v1`: stage 7 owns `event.independent_source_count` | TESTED |
| A9.3 P14 | `constraints.txt` (25 pins); 28 install lines (§2.6 item 2) | TESTED |
| A9.4 P15 | `run-metrics-v1` in `$RUNNER_TEMP`; no workflow change | TESTED |
| A9.5 O-M08-6 (c), F11 | `public-report-v1`; 18 more scripts print through `stage-output-filter-v1`; `--owner-detail` refused on a runner | TESTED |
| A9.6 F12 | `render_page` refuses an unprojected payload | TESTED |
| A9.7 | `daily.yml` reduce step is an explicit, logged skip (§2.6 item 3) | TESTED |
| A9.8 | 7 user paths in 5 M03–M05 records replaced with `<user>` | VERIFIED |
| A10 legacy health | `LEGACY_HEALTH.md`, owner decisions L1–L6 | VERIFIED (logs, read-only) |
| A11 close-out | CI parity (2 runs), records, scan, noreply, one local commit `f462a73` | VERIFIED (§4, `COMMIT_RECORD.md`) |

Per-module counts from targeted runs during the mission are in `CHANGE_MANIFEST.md` (historical within M09). The claim
that the tests pass rests on the CI-parity run in §4 only.

## 3. Implemented, experimental, deployed, not audited

- **Implemented (local commit `f462a73` only, not pushed):** everything in §2.
- **Experimental / opt-in:** the whole research store and its connectors (research only; the production pipeline does
  not read it); `--owner-detail` on the two report scripts (refused on a runner); `signal-eval` v1 (only with the
  protected opt-in). Nothing opt-in was promoted. `QUANT_PIT_PATH` was not enabled. `fusion_timeline` was not touched.
- **Deployed:** nothing. The workflow changes take effect only after a merge to `main`. The encrypted publication
  also needs the `DB_ENCRYPTION_KEY` repository secret and the O-M09-2 decision.
- **Not audited (NOT VERIFIED):** real SEC and Alpaca behaviour (Part B samples); the full-backfill size (an estimate);
  the workflows on a GitHub runner with encryption (no workflow was run or dispatched); the contents of the production
  database (protected, metadata only); whether a real run ever put database error text in the version-comparison
  summary (O-M09-10).

## 4. Tests that ran here

| Run | Tree | Result |
|---|---|---|
| A0 baseline (2026-12-08) | `origin/main` `3887c45` + `387026f` | 7,233 tests, 1 non-ok (the known Windows test), 155 skipped; registry exit 0 |
| A11 run 1 (2026-12-08) | `3887c45` + snapshot `17ae90f` (merged tree `308ada09`) | 7,454 tests in 1,621 s, the same 1 non-ok, 155 skipped; registry exit 0 |
| **A11 run 2 (2026-12-09), the evidence** | **`8ba69b9` + snapshot `b5f675d` of the staged index (merged tree `7a686a3`)** | **7,454 tests in 1,196 s, the same 1 non-ok, 155 skipped; registry exit 0** |

- Command: `PYTHONPATH=src python -m unittest discover -s tests -t . -v`, then `python src/check_registry_collisions.py`;
  fresh Python 3.12.10 venv from `requirements.txt` + `constraints.txt`; a data-free copy outside the repository.
- The only non-ok is `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` (§2.8).
- +221 tests against A0, all from the 16 new M09 modules and 1 new test in `test_m08_run_health_summary`.
- Run 2 was needed because `main` moved by 6 bot commits (only `data/archives/articles_2026-10.jsonl.gz` and
  `docs/index.html`). The commit differs from the tested snapshot only in 3 records (documentation).
- Pages build-risk check (`tests.safety.test_m08_pages_guard`, because `docs/` changed): 5 OK on the final records.

Details: `evidence/A11_CI_PARITY.md`.

## 5. Boundaries kept

- No call to SEC or Alpaca. No broker connection. No workflow dispatched, re-run or cancelled. No release, asset or
  ledger write. No setting, secret, variable or ruleset changed.
- Protected files: metadata only. `POSTFLIGHT_HASHES.md` shows the same existence, size and mtime as
  `BASELINE_HASHES.md`, on 2026-12-08 and 2026-12-09. The 5 untracked protected files were never opened or staged.
- Workflows: only §2.6 items 1–3 (diff classifier: 44 key lines, 28 + 28 install lines, the reduce step; 0 unexplained).
- Pre-commit scan: 11 hits, all false positives (`evidence/A11_PRECOMMIT_SCAN.md`); noreply check PASS (author and
  committer).
- Append-only records stayed append-only (`TECHNICAL_DEBT_REGISTER.md`: +38 / −0, the earlier content unchanged).
- Git: one local commit (`f462a73`) on the M09 branch; no push, no merge, no rebase, no reset, no stash.

## 6. Owner decisions (listed, not taken)

| # | Decision | Blocks |
|---|---|---|
| **O-M09-2** | **Move the workflow install step before the database download** | **the merge** |
| Key runbook | Create the `DB_ENCRYPTION_KEY` secret (`RUNBOOK_DB_ENCRYPTION_KEY.md`) | the merge (not Part B) |
| O-M09-1 | Universe classification mode | M10 use of the universe |
| O-M09-5 | SEC path for the full backfill | B3 |
| O-M09-3, -4, -6 … -11 | Key rotation, old plaintext assets, news `knowable_at`, workflow comments, dashboard v2 table, `archive_articles.yml` skip, version-comparison report, `--owner-detail` | nothing in M09 |
| L1–L6 | Legacy pipeline fixes (`LEGACY_HEALTH.md`) | nothing in M09 |
| D15 | The O-M08-13 check after the 2026-12-13 `pipeline.yml` run | Part B (B5) |

## 7. Next: gate G1

The owner creates `_secrets\alpaca.env` (Alpaca **paper** keys) and `_secrets\sec_contact.env` and reviews Part A.
On 2026-12-09, after the commit, neither the `_secrets` folder nor either file existed (metadata check only). Part B starts only with
`Resume Mission 09 Part B from CHECKPOINT.md under exactly the same rules.`
