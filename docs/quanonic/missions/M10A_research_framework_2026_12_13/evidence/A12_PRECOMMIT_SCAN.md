# A12 — Pre-commit scan and noreply check (2026-12-13)

**Run by** the mission helper `precommit_scan_m10a.py` (outside the repository, `python -I`). It prints locations and
pattern names only, never a matched value. It scans every **added** line for:
- the public-exposure NEVER classes;
- extra secret shapes (private keys, 32-byte base64 keys, vendor tokens, key=value secrets);
- the local Windows user name;
- e-mail addresses other than the allowed placeholders.

| Range | Result |
|---|---|
| Range 1: `git diff babd5b4 add243d` (`add243d` is the dangling CI-parity candidate of the whole Part A change set, see `A12_CI_PARITY.md`) | **59 files, 10,227 added lines, 2 hits, both false positives** (table below) |
| Range 2: `--cached` just before the commit (the 59 paths plus the 3 close-out records) | see `COMMIT_RECORD.md` |
| Noreply check (configured author e-mail) | **PASS** |

| # | Location | Pattern | Verdict |
|---|---|---|---|
| 1–2 | `MISSION_PROMPT.md` line 147 | `protected_predictor`, `protected_experiment_id` | **False positive.** The prompt's protected-data rule (§2.1) names the identifiers it forbids and carries no value. M09 recorded the same pair for its own prompt copy (`../M09_data_expansion_2026_12_08/evidence/A11_PRECOMMIT_SCAN.md`, rows 8–9). The names are already committed in `CLAUDE.md` and the M09 prompt. |

No secret, key, contact e-mail, account identifier, local user path or protected value was found.
