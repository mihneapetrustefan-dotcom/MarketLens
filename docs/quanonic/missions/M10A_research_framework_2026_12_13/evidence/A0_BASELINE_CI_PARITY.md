# A0 — Baseline CI parity (2026-12-13)

**Run by** the mission helper `ci_parity_m10a.py` (stdlib only, `python -I`, outside the repository), §2.7 of the
mission prompt. Workspace `$env:USERPROFILE\Documents\marketlens\_m10a_ci_parity\baseline\` (logs in `logs\`).

| Item | Value |
|---|---|
| Base | `origin/main` `f7fae485c3da1f352035836eb74d3bbbc1f382a6` |
| Head | `babd5b4406547ea5c839677dfe7865d55b2e697f` (the carried M09 rows) |
| Merged tree | `43d17fb64ab81d56e2ded895947764ee5a17857b` (`git merge-tree --write-tree`, no conflict) |
| Data-free copy | 1,203 tree entries; 1,153 written; 50 filtered out by path (data, protected, database, ledger, archive files); pre-run problems: none |
| Python | 3.12.10, fresh venv from `requirements.txt` with `-c constraints.txt` (pip exit 0) |
| Command | `PYTHONPATH=src python -m unittest discover -s tests -t . -v` (hermetic, network black-holed) |
| Result | **Ran 7,476 tests in 1,749 s: FAILED (failures=1, skipped=155)** (TESTED) |
| The one non-ok | `test_second_supervisor_is_refused` (`tests.capture.test_supervisor_25_9g`): the known Windows capture-lock test, the only accepted non-ok (§2.7) |
| Registry-collision check | exit 0 (TESTED) |
