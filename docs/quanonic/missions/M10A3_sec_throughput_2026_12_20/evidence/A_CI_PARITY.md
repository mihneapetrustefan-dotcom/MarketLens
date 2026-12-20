# M10A3 Part A: the full suite (CI parity on the merged tree)

Evidence tag: **TESTED** (ran here, 2026-12-20, in data-free disposable copies built by `_m10a_helpers\ci_parity_m10a.py`;
never the unrestricted suite in the checkout). Command in each copy: `PYTHONPATH=src python -m unittest discover -s
tests -t . -v` with `MARKETLENS_TEST_HERMETIC=1` and the network black-holed, in a fresh Python 3.12.10 venv
(`pip install -r requirements.txt -c constraints.txt`, exit 0, constraints present); then
`src/check_registry_collisions.py`. `origin/main` was fetched before each run and stayed at `0a9bc7e` (no §2.8 case).

| Item | Run 1 | Run 2 |
|---|---|---|
| Base (`origin/main`) | `0a9bc7ed8cf3ef597f4f6efbedcaa1ba87e6bb49` | `0a9bc7ed8cf3ef597f4f6efbedcaa1ba87e6bb49` |
| Head | `c1d755c09eaaca97f960a895d7b1aeac57509598` (the Part A code) | `1e1d6e44bc897b801379cdcaccd41c92b500a3e9` (+ the test fix) |
| Merged tree | `72f62d2ee245aff1e175d8fe894b9d8df716de81` | `412f1c56ca9ccc5ab718af64faf753be9e14853a` |
| Tree entries / written / filtered out; problems | 1,331 / 1,281 / 50; none | 1,331 / 1,281 / 50; none |
| Duration | 1,991 s | 2,040 s |
| Ran | 7,777 | **7,777** |
| Result | `FAILED (failures=4, skipped=155)` | `FAILED (failures=1, skipped=155)` |
| Non-ok | the accepted `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused`, and three M10A3 tests: `TestGateAndHttp.test_ctrl_c_while_the_writer_waits_for_a_call_is_bounded` ("KeyboardInterrupt not raised"), `TestResumeAndInterrupt.test_b_resume_after_random_stops_equals_an_uninterrupted_run` ("130 not found in [4, 0]"), `TestResumeAndInterrupt.test_e_ctrl_c_stops_within_the_bound_and_resumes` ("0 != 130") | the accepted `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` only; the 32 M10A3 tests `ok` |
| Skips | 155 | 155 |
| `src/check_registry_collisions.py` | exit 0 | exit 0 |

**Run 1 failures: cause and fix.** The three tests pass under pytest (the research subset, 454 passed) but failed in the
full run. `tests/capture/test_capture_failures_25_9g.py` (discovered earlier, log line 2,157 vs 6,302) calls
`run_capture.main` in-process; it installs SIGINT/SIGTERM/SIGBREAK handlers that only set a stop flag and never restores
them. Every later test in the process then has Ctrl+C turned into a flag, and `_thread.interrupt_main()` (the tests'
Ctrl+C) raised nothing. Reproduced here by installing a handler that only returns before the M10A3 module (2 of 2
Ctrl+C tests failed). Fix (`1e1d6e4`, test-only): the `Interrupter` helper installs Python's default SIGINT handler for
its scope and restores the previous one, as in a real CLI run (`research_backfill.py` installs no handler). With the
returning handler installed first, the whole module then passed (32 ran, 0 failures) and the handler was restored. The
capture test's leak is pre-existing and recorded in the debt register (not changed: outside this mission's scope).

Counts: 7,777 = the A0 baseline's 7,745 + the 32 new M10A3 tests. Skips unchanged (155). **Run 2 is the Part A
result: the only non-ok is the accepted one.**

The workspaces (`<user>\Documents\marketlens\_m10a3_ci_parity\part_a\` and `part_a2\`) are outside the repository; their
logs stay there (`logs\run_summary.json`, `logs\unittest_discover.log`).
