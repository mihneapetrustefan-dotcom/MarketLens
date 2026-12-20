# M10A3 Part B: the full suite after the review fixes (CI parity on the merged tree)

Evidence tag: **TESTED** (ran here, 2026-12-20, in a data-free disposable copy built by `_m10a_helpers\ci_parity_m10a.py`;
never the unrestricted suite in the checkout). Command in the copy: `PYTHONPATH=src python -m unittest discover -s
tests -t . -v` with `MARKETLENS_TEST_HERMETIC=1` and the network black-holed, in a fresh Python 3.12.10 venv
(`pip install -r requirements.txt -c constraints.txt`, exit 0, constraints present); then
`src/check_registry_collisions.py`. `origin/main` was fetched before and after the run and stayed at `0a9bc7e` (no
§2.8 case: nothing to merge).

| Item | Run 3 (Part B) |
|---|---|
| Base (`origin/main`) | `0a9bc7ed8cf3ef597f4f6efbedcaa1ba87e6bb49` |
| Head | `a15c3dc02a854681eafffb59886584bee4e1fdc9` (the review fixes) |
| Merged tree | `97ce4131108127fd24b6dcac50a68dbd0c329387` (= the head's tree: the base is its ancestor) |
| Tree entries / written / filtered out; problems | 1,336 / 1,286 / 50; none |
| Duration | 2,265 s |
| Ran | **7,783** |
| Result | `FAILED (failures=1, skipped=155)` |
| Non-ok | the accepted `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` only; the 38 M10A3 tests `ok` |
| Skips | 155 |
| `src/check_registry_collisions.py` | exit 0 |

Counts: 7,783 = Part A run 2's 7,777 + the 6 review-fix tests. Skips unchanged (155). **The only non-ok is the
accepted one.** The records commit that follows changes only the mission folder (no code or test), so this run
covers the code that would be pushed.

The workspace (`<user>\Documents\marketlens\_m10a3_ci_parity\part_b\`) is outside the repository; its logs stay
there (`logs\run_summary.json`, `logs\unittest_discover.log`).
