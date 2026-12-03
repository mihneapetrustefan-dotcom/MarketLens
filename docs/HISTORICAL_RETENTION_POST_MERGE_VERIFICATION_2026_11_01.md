# Post-Merge Verification — PR #3 "Repair historical research data retention"

**Date:** 2026-11-01
**Verification window:** 2026-11-01 18:22 UTC → 18:31 UTC
**Mode:** STRICTLY READ-ONLY
**Repository:** `mihneapetrustefan-dotcom/MarketLens`
**Report:** `docs/HISTORICAL_RETENTION_POST_MERGE_VERIFICATION_2026_11_01.md` (new file; no existing report overwritten)

---

## 0. FINAL STATUS

| Dimension | Status |
|---|---|
| **MERGE** | **MERGE VERIFIED** |
| **CI** | **CI VERIFIED** (scope stated in §4.6 — no test counts quoted, logs inaccessible) |
| **PRODUCTION PIPELINE** | **PRODUCTION PIPELINE NOT RUN BY THIS VERIFICATION** |

Three qualifications belong on the front page, not buried:

1. **An independent production pipeline did run after the merge**, at 18:17–18:20 UTC. It was triggered by `schedule` (cron), not by this verification and not by the merge. Evidence in §8.
2. **The repaired retention code has not yet executed in production.** The scheduled run that fired was `daily.yml`, which does not invoke any of the three repaired scripts. The workflow that does (`pipeline.yml`) last ran at 09:27 UTC today — *before* the merge — on the old code. Evidence in §9.
3. **CI VERIFIED means the `Tests` workflow concluded `success` on both the PR head and the merge commit, and that this `success` is mechanically trustworthy** because `tests.yml` contains no `continue-on-error`. It does **not** mean a test count was read: GitHub Actions log endpoints return **HTTP 403** without `actions:read`, so no per-test figure from CI appears anywhere in this report.

---

## 1. PR #3 MERGE STATUS AND MERGE COMMIT SHA

Source: `GET /repos/mihneapetrustefan-dotcom/MarketLens/pulls/3`

| Field | Value |
|---|---|
| Number | 3 |
| Title | `Repair historical research data retention` |
| State | `closed` |
| `merged` | **`True`** |
| `merged_at` | **`2026-11-01T18:12:28Z`** |
| **`merge_commit_sha`** | **`c3116ddd8704650affe94fef8655dd48c8583433`** |
| `merged_by` | `mihneapetrustefan-dotcom` |
| Base | `main` @ `1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082` |
| Head | `fix-historical-retention` @ `f224abc5689ae8b99680c19d16064ca80726d767` |
| Commits | 1 |
| Changed files | 12 |
| Additions / deletions | +4979 / −37 |
| `mergeable_state` | `clean` |
| `created_at` | `2026-11-01T17:52:06Z` |
| `closed_at` | `2026-11-01T18:12:28Z` |
| Reviews | **0** |
| URL | https://github.com/mihneapetrustefan-dotcom/MarketLens/pull/3 |

**Open duration:** 20 m 22 s (17:52:06Z → 18:12:28Z). CI finished at 17:54:21Z, so the merge happened **18 m 07 s after CI completed** — the merge did not race the checks.

### 1.1 Merge method: a true merge commit

`git cat-file commit c3116dd` shows **two parents**, so this was a merge commit, not a squash or rebase:

```
tree   853820eefe127e6174ac3ffe8e96a1bdd24b71bf
parent 1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082   <- previous main tip
parent f224abc5689ae8b99680c19d16064ca80726d767   <- the retention-repair commit
author    mihneapetrustefan-dotcom <mihneapetru.stefan@gmail.com>  1793556748 +0200
committer GitHub <noreply@github.com>                              1793556748 +0200
gpgsig -----BEGIN PGP SIGNATURE-----   (present, GitHub web-merge signature)

Merge pull request #3 from mihneapetrustefan-dotcom/fix-historical-retention

Repair historical research data retention
```

Epoch `1793556748` → **2026-11-01T18:12:28+00:00**, matching `merged_at` exactly.

### 1.2 The merge changed no content

The merge was a trivial two-parent merge because `f224abc`'s only parent *was* the then-current main tip:

```
f224abc tree: 853820eefe127e6174ac3ffe8e96a1bdd24b71bf
c3116dd tree: 853820eefe127e6174ac3ffe8e96a1bdd24b71bf
$ git diff --stat f224abc c3116dd
(empty)
```

**The trees are identical.** No conflict resolution, no merge-time edit, nothing silently dropped or added. Whatever CI validated on `f224abc` is byte-for-byte what landed in `main`.

---

## 2. IS `f224abc...` CONTAINED IN `origin/main`?

```
$ git merge-base --is-ancestor f224abc5689ae8b99680c19d16064ca80726d767 origin/main
$ echo $?
0
```

**YES — `f224abc5689ae8b99680c19d16064ca80726d767` is contained in `origin/main`**, as the second parent of merge commit `c3116dd`.

Topology (`git log --graph --oneline origin/main`):

```
* 993dc66 (origin/main, origin/HEAD) Actualizare automata 2026-11-01 18:20 UTC
*   c3116dd Merge pull request #3 from mihneapetrustefan-dotcom/fix-historical-retention
|\
| * f224abc Repair historical research data retention
|/
* 1b6e216 Pipeline run 2026-11-01 08:47 UTC
* 7161ef4 Actualizare automata 2026-11-01 00:12 UTC
* bf29e18 Actualizare automata 2026-10-31 20:10 UTC
* d35650f Actualizare automata 2026-10-31 17:37 UTC
*   3ad5913 Merge pull request #2 from .../fix-nullable-evaluation-verdict
|\
| * 8c5ab63 Fix nullable model evaluation persistence
|/
* ab94e06 Pipeline run 2026-10-31 10:55 UTC
*   23e1f1f Merge pull request #1 from .../ibkr-paper-validation-fixes
```

PRs #1, #2 and #3 are all present, in order, each as its own merge commit. None has been reverted, rewritten or dropped.

`f224abc` metadata: author and committer date `2026-11-01T18:13:13+02:00` (= 16:13:13 UTC), subject `Repair historical research data retention`.

The source branch still exists on the remote:

```
$ git ls-remote origin refs/heads/fix-historical-retention
f224abc5689ae8b99680c19d16064ca80726d767	refs/heads/fix-historical-retention
```

---

## 3. CURRENT `origin/main` SHA

```
$ git rev-parse origin/main
993dc663bd60ad33261e7f0b6f19ce5a7f711228
```

**`origin/main` = `993dc663bd60ad33261e7f0b6f19ce5a7f711228`** — one commit *past* the merge.

That commit is an automated bot commit, not a human change:

```
tree      c491a32f14d6017c3709fa9770e3beb0efdb77a2
parent    c3116ddd8704650affe94fef8655dd48c8583433
author    marketlens-bot <actions@github.com> 1793557206 +0000   (2026-11-01T18:20:06Z)
committer marketlens-bot <actions@github.com> 1793557206 +0000

Actualizare automata 2026-11-01 18:20 UTC
```

Its diff is two files only:

```
 data/archives/articles_2026-09.jsonl.gz | Bin 85748 -> 153488 bytes
 docs/index.html                         |   2 +-
 2 files changed, 1 insertion(+), 1 deletion(-)
```

- `data/archives/articles_2026-09.jsonl.gz` grew **85,748 → 153,488 bytes** (+67,740) — the September archive was appended to by `archive_old_articles.py`.
- `docs/index.html` dashboard payload moved on:
  - `generated_at`: `2026-11-01 08:47 UTC` → **`2026-11-01 18:19 UTC`**
  - `db_size_mb`: `296.1` → **`296.6`**
  - `total_companies` `389`, `total_sectors` `12` unchanged
  - `daily_summary`: `null` → **`"Today: 95 BUY and 38 SELL recommendation(s) across 302 tracked entities."`**

This commit is the product of the scheduled daily pipeline described in §8. It touched none of the twelve PR #3 files (§5 proves their blobs are unchanged at `origin/main`).

---

## 4. ALL CHECKS ASSOCIATED WITH PR #3

### 4.1 PR check — pre-merge (`event = pull_request`)

| Field | Value |
|---|---|
| Workflow run ID | **41333655312** |
| Workflow | `Tests` (`.github/workflows/tests.yml`) |
| Event | **`pull_request`** |
| Branch | `fix-historical-retention` |
| Head SHA | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Status / conclusion | `completed` / **`success`** |
| Created → updated | `17:52:11Z` → `17:54:21Z` (2 m 10 s) |
| Run attempt | 1 (no reruns) |
| Triggering actor | `mihneapetrustefan-dotcom` |
| URL | https://github.com/mihneapetrustefan-dotcom/MarketLens/actions/runs/41333655312 |

Job `test` (id `124928806317`), runner `GitHub Actions 1000002856`, `17:52:13Z → 17:54:20Z`:

| # | Step | Status | Conclusion | Duration |
|---|---|---|---|---|
| 1 | Set up job | completed | success | 1 s |
| 2 | Run actions/checkout@v4 | completed | success | 2 s |
| 3 | Run actions/setup-python@v5 | completed | success | 0 s |
| 4 | Install dependencies | completed | success | 8 s |
| 5 | **Run full test suite** | completed | **success** | **1 m 53 s** (17:52:25→17:54:18) |
| 6 | Check company registry for collisions | completed | success | 0 s |
| 11–13 | Post-steps, Complete job | completed | success | 0 s |

### 4.2 Post-merge check — push to `main` (`event = push`)

| Field | Value |
|---|---|
| Workflow run ID | **41335408214** |
| Workflow | `Tests` (`.github/workflows/tests.yml`) |
| Event | **`push`** |
| Branch | `main` |
| Head SHA | **`c3116ddd8704650affe94fef8655dd48c8583433`** (the merge commit) |
| Status / conclusion | `completed` / **`success`** |
| Created → updated | `18:12:31Z` → `18:16:02Z` (3 m 31 s) |
| Run attempt | 1 |
| URL | https://github.com/mihneapetrustefan-dotcom/MarketLens/actions/runs/41335408214 |

Job `test` (id `124934068400`), runner `GitHub Actions 1000002857`, `18:12:33Z → 18:16:01Z`:

| # | Step | Status | Conclusion | Duration |
|---|---|---|---|---|
| 1 | Set up job | completed | success | 0 s |
| 2 | Run actions/checkout@v4 | completed | success | 3 s |
| 3 | Run actions/setup-python@v5 | completed | success | 0 s |
| 4 | Install dependencies | completed | success | 12 s |
| 5 | **Run full test suite** | completed | **success** | **3 m 10 s** (18:12:49→18:15:59) |
| 6 | Check company registry for collisions | completed | success | 0 s |
| 11–13 | Post-steps, Complete job | completed | success | 1 s |

**On the duration difference (1 m 53 s vs 3 m 10 s):** the two runs executed an identical tree (§1.2 — the trees are the same object, `853820ee`), identical `tests.yml` (§4.5), and identical commands. The 77-second spread is runner-to-runner variance (different runners, `…2856` vs `…2857`), not a different or shorter test selection. It is noted here because a *faster* passing run is exactly the shape a silently-truncated suite would take; the tree-identity proof above is what rules that out, not the green tick.

### 4.3 Other post-merge checks on `c3116dd`

`GET /commits/c3116dd…/check-runs` → `total_count: 5`.

| Check | Run ID | Started → completed | Conclusion |
|---|---|---|---|
| `test` | 41335408214 | 18:12:33 → 18:16:01 | success |
| `build` (pages) | 41335407801 | 18:12:34 → 18:12:59 | success |
| `deploy` (pages) | 41335407801 | 18:13:02 → 18:13:11 | success |
| `report-build-status` (pages) | 41335407801 | 18:13:02 → 18:13:06 | success |
| **`run-pipeline`** | **41335823326** | **18:17:14 → 18:20:11** | **success** |

`run-pipeline` is the scheduled production pipeline — see §8. It is attached to `c3116dd` because that was the main tip when its cron fired; it is **not** a PR #3 check and was not caused by the merge.

Checks on the current tip `993dc66` (`total_count: 3`) are the Pages trio only: `build` 18:20:17→18:20:38, `deploy` 18:20:42→18:20:50, `report-build-status` 18:20:41→18:20:45, all `success` (run 41336084262, `event=dynamic`, actor `github-pages[bot]`).

### 4.4 Annotations — inspected, not assumed

| Check run | Count | Content |
|---|---|---|
| `test` on `f224abc` (124928806317) | 2 | `warning`: Node.js 20 deprecated — `actions/checkout@v4`, `actions/setup-python@v5` forced onto Node 24. `notice`: `ubuntu-latest` migrating to Ubuntu 26 from 2026-10-19. |
| `test` on `c3116dd` (124934068400) | 2 | identical pair |
| `run-pipeline` on `c3116dd` (124935306661) | 2 | identical pair |

**Zero `failure`-level annotations. Zero test-related annotations.** Both are platform deprecation notices about the runner image and action Node runtime — unrelated to this change, and present on unrelated runs too.

### 4.5 Why the `success` is mechanically trustworthy

`.github/workflows/tests.yml` at `origin/main` (blob `f19d1666083325e484d0bac56caa4f6cf186cd4e`):

```
$ git cat-file blob f19d1666 | grep -n "continue-on-error"
(no output, rc=1)
```

**`tests.yml` contains no `continue-on-error` anywhere.** The test step is:

```yaml
      - name: Run full test suite
        run: PYTHONPATH=src python -m unittest discover -s tests -t . -v
      - name: Check company registry for collisions
        run: PYTHONPATH=src python src/check_registry_collisions.py
```

`unittest discover` exits non-zero on any failure or error, and with no `continue-on-error` the job conclusion cannot be rewritten. A `success` conclusion here therefore *does* prove the underlying command returned 0. This is the opposite of `pipeline.yml`, which carries **17** `continue-on-error` occurrences and whose green steps prove nothing on their own.

The workflow itself was not modified by this PR — the blob is the same object before and after:

```
$ git ls-tree 1b6e216   -- .github/workflows/tests.yml
100644 blob f19d1666083325e484d0bac56caa4f6cf186cd4e	.github/workflows/tests.yml
$ git ls-tree origin/main -- .github/workflows/tests.yml
100644 blob f19d1666083325e484d0bac56caa4f6cf186cd4e	.github/workflows/tests.yml
$ git diff --name-only 1b6e216 origin/main -- .github/
(empty)
```

Triggers are `push: branches: [main]` and `pull_request` — which is why the PR run and the post-merge push run both exist, and why no run existed on the branch before the PR was opened.

### 4.6 What CI VERIFIED does *not* cover

```
$ curl -s -o /dev/null -w "%{http_code}" .../actions/runs/41333655312/logs   -> 403
$ curl -s -o /dev/null -w "%{http_code}" .../actions/jobs/124934068400/logs  -> 403
```

Log download requires the `actions:read` scope; no `gh` CLI and no token are available in this environment (unchanged from the three earlier investigations). **Therefore no test count, no "N tests passed" line, and no suite timing breakdown from CI appears in this report.** What is proven is the exit status of `python -m unittest discover` on both SHAs, by the mechanism in §4.5.

A static count of the merged tree is offered for scale only, explicitly **not** a CI figure:

| Measure | Value |
|---|---|
| Test files under `tests/` at `origin/main` | 230 |
| `def test_` method definitions (static grep) | 5,616 |
| …of which in `tests/data_access/test_article_archive.py` | 36 |
| …in `tests/scripts/test_compute_features_archive.py` | 21 |
| …in `tests/scripts/test_event_retention.py` | **51** |
| New test methods from PR #3 | **108** |

These figures were computed twice by independent routes — `grep` over the working tree, and `git cat-file` over each `origin/main` blob — and agreed exactly (230 files, 5,616 methods, 36 / 21 / 51). Discovery prerequisites are in place: `tests/data_access/__init__.py` and `tests/scripts/__init__.py` both exist at `origin/main`, so `unittest discover` reaches all three new files.

The static total does not reconcile exactly with the 5,542 runtime tests recorded pre-merge in earlier reports (5,542 + 108 = 5,650 ≠ 5,616); static and runtime counts legitimately differ through skips, inheritance and decorated/generated cases. No claim is made from the static number beyond order of magnitude.

### 4.7 One API artefact worth not misreading

```
$ GET /commits/f224abc…/status
state=pending  total_count=0
```

**This is not a pending check.** The legacy *commit status* API returns `pending` when a commit has **zero** statuses, and this repository publishes only *check runs*, never commit statuses. The authoritative result is §4.1: `GET /commits/f224abc…/check-runs` → `total_count: 1`, `test` = `completed` / `success`.

`GET /branches/main/protection` → **HTTP 401** (requires authentication). **Whether `main` has branch protection or required checks could not be determined.** The merge proceeded with 0 reviews, which is consistent with either no protection or an owner bypass; this verification cannot distinguish them.

---

## 5. THE 12 EXPECTED FILES IN `main`

All twelve are present at the current tip `993dc66`, and every blob is **identical** to the blob in the verified commit `f224abc` — so nothing was altered between CI, merge and the subsequent bot commit.

| File | Blob (10) | Bytes | sha256 (16) | vs `f224abc` |
|---|---|---|---|---|
| `docs/HISTORICAL_DATA_RETENTION_REPAIR_REPORT_2026_11_01.md` | `57c601a22f` | 35,879 | `3457829535036a7a` | **SAME** |
| `docs/HISTORICAL_DATA_RETENTION_REVIEW_2026_11_01.md` | `9580d25ec2` | 23,477 | `338f5f0c7054cfd7` | **SAME** |
| `docs/HISTORICAL_RETENTION_CORRECTIVE_PATCH_REPORT_2026_11_01.md` | `04c9a4bb6c` | 24,525 | `5ba388af566d333f` | **SAME** |
| `docs/MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md` | `09ea5cbd7b` | 39,412 | `fd0ad8c6a29ff7ae` | **SAME** |
| `scripts/compute_features.py` | `55bcd4dc16` | 20,398 | `4f4ad6290ad7d9f6` | **SAME** |
| `scripts/fuse_events.py` | `44d142a737` | 15,890 | `7b8c3d7e712560e9` | **SAME** |
| `scripts/populate_events.py` | `d8e03574cd` | 13,789 | `854d0bb76fe415e1` | **SAME** |
| `src/data_access/article_archive.py` | `dac4bd1037` | 12,734 | `f35ae95569252900` | **SAME** |
| `src/events/retention.py` | `5a350d8743` | 20,723 | `d651935610184ac9` | **SAME** |
| `tests/data_access/test_article_archive.py` | `7c2346f2c8` | 17,094 | `f465705f6663ef6f` | **SAME** |
| `tests/scripts/test_compute_features_archive.py` | `658dbb58b3` | 19,200 | `9a4c91cbd385b76b` | **SAME** |
| `tests/scripts/test_event_retention.py` | `28f6856d90` | 42,831 | `85b625412e1bc6b1` | **SAME** |

**12 / 12 present. 0 missing. 0 modified.**

The merge introduced exactly these twelve paths and nothing else:

```
$ git diff --name-status 1b6e216 c3116dd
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
12 files changed, 4979 insertions(+), 37 deletions(-)
```

8 added, 3 modified, 0 deleted, 0 renamed. `+4979 / −37` matches the PR API exactly. No workflow file, no schema file, no D20 path, no migration.

---

## 6. PR #1 AND PR #2 CHANGES STILL INTACT

### 6.1 PR #2 — "Fix nullable model evaluation persistence"

| Field | Value |
|---|---|
| State | `closed`, `merged = True`, `merged_at` `2026-10-31T15:37:04Z` |
| Merge commit | `3ad5913be3b4b9b3ea15e527c533613ef1e71145` |
| Head | `8c5ab63f6ed61eec4f93e19d56a0c62396143c94` |
| Files | 4 (+767 / −22) |

Drift check across every file PR #2 touched:

```
$ git diff --name-status 3ad5913 origin/main -- \
    scripts/train_models.py src/data_access/model_schema.py \
    tests/data_access/test_model_evaluations_nullability.py \
    tests/scripts/test_train_models.py
(empty)
```

**Zero drift. All four files are byte-identical at `origin/main` to the state PR #2 merged.**

The substantive markers are still in place. `src/data_access/model_schema.py` (blob `fb872229b5`):

```
63: #: `beats_all_baselines` is deliberately NULLABLE and carries no
64: #: default. `ModelEvaluation.beats_all_baselines` is `Optional[bool]`
...
80:         beats_all_baselines  INTEGER,            <- nullable, no NOT NULL, no DEFAULT
```

Every neighbouring column still carries its constraint (`trained_model_id TEXT NOT NULL`, `sample_size INTEGER NOT NULL DEFAULT 0`, `small_sample INTEGER NOT NULL DEFAULT 0`, `metrics_json TEXT NOT NULL DEFAULT '{}'`), so the nullability is specific to the intended column and was not achieved by weakening the table.

`scripts/train_models.py` (blob `2570b8c30d`) retains the three-state write:

```
242:        # Three states, not two. `beats_all_baselines` is
248:            None if evaluation.beats_all_baselines is None
249:            else int(evaluation.beats_all_baselines),
```

### 6.2 PR #1 — "IBKR paper validation fixes"

| Field | Value |
|---|---|
| State | `closed`, `merged = True`, `merged_at` `2026-10-31T10:21:50Z` |
| Merge commit | `23e1f1f97ae8df6c4cdcf9221751506d351ce78e` |
| Head | `3eb8436124237005f4c4d0d3d74df52291246e46` |
| Base (merge-base) | `a616ed6ba0617152eaf63f2ba3ecd762d22b9051` |
| Files | 259 (+105,537 / −176) |

The API-equivalent file set was reconstructed and all 259 paths checked for drift:

```
$ git diff --name-only a616ed6...3eb8436 | wc -l
259
$ git diff --name-status 23e1f1f origin/main -- <all 259 paths>
M	scripts/train_models.py
```

**258 of 259 files are byte-identical at `origin/main`.** The single drift is `scripts/train_models.py`, and it is attributable in full:

```
$ git diff 23e1f1f 3ad5913    -- scripts/train_models.py | sha256sum
bef9949c875c0b44bf1e7d73f246eaff63bf3be1f1ca888bbdcef413e2e97cac
$ git diff 23e1f1f origin/main -- scripts/train_models.py | sha256sum
bef9949c875c0b44bf1e7d73f246eaff63bf3be1f1ca888bbdcef413e2e97cac
```

The two diffs hash identically, so **the only change to any PR #1 file since PR #1 merged is exactly PR #2's deliberate fix** — nothing from PR #3, and nothing unexplained. PR #3 did not touch `scripts/train_models.py` at all (§5).

**Both earlier PRs are intact.**

---

## 7. D20 UNCHANGED

All five tracked D20 paths at `origin/main`:

```
docs/D20_PROTECTED_TEST_RUNBOOK.md
research/protected_tests/ledger.jsonl
scripts/check_d20_readiness.py
scripts/validate_d20_reversal.py
tests/scripts/test_validate_d20_reversal.py
```

Blob identity across the three relevant revisions — PR #1's merge, the pre-PR-#3 main tip, and the current tip:

| Path | `23e1f1f` | `1b6e216` | `origin/main` | Bytes |
|---|---|---|---|---|
| `research/protected_tests/ledger.jsonl` | `e3df18e55788` | `e3df18e55788` | **`e3df18e55788`** | 632 |
| `docs/D20_PROTECTED_TEST_RUNBOOK.md` | `1f94f93db3f3` | `1f94f93db3f3` | **`1f94f93db3f3`** | 3,981 |
| `scripts/check_d20_readiness.py` | `60b77bb83308` | `60b77bb83308` | **`60b77bb83308`** | 6,531 |
| `scripts/validate_d20_reversal.py` | `c53e292241e4` | `c53e292241e4` | **`c53e292241e4`** | 14,246 |

**Identical blob objects throughout. D20 is unchanged — and has been unchanged since PR #1.** No D20 path appears in the merge diff of §5.

Working-tree ledger:

```
-rw-r--r-- 1 GeorgetaS 197121 633 Sep 14 12:08 research/protected_tests/ledger.jsonl
sha256 9c6c553ad943f79a8f2469818506d286b06eea501e9fdaf9ec2b63214fb732ce
```

633 bytes on disk vs 632 in git is the expected single-byte CRLF difference under `core.autocrlf=true` (one line, LF in the blob). The mtime is **2026-09-14 12:08** — the file has not been written since registration, seven weeks ago.

Content, unchanged and still a single registered entry:

```json
{"entry_hash": "e54943b4d3eabf2f4dac9b40ea6f9cd250b44aca3ebb23f264b991ea3fea3c64",
 "hypothesis": "D20 REVERSAL: market.return_60d NEGATIVE vs (d20 - d5) abnormal, cross-sectional",
 "max_quality_exclusion_share": 0.05, "method_version": "anchor-v2",
 "preregistration_commit": "754a7bd", "previous_hash": "",
 "protected_window": ["2026-08-15T01:23:31", "2026-08-27T17:09:32"],
 "recorded_at": "2026-09-14T09:08:34.734137+00:00",
 "spec_fingerprint": "2d4d4bb1534b3e238a26ee51",
 "state": "REGISTERED", "test_id": "exp-d20-reversal-anchor-v2-protected"}
```

`state` is still **`REGISTERED`** — the protected test has not been consumed, unsealed or reversed.

---

## 8. NO PRODUCTION PIPELINE TRIGGERED BY THIS VERIFICATION

### 8.1 What this verification actually did

Every operation was a local read or an unauthenticated `GET`:

- `git fetch origin --prune` — updates local remote-tracking refs only; reads the remote, writes nothing to it and nothing in the working tree
- local `git` reads: `rev-parse`, `log`, `cat-file`, `ls-tree`, `diff`, `merge-base --is-ancestor`, `ls-remote`, `status`, `reflog`
- unauthenticated `curl` **GET** requests to `api.github.com` (pulls, commits, check-runs, annotations, runs, jobs; two `logs` requests that returned 403)
- `grep` / `sha256sum` over tracked files

No `POST`, no `workflow_dispatch`, no `gh run`, no script execution, no database or backup access.

### 8.2 Proof that nothing was dispatched

```
$ GET /actions/runs?event=workflow_dispatch
total workflow_dispatch runs ever: 104
most recent: 41290... no — 41194640420  "Research Pipeline (all stages, automatic)"
             sha 23e1f1f97a  created 2026-10-31T10:54:27Z  actor mihneapetrustefan-dotcom
```

**The most recent manual dispatch anywhere in the repository is 2026-10-31T10:54:27Z — yesterday, during the PR #1 era.** Nothing has been dispatched today, by me or anyone.

### 8.3 Full disclosure: a scheduled production pipeline DID run post-merge

Every workflow run created after 17:00Z today:

| Run ID | Workflow | Path | Event | SHA | Result | Created |
|---|---|---|---|---|---|---|
| 41333655312 | Tests | `tests.yml` | `pull_request` | `f224abc568` | success | 17:52:11Z |
| 41335407801 | pages build and deployment | `dynamic/pages/…` | `dynamic` | `c3116ddd87` | success | 18:12:30Z |
| 41335408214 | Tests | `tests.yml` | `push` | `c3116ddd87` | success | 18:12:31Z |
| **41335823326** | **MarketLens Daily Pipeline** | **`daily.yml`** | **`schedule`** | `c3116ddd87` | success | **18:17:11Z** |
| 41336084262 | pages build and deployment | `dynamic/pages/…` | `dynamic` | `993dc663bd` | success | 18:20:09Z |

Run **41335823326** is a production pipeline. It is attributable to cron, not to this verification or to the merge:

- `event = schedule` — GitHub's own classification
- `daily.yml` declares only `schedule` (crons `0 13 * * *`, `30 16 * * *`, `15 21 * * *`) and `workflow_dispatch: {}`. **It has no `push` trigger**, so the merge could not have started it.
- It corresponds to the `30 16 * * *` cron, fired **1 h 47 m late** at 18:17:11Z — consistent with the scheduler drift documented repeatedly for this repository (4 h 49 m – 7 h 27 m on `pipeline.yml`).
- It was created at **18:17:11Z**; this verification's first command ran at **18:22:50Z**. **The pipeline had already finished (18:20:11Z) before this verification issued its first command.**

Its job `run-pipeline` (id `124935306661`), 18:17:14Z → 18:20:11Z, `success`:

| # | Step | Conclusion | Trustworthy? |
|---|---|---|---|
| 1 | Set up job | success | yes |
| 2 | Checkout repository | success | yes |
| 3 | Download database from release | success | yes |
| 4 | Set up Python | success | yes |
| 5 | Install dependencies | success | yes |
| 6 | Run daily pipeline (`python run_daily.py`) | success | **yes** — no `continue-on-error` |
| 7 | Sync canonical news table (TD-02) (`migrate_news_to_canonical.py`) | success | **NO — `continue-on-error: true` at line 118** |
| 8 | Archive old articles (`archive_old_articles.py --keep-days 60`) | success | **yes** |
| 9 | Keep database size under control (`reduce_database_size.py --keep-days 14`) | success | **yes** |
| 10 | Upload updated database to release | success | yes |
| 11 | Commit and push report + archive files | success | yes |
| 21–23 | Post-steps, Complete job | success | yes |

`daily.yml` contains **exactly one** `continue-on-error` (line 118, step 7, documented in the workflow as deliberate because the script is idempotent). Every other step's `success` is therefore genuine, including the archiving step.

Step 8 is the one with consequences for this repair: it moved more articles out of the live table and into `data/archives/articles_2026-09.jsonl.gz` (+67,740 bytes, §3). That is precisely the condition the merged code was written to tolerate — and it happened **before** the merged code has had a chance to read those archives back (§9).

---

## 9. THE REPAIRED CODE HAS NOT YET RUN IN PRODUCTION

This was not on the verification list but it governs the recommended next action, so it is stated with its evidence.

The three repaired scripts are invoked **only** by `pipeline.yml`:

```
$ git cat-file blob <pipeline.yml@origin/main> | grep -nE "populate_events|fuse_events|compute_features|build_research_observations|train_models"
153:        run: python scripts/populate_events.py --apply
158:        run: python scripts/fuse_events.py --apply
186:        run: python scripts/build_research_observations.py --apply
191:        run: python scripts/compute_features.py --apply
197:        run: python scripts/train_models.py --apply
```

`daily.yml` does **not** invoke them. Its pipeline step runs `python run_daily.py`, which drives in-process classes rather than those scripts — the only related reference in `run_daily.py` is an in-process call:

```
260:        "Event Fusion", [], EventFusion().fuse_events, all_articles,
```

`pipeline.yml` schedule (comments preserved — a naive `grep -v '#'` would have dropped both lines):

```yaml
    - cron: '0 2 * * 0'   # duminica — complet, cu preturi
    - cron: '0 2 * * 3'   # miercuri — reimprospatare, fara preturi
```

Today's Sunday research run was **41288953846**, `event=schedule`, SHA `7161ef41eb`, 09:27:37Z → 09:47:37Z, `success` — **before the merge, on the old code.**

**Therefore:**

- the repaired archive-aware retention logic has executed **only** in CI (`unittest`), never against production data;
- the next scheduled opportunity is the **Wednesday cron, `0 2 * * 3` → 2026-11-04 02:00 UTC nominal**, realistically 4–7 hours later given observed drift;
- that run will be the first to encounter the articles archived at 18:19 today, and the first production test of whether the repair preserves them.

`pipeline.yml` was not modified (`git diff --name-only 1b6e216 origin/main -- .github/` is empty; blob `324203be3113590c12935a836164a60e8d7bc7d6`). It still carries **17** `continue-on-error` occurrences, so when it does run, **its green steps will prove nothing on their own** — the ungated final summary step is the only honest signal, exactly as established for run #18.

---

## 10. READ-ONLY COMPLIANCE

| Constraint | Status | Evidence |
|---|---|---|
| Do not modify files | **Honoured** | `staged: 0  modified: 0  untracked: 16` — the 16 untracked files are pre-existing reports from earlier tasks, unchanged |
| Do not commit | **Honoured** | `git reflog -5` head is still `f224abc HEAD@{0}: commit: Repair historical research data retention` — no new entry |
| Do not push | **Honoured** | `## fix-historical-retention...origin/fix-historical-retention`, no divergence; only `fetch` touched the remote |
| Do not merge | **Honoured** | no merge entry in reflog; local HEAD still `f224abc` |
| Do not dispatch workflows | **Honoured** | last `workflow_dispatch` anywhere = 2026-10-31T10:54:27Z (§8.2) |
| Do not access production databases or backups | **Honoured** | no release asset download, no `db-latest` access, no `.sqlite`/`.db` open |
| Do not train models | **Honoured** | no training script invoked |
| Do not touch D20 | **Honoured** | ledger mtime still 2026-09-14 12:08, blob unchanged (§7) |
| Do not overwrite any existing report | **Honoured** | target path did not exist before this write (`ls` → "No such file or directory") |

This report itself is the only file created.

---

## 11. REMAINING RISKS

Ranked by what could actually cost data or produce a wrong research conclusion.

**1. The repair is merged but unexercised in production (highest).** It has passed CI and nothing else. The Wednesday `pipeline.yml` run is the first real test, and its 17 `continue-on-error` directives mean a partial failure there will *display* as green. If the archive reader misbehaves against the real 35-file, 24 MB, duplicate-laden archive set — a shape no fixture fully reproduces — the symptom will be silent under-recovery of features, not a red check.

**2. The mutable canonical ID, still unresolved.** `canonical_id_for(report_ids)` content-addresses a mutable set, so `canonical_events.canonical_event_id`, `research_observations.event_id` and `event_studies.event_id` can be orphaned by a legitimate re-fusion. Documented in `src/events/retention.py` under "UNRESOLVED ARCHITECTURAL RISK: THE CANONICAL ID IS MUTABLE"; deliberately not fixed, and it blocks any event re-derivation.

**3. Already-deleted history is not recovered.** The repair stops future over-deletion. It does not restore the ~700 event reports and ~450 canonical events removed by earlier blanket sweeps. Model-sample counts will not jump on Wednesday for that reason alone.

**4. Archiving continues to outrun the repair.** Today's 18:19 archiving moved more articles out of the live table, and `daily.yml` runs three times a day (13:00, 16:30, 21:15 UTC) against `pipeline.yml`'s twice a week. Between now and Wednesday, roughly six more archiving passes will run before the archive-aware reader gets its first production execution.

**5. Unbounded growth of preserved rows.** `events` and `canonical_events` now retain terminal and out-of-scope rows that were previously swept. The only backstop is the `--max-db-mb 1400` guard; current DB size is 296.6 MB, so there is headroom, but the growth rate under the new policy has never been measured.

**6. Branch protection on `main` is unknown.** `GET /branches/main/protection` returned 401. PR #3 merged with **0 reviews** and this verification cannot tell whether required checks are configured or were bypassed. A future merge could land without CI.

**7. CI logs remain unreadable.** 403 on both log endpoints, for the fourth investigation in a row. Exit statuses are verifiable; test counts, warnings and skip lists are not. Any question of the form "did test X actually run?" is currently unanswerable from CI.

**8. Platform deprecations, dated.** `actions/checkout@v4` and `actions/setup-python@v5` are being forced onto Node 24, and `ubuntu-latest` began migrating to Ubuntu 26 on 2026-10-19. Both are warnings today and could become hard failures without any change on this side.

---

## 12. RECOMMENDED NEXT ACTION

**Verify the Wednesday 2026-11-04 `pipeline.yml` run (`0 2 * * 3`, expect 02:00 UTC nominal and 4–7 h late) by reading its ungated summary step, not its per-step conclusions — and in particular record the row counts that `scripts/populate_events.py` now prints.**

That run is the first production execution of the merged code and the only way to learn whether the repair works on real data. One thing to capture above all others: the retention summary the repaired `populate_events.py` emits — the `keep_archived_source`, `keep_out_of_scan_scope`, `keep_unresolved` and `keep_terminal_history` counts, the `ArticleArchive` statistics, and the up-to-10 UNRESOLVED sample rows. Those numbers answer, in one reading, whether archived evidence is now being recovered instead of deleted, and they are the baseline every later run gets compared against.

Two things that would make that verification trustworthy, both cheap:

- **Obtain `actions:read`** (install and authenticate `gh`, or provision a token) before Wednesday. Without it the summary step's output is unreadable and the verification degrades to exit statuses again.
- **Treat every `pipeline.yml` step conclusion as unproven.** 17 `continue-on-error` directives; only the ungated final summary step, which `exit 1`s on any stage `outcome == failure`, carries information.

No claim is made that any model is qualified. The cluster-insufficiency cause identified on 2026-11-01 is a feature-coverage collapse; this merge removes one of its ongoing causes and recovers none of the data already lost, so the qualification gates remain exactly where they were.

---

## 13. SHA REFERENCE

| Object | SHA |
|---|---|
| **Current `origin/main`** | `993dc663bd60ad33261e7f0b6f19ce5a7f711228` |
| **PR #3 merge commit** | `c3116ddd8704650affe94fef8655dd48c8583433` |
| **Retention-repair commit** | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Pre-merge `main` tip (merge parent 1) | `1b6e2165b8822c890ce6ee0d1f6f9b5958ad3082` |
| Shared tree of `f224abc` and `c3116dd` | `853820eefe127e6174ac3ffe8e96a1bdd24b71bf` |
| Tree of `993dc66` | `c491a32f14d6017c3709fa9770e3beb0efdb77a2` |
| PR #2 merge commit | `3ad5913be3b4b9b3ea15e527c533613ef1e71145` |
| PR #2 head | `8c5ab63f6ed61eec4f93e19d56a0c62396143c94` |
| PR #1 merge commit | `23e1f1f97ae8df6c4cdcf9221751506d351ce78e` |
| PR #1 head | `3eb8436124237005f4c4d0d3d74df52291246e46` |
| PR #1 merge-base | `a616ed6ba0617152eaf63f2ba3ecd762d22b9051` |
| D20 ledger blob (unchanged since PR #1) | `e3df18e55788…` (632 bytes) |
| `tests.yml` blob (unchanged by PR #3) | `f19d1666083325e484d0bac56caa4f6cf186cd4e` |
| `pipeline.yml` blob (unchanged by PR #3) | `324203be3113590c12935a836164a60e8d7bc7d6` |
| `daily.yml` blob | `9cc7e4b46575a4a6971a5fc1c9bfbdec9847ca4d` |

| Workflow run | ID | Event | SHA | Conclusion |
|---|---|---|---|---|
| Tests (PR check) | 41333655312 | `pull_request` | `f224abc568` | success |
| Tests (post-merge) | 41335408214 | `push` | `c3116ddd87` | success |
| Pages (post-merge) | 41335407801 | `dynamic` | `c3116ddd87` | success |
| MarketLens Daily Pipeline | 41335823326 | **`schedule`** | `c3116ddd87` | success |
| Pages (current tip) | 41336084262 | `dynamic` | `993dc663bd` | success |
| Research Pipeline (pre-merge, old code) | 41288953846 | `schedule` | `7161ef41eb` | success |
