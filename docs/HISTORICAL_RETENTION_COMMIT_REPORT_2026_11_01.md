# Commit — Historical Research Data Retention Repair

**Date:** 2026-11-01
**Repository:** `mihneapetrustefan-dotcom/MarketLens`
**Branch:** `fix-historical-retention`
**Base:** `origin/main` = `1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082`
**Final status:** **COMMITTED LOCALLY — NOT PUSHED**

One commit, **`f224abc5689ae8b99680c19d16064ca80726d767`**, 12 files, +4,979 / −37, parented
directly on `origin/main`. The 12 unrelated reports remain untracked. Nothing was pushed, no PR
was opened, no commit was amended or rewritten, no pipeline ran, no production database or
backup was touched, and no file was changed after the commit.

---

## 1. Pre-stage state

```
branch      : fix-historical-retention
HEAD        : 1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082
origin/main : 1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082     identical (expected base MATCH)
staged      : 0
entries     : 26
```

---

## 2. Step 1 — staging

One `git add` with an **explicit 12-path pathspec**. `git add -A`, `git add .` and
`git commit -a` were not used at any point.

```bash
git add -- \
  scripts/compute_features.py \
  scripts/fuse_events.py \
  scripts/populate_events.py \
  src/data_access/article_archive.py \
  src/events/retention.py \
  tests/data_access/test_article_archive.py \
  tests/scripts/test_compute_features_archive.py \
  tests/scripts/test_event_retention.py \
  docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md \
  docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md \
  docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md \
  docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md
```

Exit 0, with eight `warning: … LF will be replaced by CRLF the next time Git touches it`
notices. Expected under `core.autocrlf=true` and identical to the PR #2 commit's behaviour —
§6.4 shows the committed blobs are LF.

---

## 3. Step 2 — verification before committing

### 3.1 `git diff --cached --name-only` — exactly 12

```
A	docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md
A	docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md
A	docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md
A	docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md
M	scripts/compute_features.py
M	scripts/fuse_events.py
M	scripts/populate_events.py
A	src/data_access/article_archive.py
A	src/events/retention.py
A	tests/data_access/test_article_archive.py
A	tests/scripts/test_compute_features_archive.py
A	tests/scripts/test_event_retention.py
```

9 added, 3 modified.

### 3.2 Exact-set comparison against the required 12

Computed as a set operation rather than read by eye:

```
required: 12   staged: 12
missing from staged : NONE
extra in staged     : NONE
EXACT MATCH         : True
```

### 3.3 No PR #1 or PR #2 file staged

```
staged files from PR #1 (23e1f1f, 254 files) : NONE
staged files from PR #2 (3ad5913,   4 files) : NONE
```

### 3.4 Forbidden-category sweep over the staged set

```
data/*: 0   config/*: 0   research/*: 0   *.db: 0   *.gz: 0
.gitignore: 0   .gitattributes: 0   *.yml: 0   requirements.txt: 0
```

### 3.5 `git diff --cached --check`

```
(no output)   exit 0
```

No trailing whitespace, no space-before-tab, no leftover conflict marker.

### 3.6 `git status --short`

12 staged entries as listed above, plus 14 untracked files, 0 unstaged modifications.

```
staged: 12    unstaged-modified: 0    untracked: 14
```

The 14 untracked are the 12 unrelated reports plus the two Git-state records written during this
sequence (`…PRECOMMIT_READINESS…`, `…BRANCH_ALIGNMENT…`), which the 12-path list deliberately
excludes.

**All step-2 gates passed, so the commit proceeded.**

---

## 4. Step 3 — review of the staged change

Read from the **index** (`git show :<path>`), not from the working tree, so the review covers
exactly what was about to be committed. Nothing was modified during the review.

### 4.1 Terminal event history is preserved — confirmed

`src/events/retention.py` as staged:

```
124  TERMINAL_STATUSES = frozenset({"superseded", "cancelled", "retracted"})
139  KEEP_TERMINAL_HISTORY = "keep_terminal_history"
153      KEEP_TERMINAL_HISTORY: "PASTRAT: stare istorica (inlocuit/anulat/retras)"
331      if status and str(status).lower() in TERMINAL_STATUSES:
336          event_id, KEEP_TERMINAL_HISTORY, detail))
342          event_id, KEEP_TERMINAL_HISTORY,          <- the supersedes_event_id branch
```

`DELETE_SUPERSEDED` appears **9 times in the staged content and 0 times in any staged `.py`
file** — all nine are in the two reports that explain why it was removed:

```
5  docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md
4  docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md
```

`TERMINAL_STATUSES` survives as a filtering constant, and both the terminal-status branch and
the `supersedes_event_id` back-reference branch now yield `KEEP_TERMINAL_HISTORY`.

### 4.2 Archive-aware feature computation is included — confirmed

`scripts/compute_features.py` as staged:

```
115  from src.data_access.article_archive import ArchivedArticle, ArticleArchive
184  def load_archived_articles(conn, archive) -> Dict[str, ArchivedArticle]:
387      archive = ArticleArchive.for_database(args.db)
388      archived_articles = load_archived_articles(conn, archive)
412          conn, instrument_id, archived_articles)
```

Plus `src/data_access/article_archive.py` (316 lines) in full.

### 4.3 `--limit` / `--since` safeguards are included — confirmed

```
scripts/populate_events.py:293   scanned_article_ids={a["article_id"] for a in articles}
scripts/fuse_events.py:162       loaded_report_ids: Optional[set] = None
scripts/fuse_events.py:193       conn, produced_ids=current_ids, loaded_report_ids=loaded_report_ids
scripts/fuse_events.py:352       persist(conn, engine, loaded_report_ids={r.report_id for r in reports})
```

### 4.4 No model-qualification or trading gate was changed — confirmed

The staged path list contains **nothing** matching `modeling`, `promotion`, `qualification`,
`train_models`, `model_schema`, `trading`, `execution`, `broker`, `ibkr`, `signals` or `risk`.

A scan of the staged `.py` diff for `MIN_EFFECTIVE_SAMPLE`, `TRAIN_FRACTION`, `EMBARGO_DAYS`,
`min_confidence` and `threshold` returned exactly **one** hit, inspected individually:

```
+                # extractor's thresholds, its classification or the
```

The word "thresholds" inside an explanatory comment in `src/events/retention.py`. **No threshold
value, gate or policy was touched.**

### 4.5 No D20 file is included — confirmed

```
staged paths matching d20 / protected_tests / ledger : NONE
staged paths under research/                          : 0
research/protected_tests/ledger.jsonl                 : 633 bytes, unchanged
```

### 4.6 No secrets or credentials — confirmed

A case-insensitive sweep of the staged diff for `api[_-]?key`, `secret`, `password`, `passwd`,
`token`, `BEGIN … PRIVATE KEY`, `ghp_`, `xox[baprs]-` and `AKIA[0-9A-Z]{16}` returned two hits,
both the English word "token" in prose about *missing* GitHub access:

```
+  is inaccessible (HTTP 403 unauthenticated; no `gh`; no token with `actions:read`).
+4. **Run logs are inaccessible** (403; no `gh`; no `actions:read` token). …
```

No credential, key, token value or private key material is present.

---

## 5. Step 4 — the commit

```bash
git commit -m "Repair historical research data retention" \
           -m "Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

```
[fix-historical-retention f224abc] Repair historical research data retention
 12 files changed, 4979 insertions(+), 37 deletions(-)
```

No `--amend`, no rebase, no `--force`, no history rewrite. The reflog confirms a plain commit on
top of the checkout:

```
f224abc HEAD@{0}: commit: Repair historical research data retention
1b6e216 HEAD@{1}: checkout: moving from fix-nullable-evaluation-verdict to fix-historical-retention
8c5ab63 HEAD@{2}: commit: Fix nullable model evaluation persistence
```

**Note on the message.** The subject is exactly as specified. The
`Co-Authored-By: Claude Opus 5` trailer is this session's required attribution line and matches
the three preceding commits of this work (`0746464`, `3eb8436`, `8c5ab63`); it is recorded here
because it was not part of the literal instruction.

---

## 6. Step 5 — verification of the commit

### 6.1 Exact commit SHA

**`f224abc5689ae8b99680c19d16064ca80726d767`**

```
parent    : 1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082
author    : mihneapetrustefan-dotcom <mihneapetru.stefan@gmail.com>
committer : mihneapetrustefan-dotcom <mihneapetru.stefan@gmail.com>
date      : 2026-11-01T18:13:13+02:00
subject   : Repair historical research data retention
```

Full message:

```
Repair historical research data retention

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>
```

Single parent, equal to `origin/main` — a linear commit directly on the current main tip, no
merge.

### 6.2 Exact committed file list

```
A  docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md         579 +
A  docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md                447 +
A  docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md    446 +
A  docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md               710 +
M  scripts/compute_features.py                                        175 +-
M  scripts/fuse_events.py                                              41 +-
M  scripts/populate_events.py                                          78 +-
A  src/data_access/article_archive.py                                 316 +
A  src/events/retention.py                                            471 +
A  tests/data_access/test_article_archive.py                          377 +
A  tests/scripts/test_compute_features_archive.py                     407 +
A  tests/scripts/test_event_retention.py                              969 +
```

### 6.3 Commit summary

**12 files changed, 4,979 insertions(+), 37 deletions(-).**

| Group | Files | Content |
|---|---|---|
| Pipeline scripts (modified) | 3 | +257 / −37 — evidence-based retention policy, canonical sweep scoped to loaded reports, archive-aware article lookup |
| New source modules | 2 | 787 lines — streaming archive reader, retention policy |
| New test files | 3 | 1,753 lines — **108 tests** |
| Reports | 4 | 2,182 lines — audit, repair, review, corrective patch |

### 6.4 Committed blobs are LF

Despite the eight CRLF warnings at `git add` time, with `core.autocrlf=true` the index stores
LF. Verified by reading the blobs back out of the commit:

```
LF  src/events/retention.py
LF  tests/scripts/test_event_retention.py
LF  src/data_access/article_archive.py
LF  docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md
```

### 6.5 Remaining working-tree changes

```
## fix-historical-retention...origin/main [ahead 1]

staged: 0    unstaged-modified: 0    untracked: 14
```

Index clean, no tracked file modified, nothing left half-staged. The 14 untracked files are
listed in §6.6.

### 6.6 Unrelated reports remain uncommitted — confirmed

Checked individually with `git ls-files --error-unmatch`; every one reports **untracked**:

| Twelve unrelated reports | |
|---|---|
| `docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md` | UNTRACKED |
| `docs/PIPELINE_FAILURE_INVESTIGATION_2026_10_31.md` | UNTRACKED |
| `docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` | UNTRACKED |
| `docs/POST_DISPATCH_PIPELINE_REPORT_2026_10_31.md` | UNTRACKED |
| `docs/POST_MERGE_NULLABLE_FIX_CI_REPORT_2026_10_31.md` | UNTRACKED |
| `docs/POST_SUNDAY_PIPELINE_VERIFICATION_2026_11_01.md` | UNTRACKED |
| `docs/PR_1_PRE_MERGE_REVIEW_2026_10_31.md` | UNTRACKED |
| `docs/TRAIN_MODELS_FIX_BRANCH_PREPARATION_2026_10_31.md` | UNTRACKED |
| `docs/TRAIN_MODELS_PERSISTENCE_COMMIT_REPORT_2026_10_31.md` | UNTRACKED |
| `docs/TRAIN_MODELS_PERSISTENCE_FAILURE_ANALYSIS_2026_10_31.md` | UNTRACKED |
| `docs/TRAIN_MODELS_PERSISTENCE_FINAL_VALIDATION_2026_10_31.md` | UNTRACKED |
| `docs/TRAIN_MODELS_PERSISTENCE_FIX_REPORT_2026_10_31.md` | UNTRACKED |
| **Two Git-state records, also excluded** | |
| `docs/HISTORICAL_RETENTION_PRECOMMIT_READINESS_2026_11_01.md` | UNTRACKED |
| `docs/HISTORICAL_RETENTION_BRANCH_ALIGNMENT_2026_11_01.md` | UNTRACKED |

This report is a fifteenth untracked file once written.

### 6.7 The branch is still based on `origin/main` — confirmed

```
* f224abc  Repair historical research data retention
* 1b6e216  Pipeline run 2026-11-01 08:47 UTC          <- origin/main
* 7161ef4  Actualizare automata 2026-11-01 00:12 UTC
* bf29e18  Actualizare automata 2026-10-31 20:10 UTC

behind origin/main: 0     ahead of origin/main: 1
```

Linear, one commit ahead, zero behind. `origin/main` itself is untouched at `1b6e216`.

### 6.8 Not pushed

```
git ls-remote --heads origin fix-historical-retention  ->  0 refs
```

The branch exists only locally. No PR was opened.

### 6.9 Post-commit sanity

The three new suites re-run against the committed tree. No file was modified.

```
tests.data_access.test_article_archive          Ran 36 tests in  4.448s   OK
tests.scripts.test_event_retention              Ran 51 tests in 59.270s   OK
tests.scripts.test_compute_features_archive     Ran 21 tests in 27.786s   OK
```

**108 tests, 0 failures, 0 errors.**

---

## 7. Boundaries

| Boundary | Status |
|---|---|
| Do not push | **Honoured** — branch absent on origin |
| Do not open a PR | **Honoured** |
| Do not run the production pipeline | **Honoured** — no workflow dispatched, no pipeline script run against a real database |
| Do not access production databases or backups | **Honoured** — no release read, no network call to GitHub beyond `ls-remote`'s ref listing; `Documents\MarketLensBackups` not opened |
| Do not change code after committing | **Honoured** — `git status` shows 0 unstaged modifications; the post-commit test run is read-only |
| Do not amend or rewrite any existing commit | **Honoured** — reflog shows one plain `commit`; `8c5ab63` and every earlier commit unchanged |
| Never `git add -A` / `git add .` / `git commit -a` | **Honoured** — a single explicit 12-path pathspec |
| No D20 change | **Honoured** — ledger 633 bytes, nothing under `research/` staged or committed |

---

## 8. Final status

**COMMITTED LOCALLY — NOT PUSHED**

| | |
|---|---|
| Commit | **`f224abc5689ae8b99680c19d16064ca80726d767`** |
| Branch | `fix-historical-retention`, 1 ahead / 0 behind `origin/main` |
| Parent | `1b6e216` = `origin/main` (linear, no merge) |
| Files | **12** — exact match to the required set, verified as a set operation |
| Size | +4,979 / −37 |
| Tests | 108 new tests, all passing after the commit |
| Excluded | 12 unrelated reports + 2 Git-state records, all still untracked |
| Index / worktree | 0 staged, 0 unstaged, no in-progress operation |

Every step-2 gate passed on the first attempt, every step-3 confirmation was verified from the
index rather than the working tree, and no step was skipped or improvised.

---

## 9. Recommended next action

**Push the branch with an explicit refspec, then open the PR so CI runs the full suite.**

```bash
git push -u origin fix-historical-retention
```

The explicit form is required, not stylistic: `git switch -c … origin/main` set this branch's
upstream to `refs/heads/main`, so a bare `git push` aims at `main`. `push.default=simple`
refuses the mismatch rather than performing it, and `-u` repoints tracking at the feature branch
— the same correction applied to the PR #2 branch and recorded in
`docs/HISTORICAL_RETENTION_BRANCH_ALIGNMENT_2026_11_01.md` §5.

`tests.yml` triggers on `push: branches:[main]` and on `pull_request`, so the push alone runs
nothing; the 5,542-test suite runs when the PR opens. That matters here, because only 108 of
those tests have been exercised against this commit — the focused set. The package sweeps run
earlier (796 tests) were against the same content on the previous base.
