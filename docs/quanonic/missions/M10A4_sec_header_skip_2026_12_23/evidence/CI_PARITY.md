# M10A4 step 6: the full suite on the final code (CI parity on the merged tree)

Evidence tag: **TESTED** (ran here, 2026-12-23, in a data-free disposable copy built by `_m10a_helpers\ci_parity_m10a.py`;
never the unrestricted suite in the checkout). Same command and environment as in M10A3 (`B_CI_PARITY.md`).

**The acceptance rule of the mission is not met as written:** besides the accepted Windows test, one more test failed once.
Whether to accept that is an owner decision (Q-M10A4-4).

| Item | Run 2 |
|---|---|
| Base (`origin/main`) | `87d55cc128a7664d3cb34e0ce6512b28530983cc`; fetched again after the run: not moved |
| Head | `cac07386e3ef4691e4dd0b145eeef86b300a034f` (the review fixes; the last commit that changes code or tests) |
| Merged tree | `4cdcc97808578302ee4e3e057ec9d90ee1854052` |
| Tree entries / written / filtered out; problems | 1,351 / 1,301 / 50; none |
| Duration | 2,120 s |
| Ran | **7,811** = the 7,783 of M10A3 + the 28 new tests |
| Result | `FAILED (failures=2, skipped=155)` |
| Non-ok 1, accepted | `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` |
| Non-ok 2, **not on the accepted list** | `tests.scripts.test_td35_scope_c_fusion_gate.TestAdmitted.test_older_superseded_run_does_not_block_a_confirmed_latest_run` |
| `src/check_registry_collisions.py` | exit 0 |

Run 1, on `717c2e3`, was stopped at about 6,200 tests because the review changed the code. It had not reached this test and
is not evidence.

## The second failure

The test starts two populate runs one after the other and expects the second to be the latest. The gate refused with
`two populate runs share the latest started_at`: both runs had exactly the same start time.

| Check, in the same disposable copy | Result |
|---|---|
| Modules of this branch loaded by the test | none (`src/research_store`, `scripts/research_backfill.py`) |
| The test, its gate and its ledger changed by this branch | no |
| Clock frozen | the same failure, 5 of 5 |
| Clock that always moves | passes, 40 of 40 |
| Real clock, repeated afterwards | passes, 123 of 123 alone and 31 of 31 inside its class |
| Time between the two starts | 20 to 45 ms alone, 16.5 to 28 ms inside its class |
| Clock step | about 1 ms when repeated; during the suite about 15.6 ms (the durations in its log are only 0.0, 0.015 and 0.016 s) |

**Cause: very likely, not proven.** Windows gave both runs the same clock step. On Python 3.12 the clock of Windows moves in
steps of up to 15.6 ms, and the gap between the two starts comes close to that. The failure itself was not reproduced with a
real clock: with simulated steps of 15.6 ms, 92 of 92 repetitions passed on the machine as it was then (on battery).

The gate did what it should: it refuses when it cannot tell which run is the latest. The weakness is in the test. No earlier
mission recorded this failure. The full suite was not repeated: the prompt asks for one run on the final code, and the laptop
was at 34 % battery.

The workspace (`<user>\Documents\marketlens\_m10a4_ci_parity\run_2\`) stays outside the repository with its logs.
