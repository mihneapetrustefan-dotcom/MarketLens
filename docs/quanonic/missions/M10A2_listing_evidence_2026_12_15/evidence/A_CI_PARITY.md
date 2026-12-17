# M10A2 §7.1 — full suite on the branch and CI parity on the merged tree

Evidence tag: TESTED (ran here, 2026-12-16).

| Item | Value |
|---|---|
| Head tested | `543a3e6` (the Part A commit) |
| Base | `origin/main` `7b5bef5` (moved from `a0b676e` since A0: automated article archive and `docs/index.html` only; re-fetched after the run, unchanged) |
| Where | a data-free copy of the merged tree (`ci_parity_m10a.py prepare --base origin/main --head 543a3e6`): merged tree `62c0740`, 1,300 tree entries, 1,250 written, 50 filtered out (protected or data paths), 0 problems, 18 user-path notes in docs (18 at A0 as well); fresh venv from `requirements.txt` + `constraints.txt` (pip exit 0). CLAUDE.md forbids the unrestricted suite in this checkout, which holds protected files, so this one run serves as both the full suite on the branch and CI parity. |
| Command | the `tests.yml` command (`python -m unittest discover`), then the registry-collision check |
| Ran | 7,707 tests in 1,968 s (A0: 7,640) |
| Result | `FAILED (failures=1, skipped=155)` |
| Non-ok | 1: `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` (the accepted Windows capture-lock test, §2.8); no other failure or error |
| Registry collisions | exit 0 |

Workspace and logs (outside the repository): `$env:USERPROFILE\Documents\marketlens\_m10a2_ci_parity\partA\`,
`_m10a2_ci_parity\partA_prepare.log`, `_m10a2_ci_parity\partA_run.log`.
