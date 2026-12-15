# M10A B3 — merge, checks, independent review and fixes (2026-12-14)

Evidence tags: VERIFIED (checked here, output read), TESTED (a test that ran here), REPORTED (said by the reviewer
or a tool, not re-derived), NOT VERIFIED. Paths are written as `$env:USERPROFILE`.

## 1. Merge of `origin/main` (B3.1)

* `git fetch origin`; `origin/main` was `689c998`: 6 bot commits since the branch point, touching only
  `data/archives/articles_2026-10.jsonl.gz` and `docs/index.html` (VERIFIED, metadata only).
* `git merge --no-ff origin/main` → merge commit `4884de6` (parents `edb7edf`, `689c998`), no conflict, Co-Authored-By
  trailer, author and committer both `…@users.noreply.github.com` (VERIFIED, yes/yes pattern check).

## 2. CI parity, run 1 (merged tree before the review fixes)

`ci_parity_m10a.py prepare` on `git merge-tree --write-tree origin/main HEAD` = tree `5533136f2b7920f91a2e1e082475bc5a31c38a52`
(1,259 entries, 1,209 written, 50 filtered by the protected-path filter); a fresh Python 3.12 venv from
`requirements.txt` + `constraints.txt` (pip exit 0); then `PYTHONPATH=src python -m unittest discover -s tests -t . -v`
with `MARKETLENS_TEST_HERMETIC=1` and the network black-holed, and the registry-collision check (TESTED):

| Ran | Result | Non-ok | Collision check | Time |
|---:|---|---|---|---:|
| 7,620 | FAILED (failures=1, skipped=155) | only `test_second_supervisor_is_refused` (the known Windows capture-lock test, accepted by §2.7) | exit 0 | 1,745 s |

7,620 = Part A's 7,602 + the 18 Part B tests (9 subtype scope, 8 server errors, 1 cessation). Run 2 (after the review
fixes) is in section 7.

## 3. Other checks (B3.2)

| Check | Result |
|---|---|
| `actionlint` 1.7.12 on `.github/workflows/` | only the pre-existing `pipeline.yml:75:19` finding; `git diff origin/main HEAD -- .github` is empty (VERIFIED) |
| Pages guard (`tests.safety.test_m08_pages_guard`) | 5 OK (TESTED) |
| Full-range scan `origin/main..HEAD` (secrets, e-mail addresses, user paths, account ids, protected names) | 70 files, 11,583 added lines, 2 hits: the 2 known Part A false positives in `MISSION_PROMPT.md:147` (the names of protected items, quoted by the prompt) (VERIFIED) |
| Noreply, every commit of the range | `4884de6`, `edb7edf`, `0bdcd9f`, `babd5b4`: author and committer `…@users.noreply.github.com` (VERIFIED) |
| Protected metadata (size, mtime only) | 15 of 15 identical to the B0 re-entry (VERIFIED) |

## 4. Independent read-only review (B3.3)

A separate agent, read-only, with the full B3.3 checklist; it ran the 13 `test_m10a_*` modules and the 3 guard modules
(162 tests, OK) and three inline checks on an in-memory store (no file written, no store opened) (REPORTED).

| Checklist item | Reviewer's verdict |
|---|---|
| 1. No guard weakened, no workflow changed | PASS (no diff in `.github/`, `src/safety/`, `db_publication.py`; the M09 guard test only extended) |
| 2. Research data stays local | PASS (output folders inside a git working tree refused; stores through `guard_store_path`) |
| 3. The production pipeline reads no research data | PASS (only the allow-listed owner-run scripts import `src.research_store`) |
| 4. The seal cannot be bypassed | FAIL → F1, F6 (fixed) |
| 5. The prereg hash check is enforced | partial → F3 (fixed) |
| 6. No look-ahead | partial → F2 (fixed), F7 (recorded, Q-M10A-15) |
| 7. Costs and capital match §1.2 | PASS on the parameters; defects F4, F5, F9 (fixed) |
| 8. No secret, e-mail, path or licensed content | PASS (the owner's GitHub handle in three records: Q-M10A-17) |
| 9. Every claim has evidence | partial → F8 (corrected in the debt register; sensitivity implemented) |

| Finding | Reviewer severity / verdict | Disposition | Test |
|---|---|---|---|
| F1 seal bypass with non-canonical dates (`'20251130'`) | should-fix, CONFIRMED | fixed | `TestSealHardening.test_non_canonical_dates_are_refused`, `test_returned_rows_are_checked_again` |
| F2 holdout direction chosen from holdout data | should-fix, CONFIRMED | fixed | `TestHoldoutDirection` (3 tests) |
| F3 prereg hash bound to any file (`--prereg-file`); trial count restarts per hash | should-fix, CONFIRMED | fixed; the draft prereg aligned (Q-M10A-16) | `test_the_scripts_hash_only_the_committed_path`, `test_the_committed_file_check_in_a_git_working_tree`, `TestTrialCount`, dry-run test 2 |
| F4 backtest ignores corporate actions | should-fix, CONFIRMED | fixed | `test_a_split_rescales_the_position`, `test_a_split_in_the_lookback_does_not_inflate_the_volatility`, `test_a_cash_merger_closes_at_the_consideration`, `test_the_spy_benchmark_counts_dividends` |
| F5 missing exit bar; dropped liquidation | should-fix, CONFIRMED | fixed | `test_a_missing_exit_bar_closes_at_the_next_open`, `test_a_full_stop_liquidation_waits_for_the_next_bar` |
| F6 unsealed actions and universe inputs; v1 post-window bars | should-fix, CONFIRMED / PLAUSIBLE | fixed; v1 post-window bars recorded (M09 tools only) | `test_actions_are_sealed_by_effective_date`, `test_universe_inputs_are_sealed` |
| F7 cessation corroborated by an unfetched gap | should-fix, PLAUSIBLE | recorded; part of Q-M10A-15 (the master builds are on HOLD) | — |
| F8 overstated claims; −100% sensitivity missing | should-fix, CONFIRMED | sensitivity implemented; claims corrected in the debt register (reports not edited) | `test_missing_exits_carry_the_worthless_sensitivity` |
| F9 placebo draws non-members; no earnings or delisting exits | note, CONFIRMED | fixed; no contrary exit for a random entry (named relaxation) | `test_the_placebo_draws_members_of_the_drawn_session` |
| F10 an R1 5xx recorded for ever as "no cover" | note, CONFIRMED | fixed | `test_an_r1_failure_is_never_recorded_as_no_cover` |
| F11 liquidity window; sample-store path check; short proceeds; `class_key`; GitHub handle | notes | liquidity and real-path check fixed; the rest recorded (Q-M10A-15, Q-M10A-17, module text) | `test_liquidity_uses_the_sixty_sessions_before_the_entry` |

## 5. The new tests fail on the code before the fixes (TESTED)

A scratch copy (outside the repository) of `src/`, `scripts/`, `tests/` and the pre-registration, with every changed
`src/` and `scripts/` file replaced by its `HEAD` version (`git show HEAD:<path>`), ran
`tests.research_store.test_m10a_review_fixes`: **17 tests, failures=3, errors=14**. The 3 failures are the seal
behaviour itself (F1, F6). The 14 errors come from parameters and functions added by the fixes (the reviewer's inline
runs had shown those behaviours: a −50% split trade, equity 9,293.49 instead of about 10,000; a position held six
weeks past its horizon). With the fixes: 17 OK.

## 6. Targeted runs after the fixes (TESTED, the CI-parity venv, hermetic)

| Command | Ran | Result |
|---|---:|---|
| `python -m unittest discover -s tests/research_store -t .` | 271 | OK |
| `python -m unittest tests.safety.test_m10a_research_guards tests.safety.test_m09_research_store_guards tests.safety.test_m08_pages_guard tests.safety.test_m09_public_safe_reports` | 45 | OK |
| `python -m unittest tests.research_store.test_m10a_prereg_gate` (after the pre-registration text update) | 13 | OK |

## 7. The Part B sample dry run, re-run on the fixed engines (SAMPLE: NOT EVIDENCE)

Same commands as Part B (`research_engines.py event-study --run-kind sample --mode strict`, then `backtest` long-only
and `--long-short` with that study, then `research_stage_gate.py`), on the sample store, development dates only;
outputs stay in `$env:USERPROFILE\Documents\marketlens\_research_store\reports\` (TESTED; structural counts only,
no result is reported):

| Step | Exit | Time | Structure |
|---|---:|---:|---|
| event-study-v2 | 0 | 2.9 s | 33 attached events, 64 registered summaries |
| backtest-v2 long-only | 0 | 10 min 29 s | 12 hypotheses, 5 with fills, 70 fills; skipped: short-not-allowed 88, size-zero 8, max-positions 1; late exits 0, unresolved 0; placebo 1,000 draws |
| backtest-v2 long/short | 0 | 10 min 31 s | 12 hypotheses, all with fills, 210 fills; late exits 0, unresolved 0; placebo 1,000 draws |
| stage gate (each) | 0 | 1.3 s / 1.2 s | label carried; the E12 kill text printed (expected with 33 events, not a result) |

Every output carries `SAMPLE: NOT EVIDENCE`. The engines now read corporate actions for the traded and placebo
securities; the run times are within 10% of Part B's.

## 8. CI parity, run 2 (the review-fix candidate)

The staged change set was written to a candidate commit object `9cb9ba5` (`git write-tree` + `git commit-tree`, no
branch moved; tree `f9e25eb7ca546464f5899fd5e0fcdf776f881153`). `git merge-tree --write-tree origin/main 9cb9ba5`
gives the same tree (`origin/main` `689c998` is already merged). Prepare: 1,262 entries, 1,212 written, 50
filtered, no problems (18 notes: older records already on `main` that contain an absolute Windows user-profile path; none in the M10A folder);
pip exit 0 with the constraints. Run (TESTED):

| Ran | Result | Non-ok | Collision check | Time |
|---:|---|---|---|---:|
| 7,640 | FAILED (failures=1, skipped=155) | only `test_second_supervisor_is_refused` (the known Windows capture-lock test) | exit 0 | 1,869 s |

7,640 = run 1's 7,620 + the 20 B3 tests (17 review-fix tests, 2 pre-registration tests, 1 server-error test).
`origin/main` was still `689c998` after the run (`git ls-remote`).

The B3 commit is this candidate plus the records that state these results (`00_MISSION_REPORT.md`, this file,
`POSTFLIGHT_HASHES.md`, `COMMIT_RECORD.md`, `CHECKPOINT.md`); the check is in `COMMIT_RECORD.md`.
