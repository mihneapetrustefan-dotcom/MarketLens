# PR #1 — Pre-Merge Review

**Repository** MarketLens · PR #1 `ibkr-paper-validation-fixes` → `main`
**PR head** `3eb8436124237005f4c4d0d3d74df52291246e46`
**`origin/main`** `a2281e699d42912014389f8bb9bea8d54d199a23` (fetched 2026-10-31)
**Merge base** `3a664d774569a220754930b528c793708a33c603` (2026-09-10)
**Date** 2026-10-31
**Mode** Strictly read-only. No file other than this report was created or
modified; nothing was staged, committed, rebased, merged, pushed, and no
GitHub setting or PR field was touched.

**Method** Every structural claim was derived from `git` plain-object
inspection (`ls-tree`, `cat-file`, `diff`, `merge-base`) and from
unauthenticated GitHub REST reads. Claims are labelled **VERIFIED** when a
command in section 4 produced them and **ASSUMPTION** when they are
inference. No test was executed; coverage statements are static analysis of
the test sources, not an observed run.

---

## 1. Objective and scope

Decide whether PR #1 is safe to merge into `main`, by answering nine
questions: the shape of the change, its features, overlap with the
automated commits that landed on `main` in the meantime, unrelated or risky
content, adequacy of the green CI, database/configuration/operational
implications, regression risk against newer `main`, merge strategy, and
blocking issues.

Out of scope: performing the merge, reviewing the correctness of the
research conclusions inside the phase reports, and running the test suite.

---

## 2. Work performed

1. Confirmed repository, branch, working-tree and remote state.
2. Grouped all 259 changed files by directory and functional area.
3. Computed the set of files `main` changed since the merge base and
   intersected it with the PR's file set.
4. For **every** file touched on either side, resolved the base/`main`/PR
   blob triple and classified the three-way merge outcome. This is a
   complete decision procedure: it establishes conflict-freedom and
   regression-freedom without performing a merge.
5. Audited the change for secrets, oversized binaries, debug leftovers and
   dependency movement.
6. Read the CI workflow, verified it is byte-identical on both refs, and
   statically counted the test methods that cannot run on a clean checkout.
7. Catalogued every schema DDL statement the PR adds or changes.
8. Built the complete active-cron inventory and mapped scheduled workflows
   to the PR-modified scripts they execute.
9. Checked whether committed documents cite branch commit SHAs, which
   constrains the merge strategy.

---

## 3. Files inspected or modified

**Modified:** none.

**Created:** `docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md` (this file). The
filename follows the dated-audit convention of
`docs/AUTOMATION_AUDIT_2026_09_11.md`; no existing report was overwritten
(`ls docs/ | grep -iE 'PR_1|PRE_MERGE|MERGE_REVIEW'` → no match).

**Inspected (read-only):** `.gitattributes`, `.gitignore`,
`requirements.txt`, all 26 files in `.github/workflows/`,
`.github/workflows/tests.yml` in particular, all 10 changed modules under
`src/data_access/`, `src/data_access/market_data_schema.py`,
`tests/adaptive/market_fixture.py`, `tests/adaptive/test_universe_persistence.py`,
`tests/adaptive/test_dynamic_universe.py`, the five files changed on both
sides (listed in 5.3), `research/protected_tests/ledger.jsonl`,
`docs/AUTOMATION_AUDIT_2026_09_11.md`, `docs/PHASE_25_9I_F6D_REPORT.md`,
`docs/PHASE_25_9I_F6C_REPORT.md`, plus tree-level listings of all 767 files
at HEAD.

---

## 4. Commands and checks executed

All read-only. Nothing below writes to the repository, the index, the
working tree, GitHub, or any external system.

```
git rev-parse --show-toplevel / --show-current / HEAD
git remote -v
git status --porcelain
git fetch --no-tags origin main
git merge-base HEAD origin/main
git merge-base --is-ancestor 3eb8436 origin/main          # exit 1
git rev-list --left-right --count origin/main...HEAD      # 202  66
git diff --name-status <base>..HEAD                       # 220 A, 39 M, 0 D, 0 R
git diff --name-only <base>..origin/main | sort           # 30 files
comm -12 <main files> <pr files>                          # 5 overlapping files
git diff origin/main HEAD -- <the 5 overlapping files>    # 0 lines of output
git ls-tree -r --format='%(objectname) %(path)' <ref>     # for base, origin/main, HEAD
  + blob-triple classification over the union of touched paths (284 paths)
git ls-tree -r -l HEAD                                    # sizes
git diff <base>..HEAD -- .gitignore requirements.txt config deploy research
git diff <base>..HEAD | grep '^+' | grep -iE '<secret patterns>'
git diff <base>..HEAD -- src scripts | grep -cE 'TODO|FIXME|XXX|HACK'   # 0
git diff <base>..HEAD -- src | grep -cE '^\+\s*print\('                 # 0
git diff --name-only origin/main HEAD -- .github/workflows              # empty
git log --oneline --no-merges <base>..HEAD                # 66, linear
git log --merges --oneline <base>..HEAD                   # 0
grep -rnE '^[[:space:]]*- cron:' .github/workflows/       # 5 active entries
grep -rh 'python-version' .github/workflows/              # 25 × '3.12'
AST pass over tests/**: test methods vs. methods gated on an absent database
GitHub REST (unauthenticated GET, no credentials used or stored):
  /repos/.../pulls/1
  /repos/.../commits/3eb8436.../check-runs
```

---

## 5. Results and supporting evidence

### 5.1 Change shape (Task 1) — VERIFIED

259 files: **220 added, 39 modified, 0 deleted, 0 renamed.** 66 commits,
all by `mihneapetrustefan-dotcom`, 2026-09-11 → 2026-10-30, **linear — zero
merge commits** on the branch. Total content of the 259 files: **5,147,823
bytes; no file exceeds 1 MB.**

| Area | Files | Content |
|---|---|---|
| `src/adaptive` | 36 A | Adaptive universe layer: universe, eligibility, scoring, admission, selector, repository, allocation, thesis, event reassessment, market data, flags |
| `tests/adaptive` | 27 A | 1,124 test methods |
| `src/capture` + `tests/capture` | 9 A + 6 A | Supervised intraday capture (Phase 25.9G–H); 146 test methods |
| `src/marketdata` + `tests` | 9 A + 4 A | Operational market-data layer (Phase 25.7) |
| `src/trading` + `tests` | 6 A / 3 M + 4 A | `clock`, `leases`, `pricing`, `readiness`, `schedule`, `session_runner`; `loop.py` +256/−17 |
| `src/execution` | 1 A / 5 M | IBKR `gateway.py` +150/−36, `transport.py`, `mock_transport.py`, `orchestrator.py`, `service.py`, new `adapters/submission_guard.py` |
| `src/data_access` | 6 A / 4 M | Five `adaptive_*_schema` modules, `market_data_schema`, plus additive changes to three existing schemas |
| `src/domain` | 9 A / 2 M | Model/contract definitions |
| `src/modeling`, `signals`, `experiments`, `autoresearch`, `challengers`, `research`, `impact`, `features` | 11 A / 10 M | Research phases 25.9A–F |
| `scripts/` | 32 A / 6 M | New operational and research entry points |
| `docs/` | 48 A | Phase architectures, pre-registrations, reports, raw results |
| `config/` | 2 A | `parent_universe_v1.json`, `capture_universe_v1.json` |
| `deploy/windows` | 1 A | `capture_task.ps1` (Windows Task Scheduler installer) |
| `research/protected_tests` | 1 A | `ledger.jsonl` — 1 line |
| root | 3 | `.gitattributes` A, `.gitignore` M, `requirements.txt` M |
| `.github/workflows` | 3 M | Already identical on `main` — see 5.3 |

### 5.2 Major features, fixes, configuration, migrations, tests (Task 2) — VERIFIED

**Features.** The adaptive universe stack (25.9I-A…F: parent universe,
session selection, allocation, thesis, event reassessment, market data); an
operational market-data layer (25.7); a real-clock session runner with
leases, schedule and readiness gates (25.8/25.9E); a supervised continuous
intraday capture service with a Windows scheduled-task installer (25.9G–H);
and the 25.9A–F.6D research programme with pre-registration discipline.

**Fixes.** IBKR auth/keepalive POST bodies; gateway account identity
check; cold-subscription handling; venue-answered market-open; calendar
loaded per invocation; logistic specification and probability scoring;
corroboration counted in specifications rather than prediction rows;
duplicate daily-workflow release-asset race; TD-02 orphaned entity-link
recovery from archives; capture supervisor ownership and health checks; and
adaptive-test CI portability (the two commits reviewed earlier in this
session).

**Configuration.** `requirements.txt` adds exactly one pin,
`requests==2.34.2`, with a recorded reason. `.gitignore` adds the corpus-v2
artifacts and `data/capture/`. `.gitattributes` is new and contains a
single scoped rule, `config/capture_universe_v1.json text eol=lf`.

**Migrations.** Ten `src/data_access` modules. The DDL inventory:

| Module | DDL |
|---|---|
| `adaptive_allocation_schema.py` | 2 `CREATE TABLE IF NOT EXISTS`, 2 `CREATE INDEX IF NOT EXISTS` |
| `adaptive_event_schema.py` | 3 tables, 4 indexes (all IF NOT EXISTS) |
| `adaptive_market_data_schema.py` | 4 tables, 4 indexes |
| `adaptive_thesis_schema.py` | 3 tables, 3 indexes |
| `adaptive_universe_schema.py` | 6 tables, 3 indexes |
| `market_data_schema.py` | 3 tables, 4 indexes, 2 `DELETE FROM` |
| `challenger_schema.py` (M) | +1 `ALTER TABLE … ADD COLUMN` |
| `experiment_schema.py` (M) | +2 `ALTER TABLE … ADD COLUMN` |
| `price_cache_schema.py` (M) | +1 index |
| `trading_loop_schema.py` (M) | +1 `ALTER TABLE … ADD COLUMN` |

**No `DROP TABLE`, no `DROP COLUMN`, no destructive migration anywhere.**
All four `ALTER TABLE` sites are `ADD COLUMN` guarded by a
`PRAGMA table_info` membership test, so they are idempotent and safe to
re-run. The two `DELETE FROM` statements are a retention prune scoped to
the PR's **own new** tables (`market_data_bars`, `market_data_cycles`), not
to any pre-existing production table.

**Tests.** The suite totals **5,472 test methods** across 28 directories;
the PR adds 56 test files, including 1,124 adaptive and 146 capture test
methods.

### 5.3 Overlap with the automated changes on `main` (Task 3) — VERIFIED

`main` changed **30 files** since the merge base: 24 `data/archives/*.jsonl.gz`,
`docs/index.html`, three workflow files, `scripts/migrate_news_to_canonical.py`
and its test. Five of those are also in the PR's file set:

| File | Status |
|---|---|
| `.github/workflows/archive_articles.yml` | **byte-identical** on `origin/main` and HEAD |
| `.github/workflows/daily.yml` | **byte-identical** |
| `.github/workflows/pipeline.yml` | **byte-identical** |
| `scripts/migrate_news_to_canonical.py` | **byte-identical** (blob `e626ac7`) |
| `tests/scripts/test_migrate_news_to_canonical.py` | **byte-identical** (blob `18e5508`) |

`git diff origin/main HEAD` restricted to those five paths produces **zero
lines of output**. These are branch commits (`6df930b`, `993bbdf`) whose
content already reached `main`; the apparent overlap is a no-op.

### 5.4 Unrelated, obsolete, duplicate or risky content (Task 4) — VERIFIED

- **Secrets:** none. Two scans of added lines — a broad credential-pattern
  grep and a literal-assignment grep — returned no credential. Every hit
  was documentation prose or a test asserting the *absence* of credentials
  (e.g. `test_command_carries_no_secret`, and a guard scanning for
  `getpass|password\s*=|ConvertTo-SecureString`).
- **Oversized content:** none. Largest file is
  `docs/PHASE_25_9I_F6D_RESULTS.json` at 205,679 bytes; zero files over
  1 MB. The 196 MB corpus is correctly excluded and is instead described by
  committed manifest hashes.
- **Debug leftovers:** `0` added `TODO|FIXME|XXX|HACK` lines and `0` added
  bare `print(` calls under `src/`.
- **Deletions:** none, so nothing existing is removed.
- **Dependencies:** one added pin. All 25 workflow Python setups specify
  `3.12`, the same version the green CI used, and 19 workflows install this
  exact `requirements.txt` — so the install is empirically proven on the
  target platform.
- **Scope:** the PR is broad (seven weeks, phases 25.7 → 25.9I-F.7) but
  internally coherent; each commit subject maps to a phase or a named fix.
  No reverted-then-reapplied pair and no duplicate implementation of the
  same component was found. The breadth is a review-burden observation, not
  a defect. **ASSUMPTION:** judged from commit subjects and file layout, not
  from reading all 105k added lines.

### 5.5 Adequacy of the green CI (Task 5) — VERIFIED, with a measured gap

`.github/workflows/tests.yml` is **byte-identical** (`f19d1666`) on
`origin/main` and HEAD, triggers on `push: branches:[main]` and on
`pull_request`, and runs on `ubuntu-latest` / Python 3.12:

```
pip install -r requirements.txt
PYTHONPATH=src python -m unittest discover -s tests -t . -v
PYTHONPATH=src python src/check_registry_collisions.py
```

The check run for `3eb8436` is `test / completed / success` at
2026-10-30T11:23:30Z. Because the workflow file is identical on both refs
and already lives on `main`, the post-merge push to `main` will re-run the
same suite — no CI configuration is being introduced or changed.

**The measured gap.** An AST pass over every test method found **138 of
5,472 (2.5%)** gated by `skipUnless` on a database that is gitignored and
therefore absent from any clean checkout (`data/marketlens.db`,
`data/marketlens_corpus_v2.db`):

```
tests/adaptive/test_corpus_recovery.py                36 of  71 gated
tests/adaptive/test_f6b_frozen_experiment.py          23 of  59 gated
tests/adaptive/test_research_snapshot_integrity.py    23 of  55 gated
tests/adaptive/test_f6c_calibration.py                15 of  71 gated
tests/adaptive/test_signal_boundary.py                14 of  40 gated
tests/adaptive/test_sample_adequacy.py                 8 of  24 gated
tests/adaptive/test_event_boundary.py                  7 of  37 gated
tests/adaptive/test_f6d_feature_information.py         7 of  63 gated
tests/adaptive/test_research_discipline.py             4 of  33 gated
tests/adaptive/test_dynamic_universe.py                1 of  45 gated
```

All 138 are confined to `tests/adaptive/` and are *evidence-about-the-corpus*
tests, which by construction cannot be served by a fixture. A further
handful of runtime `skipTest(...)` calls ("the experiment has not been run
yet") skip when a result row is absent. Guards on committed artifacts
(`PHASE_*_HANDOFF.json`, `PHASE_*_PREREGISTRATION.md`, `PHASE_*_RESULTS.json`)
**do** run on CI, because those files are in the repository.

So the green check covers the behavioural surface — including every capture,
trading, execution, marketdata and adaptive-logic test — and does not cover
the corpus-evidence assertions. That is a property of the repository's data
layout, not a defect in this PR; it is the status quo on `main` as well.
**Limitation:** the counts above are static. The actual run's
skipped-test tally could not be read, because the Actions log download
returns `403 Must have admin rights to Repository` for an unauthenticated
client and `gh` is not installed.

### 5.6 Database, configuration, environment and operational implications (Task 6) — VERIFIED

- **Database.** All new tables are `IF NOT EXISTS`; all four column
  additions are guarded and idempotent; nothing is dropped or rewritten.
  The additive migrations will execute the first time a merged pipeline run
  initialises its schemas against the production database.
- **Environment.** One new dependency pin (`requests==2.34.2`), already
  installed successfully by the green CI on Python 3.12.
- **Configuration.** Two universe artifacts become part of `main`. The
  `.gitattributes` rule pins `config/capture_universe_v1.json` to LF; the
  blob is already LF, so the rule records existing bytes rather than
  renormalising them, and its scope is one file, so no unrelated file is
  renormalised at merge.
- **Operations — no new automation.** All 26 workflow files are identical
  on `origin/main` and HEAD: **the PR adds no workflow and changes no
  schedule.** `data/capture/` is tracked on neither ref, so the new
  ignore rule cannot orphan committed content. The Windows scheduled task
  in `deploy/windows/capture_task.ps1` is operator-installed on the
  developer host, not cloud automation; it stores no password.
- **Operations — the real implication.** The complete active-cron
  inventory is five entries in two workflows:

  | Workflow | Schedule (UTC) | Runs PR-modified code? |
  |---|---|---|
  | `daily.yml` | 13:00, 16:30, 21:15 daily | `scripts/migrate_news_to_canonical.py` — **already identical on `main`**, so unchanged by the merge |
  | `pipeline.yml` | 02:00 Sunday and Wednesday | **Yes:** `cache_price_candles.py --include-unstudied`, `train_models.py --apply`, plus `run_experiment.py` / `run_research.py`, which import the modified `src/modeling`, `src/signals`, `src/challengers`, `src/experiments`, `src/autoresearch` and `src/data_access` |

  Today is Saturday 2026-10-31, so the **next `pipeline.yml` run is
  Sunday 2026-11-01 at 02:00 UTC.** If the merge lands today, that
  unattended twice-weekly research pipeline is the first thing to execute
  the new code — and to apply the additive migrations — against the
  production database and the `db-latest` release asset. This is a timing
  fact to decide about, not a defect: the code path is unit-tested and the
  migrations are additive and idempotent.

### 5.7 Could merging overwrite or regress newer functionality on `main`? (Task 7) — VERIFIED: no

For every path touched on either side, the base/`main`/PR blob triple
determines the three-way outcome with no judgement involved:

| Class | Count | Meaning |
|---|---|---|
| A — no-op | **5** | `main` and PR blobs already identical |
| B — `main` wins | **25** | PR blob equals base, `main` advanced → `main`'s newer version is kept |
| C — PR applies cleanly | **254** | `main` blob equals base → the PR's change lands unopposed |
| D — both changed | **0** | would require content merge and could conflict |

The 25 class-B files are exactly the 24 `data/archives/*.jsonl.gz`
regenerated by the bot plus `docs/index.html`. Because the PR leaves them
at their base content, the three-way merge keeps `main`'s newer blob.
**Nothing newer on `main` is overwritten or reverted.**

The empty class D is the mechanical explanation of GitHub's
`mergeable_state: clean`: there is no file that both sides changed, so
there is nothing to conflict over. This classification was computed twice,
by two independently written scripts, with identical tallies (5 / 25 / 254).

Residual, non-mechanical risk: `main`'s automation regenerates data with
the code in `main`. After the merge, that code is the PR's code
(section 5.6). A semantic regression there would not show up as a merge
conflict. **ASSUMPTION:** the unit suite is a sufficient proxy for that
behaviour; it is not a full pipeline rehearsal.

### 5.8 Recommended merge strategy (Task 8) — merge commit (`--no-ff`)

**Recommendation: a merge commit. Do not squash and do not rebase.**

1. **Squashing would destroy the audit trail the repository is built on.**
   The research programme commits a pre-registration *before* the harness
   exists, then the results after — `ed016e8` "pre-registration, committed
   before any candidate was run", then `1be725d` with the outcome. That
   ordering is the evidence that the hypothesis preceded the result.
   Collapsing 66 commits into one erases it.
2. **Rebasing would invalidate SHAs cited inside committed documents.** The
   phase reports reference branch commits by hash — `docs/PHASE_25_9I_F6D_REPORT.md`
   cites `2e3cc2d`, and `2f1977f`, `7914aee`, `83948af`, `a8a8747`,
   `cc96927` are likewise cited and all resolve to branch commits. A rebase
   rewrites every one of those SHAs and silently breaks the references.
3. **A merge commit is the lowest-risk mechanism available.** Class D is
   empty, so no conflict resolution is required; the branch is linear with
   zero internal merges, so the resulting history stays readable; and the
   merge commit records the 202/66 divergence point for later bisection.
4. A squash would also produce one ~105k-line commit, which is the worst
   possible unit for `git bisect` or `git blame` on a 259-file change.

### 5.9 Issues that must be resolved before merging (Task 9)

**Blocking issues: none.** No defect was found that must be fixed first.

Three advisories, in descending order of consequence — decisions, not fixes:

1. **Pipeline timing.** `pipeline.yml` fires Sunday 2026-11-01 at 02:00 UTC
   and will be the first unattended execution of the modified research
   pipeline, including the additive migrations, against the production
   database. Either accept that, or merge and then exercise
   `pipeline.yml` once via `workflow_dispatch` while watching it, before
   the cron arrives.
2. **The 138 corpus-gated tests never run on CI.** The green check does not
   cover them. They were exercised on the developer host, where the corpus
   exists. If that assurance matters for this merge, run the full suite
   locally once more and keep the output; CI cannot substitute.
3. **Review depth.** 259 files and ~105k added lines were reviewed
   structurally — layout, DDL, dependencies, secrets, merge mechanics — not
   line by line. Line-level correctness rests on the 5,472-method suite and
   on the per-phase reviews recorded in `docs/`.

---

## 6. Issues, limitations, risks and unresolved items

| Item | Kind | Detail |
|---|---|---|
| Actions log unreadable | Limitation | `403 Must have admin rights to Repository` unauthenticated; `gh` not installed. The run's exact skip/pass tallies could not be read, so 5.5 is static analysis. |
| `merge_commit_sha` is a test merge | Clarification | The PR reports `425b28f8…`. On an **open** PR that is GitHub's ephemeral test-merge commit, not evidence of a merge; it is unreachable from `main`. |
| Legacy combined status is `pending` | Clarification | `/commits/<sha>/status` returns `state: pending` with **zero** statuses — nothing registered on the old commit-status API. The Checks API (`test / success`) is authoritative. |
| Post-merge pipeline behaviour | Risk | Covered in 5.6/5.7. Unit-tested, not rehearsed end to end. |
| Corpus-evidence tests | Risk | 138 methods, developer-host only. |
| Line-level review | Limitation | Structural, not exhaustive (see 5.9.3). |
| Snapshot age | Limitation | `origin/main` was read at `a2281e6`. The bot commits several times a day, so by merge time `main` may have advanced; the class-B set would grow with more regenerated data files, which does not change the conclusion. |

No credential, token, password or account identifier appears in this
report, and none was encountered during the review.

---

## 7. Final status

**COMPLETE.**

All nine tasks were answered from verified evidence. The read-only
constraint held: this report is the only file written.

### Verdict: SAFE TO MERGE

Supporting evidence, in one line each:

- **No conflict is possible.** 0 of 284 touched paths were changed on both
  sides; the `mergeable_state: clean` claim is mechanically confirmed.
- **No regression of newer `main` work.** The 25 files the bot advanced are
  untouched by the PR, so `main`'s versions survive the merge.
- **No new automation and no schedule change.** All 26 workflow files are
  byte-identical on both refs.
- **Migrations are additive and idempotent.** 21 `CREATE TABLE IF NOT
  EXISTS`, 4 guarded `ADD COLUMN`, no `DROP`, and the only `DELETE`s are
  retention prunes on the PR's own new tables.
- **Hygiene is clean.** No secrets, no file over 1 MB, no deletions, no
  added TODO/FIXME, no debug prints, one justified dependency pin.
- **CI is green on the exact head** and covers 5,334 of 5,472 test methods;
  the 138 it skips are corpus-evidence tests that no clean checkout can run.

---

## 8. Recommended next action

**Merge PR #1 into `main` using a merge commit** (GitHub's "Create a merge
commit" — not "Squash and merge", not "Rebase and merge"), at
https://github.com/mihneapetrustefan-dotcom/MarketLens/pull/1

Immediately afterwards, watch the `Tests` run that the merge triggers on
`main`, and decide advisory 5.9.1: either trigger `pipeline.yml` manually
and observe it, or let the Sunday 2026-11-01 02:00 UTC cron be the first
unattended run of the merged code.

Merging modifies the repository and so was outside the scope of this
read-only review; it needs an explicit decision by the repository owner.
