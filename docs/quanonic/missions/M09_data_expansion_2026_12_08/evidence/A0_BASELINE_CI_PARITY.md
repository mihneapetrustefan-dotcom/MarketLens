# A0.8: baseline CI parity (VERIFIED, 2026-12-08)

| Item | Value |
|---|---|
| Tree tested | `git merge-tree --write-tree origin/main HEAD` = `c909ef4acc0acaa4b8d2ae5d695939d02f3d687d` (`origin/main` `3887c45` merged with `387026f`) |
| Copy | data-free raw-blob copy outside the repository: `$env:USERPROFILE\Documents\marketlens\_m09_ci_parity\baseline\copy` (1,089 of 1,139 tree entries written; 50 filtered: `data/`, `research/`, `docs/recovery`, V4 names, database/ledger files, the 5 pinned T7/T8 files); a disposable git repository with no remote |
| Environment | fresh venv, Python 3.12.10, `pip install -r requirements.txt` (exit 0). `constraints.txt` does not exist on this tree yet (it is added by A9.3) |
| Command | `PYTHONPATH=src python -m unittest discover -s tests -t . -v` (the `tests.yml` command), then `python src/check_registry_collisions.py` |
| Result | **Ran 7,233 tests in 1,674 s: FAILED (failures=1, skipped=155)** |
| The one non-ok | `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused`: the known Windows capture-lock test (§2.8), the only accepted non-ok result |
| Registry collisions | exit 0 |
| Tool | `_m09_helpers\ci_parity_m09.py prepare` / `run` (outside the repository); logs in `_m09_ci_parity\baseline\logs\` |

The 147-test difference from the Linux runner equals the 3 pinned T7/T8 test files, which are excluded from the copy
by name, as in M08 (REPORTED, M08 records).
