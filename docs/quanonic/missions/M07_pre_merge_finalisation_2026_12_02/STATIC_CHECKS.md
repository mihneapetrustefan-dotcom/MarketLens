# M07 — Static checks (§11.1)

`static_m07.py` (stdlib, `python -I`, outside the repository; SHA-256 in `CHECKPOINT.md`): parses source and workflow
TEXT and git objects only; imports no project code; opens no protected path; reads no file covered by the §3.2
exclusions (check X0 proves none of the changed files is one). Run on the final working tree against merge commit A
(`03ccc38`) and `origin/main` (`cc5bbcf`), and against the M07 real-data reports (N4b).

It carries the M02–M06 checks that apply to M07's changes (parsing, control bytes, workflows unchanged, pinned
`uses:`, order call sites, execution/portfolio/paper/adaptive/capture files unchanged, argparse defaults, direct
`sqlite3.connect(args…)`, `tests` imports, protected locations named in code, write-SQL literals, DROP/RENAME,
secrets, account identifiers, URLs, real-data strings, M01–M06 deliverables, register prefix, `feature-policy-v2`
flag, predict/loop refusals, rule v2 in the new report SQL, no workflow applying the unique-index migration) and adds
the M07 checks of the brief: **W2** triggers, schedules and concurrency equal `origin/main` for shared workflows;
**W3** every `uses:` pinned; **M7-1/M7-2** the 4A refusal precedes the experimental test inside the same check step
and the gate lost no line; **M7-3** 4B changes no old identity; **M7-4** no `main` change dropped a guard;
**M7-5** no real-data or archive content in any repository file; **I3/I4** no e-mail address and no new local user
path.

First pass: 37/39 — I3 (a synthetic `…@example.invalid` placeholder that already exists at commit A) and N4a (my
first URL rule was stricter than M06's informational listing) were refined to classify explicitly; no repository file
changed for them. The run was repeated after the independent review fixes (the 4A expression the M7-1 check locates became `signal_models & context.protected_predictor_models`). A later pass found the local helpers path in this mission's `CHECKPOINT.md`: replaced by `…\`, and
I4 was narrowed to the lines M07 adds (older occurrences: O-M06-11). **Final: 39/39 PASS.**

| # | Check | Result | Detail |
|---|---|---|---|
| 1 | INV | PASS | 28 changed or new files vs commit A (9 Python, 7 modified Python) |
| 2 | X0 no changed file falls under the search exclusions (so every check below may read them) | PASS | none |
| 3 | A1 Python files parse | PASS | 9 files |
| 4 | A2 no control bytes | PASS | none |
| 5 | W1 workflows byte-identical to commit A (M07 commit B changes none) | PASS | empty |
| 6 | W2 triggers, schedules, branch filters and concurrency equal origin/main for every shared workflow (dispatch-input texts excluded) | PASS | 26 shared workflows equal |
| 7 | W3 every uses: pinned to a 40-hex SHA | PASS | all pinned |
| 8 | S6 no workflow applies the unique-index migration | PASS | none |
| 9 | C order call sites per modified file equal commit A | PASS | equal |
| 10 | N3c no execution/portfolio/paper/adaptive/capture/backtest/sizing/mode/config file changed | PASS | git diff --stat empty |
| 11 | N3 added lines of the 4A files name no order/broker/risk/sizing token | PASS | none |
| 12 | M7-1 4A refusal inside the governance step, BEFORE the experimental test, same check count | PASS | {"governance": 13185, "refusal": 13789, "experimental": 14434, "checks_in_step": 1} |
| 13 | M7-2 4A removed no line of the gate or the codes (additions only) | PASS | {"numstat": ["3", "0", "src/domain/trading_loop_models.py", "39", "0", "src/trading/eligibility.py"]} |
| 14 | M7-2b the loop hands the refused set to the gate | PASS | 1 call site |
| 15 | M7-3 4B pre-policy identity map unchanged (old identities never rewritten) | PASS | MODEL_IDENTITY_VERSION = {training_dataset.LEGACY_LABEL_VERSION: "v1",                           training_dataset.PIT_LABEL_VERSION: "pit-v1"} |
| 16 | M7-3b no added code updates stored models, predictions or evaluations | PASS | none |
| 17 | M7-3c every new model spec uses the policy identity | PASS | no pre-policy literal in a new specification |
| 18 | S1 feature-policy-v2 flag still set only by train_models.py, on both paths | PASS | 2 call sites; default False |
| 19 | S2 predict.py and loop refusals still present | PASS | present |
| 20 | S3 the new report section applies rule v2 and the d20/d60 exclusion in its SQL | PASS | present |
| 21 | D no argparse default in a changed script names a protected location | PASS | none |
| 22 | E no direct sqlite3.connect(args.) in changed scripts | PASS | none |
| 23 | H no src/ or scripts/ module imports tests | PASS | none |
| 24 | M04-2 no changed code names a protected location | PASS | none |
| 25 | M1 no write-SQL literal added or removed in modified non-test code | PASS | equal |
| 26 | M2 no DROP or RENAME added to code | PASS | none |
| 27 | I1 no secret or signed-URL pattern in changed files | PASS | none |
| 28 | I2 no account-identifier-shaped string in changed files | PASS | none |
| 29 | I3 no e-mail address in changed files (noreply/example excepted) | PASS | none |
| 30 | I4 no local Windows user path added by M07 (O-M06-11: older occurrences acknowledged) | PASS | none |
| 31 | N4a every URL in a changed file classified (no data-site URL added) | PASS | {"classified": {"github.com with the <owner> placeholder": ["docs/TECHNICAL_DEBT_REGISTER.md", "docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md", "docs/quanonic/missions/M06_release_readiness_2026_12_02/COMMIT_RECORD.md", "docs/quanonic/missions/M07_pre_merge_fi... |
| 32 | N4b/M7-5 no real-data line/string (>= 40 chars) from the M07 reports in a changed file; every match classified | PASS | {"classified": {"asset SHA-256 (recorded by design)": ["docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md", "docs/quanonic/missions/M07_pre_merge_finalisation_2026_12_02/CHECKPOINT.md", "docs/quanonic/missions/M07_pre_merge_finalisation_2026_12_02/REAL_DATA_FOLLOW... |
| 33 | M7-5b no archive, database or JSONL file in commit B's paths | PASS | none |
| 34 | M7-6 no protected or data path among the changes | PASS | none |
| 35 | M7-4 no main change could drop a guard (main changed no code, test or workflow since f224abc) | PASS | empty |
| 36 | M04-5 no M01-M06 deliverable modified except M06 COMMIT_RECORD as found | PASS | {"other": "none", "m06_commit_record_sha256": "b97c9c9aeeee9426"} |
| 37 | REG register: HEAD blob is a byte-identical prefix, LF only | PASS | HEAD 280081 B, working tree 283389 B |
| 38 | L1 no modified file has mixed line endings | PASS | none |
| 39 | L2 no line-ending churn (no file loses more than 100 lines) | PASS | none |
