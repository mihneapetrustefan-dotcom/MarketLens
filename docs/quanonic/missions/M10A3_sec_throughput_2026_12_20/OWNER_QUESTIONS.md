# M10A3: owner questions

The agent makes no owner decisions (§0). Each question lists the options, their costs and a recommendation. Work that does not depend on the answer continues.

| # | Question | Status |
|---|---|---|
| Q-M10A3-1 | The default of `--sec-concurrency` (1–6), and the N the owner's commands use | **DECIDED at G1 (2026-12-20, architect, owner-approved): option A.** Code default 1; the owner's commands use `--sec-concurrency 4` on the three SEC steps; the owner confirms the final N at the push approval from the Part B rate measurement, under the stop rule of the G1 addendum (`MISSION_PROMPT.md`) |

## Q-M10A3-1: the default of `--sec-concurrency`

**Evidence (Part A, offline; ESTIMATE).** On the mock EDGAR (`evidence/WP4_MOCK_THROUGHPUT.md`) the rate is
latency-bound at N = 1 and reaches the cap region (about 7.5/s on the mock, which also pays a pause at each quarter
boundary) from N = 3 when the latency is 50–400 ms. With a latency like the one measured on the serial path (mean
about 350 ms: N = 1 gives about 2.8/s on the mock, as live), N = 4 is the first value in the cap region. Above that,
N only adds requests in flight (more to discard on a stop, more connections to EDGAR) without more speed, because
the cap (8/s) binds. Every N gave identical stored data in the tests.

| Option | What it means | Cost / risk |
|---|---|---|
| **A. Code default stays 1; the owner's commands say `--sec-concurrency 4`** | the runbook and the owner card carry the option explicitly on the three SEC steps | **Recommended.** Nothing changes for any command that does not ask for it; easy to lower (3) or turn off (1) per command if EDGAR answers 429 or 5xx bursts; the card shows what runs |
| B. Code default becomes 4 | every `sec`, `sec-cover-v2`, `sec-subtype-docs` run is parallel unless `--sec-concurrency 1` is given | the same speed as A; a silent change for anyone using the old commands; the other sources refuse N > 1, so the default would have to depend on the source |
| C. Code default 1; commands use 3 | as A, with less headroom | at the cap only while live latency stays under about 0.37 s; Part B decides between 3 and 4 |
| D. Code default 1; commands use 6 | as A, with the maximum | no faster than 4 at the cap; the most requests in flight and discarded on a stop |
| E. Keep the serial path only | no change | the remaining SEC backfill stays at about 885,600 requests: about 88 h, about 14 sessions (ESTIMATE), instead of about 31–49 h, 5–8 sessions |

**Recommendation:** A with N = 4, to be confirmed by the Part B rate measurement (if EDGAR answers 429 at 4, the
plan lowers N and measures again, prompt §8.3). The owner confirms the value in the push approval.

**Decision (G1, 2026-12-20):** option A, as recommended. Part B measures N = 4 live; the pre-push summary recommends
N = 4 unless a stop condition of the G1 addendum holds (rate at N = 4 below 5/s; any 403; any 429 at N = 4, then N = 3
is measured too; a 5xx share at N = 4 clearly above the serial run's), in which case the agent stops and reports.

**Final value (push approval, 2026-12-20):** N = 4 confirmed for the owner's commands ("Final N = 4 confirmed for the
owner's commands"), with `APPROVE M10A3 PUSH`. The code default stays 1.

## R4 (independent review): `--to 2026-11-30` in the 8-K command — DECIDED

**Decision (owner, push approval, 2026-12-20):** keep `--to 2026-11-30` in the 8-K command ("R4: keep `--to
2026-11-30` in the 8-K command (owner decision of 2026-12-17)"). No change to the runbook or the card.
