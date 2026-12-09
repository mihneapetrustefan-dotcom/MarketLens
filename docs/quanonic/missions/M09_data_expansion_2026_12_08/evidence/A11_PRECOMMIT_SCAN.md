# A11.3: pre-commit scan and noreply check (VERIFIED, 2026-12-08)

| Item | Value |
|---|---|
| Tool | `$env:USERPROFILE\Documents\marketlens\_m09_helpers\precommit_scan_m09.py` (outside the repository, `python -I`). It prints locations and pattern names, never a matched value |
| Patterns | the `src/safety/public_exposure.py` NEVER classes (protected identifiers, e-mail addresses, account ids, token shapes, absolute user paths); private-key headers; 32-byte base64 keys; Slack and Anthropic token shapes; `KEY=value` assignments to the M09 secret variable names; the local Windows user name (whole word, any case). E-mail addresses on reserved example domains are allowed |
| Range 1 | `git diff HEAD 17ae90f` (`17ae90f` is the CI-parity snapshot of the whole Part A change set, see `A11_CI_PARITY.md`): **134 files, 11,615 added lines, 11 hits, all false positives** (table below) |
| Range 2 | the staged change set immediately before the commit, which adds the A11 records to range 1: result in `COMMIT_RECORD.md` |
| User-name check | armed (the user name was resolved from the environment; not printed): **0 hits** |
| Noreply check | **PASS**: the repository-level author e-mail is a GitHub noreply address (value not printed) |

## Hits in range 1 and their classification

| # | Location | Pattern | Classification |
|---|---|---|---|
| 1–7 | M03 and M04 `REGRESSION_REPORT.md` line 8; M05 `CHANGE_MANIFEST.md` lines 42–44, `CHECKPOINT.md` line 70, `REGRESSION_REPORT.md` line 8 | `absolute_user_path` | False positive: the A9.8 redaction itself. Every matching line has the `<user>` placeholder in place of the user segment (7 of 7, VERIFIED), and the user-name check finds 0 |
| 8–9 | M09 `MISSION_PROMPT.md` line 86 | `protected_predictor`, `protected_experiment_id` | False positive: the prompt's protected-data rule names the identifiers it forbids; it carries no value. The same names are already in more than 20 committed public files at `HEAD` (among them `CLAUDE.md` and `SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md`; file counts only, VERIFIED) |
| 10 | `tests/research_store/test_m09_sec.py` line 27 | `email_address` | False positive: the SEC's public webmaster address, which every EDGAR `master.idx` header prints. It sits in the recorded header-format fixture; the header block ends at the dashed line and is never parsed as a record. Institutional, not personal |
| 11 | `tests/research_store/test_m09_sec.py` line 373 | `key_value_secret` | False positive: a synthetic value written to a temporary folder; the test proves that the error message names the missing variable and never echoes a value |

No hit needed a change, so none was a stop condition (mission prompt, "Stop conditions").
