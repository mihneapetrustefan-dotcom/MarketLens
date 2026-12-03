# M04 — Commit record

**Authorised by the brief (owner decision, Section 8):** one second LOCAL commit on the current branch
`quanonic-local-m01-m03`, never pushed. No branch was created or switched; no push, pull, fetch, merge, rebase,
reset, restore, stash, clean, tag, cherry-pick or `--amend`; no `git config` change; `backup-before-redact` and
every other branch untouched.

| Field | Value |
|---|---|
| Branch | `quanonic-local-m01-m03` (no upstream) |
| Parent (base HEAD) | `3ef3be88acdf1a4ea6b285e2d9b24bfbe19068f5` |
| Message (subject) | `Quanonic local preservation: M04 models, signals, orchestration and CI (not deployed)` |
| Staging | explicit `git add -- <path> …` of the reviewed paths listed in [`CHANGE_MANIFEST.md`](CHANGE_MANIFEST.md) (never `-A` or `.`) |
| Included as it stands | the M03 `COMMIT_RECORD.md` working-tree modification (it predates M04) |
| Never staged | the three `docs/QUANT_MODELS_V4_*` files and `docs/recovery/` (protected, untracked), anything under `data/` or `research/protected_tests/`, any database file |

## Pre-commit checks (run before `git commit`)

1. The staged list equals the manifest's file list plus this record, the manifest and `postflight_hashes.txt`
   (`git diff --cached --name-only`).
2. No staged path matches `data/`, `research/protected_tests/`, `docs/recovery/`, `QUANT_MODELS_V4`, `*.db`,
   `*.sqlite*`, `*.jsonl`, `*.ledger`.
3. `git diff --cached --numstat`: no binary entry; deletions only where intended (the root README body, the
   rewritten workflow steps).
4. Static checks ALL PASS on the staged content (`STATIC_CHECKS.md`).

## Result

(appended after the commit, in the working tree only — like M03's record, this file cannot contain its own commit
id)

| Field | Value |
|---|---|
| Commit | `50e051799244167a8d252235284aa7da6ef469db` |
| Branch after the commit | `quanonic-local-m01-m03` at `50e0517` (no upstream; **not pushed**) |
| Files | 114 changed (+6,718 / −1,091; includes the manifest, this record as committed, and `postflight_hashes.txt`) |
| Pre-commit checks | staged list = planned list (114 = 114); no protected or pinned path staged; no binary entry; `docs/TECHNICAL_DEBT_REGISTER.md` +64 / −0 with the staged blob's first 268,244 bytes identical to HEAD's blob |
| Left untracked (never staged) | the 3 `docs/QUANT_MODELS_V4_*` files and the 2 `docs/recovery/` files |
| Other branches | unchanged (same tips as pre-flight: `backup-before-redact` 7cd520f, `fix-historical-retention` f224abc, `fix-nullable-evaluation-verdict` 8c5ab63, `fix/daily-pipeline-collision` f05ce23, `ibkr-paper-validation-fixes` 3eb8436, `main` 3a664d7) |
| Hooks | none skipped (`--no-verify` not used) |
