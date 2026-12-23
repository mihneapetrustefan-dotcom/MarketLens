# M10A4: checkpoint

Resume with: `Resume Mission M10A4 from CHECKPOINT.md under exactly the same rules.`

| Item | State |
|---|---|
| Branch | `quanonic-m10a4-sec-header-skip`, from `origin/main` `87d55cc` (`git switch --no-track -c`; no upstream until the push) |
| Current step | 9: stopped for the push. Waiting for the owner: `APPROVE M10A4 PUSH`, and the answer to Q-M10A4-4 |
| Live budget used | SEC 1,500 of 1,500 (nothing left: no further live request) |
| Helpers (outside the repository) | `_m10a4_helpers\` (`sgrep.sh`: the §2.2 search wrapper; `subset.sh`: the research tests in 4 shards; `live_run.py`: the 1,500-request live runner; `post_commit_check.sh`; commit messages); `_m10a_helpers\` and `_m10a3_helpers\` reused unchanged |

## Steps

| Step | State | Notes |
|---|---|---|
| 1 start | DONE | no `research_backfill` or `backfill_auto` process; `git status --porcelain` listed only the three M10A3 record files; the local `main` was at `ad7e422` (0 commits ahead of `origin/main`); branch created from `origin/main` carrying the files unchanged; commit `eead894` `M10A3: post-push records` (29 added lines, 0 exposure hits, noreply PASS, 0 CR bytes) |
| 2 baseline | DONE | `origin/main` `87d55cc` = the PR #10 merge `ad7e422` + 19 bot commits, which change only `data/archives/articles_2026-10.jsonl.gz` and `docs/index.html` (§2.8 paths). No baseline run: M10A3 parity on `a15c3dc` (7,783 ran, only the accepted non-ok) and the green `test` check of PR #10 |
| 3 implement | DONE | `sec-header-skip-v1`; the prompt's reading of the code confirmed on all three points, and the §4 suspicion too (`OWNER_QUESTIONS.md` Q-M10A4-1) |
| 4 offline tests | DONE | `tests/research_store/test_m10a4_header_skip.py`; `evidence/OFFLINE_TESTS.md`; code commit `717c2e3` |
| 5 live check | DONE | 1,500 requests, all 2xx, 7.6/s and 7.2/s; **no 5xx, so the rule was not exercised live**; `evidence/LIVE_CHECK.md` |
| 6 CI parity | DONE, RULE NOT MET | on `cac0738`: 7,811 ran, 155 skipped, 2 failed: the accepted Windows test and one more, outside this branch's code (`evidence/CI_PARITY.md`, Q-M10A4-4). `origin/main` still `87d55cc` |
| 7 independent review | DONE | no blocker; 11 findings: 8 fixed or corrected, 3 existed before and are recorded (`evidence/independent_review.md`); fixes in `cac0738` |
| 8 records and scan | DONE | `00_MISSION_REPORT.md`, `POSTFLIGHT_HASHES.md` (15 of 15 identical), `evidence/CI_PARITY.md`; commit 4; the commit-by-commit scan runs after it, its result is added to `COMMIT_RECORD.md` together with the post-push rows |

## Decisions taken inside the scope

* **Stricter than §3.1:** the step orders the filings by the form in the index, the writer links by the form in the
  header. A filing indexed as `8-K` with an `8-K/A` header is linked in the originals phase, so the rule "originals first"
  alone is not enough. While a filing of a company is missing, that company's later filings are fetched but held back.
* **Look-ahead 16 x N for headers** (was 4 x N): needed for D3, because results are written in order.
* **Refusals (exit 2):** a quarter after one that lists missing filings; an index that does not contain a listed missing
  filing, or a sample without its company. Each would pass over a missing filing.
* **A 15-minute limit by the clock** for the retry rounds of a quarter (review F3).
* **403s of a header are carried to its next try**, so splitting one long try into several does not weaken the rule.

## Process note

2026-12-23: one `grep -l` for `ingest_quarter` ran over `src/` and `scripts/` without the mandatory file exclusions of
§2.2. It printed file names only, none of them an excluded file; no excluded file's content was shown. Every later
content search goes through `sgrep.sh`, which refuses other roots and always applies the exclusions.
