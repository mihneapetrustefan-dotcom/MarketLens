# M10A3 A0.7: the baseline suite (CI parity, before any M10A3 code)

Evidence tag: **TESTED** (ran here, 2026-12-20, in a data-free disposable copy; never the unrestricted suite in
the checkout).

| Item | Value |
|---|---|
| Base (`origin/main`) | `0a9bc7ed8cf3ef597f4f6efbedcaa1ba87e6bb49` |
| Head (branch `quanonic-m10a3-sec-throughput`) | `23f8ad873b1cf649ac0d846caaed83ac27c8165b` (M10A2 post-push records only) |
| Merged tree (`git merge-tree --write-tree`) | `d8aa69f98a956810914d77a1d80fa0ed4fd5da37` |
| Tree entries / written / filtered out (protected or data paths) | 1,313 / 1,263 / 50; problems: none |
| Environment | fresh Python 3.12.10 venv, `pip install -r requirements.txt -c constraints.txt` (exit 0, constraints present) |
| Command | `PYTHONPATH=src python -m unittest discover -s tests -t . -v` with `MARKETLENS_TEST_HERMETIC=1`, network black-holed |
| Duration | 2,070 s |
| Ran | **7,745** |
| Result | `FAILED (failures=1, skipped=155)` |
| Non-ok | `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` only: the one accepted non-ok (prompt §2, CI parity) |
| Skips | 155 |
| `src/check_registry_collisions.py` | exit 0 |

The same counts as the historical M10A2 final run (7,745 ran, 1 accepted non-ok, 155 skipped: REPORTED in the
M10A2 records). The workspace (`<user>\Documents\marketlens\_m10a3_ci_parity\baseline\`) is outside the repository;
its logs stay there (`logs\run_summary.json`, `logs\unittest_discover.log`).
