# M10A2 — Pre-push summary (§8.5 item 4)

**Branch** `quanonic-m10a2-listing-evidence`, from `origin/main` `a0b676e` (the PR #8 merge); `origin/main` now
`0c1ef12`, contained in the branch (0 behind). Nothing pushed yet. The PR is never merged by the agent.

## Commits (`origin/main..HEAD`)

| Commit | Message |
|---|---|
| `b614ff1` | M10A: post-merge mission records |
| `543a3e6` | M10A2 Part A: class-aware listing evidence, security-master-v3, universe-v3 |
| `1204a36` | M10A2 Part A: Gate G1 records (Part A report, CI parity) |
| `5c369f5` | M10A2 Part B: G1 addendum, live-sample fixes, exit-rules-v2, evidence |
| `02597cf` | Merge origin/main into quanonic-m10a2-listing-evidence (M10A2 Part B sync) |
| `2ac7509` | M10A2 Part B: independent review fixes, sample re-run, evidence |
| `758435c` | Merge origin/main into quanonic-m10a2-listing-evidence (M10A2 §8.5 sync) |
| (records) | M10A2: close-out records (mission report, commit record, postflight) |

## Files changed by area (net diff against `origin/main`, with the records commit: 81 files)

* `src/research_store/` (21) and `src/data_access/table_owners.py`: v3 cover facts, class keys, symbols,
  security-master-v3, coverage, store v3 and readers, bars v3, bar validation v2, universe v3, the engines' v3 inputs,
  the gate, seals; `writer.py` additive only. Unchanged: the raw-fact modules of the steps allowed on `main` (§4.3).
* `scripts/` (5): the backfill, engine, gate, data-quality and owner-view CLIs.
* `tests/research_store/` (26): new M10A2 modules (listing evidence, bars and universe, backfill v3, synthetic end to
  end, G1 addendum, review fixes) and updated M10A modules; synthetic fixtures and hand-trimmed public SEC cover
  snippets only.
* `docs/` (28): the M10A2 mission folder, the security-master-v3 design, the pre-registration DRAFT (no hash), the
  technical debt register (appended), pointer lines in the M09 and M10A runbooks, the M10A post-merge records.
* No change under `.github/`; no workflow, setting, secret or release touched.

## Tests and CI parity

* Research + safety suites (hermetic): 406 passed, 708 subtests.
* CI parity on `758435c` (data-free copy, fresh venv, `tests.yml` command + registry collisions): **7,745 ran in 1,445 s; 1 non-ok, the accepted `test_second_supervisor_is_refused`; 155 skipped; registry collisions exit 0** (merged tree `ed25d48`)
* The unrestricted suite was not run in the working checkout (protected files present).

## Independent review

G1-7 CONFIRMED: no daily `bars-v2-asof` series reaches an engine path (code paths and a test). Defects fixed with
tests: F1 (rule (b) chronological), F2 (`class-key-v3`), F3 (`action-subject-v1`; seen on the sample); limitations
fixed: F4, F7, F8; nits fixed: F5, F9; recorded: F6, F10 and one PLAUSIBLE item. Details:
`evidence/independent_review.md`.

## Live sample (§8.2–§8.4)

SEC 4,956 of 15,000 requests; Alpaca 1,019 of 3,000; 10 of 10 regression cases pass (U+FFFD fixtures only); research
outputs stay local; committed records carry counts, dates and regression tickers.

## Scan

Full range, commit by commit: no secret, user path, account identifier or e-mail address other than the noreply
addresses; author and committer noreply in every commit; the two known name-only hits in `MISSION_PROMPT.md` line 50
(as in the merged M10A prompt). One record slip: commit `5c369f5` carries four sample-probe return percentages in
`CHECKPOINT.md`, removed from the final tree (owner decision below).

## Open questions

1. **Before the push (owner):** publish `5c369f5` as is, or have a new branch made from `origin/main` with the same
   final tree so the four sample figures are never published (`00_MISSION_REPORT.md` §10 item 1).
2. Owner options for later: option (b) (30,672 originals, about 1–2 h of SEC requests); fetching every 10-Q cover
   (about 113,400–123,700 requests).
3. O-M10A2-1 untouched.
