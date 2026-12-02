# M07 — Merge of `origin/main` into `quanonic-local-m01-m03` (Phase 2)

| Item | Value |
|---|---|
| Command | `git merge --no-ff --no-commit origin/main` on `quanonic-local-m01-m03` (HEAD `d14de76`) |
| `origin/main` merged | `cc5bbcf150805db86d92dc3bf28958913a6e8377` (fetched once in Phase 1) |
| Merge base | `f224abc5689ae8b99680c19d16064ca80726d767` |
| Result | "Automatic merge went well; stopped before committing as requested" — **0 conflicts**, `MERGE_HEAD` = `cc5bbcf…` |
| Staged by the merge | exactly the 5 paths `main` changed (below); every other tracked path identical to `d14de76` (`git diff --cached --quiet HEAD -- . ':(exclude)<the 5>'` → 0) |
| Abort | not needed (no protected path, no conflict, no owner decision required) |

## 1. Per-path resolution

| Path | Side taken | Rule (§7.2) / reason |
|---|---|---|
| `docs/index.html` | `main` (automatic; this branch never changed it) | generated dashboard page committed by `main`'s daily bot |
| `data/archives/articles_2025-12.jsonl.gz` | `main` (automatic) | production archives; content never opened |
| `data/archives/articles_2026-01.jsonl.gz` | `main` (automatic) | same |
| `data/archives/articles_2026-09.jsonl.gz` | `main` (automatic) | same (85,748 B → 1,865,294 B) |
| `data/archives/articles_2026-10.jsonl.gz` | `main` (automatic, added) | same (new, 117,241 B) |
| every other path | this branch (automatic; `main` never changed it since `f224abc`) | M02–M06 work kept as committed |

No path needed a manual edit. Git wrote the four archive files into the working tree mechanically; M07 never opened,
searched or printed them.

## 2. Workflows

* **`main` changed no workflow** since `f224abc` (`.github/` byte-identical between `f224abc` and `cc5bbcf`), so there
  is no `main` change to port and none was dropped. This branch's hardened workflows (gating, A1 database path, ledger
  download and publish, timeouts, permissions, pinned SHAs, alerts, report-only steps) are kept unchanged.
* **Triggers, schedules, concurrency (§3.12):** for the 26 workflows that exist on `main`, the `on:` events,
  `schedule:` crons, branch filters and every `concurrency:` group of the merged tree equal `origin/main`'s (text
  comparison, comments removed). One reasoned difference, inside a trigger's **input definition**, not the trigger:
  `migrate_db_to_release.yml` — on both sides `workflow_dispatch` only, no schedule, no `concurrency:` key on either side; this
  branch (retired in commits `3ef3be8`/`50e0517`) says in the input description that the workflow is retired and writes nothing and makes
  the input optional, where `main` still asks for `MIGRATE` as for a destructive one-time action. Restoring `main`'s
  input text would describe an action the workflow no longer performs, so the branch's text is kept. **Reviewer and
  owner: please confirm this reading** (if the owner wants byte-equal `on:` blocks, the two input lines can be restored
  without any functional effect).
* The 2 workflows that exist only on this branch (`bootstrap_db_publication.yml`, `version_comparison.yml`) keep their
  own triggers (dispatch only).
* **Pinning:** every `uses:` in the merged tree is pinned to a 40-hex SHA (unchanged from M05 P7); `main` added no job,
  step or action, so nothing new needed pinning.

## 3. Code, guards and the review of `main`'s code changes

`main` changed **no file under `src/`, `scripts/` or `tests/`** since `f224abc`. Consequently:

| Guard (M02–M06) | State after the merge |
|---|---|
| protected-path guard (`src/safety/protected_paths.py`, stage `--db` handling) | unchanged (`d14de76`) |
| append-only / history-preserving writers (M03), TD-35 staging and ledger publication | unchanged |
| fail-closed database access, A1 path, gating (QB-001) | unchanged |
| execution authority and trading gates | unchanged |
| protected-content exclusion rule v2 | unchanged |
| `feature-policy-v2` (M06 A) | unchanged |

Review of `main`'s code changes for history-destroying writes and protected content: **nothing to review — no code
change exists in the range**. No `main` change was ported into a guarded design and none was deferred.

## 4. Documentation and the register

`main` changed no documentation besides the generated `docs/index.html`. `docs/TECHNICAL_DEBT_REGISTER.md` is
identical to this branch's HEAD after the merge (`main` did not change it, so nothing of either side can be lost);
M07's own entry is appended later, in commit B. No M01–M06 deliverable is touched by the merge.

## 5. Protected paths

None in the range and none in the merge (names checked against §3.1). No abort condition (§7.4) occurred.

## 6. Verification before commit A

| Check | Result |
|---|---|
| Pre-commit-A checks (`pre_commit_a.py`, stdlib, outside the repository) | **11/11 PASS**: merge of `cc5bbcf` in progress; staged = the 5 `main` paths, equal to `origin/main`; all else = HEAD; no unmerged path; no code/workflow/config path changed (so every M02–M06 static property verified on `d14de76` by M06's 29/29 still holds for the merged tree); no protected path; archive names only `articles_YYYY-MM.jsonl.gz`; every `uses:` pinned; secret/account scan of the merged diff 0/0; register and M01–M06 deliverables untouched |
| Trigger equality vs `origin/main` | 25/26 equal; the 26th as in §2 |
| Full regression on the merged tree | see `REGRESSION_REPORT.md` §3 (run `merged`) |

Commit A: see `COMMIT_RECORD.md`.
