# M10A3: commit record

Branch `quanonic-m10a3-sec-throughput`, created at A0 from `origin/main` `0a9bc7e` with `git switch -c`. It carried the 3 uncommitted M10A2 record files.
The branch tracks `origin/main`, as `git switch -c ... origin/main` sets by default. Every push is explicit (`git push -u origin quanonic-m10a3-sec-throughput`, only after `APPROVE M10A3 PUSH`).

Before every commit:
- the noreply check: the repository-level `user.email`, then the new commit's author and committer, all checked by pattern and never printed;
- no `GIT_AUTHOR_*` or `GIT_COMMITTER_*` variable set;
- the pre-commit exposure scan (`_m10a_helpers\precommit_scan_m10a.py --cached`);
- the return/price pattern check (`_m10a3_helpers\return_price_check_m10a3.py --cached`; matches are classified by hand).

Messages come from files outside the repository. Commit objects are checked for 0 CR bytes.

| # | Commit | Message | Files | Pre-commit scan | Return/price check | Noreply (config / author / committer) |
|---|---|---|---|---|---|---|
| 1 | `23f8ad8` | `M10A2: post-push records` | 3 (the M10A2 `CHECKPOINT.md`, `COMMIT_RECORD.md`, `evidence/B_PRE_PUSH_SUMMARY.md`) | 65 added lines, 0 hits | 65 added lines, 0 matches | PASS / PASS / PASS; 0 CR bytes in the commit object and its diff |
| 2 | `c1d755c` | `M10A3 Part A: sec-fetch-parallel-v1, parallel SEC fetching under the 8/s cap` | 28 (code, tests, design note, runbook pointers, debt register entry, mission records and evidence; `CHANGE_MANIFEST.md`) | 3,261 added lines, 0 hits | 3,261 added lines, 1 match: a Python `return` statement with the loopback address in `tests/research_store/mock_edgar.py` (code, not a research figure) | PASS / PASS / PASS; 0 CR bytes in the commit object and its diff |
| 3 | `1e1d6e4` | `M10A3 Part A: the Ctrl+C tests install the default SIGINT handler` | 2 (`tests/research_store/test_m10a3_sec_parallel.py`, `docs/TECHNICAL_DEBT_REGISTER.md`) | 14 added lines, 0 hits | 14 added lines, 0 matches | PASS / PASS / PASS; 0 CR bytes in the commit object and its diff |
| 4 | `87d37d2` | `M10A3 Part A: report and records (Gate G1)` | 5 (mission folder only: `PART_A_REPORT.md`, `evidence/A_CI_PARITY.md`, `CHECKPOINT.md`, `CHANGE_MANIFEST.md`, `COMMIT_RECORD.md`) | 222 added lines, 0 hits | 222 added lines, 2 matches: the session-1 share of the owner card's request count (19 % and 16 % of the 8-K requests), not a research figure | PASS / PASS / PASS; 0 CR bytes in the commit object and its diff |
| 5 | `63e7fde` | `M10A3 Part B: G1 decisions and the live sample evidence` | 8 (the G1 addendum in `MISSION_PROMPT.md`, `OWNER_QUESTIONS.md`, the v3 runbook section 5, `CHECKPOINT.md`, `COMMIT_RECORD.md`, `evidence/B_EQUALITY.md`, `B_INTERRUPT.md`, `B_RATE.md`) | 238 added lines, 0 hits | 238 added lines, 5 matches: 5xx shares of the live requests and the share of the 8/s cap reached (`B_RATE.md`, `CHECKPOINT.md`), the row of commit 4 (owner-card session shares), a duration ("the return of `main()`", `B_INTERRUPT.md`); request statistics, not research figures | PASS / PASS / PASS; 0 CR bytes in the commit object and its diff |
| 6 | `a15c3dc` | `M10A3 Part B: fixes from the independent review` | 11 (`sec_parallel.py`, `sec_edgar.py`, `subtypes.py`, `cover_v2.py`, `sec_listing.py`, `test_m10a3_sec_parallel.py`, `mock_edgar.py`, the design note, the debt register, `evidence/B_EQUALITY.md`, `B_INTERRUPT.md`) | 292 added lines, 0 hits | 292 added lines, 0 matches | PASS / PASS / PASS; 0 CR bytes in the commit object and its diff |
