# M10A3: checkpoint

Resume phrase: `Resume Mission M10A3 Part B from CHECKPOINT.md under exactly the same rules.`

| Item | Value |
|---|---|
| Branch | `quanonic-m10a3-sec-throughput` (from `origin/main` `0a9bc7e`; tracks `origin/main`; pushes are explicit) |
| Current part / WP | **Part B** (approved 2026-12-20 with the G1 addendum in `MISSION_PROMPT.md`): live runs done (equality PASS, interrupt PASS, rate measured; no stop condition); §8.6 done up to the pre-push STOP |
| Last completed step | Part A close: subset 454 passed; code commit `c1d755c`; CI parity run 1 (3 order-dependent M10A3 Ctrl+C tests) → test fix `1e1d6e4`; CI parity run 2: only the accepted non-ok; `PART_A_REPORT.md`; the records commit |
| Next step | none in M10A3: PR #10 is open for review and merge by the owner (never merged by the agent). The next mission's A0 commits these post-push records |
| Live budget used | SEC **4,352 of 5,000, final** (ledger: `_m10a3_helpers\partB\budget_m10a3.json`, outside the repository); no Alpaca; no further live call planned |
| Uncommitted paths | the post-push records: `COMMIT_RECORD.md` (row 7, the final scan, the push and PR), `OWNER_QUESTIONS.md` (final N, R4), this file |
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
| §7.4 G1 | DONE | `APPROVE M10A3 PART B` received 2026-12-20 with the G1 addendum (Q-M10A3-1 option A; plan approved; rate stop rule; §2.2 searches) |
| B prep | DONE | harness outside the repository (`_m10a3_helpers\partB\`: budget ledger, one-process lock, e-mail-shape check of every log, simulated Ctrl+C); store metadata recorded before the first request (main store 941,887,488 B, last modified 2026-12-18, never opened) |
| B1.1–B1.4 | DONE | 2,732 requests; equality PASS on 27 fact tables (`evidence/B_EQUALITY.md`); interrupt and resume PASS (`evidence/B_INTERRUPT.md`) |
| B2.1 | DONE (stopped, exit 5) | N = 1, 598 requests, one header 502 after 5 back-offs at the end |
| B2.2 | DONE | N = 4 `--resume`: stopped at once on the same header (22 requests); after the 600 s wait B2.2b: 1,000 requests, all 2xx, 7.63/s; B2.3 not needed (no 429) |
| Stop rule (G1 addendum 3) | DONE: not met | rate at N = 4 7.63/s; no 403; no 429; 5xx share N = 4 0.29 % vs N = 1 0.26 % over all runs (the same header's attempts) → recommend N = 4 (`evidence/B_RATE.md`) |
| Store metadata after the live runs | DONE | the main store and the earlier sample stores unchanged (size, mtime); three new M10A3 stores |
| §8.6.1 sync | DONE | `git fetch`: `origin/main` still `0a9bc7e` (unchanged since A0): nothing to merge; §2.8 not needed |
| §8.6.2 independent review | DONE | a separate read-only agent; 1 defect (R1), 2 risks (R2, R3), 8 nits, 4 evidence items; fixed with 6 tests that fail on the pre-fix code; commit `a15c3dc` (`evidence/independent_review.md`) |
| Tests after the fixes | DONE | research subset 460 passed, 763 subtests; the M10A3 module with a leaked SIGINT handler 38 ran, 0 failures; N = 1 replay 14/14 identical; CI parity on `a15c3dc` (`evidence/B_CI_PARITY.md`) |
| §8.6.3 full-range scan | DONE | commit by commit over `origin/main..HEAD` (`evidence/B_PRE_PUSH_SUMMARY.md`) |
| §8.6.4–5 records | DONE | `00_MISSION_REPORT.md`, `POSTFLIGHT_HASHES.md` (15/15 protected entries identical to A0; all research stores unchanged since the live runs), `evidence/B_PRE_PUSH_SUMMARY.md`, `COMMIT_RECORD.md`, `CHANGE_MANIFEST.md` |
| §8.6.6 STOP | DONE | `APPROVE M10A3 PUSH` received 2026-12-20: final N = 4; R4 kept (`--to 2026-11-30`) |
| Push and PR | DONE | `origin/main` unchanged (`0a9bc7e`, no §2.8 case); `git push -u` at `7088ca3`; PR #10 (base `main`); CI `test` pending at creation; auto-fix and auto-merge off |
| §8.5 owner card | DONE | `SESIUNEA_1_BACKFILL.md` (outside the repository): the top mark; `--sec-concurrency 4` in the overview table and at D8, R2 and Part F; the 8-K time 27 h 50 min at the measured 7.6/s (≈ 5 sessions; session-1 share ≈ 137,000, ≈ 18 %); 34 of 34 PowerShell blocks parse with 0 errors |

Process note (2026-12-20): one content search over `tests/` was not scoped to exclude `tests/adaptive/` and the
`*t7*`/`*v4_*` modules (§2.2); it listed file names only, none of those files was opened, and later searches were
scoped.
