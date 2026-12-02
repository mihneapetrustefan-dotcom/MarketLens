# M05 — Commit record

**Authorised by the brief (owner decision 13, §11.5):** one third LOCAL commit on the current branch
`quanonic-local-m01-m03`, never pushed. No branch created or switched; no push, pull, fetch, merge, rebase, reset,
restore, stash, clean, tag, cherry-pick, `--amend`, worktree or config change; `backup-before-redact` and every other
branch untouched.

| Field | Value |
|---|---|
| Branch | `quanonic-local-m01-m03` (no upstream) |
| Expected parent | `50e051799244167a8d252235284aa7da6ef469db` |
| Message (subject) | `Quanonic local preservation: M05 real-data diagnostics, shadow rehearsal and release preparation (not deployed)` |
| Body | states "local only, not pushed, not deployed" |
| Staging | `git --literal-pathspecs add -- <path> …` of the reviewed paths in [`CHANGE_MANIFEST.md`](CHANGE_MANIFEST.md) (never `-A` or `.`) |
| Included as found | M04's `COMMIT_RECORD.md` working-tree modification (M04's post-commit result append) |
| Never staged | the three `docs/QUANT_MODELS_V4_*` files and `docs/recovery/` (protected, untracked), anything under `data/`, `research/`, `.env*`, `.venv/`, any database, `*.jsonl`, logs, anything over 5 MB, anything from `_m05_realdata` |

## Pre-commit checks (run before `git commit`)

1. 11.1–11.4 hold (`STATIC_CHECKS.md`, `REGRESSION_REPORT.md` §5, `00_MISSION_REPORT.md` §4, post-flight in
   `CHECKPOINT.md`).
2. The staged list equals the manifest's files (`git diff --cached --name-only`).
3. No staged path matches `data/`, `research/`, `docs/recovery/`, `QUANT_MODELS_V4`, `.env`, `.venv`, `*.db`,
   `*.sqlite*`, `*.jsonl`, `*.log`, `_m05_realdata`; no staged file is over 5 MB.
4. Secret and account scans on the staged content (`STATIC_CHECKS.md` I1, I2).
5. `git diff --cached --numstat`: no binary entry; deletions only where intended (the 56 replaced `uses:` lines);
   no line-ending churn (every file's changed-line count equals its intended change).

## Result

(appended after the commit)

(appended after the commit, in the working tree only: like M04's record, this file cannot contain its own commit id)

| Field | Value |
|---|---|
| Commit | `d15421eadc6ebf9b93e184c79ee71ff17fdabf3b` |
| Parent | `50e051799244167a8d252235284aa7da6ef469db` (as expected) |
| Branch after the commit | `quanonic-local-m01-m03` at `d15421e` (no upstream; **not pushed**, **not deployed**) |
| Files | 59 changed (+2,312 / −102; the 102 deletions are the 56 replaced `uses:` lines and the replaced code lines of the 8 modified Python files) |
| Pre-commit checks | staged list = planned list = manifest (59 = 59); no protected, database, log, `.env`, `.venv` or `_m05_realdata` path; no file over 5 MB; no binary entry; workflows 2/2 or 3/3 lines each (only `uses:`); every document change +N/−0 (register +40/−0, HEAD blob a byte-identical prefix); static checks ALL PASS except the reviewed exception N4b; secret/account scans clean |
| Post-commit (read-only) | `git status`: only the 3 `docs/QUANT_MODELS_V4_*` and 2 `docs/recovery/` files untracked (never staged); stash 0; other branches unchanged: `backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7 |
| Hooks | none skipped (`--no-verify` not used) |
