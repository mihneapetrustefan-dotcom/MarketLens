# M10A3 WP4: the offline tests of `sec-fetch-parallel-v1`

Module: `tests/research_store/test_m10a3_sec_parallel.py` (32 tests). Helpers: `tests/research_store/mock_edgar.py`
(a local mock EDGAR on 127.0.0.1: jittered latency, faults — status with `Retry-After`, connection reset, hang ending
in a client timeout — and the real `RequestsTransport` per thread) and `tests/research_store/m10a3_worlds.py`
(invented CIKs, accessions and documents; the M10A2 synthetic cover fixtures). Everything is FIXTURE data; no network.

| Prompt item | Test | What it shows |
|---|---|---|
| unit | `test_concurrency_bounds` | 1–6 accepted; 0, 7, bool, str, float refused; ids and step list |
| unit (d) | `test_the_same_messages_stats_and_delays_as_serial` | 9 scripted sequences (403 ×3, 429 + `Retry-After`, 403 ×2 then 200, 503 persists, 503 with one back-off, 418, 429 persists, network errors persist, one network error): same outcome, message, stats and back-off delays as `VendorHttp` |
| unit | `test_budget_is_charged_before_the_request` | the cap stops before the request; no slot leaks |
| unit (d) | `test_refusals_are_global_and_an_answer_in_flight_does_not_hide_them` | an answer to a request started before a refusal does not reset the count; a later one does |
| unit (d) | `test_concurrent_refusals_stop_with_the_serial_message` | 6 workers on 403s: only `3 consecutive HTTP 403 refusals`; the gate aborts |
| unit (c) | `test_rate_and_in_flight_under_load` | 32 starts, 8 threads: at most 8 in any 1.0 s, smallest gap ≥ 1/8 s − 30 ms, mean gap ≥ 1/8 s, at most 6 in flight |
| unit (d) | `test_a_backoff_pauses_every_worker` | a start waits for another worker's pause |
| unit (e) | `test_abort_wakes_a_pause_and_refuses_new_starts` | abort ends a 60 s pause at once; nothing starts after it |
| unit | `test_ordered_fetcher_keeps_the_input_order_and_the_prefix` | input order; on an error only the prefix before it; at most N in flight; bounded lookahead |
| unit | `test_an_input_error_is_raised_in_its_turn` | an error of the unit list comes after the units before it |
| unit | `test_a_single_call_runs_on_a_worker_and_raises_its_error_in_the_writer` | `call()` runs on a worker (serial: inline); its error is raised in the writer; the gate aborts |
| unit (e) | `test_ctrl_c_while_the_writer_waits_for_a_call_is_bounded` | Ctrl+C while waiting for a 20 s request returns within poll + drain |
| unit (f) | `test_the_serial_fetcher_fetches_inline_just_before_the_writer` | N = 1: dispatch, fetch, write, unit by unit |
| unit (b) | `test_the_writer_unit_is_all_or_nothing` | a `KeyboardInterrupt` inside `writer.unit()` leaves nothing |
| (a) | `test_a_8k_step_serial_and_parallel_store_the_same_rows` | 8-K step, 2 quarters, latency 50–400 ms, a slow original before its same-quarter amendment: N = 1/3/6 identical rows and checkpoints; amendments linked; the User-Agent unchanged |
| (a) | `test_a_cover_step_serial_and_parallel_store_the_same_rows` | cover v2 targets with every fallback and a 503 instance: identical counts, rows, checkpoints |
| (a) | `test_a_cover_v2_with_submissions_first_serial_and_parallel_store_the_same_rows` | `backfill_v3.cover_v2` from the store, submissions first: identical |
| (a) | `test_a_subtype_step_serial_and_parallel_store_the_same_rows` | subtype documents, fresh and with stored targets: identical rows, counts and request counts |
| (b) | `test_b_resume_after_random_stops_equals_an_uninterrupted_run` | random caps (exit 4) and Ctrl+C (exit 130) at random times, resumed until done: whole units after every stop; final store equals serial |
| (b) | `test_b_a_resume_may_change_the_concurrency` | N = 4 capped → N = 1 capped → N = 6: whole units; final store equals serial |
| (e) | `test_e_ctrl_c_stops_within_the_bound_and_resumes` | a request hanging 25 s: exit 130 under 8 s, the serial message, `"run": "stopped"`, resume equals serial |
| (c) | `test_c_rate_and_concurrency_on_the_mock_including_retries` | over 90 requests with 429, 503 and reset retries, N = 6: gate starts ≤ 8 in any 1.0 s, server ≤ 8 per 0.95 s and ≤ 6 in flight; every retry through the gate |
| (d) | `test_d_three_refusals_stop_every_worker_with_the_serial_message` | CLI N = 1 vs N = 3: exit 5, the same stderr, no request after the end |
| (d) | `test_d_unexpected_status_and_persistent_network_errors_fail_closed_alike` | 418, persistent resets, persistent timeouts: the same exit code and stderr |
| (d) | `test_d_transient_resets_timeouts_and_429_end_in_the_same_store` | transient faults: exit 0 both ways, identical rows and network-error counts |
| (d) | `test_d_a_429_pauses_every_worker_for_the_serial_delay` | no request arrives during the 2 s back-off of another worker |
| (d) | `test_d_the_5xx_outage_rule_stops_at_the_same_document` | 3 documents in a row: the same message and the same rows written before it |
| (f) | `test_f_n1_requests_exactly_the_serial_sequence_and_starts_no_thread` | CLI N = 1: the serial algorithm's exact paths; no thread started; parameters and final line unchanged; no contact in the output |
| (f) | `test_f_n1_cover_and_subtype_sequences_are_the_serial_ones` | the exact request paths of the cover and subtype steps |
| (g) | `test_g_the_flag_is_refused_outside_its_steps_and_range` | N > 1 for other sources and N outside 1–6: exit 2, no store; the superseded and E9 refusals unchanged |
| (g) | `test_g_plan_names_the_transport_and_makes_no_call` | the `--plan` line for N = 1 and N = 4; no request |
| (g) | `test_g_a_parallel_run_records_its_transport_and_leaves_no_worker` | `sec_transport`/`sec_concurrency` recorded; `requests_used` = the http counts; the User-Agent unchanged; no contact in the output; no worker thread left |

(g) also: the existing seal, guard and refusal tests of `tests/research_store` and the research-store safety tests
run unchanged in the subset (`PART_A_REPORT.md` §4) and in CI parity.
