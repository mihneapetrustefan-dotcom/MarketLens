# M10A4 step 4: offline tests

Evidence tags: TESTED (run here on 2026-12-23), FIXTURE (synthetic mock EDGAR, invented filings).

## Results

| Run | Result |
|---|---|
| Research subset (`tests/research_store` and the 5 research guard modules of `tests/safety`), 4 shards in parallel | after the review fixes: 488 passed, 887 subtests, 0 failed, 0 skipped (before them, on `717c2e3`: 487 and 883; M10A3 result: 460 passed; the 28 new tests are the difference) |
| `test_m10a4_header_skip.py` alone | 28 passed, 124 subtests |
| N = 1 replay of 14 scenarios, `origin/main` code against this branch | 13 identical (requests, exit codes, messages, records, rows, checkpoints) once the three new counts, all 0, are left out. The 14th is a header answering 503 six times: before, exit 5; now it is skipped, recovered, and the run ends with exit 0, as intended |
| 21 deliberately broken copies of the code (after the review fixes) | all 21 make at least one test fail; the unbroken copy passes |

## Where each case of the prompt (§6.4) is tested, at N = 1 and N = 4

| Case | Test |
|---|---|
| One header fails for a while | `test_one_stuck_header_is_skipped_then_recovered` |
| A skipped original with its amendment in the same quarter; two originals in one period | `test_a_skipped_original_leaves_every_link_as_without_errors` (17 combinations), `test_random_failures_never_change_the_stored_rows` (30 random worlds, N = 1, 2, 4, 6) |
| A header that never recovers, then a resume | `test_a_header_that_never_recovers_…`, `test_an_amendment_that_never_recovers_…` |
| A burst that recovers; a real outage | `TestOutage` (3 tests) |
| 403 during a skip or a retry round | `TestRefused403` (2 tests), `test_refusals_of_one_url_are_carried_over_its_calls` |
| Ctrl+C during a retry wait | `test_ctrl_c_ends_a_retry_wait_at_once_and_the_run_resumes` (returns in under 1 s) |
| The other workers keep working; the limits hold | `test_the_other_workers_keep_working_and_the_limits_hold` (N = 4, real back-offs) |
| No 5xx: nothing changes | the replay above, `test_the_world_has_every_kind_of_link`, and the unchanged M10A3 equality tests |
| Stops and resumes in the middle of failures | `test_stops_and_resumes_in_the_middle_of_failures_…` (12 random histories), `test_a_checkpoint_of_the_earlier_code_resumes_normally`, `test_a_filing_stored_after_the_last_checkpoint_listed_it` |
| A quarter is never passed over or closed on a gap | `TestRefusals` (3 tests) |
| The 15-minute limit | `test_the_retries_stay_under_fifteen_minutes_a_quarter` |

"Identical rows" means equal `store_digest` digests (`canonical-rows-v1`): whole rows, link fields included. `fact_hash`
does not cover the link fields and was not used as proof.

One M10A3 assertion changed: two 503s of one header are now two back-offs of one worker, not two global pauses.
