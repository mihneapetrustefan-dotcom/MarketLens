# M10A3: pre-push summary (§8.6 step 4)

**Branch** `quanonic-m10a3-sec-throughput`, from `origin/main` `0a9bc7e` (unchanged since A0; no merge needed). Seven
local commits: the six below and the close-out records commit that carries this file (mission folder only). Nothing
is pushed yet; the PR is never merged by the agent.

**What it is.** `sec-fetch-parallel-v1`: an opt-in option `--sec-concurrency N` (1–6) for the three remaining SEC
steps of the research backfill (`sec`, `sec-cover-v2`, `sec-subtype-docs`). Up to N requests in flight under one
global cap (at most 8 starts in any rolling second, at most 6 in flight), one store writer, global back-offs, and
the serial path's messages and exit codes. The code default stays 1 (the serial path, unchanged; G1 decision,
option A). Implemented and experimental/opt-in; not deployed (the research store is local, nothing is scheduled).

## Commits (`origin/main..HEAD`)

| Commit | Message |
|---|---|
| `23f8ad8` | M10A2: post-push records |
| `c1d755c` | M10A3 Part A: sec-fetch-parallel-v1, parallel SEC fetching under the 8/s cap |
| `1e1d6e4` | M10A3 Part A: the Ctrl+C tests install the default SIGINT handler |
| `87d37d2` | M10A3 Part A: report and records (Gate G1) |
| `63e7fde` | M10A3 Part B: G1 decisions and the live sample evidence |
| `a15c3dc` | M10A3 Part B: fixes from the independent review |
| (this commit) | M10A3 Part B: close-out records (pre-push) |

## Files changed by area (diff against `0a9bc7e`, with the records commit: 41 files)

* `src/research_store/` (7): `sec_parallel.py` and `store_digest.py` (new); `sec_edgar.py`, `cover_v2.py`,
  `subtypes.py`, `sec_listing.py` (each step split into a pure fetch and the unchanged consumer loop), `writer.py`
  (`unit()`, a savepoint: a unit is stored whole or not at all).
* `scripts/` (1): `research_backfill.py` (`--sec-concurrency`, refusals, the `--plan` line, run parameters).
* `tests/research_store/` (4, new): `test_m10a3_sec_parallel.py` (38 tests), a local mock EDGAR, synthetic worlds,
  the mock throughput estimate (not collected).
* `docs/` (29): the design note `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`; the M10A3 mission folder (21);
  the v3 runbook section 5 and the M10A2 post-push records (4); one pointer line each in the M09 and M10A runbooks;
  the technical debt register (appended).
* No change under `.github/`; no workflow, setting, secret, release or asset touched. No stored fact, fact version,
  table or schema change.

## Tests and CI parity (run here)

* Research + safety subset (hermetic): **460 passed, 763 subtests passed**, 0 failed, 0 skipped.
* The M10A3 module with a leaked flag-only SIGINT handler (the full-suite order): 38 ran, 0 failures.
* The 6 review-fix tests fail on the pre-fix code, each on its defect; N = 1 replay through the pre-mission code:
  14 of 14 scenarios identical.
* CI parity on `a15c3dc` (merged tree `97ce413`; data-free copy, fresh venv, the `tests.yml` command, registry
  collisions): **7,783 ran in 2,265 s; 1 non-ok, the accepted
  `test_second_supervisor_is_refused`; 155 skipped; registry collisions exit 0**.
* The unrestricted suite was not run in the working checkout (protected files present).

## Independent review

One read-only review by a separate agent. Fixed with tests: **R1** (a defect: in a thread race a vendor stop at
N > 1 could be reported as an unexpected error, exit 1 instead of 5), **R2** (one always-refused URL now stops after
3 refusals with the serial message), **R3** (the subtype step keeps at most 2·N documents ahead), R5, R9; nits R6,
R7, R8, R11; evidence wording qualified (equality scope; a simulated SIGINT). Recorded, not changed: R10 and two
small items (debt register). Question for the architect: R4 (`--to 2026-11-30` in the 8-K command, the owner's
decision of 2026-12-17). Details: `evidence/independent_review.md`.

## Live sample (new sample stores only; never the main research store)

SEC **4,352 of 5,000** requests; no other vendor; one SEC process at a time; every run capped.

* Equality N = 1 vs N = 4 on 34 issuers (8 quarters of 8-Ks and the cover facts v2): identical canonical rows; also
  after a simulated Ctrl+C (exit 130, the serial message, 0.17 s) and `--resume`.
* Rate, market-wide 8-K quarter: N = 1 3.10 requests/s (without its back-off tail), **N = 4 7.63 requests/s**; no
  403, no 429; 5xx share N = 4 0.29 % vs N = 1 0.26 % over all runs (one header's attempts, the same 502 stop at
  both N).
* G1 stop rule: not met. **Recommended N = 4**, for the owner to confirm with the push approval.
* Projection (ESTIMATE): the remaining SEC backfill ≈ 33–34 h (≈ 5 sessions) at N = 4 vs ≈ 75–81 h (≈ 12) serially.

## Scan

Commit by commit over `origin/main..HEAD` (the six commits above; the records commit is scanned before it is made
and the whole range again after it): 0 hits for secrets, user paths, account identifiers or e-mail addresses other
than noreply; author and committer noreply on every commit; no e-mail shape or user name in any message; 0 CR bytes;
one parent each. The return/price check over every added line finds no research figure: 8 matches, all classified
by hand (a code `return` statement in the mock; owner-card session shares; 5xx shares of the live requests and the
share of the cap reached; one duration).

## Open questions

1. The final N for the owner's commands (recommended 4), confirmed in `APPROVE M10A3 PUSH`.
2. R4 for the architect: keep `--to 2026-11-30` in the 8-K command (the owner's decision of 2026-12-17; the same
   quarters as the default end before 2027-01-01).
3. O-M10A2-1 untouched.
