# M10A4: owner questions

The agent makes no owner decisions. None of these questions blocks the mission.

| # | Question | Status |
|---|---|---|
| Q-M10A4-1 | `sec-cover-v2` and `sec-subtype-docs` say `done` while documents are missing | OPEN |
| Q-M10A4-2 | The outage message does not match the owner's helper script | OPEN |
| Q-M10A4-3 | The values chosen by the agent (§3.2, §3.3 asked for a proposal) | OPEN: confirm at the push approval |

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

## Q-M10A4-2: the outage stop and the owner's helper script

The helper recognises a temporary error by `sec-edgar: HTTP 5\d\d persisted` (§3.2). The outage message asked for in §3.4
is `sec-edgar: 3 documents in a row failed with HTTP 503 (an outage?)`, which does not match.

**This is new for the 8-K step** (found by the independent review; an earlier version of this page said the opposite).
Until now the step had no "in a row" rule: an outage ended as `HTTP 503 persisted after 5 back-offs`, which the helper
recognised. With this branch and the helper as it is, an outage in the 8-K step is no longer taken as temporary, so
the helper would not resume by itself.

**Recommendation:** let the helper also accept `documents in a row failed with HTTP 5\d\d`, with a longer wait before the
resume (for example 15 minutes), before the next owner run with this code. The alternative is a different outage
message in the 8-K step, which would change §3.4. The script is outside the repository and was not read or changed.

## Q-M10A4-3: the chosen values

| Value | Chosen | Why |
|---|---|---|
| Back-offs for one header | 2 (2 s, 4 s): 3 requests | short hiccups pass; a stuck header is left after about 6 s instead of 62 s |
| Waits before the retry rounds | 0, 30, 60, 120, 240 s, in each of the two phases | 7.5 minutes a phase when SEC answers fast |
| Limit of a quarter's retry rounds | 15 minutes by the clock, requests included | §3.2; without it, slow 504 answers or many stuck filings would pass 15 minutes |
| Headers fetched ahead | 16 x N (was 4 x N) | results are written in order, so with 4 x N the other workers would run dry within about 2 s of a 6 s back-off |
| A later `--from` while an earlier quarter lists missing filings | refused (exit 2) | §3.1: a later amendment can link back to the missing filing. The owner's command starts at 2016-01-01, so it never meets this. A quarter stopped for another reason, with no filing listed, can still be passed over, as before |
| A listed missing filing that SEC's index does not contain on the resume | refused (exit 2), the quarter stays open | D2. If SEC ever withdraws such a filing for good, the backfill stays blocked at that quarter until the architect decides |
