# M10A2 A0.7 — baseline test run (before any M10A2 code change)

Evidence tag: TESTED (ran here, 2026-12-15).

| Item | Value |
|---|---|
| Head tested | `b614ff1` (branch `quanonic-m10a2-listing-evidence`: `origin/main` `a0b676e` + the M10A post-merge records) |
| Where | a data-free copy of the merged tree (`ci_parity_m10a.py prepare --base origin/main --head b614ff1`): 1,262 tree entries, 1,212 written, 50 filtered out (protected or data paths), 0 problems; fresh venv from `requirements.txt` + `constraints.txt` (pip exit 0). CLAUDE.md forbids the unrestricted suite in this checkout, which holds protected files. |
| Command | the `tests.yml` command (`python -m unittest discover`), then the registry-collision check |
| Ran | 7,640 tests in 1,809 s |
| Result | `FAILED (failures=1, skipped=155)` |
| Non-ok | 1: `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` (the accepted Windows capture-lock test, §2.8) |
| Registry collisions | exit 0 |

Workspace and log (outside the repository): `$env:USERPROFILE\Documents\marketlens\_m10a2_ci_parity\baseline\`,
`_m10a2_ci_parity\baseline_run.log`.
