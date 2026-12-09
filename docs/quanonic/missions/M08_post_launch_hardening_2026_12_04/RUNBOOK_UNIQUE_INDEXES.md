# Runbook — unique indexes on the published database (release step 10)

**Who runs it:** the owner, by hand. No workflow runs it (tested: `test_no_workflow_applies_the_migration`).
**When:** after M08 is merged into `main`, after a few scheduled runs have succeeded on the new protocol (owner
decision O-M06-4), on a day when you can watch the next pipeline run.
**What it does:** adds two UNIQUE indexes to the shared database, so the same signal or the same current prediction
can never be stored twice: `uq_signals_identity_hash` on `signals(signal_identity_hash)` and
`uq_predictions_current_model_observation` on `predictions(trained_model_id, observation_id) WHERE superseded_at IS NULL`
(it also adds the empty marker columns `superseded_by` / `superseded_at` if they are missing). It **never deletes or
changes a row**. If any duplicate exists, it creates **nothing** and tells you.
**Design:** the M06 step-10 procedure of `docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` (download the verified copy →
read-only plan → apply → publish as a new digest), with the M08 guards: the apply needs a confirmation word, the
file's SHA-256 and a verified backup, and runs in one all-or-nothing transaction.
**Rehearsed:** on synthetic databases only (`tests/safety/test_m08_unique_index_tooling.py`: clean data, duplicates,
re-run, interrupted apply, rollback; M06 also rehearsed it on a real copy: `ready` → `created` → idempotent).

**M09 update (2026-12-08, encrypted publication `db-publication-v2`, owner decision D3).** From the first encrypted
publish on, the published asset is `marketlens-<sha>.db.enc`, and the download and publish commands need the local key
file `_secrets\db_encryption.key` (see `RUNBOOK_DB_ENCRYPTION_KEY.md` in the M09 mission folder). The steps below pass
`--key-file` every time, so they work whether the latest asset is v1 (`.db`, plaintext) or v2 (`.db.enc`). `<sha>` is
always the SHA-256 of the **decrypted** database, which is the file you work on.

Replace `<owner>` below with your GitHub user name (the `<owner>` in `github.com/<owner>/MarketLens`). Everything is
typed in **PowerShell**. Expected duration: 20–30 minutes.

## 0. Before you start

1. `gh` must be installed and signed in (see `CHECKPOINT.md`, blocker B-1):

   ```powershell
   gh auth status
   ```

   Expected: `Logged in to github.com account <owner>`.
2. **Pause the schedules** so no workflow publishes while you work: GitHub → *Actions* → **MarketLens Daily
   Pipeline** → **⋯** (top right) → **Disable workflow**. Two workflows carry that name: use the one whose file, shown
   under the title, is `.github/workflows/daily.yml` (the other is `archive_articles.yml`). Then the same for
   **Research Pipeline (all stages, automatic)** (`pipeline.yml`). If a run of either is in progress, wait until it has
   finished first.
3. Get the merged code:

   ```powershell
   cd "$env:USERPROFILE\Documents\marketlens\claude code"
   git fetch origin
   git status
   ```

   Expected: `nothing added to commit` (the untracked `docs/QUANT_MODELS_V4_*` files and `docs/recovery/` are normal).
   If `git status` lists modified files, **stop** and ask (do not discard anything). Then:

   ```powershell
   git switch main
   git pull --ff-only origin main
   ```
4. **The encryption key file** (M09). Check it by metadata only; never open it, print it or paste it anywhere:

   ```powershell
   $key = "$env:USERPROFILE\Documents\marketlens\_secrets\db_encryption.key"
   (Test-Path $key) -and ((Get-Item $key).Length -gt 0)
   ```

   Expected: `True`. If `False`, stop and follow `RUNBOOK_DB_ENCRYPTION_KEY.md` first (the file must hold the same key
   as the GitHub secret `DB_ENCRYPTION_KEY`).
5. The project's packages in the virtual environment (M09 adds `cryptography`):

   ```powershell
   & "$env:USERPROFILE\Documents\marketlens\claude code\.venv\Scripts\python.exe" -m pip install -r requirements.txt -c constraints.txt
   ```

   Expected: it ends without an error.

## 1. Make a work folder outside the repository

```powershell
$repo = "<owner>/MarketLens"
$w = "$env:USERPROFILE\Documents\marketlens\_index_migration\$(Get-Date -Format yyyyMMddTHHmmss)"
New-Item -ItemType Directory -Force $w | Out-Null
$py = "$env:USERPROFILE\Documents\marketlens\claude code\.venv\Scripts\python.exe"
$key = "$env:USERPROFILE\Documents\marketlens\_secrets\db_encryption.key"
```

(The tool refuses any database inside the repository folder, and every protected path.)

## 2. Download the verified published copy

```powershell
& $py scripts\db_publication.py download --repo $repo --db "$w\published_copy.db" --state "$w\state.json" --key-file $key
```

Expected: `DOWNLOADED verified marketlens-<sha>.db (sha256 <sha>) at ledger <commit>` when the latest asset is v1, or
`DOWNLOADED verified marketlens-<sha>.db.enc (sha256 <sha>) at ledger <commit>` when it is v2 (checked, decrypted and
checked again). Write down `<sha>`. Stop if it prints `REFUSED`. `REFUSED (wrong_key)` or `REFUSED (key_id_mismatch)`
means the key file is not the key the database was published with.

## 3. Make the backup and check both files

```powershell
Copy-Item "$w\published_copy.db" "$w\backup_before_indexes.db"
Get-FileHash -Algorithm SHA256 "$w\published_copy.db", "$w\backup_before_indexes.db" | Format-Table Hash, Path -AutoSize
```

Expected: the two hashes are identical and equal (ignoring upper/lower case) to the `<sha>` of step 2. Stop if not.

## 4. Read-only check

```powershell
& $py scripts\migrate_unique_indexes.py --db "$w\published_copy.db" --check
```

Expected (exit 0):

```
uq_signals_identity_hash                      signals      ready
    key: (signal_identity_hash)
uq_predictions_current_model_observation      predictions  ready
    key: (trained_model_id, observation_id  WHERE superseded_at IS NULL)
SHA-256 of --db: <sha>
READ-ONLY: nothing was written. Use --apply (guarded) to create the indexes that are ready.
```

- `exists` instead of `ready`: the index is already there; nothing to do for it.
- **`duplicates (N duplicate group(s), M row(s))` → STOP.** Copy only the counts (not the keys) into a message for the
  architect. Nothing must be deleted to "make it pass"; that is an owner decision with its own plan.

## 5. Apply (guarded, all-or-nothing)

```powershell
$sha = (Get-FileHash -Algorithm SHA256 "$w\published_copy.db").Hash.ToLower()
& $py scripts\migrate_unique_indexes.py --db "$w\published_copy.db" --apply --confirm CREATE-UNIQUE-INDEXES --expected-sha256 $sha --backup "$w\backup_before_indexes.db"
$LASTEXITCODE
```

Expected: two `created` lines, `SHA-256 of --db after the change: <new sha>`, and `0`.

| Exit | Meaning | What to do |
|---|---|---|
| 0 | created (or already there) | continue |
| 2 | a guard refused (the message says which: confirmation word, SHA-256, backup, protected or in-repository path, `-wal` file) | nothing was written; fix what the message says and repeat step 5 |
| 3 | duplicates: **nothing** was created or changed | STOP (as in step 4) |
| 1 | unexpected error: everything was rolled back | STOP; send the message (no data in it) to the architect |

Confirm:

```powershell
& $py scripts\migrate_unique_indexes.py --db "$w\published_copy.db" --check
```

Expected: both lines say `exists`.

## 6. Publish the indexed copy as a new digest

```powershell
& $py scripts\db_publication.py publish --repo $repo --db "$w\published_copy.db" --state "$w\state.json" --workflow owner-index-migration --workflow-run 1 --key-file $key
```

Expected: `PUBLISHED marketlens-<new sha>.db.enc parent <sha> at ledger <commit>` (M09: every publish is encrypted;
nothing is ever uploaded in plaintext).

- Exit **4** (`NOT PUBLISHED - COMPARE-AND-SWAP REJECTED`): a workflow published in between. Nothing was published.
  Start again from step 1 with a new folder.
- Exit **3** (`REFUSED`): stop and ask. `REFUSED (key_missing)` or `REFUSED (key_invalid)`: the key file is missing
  or malformed, and nothing was uploaded.

## 7. Finish

1. Re-enable the two schedules (*Actions* → the same two workflows → **Enable workflow**).
2. Run or wait for the next pipeline run and check, in its log, that the download step prints `DOWNLOADED verified
   marketlens-<new sha>.db.enc` and that stages 8–10 finish as before (the writers work with the indexes: TESTED on
   synthetic data, `test_m06_unique_indexes.py`).
3. Keep the work folder (it holds the backup) until that run is green; then you may delete it.

## Rollback

**Before step 6 (nothing published):** nothing to undo on GitHub. Delete the work folder, re-enable the schedules.

**After step 6:** the ledger never republishes an older digest (owner decision O-M06-3), so the rollback is a *new*
digest without the indexes:

```powershell
$w = "$env:USERPROFILE\Documents\marketlens\_index_rollback\$(Get-Date -Format yyyyMMddTHHmmss)"
New-Item -ItemType Directory -Force $w | Out-Null
& $py scripts\db_publication.py download --repo $repo --db "$w\published_copy.db" --state "$w\state.json" --key-file $key
Copy-Item "$w\published_copy.db" "$w\backup_before_rollback.db"
$sha = (Get-FileHash -Algorithm SHA256 "$w\published_copy.db").Hash.ToLower()
& $py scripts\migrate_unique_indexes.py --db "$w\published_copy.db" --rollback --confirm DROP-UNIQUE-INDEXES --expected-sha256 $sha --backup "$w\backup_before_rollback.db"
& $py scripts\db_publication.py publish --repo $repo --db "$w\published_copy.db" --state "$w\state.json" --workflow owner-index-rollback --workflow-run 1 --key-file $key
```

Expected: two `dropped` lines, then `PUBLISHED marketlens-<sha>.db.enc parent <sha>`. The marker columns stay (harmless;
the writers work with and without the indexes). Pause the schedules before and re-enable them after, as above.
