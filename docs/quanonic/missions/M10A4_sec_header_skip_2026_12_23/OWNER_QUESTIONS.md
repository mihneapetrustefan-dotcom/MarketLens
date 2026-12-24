# M10A4: owner questions

The agent makes no owner decisions. Q-M10A4-4 has to be answered before the push; the others do not block it.

| # | Question | Status |
|---|---|---|
| Q-M10A4-1 | `sec-cover-v2` and `sec-subtype-docs` say `done` while documents are missing | OPEN |
| Q-M10A4-2 | The outage message and the owner's helper script | CLOSED: the helper already accepts it |
| Q-M10A4-3 | The values chosen by the agent (§3.2, §3.3 asked for a proposal) | OPEN: confirm at the push approval |
| Q-M10A4-4 | A second test failed in the full suite, outside this branch's code | OPEN: answer before the push |

## Q-M10A4-1: `sec-cover-v2` and `sec-subtype-docs`

**Confirmed by reading the code (VERIFIED; nothing changed there):**

- Both steps end with a `done` checkpoint whatever `failed_5xx` is (`cover_v2.py`, `ingest_cover_facts_v2`;
  `subtypes.py`, `ingest_subtype_documents`), and the run ends with exit 0.
- Their primary documents use all five back-offs (2 to 32 s), each pausing every worker. Only the XBRL instance of a
  cover filing has a short limit (one back-off).
- Neither step reads its own `done` mark: running the same command again asks only for the documents not stored yet. So
  nothing is lost, but only the `failed_5xx` count in the final line says that another run is needed.
- One more case in `sec-cover-v2`: when the instance keeps answering 5xx, the step stores the cover facts read from the
  primary document instead, and the filing counts as stored. Those rows can differ from a run without errors
  (`instance_5xx` counts these filings).

| Option | What it means | Cost |
|---|---|---|
| **A. A small mission like this one, before the first market-wide run of the two steps** | the same rule: short back-off, retry at the end, `done` only when nothing is missing; plus a decision on the instance fallback | **Recommended.** A few hours; the later builds read these facts, so a gap there would go unnoticed |
| B. No code change; the owner card says "run the step again until `failed_5xx` is 0" | works today | relies on reading one number; a stuck document pauses every worker for about a minute; the instance fallback stays |

## Q-M10A4-2: the outage stop and the owner's helper script — CLOSED, nothing to do

The outage message asked for in §3.4 (`sec-edgar: 3 documents in a row failed with HTTP 503 (an outage?)`) does not match the
pattern quoted in §3.2 (`sec-edgar: HTTP 5\d\d persisted`). It is new for the 8-K step, where an outage used to end as
`HTTP 503 persisted after 5 back-offs`.

The helper itself (`backfill_auto.py`, outside the repository, saved 2026-12-23 17:45, read here and not changed) already
accepts both messages. Its pattern was tested against the messages of this branch (TESTED): both temporary stops match; a
403 stop and a refusal (exit 2) do not, so the helper ends the session on them, as it should. Two earlier notes in this
branch, in the debt register and in the message of commit `cac0738`, say that the helper does not recognise the outage
message; they were written before the script was read.

## Q-M10A4-3: the chosen values

| Value | Chosen | Why |
|---|---|---|
| Back-offs for one header | 2 (2 s, 4 s): 3 requests | short hiccups pass; a stuck header is left after about 6 s instead of 62 s |
| Waits before the retry rounds | 0, 30, 60, 120, 240 s, in each of the two phases | 7.5 minutes a phase when SEC answers fast |
| Limit of a quarter's retry rounds | 15 minutes by the clock, requests included | §3.2; without it, slow 504 answers or many stuck filings would pass 15 minutes |
| Headers fetched ahead | 16 x N (was 4 x N) | results are written in order, so with 4 x N the other workers would run dry within about 2 s of a 6 s back-off |
| A later `--from` while an earlier quarter lists missing filings | refused (exit 2) | §3.1: a later amendment can link back to the missing filing. The owner's command starts at 2016-01-01, so it never meets this. A quarter stopped for another reason, with no filing listed, can still be passed over, as before |
| A listed missing filing that SEC's index does not contain on the resume | refused (exit 2), the quarter stays open | D2. If SEC ever withdraws such a filing for good, the backfill stays blocked at that quarter until the architect decides |

One consequence of D2 to keep in mind: a header that never answers keeps the backfill at its quarter. The run then stops with
exit 5 each time, and the helper ends the session after its series of waits. The checkpoint lists the filing.

## Q-M10A4-4: the second failure in the full suite

The prompt accepts only the known Windows test (§6). `test_older_superseded_run_does_not_block_a_confirmed_latest_run` failed
too, once, because its two runs got the same start time (`evidence/CI_PARITY.md`). It loads no code of this branch.

* **Accept it for this push (recommended).** It passed in all 154 repetitions, and the refusal it met is the correct behaviour.
* **Repeat the full suite first:** about 36 minutes, with the laptop plugged in.

Either way the test should later be made independent of the clock. That is outside the scope of M10A4 (debt register).
