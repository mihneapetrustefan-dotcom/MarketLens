# M07b — CI-parity fix: checkpoint log

Mission directory: `docs/quanonic/missions/M07b_ci_parity_fix_2026_12_03/`.
Resume rule (brief §9): read this file and the git state first; never repeat a commit or a push (check `git log -1`,
`git status`, `git ls-remote origin refs/heads/quanonic-local-m01-m03` before each).

## Pre-flight (2026-12-03, 17:34 UTC)

| Check | Value | As expected? |
|---|---|---|
| HEAD | `0c120cdcbf68eeb6bc2ec3e02b01d4e6e55b0511` on `quanonic-local-m01-m03` (no upstream) | yes |
| `git ls-remote origin refs/heads/quanonic-local-m01-m03` | `0c120cd…` | yes |
| `git status --porcelain -uall` | ` M` M07 `COMMIT_RECORD.md` (the push result, +45 lines); `??` the 3 `docs/QUANT_MODELS_V4_*` and the 2 `docs/recovery/*.json` | yes |
| Stash | 0 | yes |
| Commit identity | noreply: yes | yes |
| Other branches | unchanged since M07 (`backup-before-redact` 7cd520f, `main` 3a664d7, …) | yes |
| Remote `main` (information) | `c440718…` (moved again since M07) | — |
| Protected metadata (size, mtime; content never read) | `data/marketlens.db` 195,997,696 B 2026-09-11T08:21:56Z; `data/marketlens_corpus_v2.db` 205,807,616 B 2026-10-04T16:55:40Z; `research/protected_tests/ledger.jsonl` 633 B 2026-09-14T09:08:36Z; `docs/recovery/` 1,124,132 B and 5,307 B (unchanged) | yes |

**CI failure being fixed (from the owner's CI log `job-logs.txt`, outside the repository):** `Ran 7048 tests` —
`FAILED (failures=1, errors=5, skipped=203)`; command `PYTHONPATH=src python -m unittest discover -s tests -t . -v`,
Python 3.12.

**Helpers.** Stdlib, `python -I`, outside the repository in `…\marketlens\_m07b_helpers\` (deleted at the end). The
regression runner and the search wrapper were recovered from this session's transcript (M06/M07 versions) and
re-adapted; the wrapper's exclusions were re-tested on a dummy directory (only the 2 ordinary files matched; a root
target was refused).

## Progress

| Step | Status | Notes |
|---|---|---|
| Pre-flight + mission dir | DONE | above |
| Evidence: PyYAML | DONE | `.venv`: PyYAML **6.0.3** (`pip show`); `requirements.txt` has no `PyYAML` line; `tests.yml` installs `pip install -r requirements.txt` only |
| Evidence: imports | DONE | AST survey (import names only, no code run): third-party top-level names = `feedparser`, `numpy`, `pandas`, `requests`, `yaml`, `yfinance`; `yaml` unguarded in 4 test modules (+2 guarded), `numpy` unguarded in 4 files and NOT in `requirements.txt` (provided by `pandas==3.0.5`, which requires `numpy`: `pip show pandas`) |
| Evidence: scenario mode | DONE | `scripts/signal_horizon_status.py --scenario` calls `guard_path(args.db)` then `scenarios()`, which builds in-memory fixtures with `horizon_intelligence` and `target_estimation` only; neither module contains `sqlite3` or a connection call; every `sqlite3` use in the other imported modules is inside a function taking a `conn` (database modes only); no module opens anything at import. → **remedy (a)** |

| Fix 1 (PyYAML) | DONE | `requirements.txt` +12/−0 (append in the file's style; CRLF kept, prefix byte-identical): `PyYAML==6.0.3` |
| Fix 1 guard | DONE | `tests/safety/test_m07b_requirements_cover_imports.py` (import-coverage guard, 5 tests) |
| Fix 2 (remedy a) | DONE | `scripts/signal_horizon_status.py`: `--db` optional only with `--scenario`; other modes exit 2; `--db` always guarded; scenario tests (4) in the same new module; `tests/adaptive/test_signal_boundary.py` NOT edited (its test passes unchanged) |
| Targeted run | DONE | `m07b_t1` (copy, `.venv`): new module (9 tests) + `test_stage_scripts_db` → safety 2 modules, 23 tests OK; the 5 yaml-importing `tests/scripts` modules → 108 tests, only the 23 known git sub-tests (no `.git` in the copy) |
| Guard proof | DONE | `m07b_proof`: a kept copy with HEAD's `requirements.txt` restored (no PyYAML) → `test_every_third_party_import_is_installed_by_requirements` **FAIL** (`{'yaml': [...]} != {}`); with the fix: OK; copy deleted |
| CI-parity prepare | DONE | `_m07b_ci\<UTC>\`: copy 898 files, pre-run problems `[]`; 5 path matches = the acknowledged user path in M03–M05 mission docs (doc text, O-M06-11; recorded, not code); disposable `git init` + one commit, remotes none; fresh venv from `py` 3.12 (3.12.10); `pip install -r requirements.txt` exit 0 (PyYAML 6.0.3 installed; freeze in the log) |
| Static first pass | DONE | `static_m07b.py` 16/16 |
| CI-parity run | DONE | 7,013 tests, `FAILED (failures=2, errors=2, skipped=220)`, registry check exit 0 (1,688 s); the 6 CI problems fixed; non-ok: the Windows launcher case and 3 copy-scope items (research files under `docs/` outside the copy) — all passed on GitHub; test-by-test comparison with the GitHub log in `CI_PARITY_RUN.md`; copy and venv deleted, logs kept in `_m07b_ci\20261203T175208Z\logs\` |
| Full local regression | DONE | run `m07b_full` (copy `20261203T175418Z`, 778 files, problems `[]`): **233 modules, 6,304 tests, 2 skips**; only (c): launcher case, 23 git sub-tests |
| Docs | DONE | TESTING §14 (+36/−0) and register (+20/−0) appended byte-wise (prefixes identical, LF) |
| Static checks | DONE | `static_m07b.py` 16/16 PASS (allowed files only; workflows byte-identical to `0c120cd`; `tests/adaptive` unchanged; no protected path; register prefix; requirements append-only, CRLF; the three `signal_horizon_status` guard properties; secret/account/e-mail/user-path scans of added lines; no mixed line endings); only `tests.yml` reacts to push/pull_request |
| Commit C and push | IN PROGRESS | see `COMMIT_RECORD.md` |

**Helpers (SHA-256; deleted after the push):**

  * `append_docs.py` `6518ae6a455b7a2a746563884fb723af3e1b4dab5cd55ff53025a30f335972b4`
  * `ci_parity.py` `82ed96986d55f3f4eec140d82ec46b4e1bc6c3da09ec0281af59654fe5c613ce`
  * `compare_ci.py` `19bc3aa9264366cc99a4891f3607eab525d83a6bc289ea81f2f42f6413338fbf`
  * `extract_helpers.py` `055665f7f4e2070853cf77b29010e05953b0aa9e1cc38d44b3b52b66fa6fcf0d`
  * `import_survey.py` `aab0acf95b6e3c06bfd71b4935e2aa42a6a6d3f167f69f0c6fd8ee943b9dd576`
  * `postflight_m07.py` `0bd3a0b388d7d3bf63cd7762774731e38fc84b71ec99887da482b95371fe9594`
  * `push_scan_m07.py` `60e6ce350054164cc52172ead750abf9db9e02443b31eb07a6d2dcbe8db345d6`
  * `regress.py` `bb714d56a5e1aad8a45bd70bcf4c248368de3d8ac8b6ef6c6d0c4b57053b64a7`
  * `regress_m06.py` `82df59780c950d1969d44d8efcdd7ade8eb2dc9a960208556abcbd3fb40c6e9f`
  * `sgrep.sh` `a1b32bb2662dd544f45dc33fd08909fa250a171845b364123e77275fb5c26376`
  * `static_m07.py` `75979d7fdeca78847e52ccf0e15232d316faf5c15e23f2f9e84dfd87a2cfe93a`
  * `static_m07b.py` `585d10986543d4c6c89803f32847069f6c9fb3c3ffde4882f7247fb3e8754830`

## Incidents and process notes

* **I-1 (M07b, search rule §3.2; self-reported).** The first import survey (an AST parse of `src/`, `scripts/`,
  `tests/` for import NAMES only) excluded the 8 named pinned/V4/T7 files but not every file whose NAME matches
  `*t7*`, `*t8*`, `*v4_*`; it therefore also parsed e.g. `tests/modeling/test_v4_baseline.py` (and any
  `scripts/*v4_*` module). Only top-level import names were printed (`run_v4_baseline`, `run_first_baseline`,
  `build_parent_universe` among them — first-party module names). Re-run with the name patterns excluded: the same
  third-party set. The survey also parsed the protected-touching `tests/adaptive/` modules for import NAMES only
  (as the brief allows for the guard). No protected data file was involved.
