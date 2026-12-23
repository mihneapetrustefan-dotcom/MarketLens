# M10A4 step 7: independent read-only review

**Reviewer:** a separate agent with a fresh context, on commit `717c2e3`, 2026-12-23. It got the prompt, the commit and the
old code, wrote its own test worlds, and changed nothing in the repository. Its scripts stay outside the repository.

**Verdict:** no blocker. No wrong link and no lost row caused by the change.

## What it tried on the two main points

* **Same rows as a run without errors (§3.1):** 59 random worlds, 471 runs with N = 1 to 6: 5xx, 403, 429 and network errors,
  request caps, hard kills, Ctrl+C at random lines, co-registrants, index and header forms that differ both ways, links
  across quarters. The final rows were always those of the run without errors. Also 84 runs with failures only, and 30
  stores begun by the old code and finished by the new one: all equal. **After the fixes below**, the same experiments
  with new seeds: 109 worlds, 923 runs, and 132 comparisons with failures only: all equal (TESTED).
* **A quarter `done` with a filing missing:** checked after each of the 471 stops: none, except F2, F5 and F6 below.

It also found correct: no 5xx at N = 1 (68 runs, old against new code: same requests, waits, messages and rows); the 403 rule in
several hundred mixed runs; the rate and in-flight limits; Ctrl+C at N = 4 (0.07 to 0.25 s); no deadlock, no lost unit.

## Findings and what was done

| # | Finding | Severity (reviewer) | Outcome |
|---|---|---|---|
| F1 | `OWNER_QUESTIONS.md` said the helper script never recognised an outage. False for the 8-K step: it used to end as `HTTP 503 persisted after 5 back-offs`, which matches; the message asked for in §3.4 does not | major (records) | **Corrected** in Q-M10A4-2. The code follows §3.4. The helper was read afterwards: it already accepts both messages, so nothing is needed |
| F2 | A listed missing filing that the index no longer contained let the quarter become `done`, with nothing in the output | minor | **Fixed:** refused (exit 2), the quarter stays open. Test added |
| F3 | The 15 minutes left out the retries' own requests and back-offs | minor | **Fixed:** a limit by the clock, `RETRY_LIMIT_SECONDS`. Test added |
| F4 | `Retry-After: 300` on every answer can hold the run for a long time (outage: 70 minutes at N = 1, 25 before; one header: 97.5 minutes) | note | One header: **about 30 minutes** with the F3 limit (measured with a simulated clock). Outage: unchanged, SEC's own request is honoured; stated in the design note |
| F5 | A quarter stopped for another reason, with no filing listed, can be passed over with a later `--from` | note, existed before | Not changed; debt register item (3), Q-M10A4-3 |
| F6 | An index that answers 404 closes a quarter that lists no missing filing | note, existed before | Not changed (`master.idx` handling is out of scope); debt register item (2) |
| F7 | An index that loses an original for one run can leave its amendment without a link | note, existed before | Not changed; debt register item (5) |
| F8 | No test for a filing stored just before an abrupt end and still listed | minor (test) | **Test added** |
| F9 | No test that the final message gives the latest status | note (test) | **Test changed** (502 first, then 504) |
| F10 | Four tests with narrow timing margins | note (test) | **Changed:** the Ctrl+C tests wait for the state they need instead of a fixed time; wider margins |
| F11 | Three inaccurate statements: look-ahead cost, the runbook on pauses, `headers_missing` absent from the final line of a refused quarter | note | **Fixed** (two texts; the final line now has the counts) |

The reviewer could not check: live EDGAR behaviour, the owner's helper script (checked afterwards), the main store, Ctrl+C with a really hanging
request (covered by the repository's tests).
