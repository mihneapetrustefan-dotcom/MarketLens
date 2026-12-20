# QUANONIC — Mission M10A3: SEC throughput (parallel fetching under a global rate cap)

**Issued:** 2026-12-18 by the project architect, on behalf of the owner (decisions approved 2026-12-18, "da la toate").
**Repository:** `mihneapetrustefan-dotcom/MarketLens` (PUBLIC). The technical identity stays **MarketLens**: never rename packages, paths or identifiers.
**Local checkout:** `%USERPROFILE%\Documents\marketlens\claude code`. Write `<user>` in every committed document; never write the Windows user name.
**Mission ID:** `M10A3`. **Mission folder:** `docs/quanonic/missions/M10A3_sec_throughput_<YYYY_MM_DD>/` (the date Part A starts).
**Structure:** Part A (offline) → **Gate G1** (architect review, hard stop) → Part B (small live verification, CI parity, independent review, push approval, PR).

Read the whole prompt before acting. Where this prompt and an earlier mission prompt disagree, this prompt wins, **except** that a safety rule always resolves to the stricter of the two.

---

## 0. Role, owner and stop conditions

- You are Claude Code, implementing on the owner's laptop (Windows 11, PowerShell). The owner is not deeply technical; the architect reviews your reports.
- You make **no owner decisions**. Record open choices in `OWNER_QUESTIONS.md` with options, costs and your recommendation; continue with work that does not depend on them.
- **Hard stops** (write `CHECKPOINT.md`, report, wait):
  1. Gate G1 at the end of Part A.
  2. Any need to touch protected data, a workflow, a secret, a setting, a release or an asset.
  3. Any change that would alter the **content** of a stored raw fact (see §4.2).
  4. A live budget that would be exceeded (§8.2).
  5. Before any `git push`: wait for the exact phrase `APPROVE M10A3 PUSH`.
- **Battery constraint.** Daytime sessions of 6–7 hours on battery, never plugged in unattended. Checkpoint after every work package and every live batch, so that `Resume Mission M10A3 from CHECKPOINT.md under exactly the same rules.` (or `... Part B ...`) continues cleanly.
- **The owner runs no backfill while this mission is open.** You must never run a backfill step against the main research store.

## 1. Context (facts you may rely on)

- **M10A2 is merged:** PR #9, merge `49c911fbae806fa791e5bf8cfd0db88d55703755`, 2026-12-17. The class-aware listing evidence, `security-master-v3`, `bar-validation-v2`, `universe-v3` and `exit-rules-v3` are on `main`.
- **The real backfill has started on the main store** (`%USERPROFILE%\Documents\marketlens\_research_store\research.db`), owner-run, 2026-12-18:
  - `--migrate`: done.
  - `sec-listing-forms --steps index,submissions`: **finished**. 50,891 SEC requests, all 2xx, in about 5 hours, which is **about 2.8 requests per second** (the `--plan` estimate was about 22,000 requests at 8/s).
    - Final line: `ciks` 46,598; `index_rows` 322,072; `listing_events` 259,295; `cover_candidates` 192,429.
  - `alpaca-actions-v2`: finished. 463 requests; 392,561 actions over 131 months.
  - `--status`: every checkpoint `done` (124 index, 46,598 submissions, 131 action months).
  - **Not started:** the `sec` 8-K step (≈764,544 requests), then the v3 steps `sec-cover-v2` (≈67,800) and `sec-subtype-docs` (≈53,300).
- **The problem.** The SEC clients fetch **one request at a time** and wait for each response. The measured ~2.8/s (and ~2.38/s for `sec-cover-v2` on the M10A2 sample) is latency-bound, not cap-bound. At that rate the 8-K step needs ~75 hours (~12 battery sessions).
- **The goal.** Reach a sustained rate close to the existing **8 requests/second cap** (SEC fair access allows 10/s) with **byte-identical stored facts**. That would cut ~8–9 battery sessions.
- **Lessons from M10A2:**
  - **Record slip.** A commit carried research figures in `CHECKPOINT.md`. Records carry counts, rates and durations only; never returns or prices. Run the return/price pattern check on the staged diff before **every** commit.
  - **Bot commits.** The bot commits on `origin/main` (`data/archives/articles_*.jsonl.gz`, `docs/index.html`) arrive every few hours (see §2.8).
- **Uncommitted records:** 3 M10A2 record files are modified and uncommitted in the working tree on `main` (`CHECKPOINT.md`, `COMMIT_RECORD.md`, `evidence/B_PRE_PUSH_SUMMARY.md` in the M10A2 mission folder). M10A3 commits them first (A0).
- **Local-only state that must stay untouched:** `.git/info/exclude` holds the 5 protected untracked files (`docs/QUANT_MODELS_V4_*` ×3, `docs/recovery/`). The owner cards live in `%USERPROFILE%\Documents\marketlens\_owner_cards\`.

## 2. Safety perimeter (binding)

**§2 of `docs/quanonic/missions/M10A2_listing_evidence_2026_12_15/MISSION_PROMPT.md` applies in full** (it incorporates the M10A §2). Read it at A0. On any difference, the stricter rule wins. Additions and clarifications for M10A3:

2.1 **Protected data and searches:** as in M10A2 §2.1–§2.2, with no exception.

2.2 **Execution.**
- No production stage, no workflow dispatch, no release, no asset, no ledger.
- **No request and no write to the main research store.** You may open the main store **read-only through `ResearchStoreReader`** only to read `--status`-level counts if a test needs a baseline. Prefer not to.
- Live vendor calls only inside the Part B budget (§8.2), only into new sample stores under `_research_store\sample\`.
- Never run the M09 `alpaca-bars` step or any step the v3 runbook lists as refused.

2.3 **Secrets.** As in M10A2 §2.4. The SEC contact e-mail is loaded by code at run time and never printed, logged, committed or written into a test. The `User-Agent` behaviour must stay exactly as it is.

2.4 **Methodology freezes.** As in M10A2 §2.5, including version discipline: if the stored output of any step could change, the new behaviour needs a new id and the old outputs stay valid or refused. This mission must **not** change stored content (§4.2), so the transport gets a new id (`sec-fetch-parallel-v1`), while the fact versions stay the same.

2.5 **Workflows:** no change under `.github/`.

2.6 **Git.** As in M10A2 §2.7:
- Allowed: fetch; a branch from `origin/main`; local commits; `git merge origin/main` (merge commit); after `APPROVE M10A3 PUSH`, push and `gh pr create`.
- Never: force, rebase, reset, `--no-verify`, amend on pushed commits, tags, `core.autocrlf` changes, push to `main`, merging a PR, branch deletion.
- Noreply check before every commit.
- Branch: `quanonic-m10a3-sec-throughput`.

2.7 **CI parity (on the merged tree):** as in M10A2 §2.8. The only accepted non-ok is `tests.capture.test_supervisor_25_9g…test_second_supervisor_is_refused`.

2.8 **Re-verification rule when `origin/main` moves (new, owner-approved).** If every commit that `origin/main` gained since the parity run touches **only** `data/archives/articles_*.jsonl.gz` and/or `docs/index.html`, and none of those paths is in the branch's diff:
- CI parity does **not** need to be re-run;
- record the commits, their paths and the empty intersection;
- the PR is then created from the branch as it is (no new merge needed).

Any other change on `origin/main` requires the usual merge and a parity re-run.

## 3. Owner decisions in force (2026-12-18)

| # | Decision |
|---|---|
| D1 | Do M10A3 **before** the 8-K step. No owner backfill during the mission. |
| D2 | Global cap stays **8 requests/second across all workers**, smooth (never more than 8 requests started in any rolling 1-second window). **At most 6 requests in flight.** One store writer only. Any 403 condition stops **all** workers. |
| D3 | Scope: every remaining SEC step: the M09 `sec` 8-K step, `sec-cover-v2`, `sec-subtype-docs`. The shared client may also serve `sec-listing-forms`, but that step is finished on the main store and must not be re-run there. |
| D4 | Proof:<br>• **identical stored data** between the serial path and the parallel path (offline on a mock server, and live on a sample);<br>• a small live rate measurement, **≤ 5,000 SEC requests in total**. |
| D5 | The data already in the main store stays valid. M10A3 changes no stored fact and requires no re-fetch. |

## 4. Objectives, non-goals, invariants

**4.1 Objective.** A shared, bounded-concurrency SEC transport (`sec-fetch-parallel-v1`) used by the three remaining SEC steps:
- a sustained rate close to 8/s on real EDGAR latency;
- the same stored facts, checkpoints and resume semantics as today;
- the same or stricter error handling.

**4.2 Invariants (hard).**
- **Same content.** For the same inputs, the set of stored rows in every raw-fact table is identical to the serial path, compared through the store's readers in a canonical order. Excluded from the comparison: run ids, ingestion timestamps, `requests_used` and HTTP counters, all documented. No schema change to existing tables; additive only if truly needed (document why).
- **Checkpoints never lie.** A unit (quarter, CIK, filing, document) is marked done only after **all** of its rows are durably written. Completion order may differ from dispatch order, but a resume after any interruption must give the same final store as an uninterrupted run.
- **Single writer.** Workers fetch and parse; only one thread writes to SQLite, in one connection.
- **Rate.** A global token bucket enforces ≤ 8 request starts per rolling second and ≤ 6 in flight, including retries and back-off re-sends. 429/`Retry-After` and back-off pauses are **global**: every worker waits.
- **Errors, at least as strict as today:**
  - "3 consecutive 403" is counted globally in completion order: stop everything, exit 5 with the same message.
  - 5xx/network persistence and the "N documents in a row failed" outage rule keep their thresholds and messages.
  - Unexpected statuses fail closed.
  - The message text and exit codes stay the same, so the owner cards stay valid.
- **Ctrl+C:** one Ctrl+C stops dispatching, cancels or drains in-flight requests within a bounded time (state it, e.g. ≤ 30 s), writes only fully completed units, records `"run": "stopped"`, prints `STOPPED: interrupted (resumable: run again with --resume)` and exits 130, exactly as today.
- **Default behaviour.** Add a CLI option `--sec-concurrency N` (1–6).
  - `N = 1` must reproduce today's serial behaviour exactly.
  - The default is decided by the owner at G1 from your Part A evidence (`OWNER_QUESTIONS.md`); until then the default stays 1.
- **Seal, guards, §4.3 of M10A2:** the holdout seal, the store guards, the superseded-step refusals and the v3 build checks are unchanged. Run their existing tests.

**4.3 Non-goals.**
- No Alpaca change.
- No new data source.
- No change to what is fetched (targets, selection rules, date ranges).
- No option (b), no every-10-Q fetch, no backfill.
- No O-M10A2-1 work.
- No workflow change.

## 5. Part A0: pre-flight and records

1. Read this prompt, the M10A2 `MISSION_PROMPT.md` §2, the M10A2 `00_MISSION_REPORT.md`, `RUNBOOK_RESEARCH_BACKFILL_V3.md`, and the M09 and M10A runbook sections on SEC fetching.
2. `git status --porcelain`: expected only the 3 M10A2 record files (the 5 protected files stay excluded). Anything else: STOP.
3. `git fetch origin`. Verify that `main` is at or behind `origin/main` with no local commits. Then `git switch -c quanonic-m10a3-sec-throughput origin/main`, carrying the 3 uncommitted files. If git refuses, STOP.
4. Review those 3 files for user paths, secrets and research figures. Run the noreply check and the return/price pattern check. Commit them as `M10A2: post-push records`.
5. Create the mission folder: `CHECKPOINT.md`, `CHANGE_MANIFEST.md`, `BASELINE_HASHES.md` (metadata only), `OWNER_QUESTIONS.md`, `COMMIT_RECORD.md`, `evidence/`, and `MISSION_PROMPT.md` (this prompt, with `<user>` paths).
6. `.venv`: verify, `pip install -r requirements.txt -c constraints.txt`, `pip check`. Check the secret files by metadata only.
7. Baseline: the full `tests.yml` command on the branch. Record counts and the non-ok list.

## 6. Part A: work packages (offline: mock HTTP only, no network)

### WP1: diagnose the serial path
- Locate the SEC transport(s) used by `sec`, `sec-cover-v2`, `sec-subtype-docs` and `sec-listing-forms` (search the allowed paths only).
- Document: connection reuse (one `requests.Session` with keep-alive, or a new connection per request); TLS setup per request; the rate limiter; back-off and retry; where parsing and writing happen; how checkpoints advance.
- If connection reuse is missing, that is a cheap partial win: include it in WP2 and measure it separately in Part B (serial with reuse vs. before).

### WP2: `sec-fetch-parallel-v1` transport
- A bounded worker pool, a global token bucket (≤ 8 starts per rolling second), ≤ 6 in flight, and per-worker or pooled sessions with keep-alive. The `User-Agent` stays unchanged.
- Global pause on 429/`Retry-After` and during back-off.
- Global error state machine (§4.2), producing identical messages and exit codes.
- A deterministic hand-off to the single writer. Units are committed whole; checkpoints advance only after durable writes.
- Ctrl+C handling (§4.2).
- `--sec-concurrency N` (1–6) on `research_backfill.py`, with a one-line note in `--plan` output stating the transport and N.

### WP3: wire the three steps
- `sec` (M09 8-K items, per quarter: `master.idx` plus one header per accession), `sec-cover-v2`, `sec-subtype-docs`.
- No change to targets, selection, parsing rules or stored fields.

### WP4: offline proof on a local mock EDGAR
- A local HTTP fixture server inside the tests: synthetic `master.idx`, headers, XBRL instances, inline documents and 8-K documents, with injected latency (e.g. 50–400 ms, jittered) and injected faults (403, 429 with `Retry-After`, 5xx bursts, connection resets, timeouts).
- **Tests, at minimum:**
  - (a) **equality:** serial (N=1) vs. parallel (N=3, 6) give identical canonical rows in every touched table, for each of the three steps;
  - (b) **resume:** interrupt at random points, several times, then resume; the final store equals an uninterrupted run, and checkpoints never mark an incomplete unit;
  - (c) **rate:** request start times on the mock never exceed 8 in any rolling second and 6 in flight, including retries;
  - (d) **errors:** 3 global consecutive 403 stops all workers with exit 5 and the same message; 429 pauses all workers; a 5xx outage gives the same stop rule as serial; unexpected statuses fail closed;
  - (e) **Ctrl+C:** stops within the stated bound, exit 130, resumable;
  - (f) **N=1** reproduces the pre-mission request sequence;
  - (g) the existing seal, guard and refusal tests still pass.
- Report the mock throughput for N = 1, 3, 6 at the injected latency, as an ESTIMATE only. Real EDGAR is measured in Part B.

### WP5: docs and owner material
- Update the M10A2 v3 runbook and the M09/M10A runbook pointers: the transport, `--sec-concurrency`, and the expected session counts as a range until Part B measures them.
- Add a design note `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`.
- Draft (do **not** write yet) the changes needed in the owner card `SESIUNEA_1_BACKFILL.md` (the 8-K command gains `--sec-concurrency N`). The card itself is updated in Part B (§8.5), outside the repository.

## 7. Part A close and Gate G1

1. Full suite on the branch, then CI parity on the merged tree (§2.7). Record both.
2. Write `PART_A_REPORT.md`:
   - WP1 diagnosis; the design;
   - the test list with results;
   - mock throughput (ESTIMATE);
   - the invariants and how each is proven;
   - the §4.2 equality statement;
   - open questions, including **the default N** (recommendation with evidence);
   - the exact Part B plan with request counts.
3. Local commits only, each with the noreply check and the return/price pattern check. **No push.**
4. **STOP at G1.** Tell the owner: "Part A complete. Send PART_A_REPORT.md and the mission folder zip to the architect." Continue only after the owner pastes `APPROVE M10A3 PART B`, possibly with an addendum that then becomes part of this prompt.

## 8. Part B: live verification, review, push

### 8.1 Stores
- New sample stores only, under `%USERPROFILE%\Documents\marketlens\_research_store\sample\`: `m10a3_serial.db` and `m10a3_parallel.db`, plus `m10a3_rate.db` for the rate test.
- Never the main store; never the M09/M10A/M10A2 sample stores, except to copy listing facts read-only if the tooling supports it.
- One SEC-calling process at a time. Never two at once.

### 8.2 Budget (hard caps: abort and checkpoint if reached)
- **SEC: ≤ 5,000 requests in total**, ≤ 8/s, the contact header from the secrets file (never printed).
- No Alpaca and no other vendor.

### 8.3 Live plan (adjust counts to stay within the budget, and state the final numbers)
1. **Equality on real data.** The M10A2 sample list (34 CIKs, `_m10a2_helpers\partB\sample_m10a2.txt`, read-only) as the sample:
   - the `sec` 8-K step for a fixed window of about 8 quarters (e.g. 2019Q3–2021Q2) into `m10a3_serial.db` with N=1, and into `m10a3_parallel.db` with the recommended N;
   - then `sec-cover-v2` on the same sample, both ways, if its prerequisites can be built in the sample store within the budget.
   - Compare the canonical rows: they must be identical (§4.2). Any difference is a defect: fix it with a test, then re-run.
2. **Rate on real EDGAR.** Market-wide `sec` 8-K for one quarter in `m10a3_rate.db`, capped with `--max-requests`. At least two short runs: N=1 (with connection reuse, if WP1 added it) and the recommended N, each about 600–1,000 requests.
   - Report the requests per second (requests ÷ elapsed seconds, measured by the run itself), the HTTP class counts, and any 429/403.
   - If 429s appear at the recommended N, lower N and re-measure within the budget.
3. **Interruption on real data.** One Ctrl+C-equivalent stop in the middle of a parallel run (a signal sent by your test harness), then `--resume`. The final rows equal the uninterrupted serial result for that window.

### 8.4 Outputs (counts, rates and durations only; never returns or prices)
- `evidence/B_EQUALITY.md`: per table, the row counts and canonical digests, serial vs. parallel; PASS/FAIL.
- `evidence/B_RATE.md`: requests per second for each N, HTTP classes, back-offs. Then the projected sessions for the remaining main-store steps, at the measured rate (ESTIMATE):
  - 8-K ≈ 764,544 requests;
  - `sec-cover-v2` ≈ 67,800;
  - `sec-subtype-docs` ≈ 53,300.
- `evidence/B_INTERRUPT.md`: the stop/resume proof.
- The recommended default N, with evidence; the owner confirms it in the push approval.

### 8.5 Owner card (outside the repository; after the push, before the stop)
- Update `%USERPROFILE%\Documents\marketlens\_owner_cards\SESIUNEA_1_BACKFILL.md`: add `--sec-concurrency N` (the recommended N) to the 8-K command in D8, R2 and Part F, and adjust the session-count line to the measured rate.
- Mark at the top: "valid only after PR M10A3 is merged".
- Parse-check every PowerShell block (parse only). Report the changed lines.

### 8.6 Sync, review, scan, push
1. `git fetch`. Apply §2.8: if `origin/main` moved only through the bot paths, record it and do not re-run parity. Otherwise `git merge origin/main` (merge commit) and re-run CI parity.
2. **Independent read-only review** by a separate agent with a fresh context. It reads the diff, this prompt and the evidence, and checks:
   - the §4.2 invariants (equality, checkpoints, single writer, rate, global errors, Ctrl+C);
   - thread-safety of shared state and of the SQLite connection;
   - that no secret or contact e-mail can be logged;
   - the unchanged `User-Agent`;
   - the unchanged seal and guards;
   - version discipline;
   - the safety perimeter.

   Fix every confirmed defect with tests. Record the findings and fixes in `evidence/independent_review.md`.
3. Full-range public-repo scan, commit by commit: secrets, user paths, non-noreply e-mails, account identifiers, **and the return/price pattern check on every added line**. If a research figure is found in any commit, STOP and report (do not rewrite history on your own).
4. The pre-push summary: branch, commits, files by area, tests and parity, review, scan, measured rate, recommended N, open questions. Write `00_MISSION_REPORT.md`, `COMMIT_RECORD.md` and `POSTFLIGHT_HASHES.md`. The rows for the push stay uncommitted for the next mission's A0.
5. **Stop and wait for `APPROVE M10A3 PUSH`.** Then:
   - `git push -u origin quanonic-m10a3-sec-throughput`;
   - `gh pr create` (title `Quanonic M10A3: parallel SEC fetching under the 8/s cap (sec-fetch-parallel-v1)`; body = the pre-push summary, with no secrets and no user paths);
   - then §8.5;
   - then report the PR number and CI status.

   Never merge. Keep any PR auto-fix feature off.

## 9. Records and resumability

- Mission folder files: `CHECKPOINT.md`, `CHANGE_MANIFEST.md`, `BASELINE_HASHES.md`, `POSTFLIGHT_HASHES.md`, `OWNER_QUESTIONS.md`, `COMMIT_RECORD.md`, `PART_A_REPORT.md`, `00_MISSION_REPORT.md`, `evidence/`, `MISSION_PROMPT.md`.
- `CHECKPOINT.md` always states: the part and WP; the last and next step; the live budget used; the uncommitted paths; the resume phrase.
- Resume phrases:
  - `Resume Mission M10A3 from CHECKPOINT.md under exactly the same rules.`
  - `Resume Mission M10A3 Part B from CHECKPOINT.md under exactly the same rules.`

## 10. Final report format (`00_MISSION_REPORT.md`)

1. A five-line summary.
2. What was built: `sec-fetch-parallel-v1`, `--sec-concurrency`, and the changed modules.
3. Invariants and their proofs (offline and live).
4. Measured rates per N; the recommended default; projected sessions for the remaining backfill (ESTIMATE).
5. Tests: suite and CI parity; the accepted non-ok only.
6. Independent review: findings and fixes.
7. Verified vs. unverified (be explicit: a sample-level equality does not prove every quarter; the main-store run is the full test).
8. Owner-card changes (outside the repository).
9. The owner's next steps after merge: the 8-K step on `main` with the approved N, one SEC process at a time.
10. Open questions and carried items (O-M10A2-1 untouched).

## Addendum: Gate G1 decisions (2026-12-20; architect, owner-approved "da la toate"; part of this prompt)

G1 review complete. Architect decisions (owner-approved 2026-12-20, "da la toate"). This addendum becomes part of the M10A3 prompt.

1. Q-M10A3-1: option A. The code default stays 1. The owner's commands (runbook section 5 and the owner card in §8.5) use `--sec-concurrency 4` for the three SEC steps. The owner confirms the final N at the push approval, from the Part B rate measurement.
2. Part B plan: approved as written in PART_A_REPORT.md §8 (B1.1–B1.4, B2.1–B2.3; SEC ≤ 5,000 requests in total, a `--max-requests` cap on every run, one SEC process at a time, new sample stores only).
3. Stop rule for the rate result. STOP before the push and report, with no choice of your own, if any of these holds:
   - the live rate at N = 4 is below 5 requests/second;
   - any 403 appears;
   - any 429 appears at N = 4 (B2.3 then measures N = 3 within the budget, and you report both);
   - the 5xx share at N = 4 is clearly above the serial run's (report both shares).
   Otherwise recommend N = 4 in the pre-push summary.
4. The scoping slip of Part A is accepted as recorded. From now on, every search stays within §2.2: the allowed paths only, with the mandatory exclusions (`*t7*`, `*t8*`, `*v4_*`, `*_v4_*`, the protected baseline files, `tests/adaptive/`, the protected-touching test modules).

Everything else stays as written. In particular, rule §2.8 applies at the sync. O-M10A2-1 stays untouched.

APPROVE M10A3 PART B
