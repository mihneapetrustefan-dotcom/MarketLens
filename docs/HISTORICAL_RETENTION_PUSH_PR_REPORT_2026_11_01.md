# Push and Pull Request — Historical Retention Repair

**Date:** 2026-11-01
**Repository:** `mihneapetrustefan-dotcom/MarketLens`
**Branch:** `fix-historical-retention`
**Commit:** `f224abc5689ae8b99680c19d16064ca80726d767`

## FINAL STATUS: **PUSHED — PR NOT OPENED (MANUAL ACTION REQUIRED)**

| Step | Outcome |
|---|---|
| 1. Pre-push verification | **PASSED** — all six checks |
| 2. Push | **COMPLETE** — `* [new branch]`, exit 0 |
| 3. Remote verification | **PASSED** — remote SHA matches exactly |
| 4. Open PR | **NOT DONE** — `gh` is not installed and no authentication is available |
| 5. CI | **NOT RUN** — and will not run until a PR exists |

Stated plainly: **the push completed and is verified; the pull request was not created, and no CI
has run against this commit.** Nothing was merged or force-pushed. No pipeline ran, no production
database or backup was opened, no model was trained or promoted, no broker integration was
touched, and D20 is unchanged.

---

## 1. Pre-push verification — all checks passed

`git fetch origin --prune` run first.

| Check | Result |
|---|---|
| Current branch is `fix-historical-retention` | **YES** |
| HEAD is the expected commit | **YES** — `f224abc5689ae8b99680c19d16064ca80726d767`, exact match |
| Commit parent is the current `origin/main` | **YES** — parent `1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082` == `origin/main` |
| **Has `origin/main` advanced since the commit?** | **NO** — still `1b6e216`, so no STOP condition |
| No staged or modified tracked files | **YES** — staged 0, modified 0, unmerged 0 |
| The 14 unrelated untracked reports untouched | **YES** — all 14 verified untracked, with sizes recorded |
| Remote branch does not already exist | **YES** — `git ls-remote --heads origin fix-historical-retention` returned 0 refs |

Ahead/behind before the push: **behind 0, ahead 1**.

### 1.1 The fourteen untracked reports, verified individually

Each checked with `git ls-files --error-unmatch`; all report untracked.

```
15,310 B  docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md
25,639 B  docs/PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md
28,761 B  docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md
21,950 B  docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md
24,658 B  docs/POST_MERGE_NULLABLE_FIX_CI_REPORT_2026_10_31.md
38,475 B  docs/POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md
24,488 B  docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md
13,690 B  docs/TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md
12,981 B  docs/TRAIN_MODELS_PERSISTENCE_COMMIT_REPORT_2026_10_31.md
25,828 B  docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md
23,748 B  docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md
25,998 B  docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md
17,216 B  docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md
12,811 B  docs/HISTORICAL_RETENTION_BRANCH_ALIGNMENT_2026_11_01.md
```

The tree holds **15** untracked files: these 14 plus
`docs/HISTORICAL_RETENTION_COMMIT_REPORT_2026_11_01.md`, written after the commit by the
commit-report step. This report makes 16.

---

## 2. Push

```bash
git push -u origin fix-historical-retention
```

Explicit refspec, as required. No bare `git push`, no `--force`, no `--force-with-lease`.

```
remote:
remote: Create a pull request for 'fix-historical-retention' on GitHub by visiting:
remote:      https://github.com/mihneapetrustefan-dotcom/MarketLens/pull/new/fix-historical-retention
remote:
To https://github.com/mihneapetrustefan-dotcom/MarketLens.git
 * [new branch]      fix-historical-retention -> fix-historical-retention
branch 'fix-historical-retention' set up to track 'origin/fix-historical-retention'.
exit: 0
```

`* [new branch]` — nothing existing was overwritten.

---

## 3. Remote verification — all passed

```
git ls-remote --heads origin fix-historical-retention
f224abc5689ae8b99680c19d16064ca80726d767	refs/heads/fix-historical-retention
```

| Check | Result |
|---|---|
| `origin/fix-historical-retention` exists | **YES** |
| Its SHA | **`f224abc5689ae8b99680c19d16064ca80726d767`** — exact match |
| Remote `main` unchanged | **YES** — `origin/main` still `1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082` |
| Local branch tracks `origin/fix-historical-retention` | **YES** |

```
## fix-historical-retention...origin/fix-historical-retention
branch.fix-historical-retention.remote = origin
branch.fix-historical-retention.merge  = refs/heads/fix-historical-retention
```

**The upstream hazard is resolved.** Before the push, `switch -c … origin/main` had set
`branch.*.merge = refs/heads/main`, so a bare `git push` would have aimed at `main`. The `-u`
repointed tracking at the feature branch.

Independently confirmed through the GitHub API — the commit is on the remote with the right
shape:

```
sha     : f224abc5689ae8b99680c19d16064ca80726d767
message : Repair historical research data retention
parents : ['1b6e2165b8']
files   : 12  |  +4979/-37
```

Local vs upstream: **behind 0, ahead 0.** Local vs `origin/main`: **behind 0, ahead 1.**

---

## 4. Pull request — NOT OPENED

### 4.1 Why

```
command -v gh          -> not found
gh auth status         -> gh: command not found
GH_TOKEN / GITHUB_TOKEN / GH_ENTERPRISE_TOKEN  -> none set
~/.config/gh/hosts.yml, ~/.git-credentials, ~/.netrc  -> none present
git config credential.helper  -> manager
```

**GitHub CLI is not installed, and no API authentication is available to this session.**

The push succeeded because `credential.helper=manager` resolved credentials from the Windows
Credential Manager inside Git itself. That mechanism is not usable for an authenticated REST
call without extracting the credential, which this session will not do. Per the instruction,
nothing was improvised and no credentials were requested in chat.

No PR-creation capability exists in this session's other tooling either: the available PR tools
bind and inspect an *existing* pull request; none creates one.

### 4.2 Current PR state on the remote

```
#2  closed  fix-nullable-evaluation-verdict -> main  Fix nullable model evaluation persistence
#1  closed  ibkr-paper-validation-fixes     -> main  Ibkr paper validation fixes
```

No PR exists for `fix-historical-retention`, open or closed.

### 4.3 Manual action required

**Open the PR here:**

https://github.com/mihneapetrustefan-dotcom/MarketLens/pull/new/fix-historical-retention

Base `main`, head `fix-historical-retention`, title:

```
Repair historical research data retention
```

The description below is ready to paste.

---

### 4.4 Proposed PR description

> ## What this fixes
>
> `archive_old_articles.py --keep-days 60` moves articles older than 60 days out of the live
> `articles` table into `data/archives/*.jsonl.gz`. Three things then went wrong, all measured in
> `docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md`:
>
> * `populate_events.py` reads `FROM articles`, stopped producing those articles' event reports,
>   and then deleted every report it did not re-produce — `events` 846 → 153 rows.
> * `fuse_events.py` rebuilds `canonical_events` from `events`, so those went too — 581 → 129.
> * `research_observations` is never deleted, so ~90 % of the 1,295 observations could no longer
>   resolve their own event, and seven article- and event-derived features fell from ~100 %
>   coverage to 8.6-10.3 % while every price-derived feature held at ~96 %.
>
> The articles were never lost — 35 gzipped archive files, 24 MB, 2023-10 to 2026-09, tracked in
> git. **Nothing read them back.**
>
> ## Historical article archive integration
>
> New `src/data_access/article_archive.py`: a streaming, read-only reader for the archive.
>
> * Files are read line by line; only four scalars per article are retained (`article_id`,
>   `published_at`, `source`, `sentiment_score`), never the whole record.
> * **One pass** regardless of how many ids are requested — `compute_features.py` resolves every
>   instrument's archived articles in a single call before the per-observation loop.
> * **Duplicates resolve first-wins** over name-sorted files. The writer appends, and the archive
>   really does contain 19,672 duplicate lines for 54,149 distinct ids, so stability matters more
>   than cleverness.
> * A missing directory, a non-gzip file, a stream truncated mid-file, a malformed line or an
>   id-less record is counted and skipped — never fatal. Partial reads are kept.
>
> `article_entities` is never pruned, so an archived article's company link survives in the
> database and tells us which ids to ask the archive for.
>
> ## Evidence-based event retention
>
> New `src/events/retention.py`. The old sweep was `stale = existing_ids - current_ids`, deleted
> wholesale. **Absence from a rebuild is not evidence of invalidity.** Deletion now requires
> positive evidence:
>
> | Condition | Verdict |
> |---|---|
> | no `article_event_links` and no `event_evidence` row | DELETE — provenance is unrecoverable |
> | `event_id != report_id_for(article_id, event_type)` | DELETE — pre-uuid4 remnant, proved by recomputation |
> | `events.status` terminal, or named by another row's `supersedes_event_id` | **KEEP** — historical record |
> | article live and scanned, but not regenerated | **KEEP**, reported as UNRESOLVED |
> | article live but not scanned | **KEEP** — the run did not look |
> | article absent from live but present in the archive | **KEEP** ← the repair |
> | article in neither | DELETE |
>
> A row the policy cannot decide about is kept and *reported*, so an extractor regression stays
> visible instead of being silently absorbed either way. On a 70-row fixture the old policy
> deleted 70/70 (100 %); this one deletes 13 (18.6 %) and keeps 57, with 10 unresolved.
>
> ## Protection of terminal event history
>
> An earlier revision of this work deleted rows with a terminal `events.status`. A review
> (`docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md`) found that wrong on two grounds, and
> it was corrected before this commit:
>
> * `EventRepository.supersede` states the invariant outright — *"the old one is marked SUPERSEDED
>   rather than deleted — historical states are never destroyed"* — and the repository offers
>   `include_superseded` on `list` and `count` precisely so callers can **filter** these rows out
>   of a view while the rows remain.
> * Deleting one demonstrably breaks a historical relationship: `canonical_id_for` hashes the set
>   of report ids in a group, so removing a report changes the group's canonical id, and
>   `research_observations.event_id` dangles. `compute_features.py:232` LEFT JOINs on exactly that
>   reference.
>
> Terminal rows are now kept as `keep_terminal_history`. Provenance and id-scheme checks keep
> precedence over it, so a terminal status cannot immortalise an orphan.
>
> ## `--limit` / `--since` safeguards
>
> Both flags restrict what a run can see, yet the old sweeps judged every unexamined row as
> stale — a single `populate_events.py --limit 10 --apply` would have deleted essentially the
> whole `events` table. `pipeline.yml` passes neither flag, so this never fired in production, but
> it was one command away.
>
> `populate_events.py` now scopes its judgement to the articles it actually read, and
> `fuse_events.py`'s `persist()` takes the reports it actually fused. **With no flags, behaviour
> is identical to before** — a test asserts that.
>
> ## Regression tests
>
> **108 new tests**, all passing:
>
> | File | Tests |
> |---|---|
> | `tests/data_access/test_article_archive.py` | 36 |
> | `tests/scripts/test_event_retention.py` | 51 |
> | `tests/scripts/test_compute_features_archive.py` | 21 |
>
> Covering: archived articles contributing to historical feature computation (with a negative
> control); historical events surviving a rebuild; genuine orphan and uuid-remnant cleanup still
> working; terminal history retained and the `supersedes_event_id` pointer still resolving after a
> rebuild; a research observation's canonical reference still resolving after retention; repeated
> execution producing identical results; conflicting archive duplicates not changing a feature
> value; missing data staying NULL where appropriate — a stored `{"score": 0.0}` is 0.0 while an
> absent one is None; and archives that are missing, malformed, non-gzip or truncated mid-stream.
>
> One test is worth naming: `test_the_archive_does_not_bypass_the_cutoff` publishes every archived
> article *after* the observation's cutoff and asserts the features stay null. Reading the archive
> widens what is visible without weakening leakage discipline.
>
> Also run on this content: 229 tests across every module importing the touched code, and 796 in
> package-level sweeps over `tests/data_access`, `tests/events`, `tests/features`,
> `tests/scripts`, `tests/research` and `tests/modeling`. 0 failures, 0 errors.
>
> ## Unresolved risk: the canonical ID is mutable
>
> **Not introduced here and not fixed here**, but documented in `src/events/retention.py` because
> it bounds what can safely come next.
>
> `canonical_id_for` hashes the set of report ids in a group, so the id changes whenever that set
> changes — when a report is deleted **and equally when a new report joins**, which
> `fuse_events`' own docstring has always stated. Three durable things key off that id and are
> never rewritten: `canonical_events.canonical_event_id`, `research_observations.event_id` (and
> its derived `observation_id_for`), and `event_studies.event_id` (and `study_id_for`).
>
> This PR *reduces* the exposure — terminal-status deletion no longer churns ids — but does not
> remove it, and it is fully live for additions. **Consequence for whoever takes up event
> re-derivation:** re-deriving the ~700 deleted reports would add them back to existing groups and
> churn every affected id, dangling more references than the original deletion did. A stable
> canonical key, or a persisted old-id → new-id mapping the dependent tables can be read through,
> has to come first.
>
> ## What this PR does NOT change
>
> * No model algorithm, feature-selection policy, cluster construction, train/test split, embargo,
>   holdout or qualification threshold. `src/modeling/`, `src/features/library.py`,
>   `src/features/engine.py` and `scripts/train_models.py` are untouched.
> * **No claim is made that any model is qualified.** This restores evidence; whether a model can
>   then be fitted is a separate, open question that the audit documents and this PR does not
>   answer.
> * No schema change, no migration, no table rebuild — no new or changed DDL.
> * No event re-derivation; the deleted reports are not recreated by this PR.
> * Nothing written to `articles` or `article_entities`.
> * No D20 change.
>
> ## Review order
>
> 1. `docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md` — the measured cause
> 2. `src/events/retention.py` — the policy, and the comment at the terminal-status branch
> 3. `src/data_access/article_archive.py` — the reader
> 4. `docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md` and
>    `docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md` — the defect found in
>    review and its correction
>
> 🤖 Generated with [Claude Code](https://claude.com/claude-code)

---

## 5. CI — not run

| Query | Result |
|---|---|
| `GET /actions/runs?branch=fix-historical-retention` | **0 runs** |
| `GET /commits/f224abc…/check-runs` | **0 check-runs** |

**This is expected, not a failure.** `.github/workflows/tests.yml` triggers on:

```yaml
on:
  push:
    branches: [main]
  pull_request:
```

A push to a feature branch matches neither. **CI will run when the PR is opened** — the same
behaviour observed for PR #2, where `Tests` #372 started 7 seconds after that PR was created.

There is therefore **no CI status to report**, and none is claimed. No failure was inspected
because no run exists.

What *has* been run against this exact commit: the three new suites, locally, after the commit —
**108 tests, 0 failures, 0 errors** (36 in 4.4 s, 51 in 59.3 s, 21 in 27.8 s). The broader
229-test and 796-test sweeps were run on identical file content before the branch was re-based;
the base change did not alter any of the twelve files, verified by SHA-256.

**The full 5,542-test suite has not been run against this commit.** Only the PR will do that.

---

## 6. Remaining risks

1. **The PR does not exist, so nothing has been reviewed or CI-tested.** Until it is opened, this
   is a pushed branch and nothing more. Highest-priority item.
2. **The mutable canonical ID** (§4.4) — the largest architectural risk in this area, documented
   in code, deliberately not fixed. It blocks event re-derivation.
3. **Derived tables will grow.** Preserving archived-source and terminal rows means `events` and
   `canonical_events` stop shrinking. The `--max-db-mb 1400` guards in both scripts remain, so
   the failure mode is a loud refusal rather than corruption. Steady-state size is unknown.
4. **A genuine retraction is no longer removed by a rebuild.** Deliberate, and the repository's
   `include_superseded` flags are the supported way to exclude such rows from a view. Nothing
   currently sets a terminal status, so the present effect is zero.
5. **The deleted history is not restored.** ~700 event reports and ~450 canonical events remain
   deleted. This PR stops the loss and restores the feature side; recovery needs re-derivation,
   which needs risk 2 solved first.
6. **Feature-coverage recovery is expected but unmeasured in production.** The mechanism is proven
   on fixtures; the real figures need a pipeline run, which these boundaries forbid. Stated as
   inference, not fact.
7. **`gh` remains unavailable**, so every future PR, CI-log read or release operation from this
   session faces the same wall. Installing and authenticating `gh` would remove a recurring
   blocker — not least for the `actions:read` access that three earlier investigations needed and
   could not get.

---

## 7. Boundaries

| Boundary | Status |
|---|---|
| No production pipeline | **Honoured** — no workflow dispatched or run |
| No production database or backup access | **Honoured** — no release asset read; `Documents\MarketLensBackups` not opened |
| No model training or promotion | **Honoured** |
| No broker integration | **Honoured** |
| No D20 changes | **Honoured** — ledger 633 bytes, unchanged |
| No merge | **Honoured** — no PR exists to merge |
| No force push | **Honoured** — one `push -u`, result `* [new branch]`; neither `--force` nor `--force-with-lease` used |
| No bare `git push` | **Honoured** — explicit refspec |
| No improvising or requesting credentials | **Honoured** — `gh` absence reported, nothing attempted around it |
| Do not claim success for an incomplete operation | **Honoured** — the PR and CI are reported as not done |

### Final local state

```
## fix-historical-retention...origin/fix-historical-retention
staged: 0    modified: 0    untracked: 15

vs origin/main                     : behind 0, ahead 1
vs origin/fix-historical-retention : behind 0, ahead 0
```

Remote branches now:

```
origin/HEAD -> origin/main
origin/fix-historical-retention      <- new
origin/fix-nullable-evaluation-verdict
origin/fix/daily-pipeline-collision
origin/ibkr-paper-validation-fixes
origin/main
```

---

## 8. Final status

**PUSHED — PR NOT OPENED (MANUAL ACTION REQUIRED)**

Steps 1-3 completed and verified: the pre-push checks all passed, `origin/main` had not advanced,
the push created a new remote branch at exactly `f224abc5689ae8b99680c19d16064ca80726d767`,
`origin/main` is unchanged, and the local branch now tracks its own remote rather than `main`.

Step 4 could not be completed: `gh` is not installed and no API authentication is available.
Step 5 is consequently empty — 0 workflow runs and 0 check-runs exist for this commit, because
`tests.yml` fires only on push-to-`main` and `pull_request`.

## 9. Recommended next action

**Open the PR manually at
https://github.com/mihneapetrustefan-dotcom/MarketLens/pull/new/fix-historical-retention, using
the title and description in §4.3-4.4, then watch the `Tests` check it triggers.**

Expect it to pass: CI runs the same `unittest discover` command that passed locally, on a
checkout without the research corpus, so it skips the corpus-gated tests this machine ran — a
strictly smaller set than what already passed. If it fails, the failure should be inspected
before any code change, exactly as with the earlier runs in this sequence.
