# QUANONIC — Mission M10A4: a stuck SEC filing header must not stop the 8-K backfill

**Issued:** 2026-12-23 by the project architect. Owner decisions approved 2026-12-23 ("da la toate").
**Repository:** `mihneapetrustefan-dotcom/MarketLens` (PUBLIC). The technical identity stays MarketLens.
**Mission folder:** `docs/quanonic/missions/M10A4_sec_header_skip_<YYYY_MM_DD>/`. **Branch:** `quanonic-m10a4-sec-header-skip`.
**Structure:** one continuous part (code, offline tests, small live check, CI parity, independent review), then one stop before the push. There is no Gate G1: the change is small, and the architect reviews everything at the push stop.

## 1. The problem

The owner's market-wide 8-K run (`--source sec --from 2016-01-01 --to 2026-11-30 --sec-concurrency 4`) keeps ending with exit 5 because one filing header answers HTTP 502/504:

| Run on the main store | Requests | Good | 5xx | Stop |
|---|---:|---:|---:|---|
| 2026-12-21, run 1 | 78 | 72 | 6 | HTTP 502 persisted |
| 2026-12-21, run 2 | 107 | 101 | 6 | HTTP 502 persisted |
| 2026-12-21, run 3 | 1,589 | 1,579 | 10 | HTTP 504 persisted |
| 2026-12-23, run 1 | 612 | 600 | 12 | HTTP 504 persisted |

No 403 or 429 was seen. A later resume got past the point where the earlier run stopped, so the errors look temporary. Whether they come singly or in bursts is not known.

What the architect read in the code on `main` (confirm it before you change anything):

- `sec_edgar.ingest_quarter` lets a `ServerErrorStop` from one header end the whole run. `cover_v2` and `subtypes` already skip such a document (`server-error-skip-v1`, `ServerFailureCounter`).
- Each stuck header first uses all five back-offs (2, 4, 8, 16, 32 s). With `sec-fetch-parallel-v1` each of these is a global pause (`FetchGate.backoff`), so one header holds every worker for about a minute.
- `ParallelFetcher._work` treats any exception from a fetch as a stop of the run, so a skipped header has to come back as a value, as `cover_v2` does it.

## 2. Owner decisions

| # | Decision |
|---|---|
| D1 | When a header keeps answering 5xx, the 8-K step skips it, records it and goes on. |
| D2 | Skipped filings are retried at the end of the quarter and on every resume. A quarter is never `done` while one is missing. |
| D3 | One isolated 5xx no longer pauses all workers. The 8/s cap and at most 6 in flight stay. |
| D4 | Several failures in a row still stop the run with exit 5. Any 403 rule stays exactly as strict. |

## 3. Required behaviour

**3.1 Same stored data as a run without errors.** This is the main requirement, and skipping can break it silently:

- `writer._amendment_link` links an 8-K/A by looking at the originals already stored for that CIK and period. If an original was skipped, the amendment is stored as `unresolved:no-original-in-store`, or is linked to the wrong single original when two should have made it ambiguous.
- Rows are append-only and `fact_hash` does not cover the link fields, so a wrong link would stay and no hash would show it.

Therefore, within a quarter: fetch the originals; retry the skipped originals; write no amendment until every original of the quarter is stored or answered 404; then do the amendments the same way. Do not start the next quarter while the current one has a missing filing, because later amendments can link back to it.

**3.2 End of a phase with filings still missing.** Retry them in a few rounds with growing waits (propose the values; keep the total under about 15 minutes, and let Ctrl+C end a wait at once). If some are still missing, stop: exit 5, resumable, quarter checkpoint not `done`. The message must start with `STOPPED: sec-edgar: HTTP 5xx persisted`, using the real status (for example `HTTP 504 persisted for 2 filing(s) at the end of 2016Q1`), because the owner's helper script recognises temporary errors by the pattern `sec-edgar: HTTP 5\d\d persisted`.

**3.3 Back-off for one header.** Use a short back-off that delays only the worker holding that header (propose the number of attempts). A `Retry-After` header and every 429 keep the global pause. Retries still go through the gate and the budget.

**3.4 Outage rule.** Three filings in a row (in input order) failing with 5xx is an outage. With four workers a hiccup of a few seconds could reach that count, so before stopping, retry the third filing once with today's full global back-off. If it still fails, stop with today's message, `N documents in a row failed with HTTP 5xx (an outage?)`, and exit 5. If it succeeds, reset the count and continue.

**3.5 Records.** Add counts for headers skipped, recovered and still missing to the quarter's counts and the final line. List the accessions still missing in the checkpoint so a resume and the architect can see them. Use existing fields; no schema change. If that is not possible, record it as a question.

**3.6 Unchanged.** 403, 429, network-error and unexpected-status rules, `master.idx` handling, Ctrl+C (exit 130), exit codes, `User-Agent`, the holdout seal and the store guards. With no 5xx in a run, the request sequence at N = 1 and the stored rows at any N are the same as now. The rule applies at N = 1 and at N > 1. Existing `in-progress` and `stopped` checkpoints in the main store must resume normally.

## 4. Out of scope

- No change to `sec-cover-v2` and `sec-subtype-docs`. Both appear to mark their scope `done` even when `failed_5xx` is above 0, and their primary documents use the long global back-off. Confirm this and describe it in `OWNER_QUESTIONS.md` with a recommendation; do not fix it here.
- No Alpaca, workflow, schema or fact-version change. No backfill. O-M10A2-1 stays untouched.

## 5. Safety

§2 of `docs/quanonic/missions/M10A3_sec_throughput_2026_12_20/MISSION_PROMPT.md` applies in full, including what it incorporates from M10A2 and M10A, and rule §2.8 for bot commits on `origin/main`. In particular:

- Protected data is never opened, and searches stay in the allowed paths with the mandatory exclusions.
- The main research store is never opened, written or used for requests. Live calls go only to a new sample store.
- Secrets are checked by metadata only. The repository is public, so records hold counts, rates and durations, never returns or prices.
- Only the approved git operations. No push before `APPROVE M10A4 PUSH`. Never merge.

## 6. Steps

1. **Start.** Check that no `research_backfill` or `backfill_auto` process is running; if one is, stop and tell the owner. `git status --porcelain` should list only the three M10A3 record files (`CHECKPOINT.md`, `COMMIT_RECORD.md`, `OWNER_QUESTIONS.md`). Fetch, create the branch from `origin/main` carrying them, and commit them as `M10A3: post-push records` after the usual checks. If the tree or git behaves differently, stop and report.
2. **Baseline.** Do not run the full suite now: the M10A3 parity result and the green PR #10 check are the baseline. Record that `origin/main` differs from the PR #10 merge `ad7e422` only by the bot paths of §2.8. If it differs in anything else, run the full baseline.
3. **Implement** §3, with a new id for the rule and a short section in `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`.
4. **Offline tests** on the existing mock EDGAR, at N = 1 and N = 4:
   - one header failing for a while: skipped, recovered at the end of the phase, and the final store identical to a run without errors;
   - a skipped original whose amendment is in the same quarter: the link is the same as without errors, including the case with two originals in one period;
   - a header that never recovers: exit 5, the §3.2 message, the quarter not `done`, no amendment written, the next quarter not started; a later resume finishes and matches the run without errors;
   - a short burst that recovers, and a real outage that stops with exit 5;
   - 403 during a skip or a retry round: the same strict stop;
   - Ctrl+C during a retry wait: exit 130 promptly, then resumable;
   - other workers keep working while one header backs off, and the rate and in-flight limits hold;
   - no 5xx: request sequence and rows unchanged.
5. **Live check**, SEC only, at most 1,500 requests in total: a new sample store, market-wide, one quarter, N = 4, capped with `--max-requests`. Report requests per second, 5xx count, headers skipped and recovered. If no 5xx occurs, say plainly that the rule was not exercised live. Stop and report on any 403.
6. **CI parity** on the merged tree, once, on the final code. Accepted non-ok: only the known Windows capture-lock test.
7. **Independent read-only review** by a separate agent with a fresh context. Ask it to look hardest at §3.1 and at any path where a quarter could be marked `done` with a filing missing. Fix confirmed defects with tests. If code changes after parity, run parity again.
8. **Records and scan:** the usual mission files, `00_MISSION_REPORT.md`, and a commit-by-commit scan for secrets, user paths, e-mail addresses and research figures.
9. **Stop for the push.** Report what changed, test and review results, live numbers, what is still unverified, and open questions. Tell the owner to send the mission folder zip to the architect. After `APPROVE M10A4 PUSH`: push the branch, open the PR (`Quanonic M10A4: skip and retry stuck SEC filing headers`), and report its number. Leave post-push record rows uncommitted.

The owner's laptop runs on battery and is not left unattended. Keep `CHECKPOINT.md` current after each step so the work can continue with: `Resume Mission M10A4 from CHECKPOINT.md under exactly the same rules.`

If something here does not match the repository and none of the stops above applies, take the safer option within scope, record it in `CHECKPOINT.md` and continue. Ask only when a decision is the owner's or cannot be undone.
