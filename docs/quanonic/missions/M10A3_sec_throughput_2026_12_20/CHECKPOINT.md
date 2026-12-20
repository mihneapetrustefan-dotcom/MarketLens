# M10A3: checkpoint

Resume phrase: `Resume Mission M10A3 from CHECKPOINT.md under exactly the same rules.`

| Item | Value |
|---|---|
| Branch | `quanonic-m10a3-sec-throughput` (from `origin/main` `0a9bc7e`; tracks `origin/main`; pushes are explicit) |
| Current part / WP | **Gate G1** (Part A complete). Waiting for `APPROVE M10A3 PART B`; nothing in Part B has started |
| Last completed step | Part A close: subset 454 passed; code commit `c1d755c`; CI parity run 1 (3 order-dependent M10A3 Ctrl+C tests) → test fix `1e1d6e4`; CI parity run 2: only the accepted non-ok; `PART_A_REPORT.md`; the records commit |
| Next step | After `APPROVE M10A3 PART B` only: record the records commit in `COMMIT_RECORD.md` (row 4), then Part B as planned in `PART_A_REPORT.md` §8 (B1.1 first) |
| Live budget used | SEC 0 of 5,000 (Part B only); no Alpaca |
| Uncommitted paths | none (the Part A records are in the records commit; the owner card is untouched, outside the repository) |
| Protected files | the 5 protected untracked files stay untracked and excluded locally; metadata baseline in `BASELINE_HASHES.md` |
| Helpers (outside the repository) | `$env:USERPROFILE\Documents\marketlens\_m10a3_helpers\` (return/price check, commit messages, the baseline JSON); the M10A helpers in `_m10a_helpers\` reused unchanged (`ci_parity_m10a.py`, `precommit_scan_m10a.py`, `baseline_m10a.py`); CI-parity workspaces in `_m10a3_ci_parity\` |

## Steps

| Step | State | Notes |
|---|---|---|
| A0.1 read | DONE | this prompt; M10A2 `MISSION_PROMPT.md` §2 (with M10A §2); M10A2 `00_MISSION_REPORT.md`; `RUNBOOK_RESEARCH_BACKFILL_V3.md`; M09 and M10A runbooks (SEC sections) |
| A0.2 status | DONE | only the 3 M10A2 record files; the 5 protected files `!!` (ignored) |
| A0.3 fetch, branch | DONE | `main` = `49c911f`, 0 local commits, 19 behind `origin/main` `0a9bc7e` (bot commits: `data/archives/articles_2026-10.jsonl.gz`, `docs/index.html`); `git switch -c quanonic-m10a3-sec-throughput origin/main` carried the 3 files |
| A0.4 records commit | DONE | `23f8ad8` `M10A2: post-push records` (`COMMIT_RECORD.md` row 1) |
| A0.5 mission folder | DONE | files above |
| A0.6 venv, secrets | DONE | Python 3.12.10; pip install exit 0 (all satisfied); `pip check` clean; `alpaca.env`, `sec_contact.env`, `db_encryption.key` exist (sizes only) |
| A0.7 baseline | DONE | 7,745 ran, 1 accepted non-ok, 155 skipped, registry collisions exit 0 (`evidence/A0_BASELINE.md`) |
| WP1 diagnosis | DONE | `evidence/WP1_DIAGNOSIS.md`: connection reuse present; latency-bound; a pre-existing partial-unit edge found |
| WP2 transport | DONE | `src/research_store/sec_parallel.py`; `writer.unit()`; `--sec-concurrency` |
| WP3 three steps | DONE | `sec`, `sec-cover-v2` (with its submissions-first), `sec-subtype-docs` |
| WP4 offline proof | DONE | `tests/research_store/test_m10a3_sec_parallel.py` (32 tests); N=1 replay vs pre-mission 14/14 identical (`evidence/WP2_N1_EQUALS_PREMISSION.md`); mock throughput ESTIMATE (`evidence/WP4_MOCK_THROUGHPUT.md`) |
| WP5 docs | DONE | `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`; v3 runbook section 5 and pointers; debt register entry |
| §7.1 tests | DONE | research subset on the final code: 454 passed, 761 subtests (388 s); after the test fix the M10A3 module: 32 passed under pytest and 32 passed through `unittest` with a leaked flag-only SIGINT handler; CI parity run 2 on `1e1d6e4`: 7,777 ran, only the accepted non-ok, 155 skipped, registry collisions exit 0 (`evidence/A_CI_PARITY.md`) |
| §7.2 report | DONE | `PART_A_REPORT.md`; `evidence/WP4_TESTS.md`, `evidence/A_CI_PARITY.md` |
| §7.3 commits | DONE | `c1d755c` (code), `1e1d6e4` (test fix), then the records commit; local only, no push; noreply, exposure scan and return/price check before each |
| Protected metadata at the close | DONE | identical to the A0 baseline (existence, size, mtime through `os.stat`; nothing opened) |
| §7.4 G1 | STOPPED | waiting for `APPROVE M10A3 PART B` |

Process note (2026-12-20): one content search over `tests/` was not scoped to exclude `tests/adaptive/` and the
`*t7*`/`*v4_*` modules (§2.2); it listed file names only, none of those files was opened, and later searches were
scoped.
