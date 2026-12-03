# Pre-Pipeline Backup of the `db-latest` Database Asset

**Repository** MarketLens · `https://github.com/mihneapetrustefan-dotcom/MarketLens.git`
**Date** 2026-10-31
**Purpose** Create the recoverable copy that
`docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` identified as precaution R1,
before the first post-merge run of `pipeline.yml` (Sunday 2026-11-01,
02:00 UTC).
**Mode** Read-only against GitHub. The only writes were the local backup
file (outside the repository) and this report. No release was created or
modified, no asset was uploaded or overwritten, no workflow was run or
dispatched, no pipeline script was executed, no financial-data provider was
contacted, no credential was read or exposed, and nothing was committed or
pushed.

**Method** Release metadata was read twice — before and after the download
— through unauthenticated GitHub REST requests, and compared field by
field. The asset was fetched to a `.part` file, size-checked, then renamed
atomically. Verification used Python's `sqlite3` with a `mode=ro` URI, and
the file's SHA-256 was taken both before and after the checks to prove
they changed nothing. Facts below are **VERIFIED** when a command in
section 7 produced them, and **ASSUMPTION** otherwise.

---

## 1. Objective and scope

Produce one verified local copy of the current `db-latest/marketlens.db`
release asset, stored outside the Git repository, so that the pipeline's
`--clobber` upload — which runs `if: always()` and has no undo — is no
longer a one-way door.

**In scope:** identifying the release and asset unambiguously, checking
disk space, downloading without touching the original, and verifying the
result (hash, exact size, SQLite `quick_check` and `integrity_check`).

**Out of scope:** anything that writes to GitHub, any pipeline execution,
and any repair, migration, vacuum or schema change to the downloaded file.

**Starting state — VERIFIED.** Repository root
`C:/Users/GeorgetaS/Documents/marketlens/claude code`, remote `origin`
`https://github.com/mihneapetrustefan-dotcom/MarketLens.git`, local branch
`ibkr-paper-validation-fixes` at `3eb8436124237005f4c4d0d3d74df52291246e46`,
`origin/main` at `23e1f1f97ae8df6c4cdcf9221751506d351ce78e`. The working
tree held exactly two untracked files — the two audit reports written
earlier today — and no modified or staged file.

---

## 2. Source release and asset identification — VERIFIED

Read from `GET /repos/mihneapetrustefan-dotcom/MarketLens/releases/tags/db-latest`
(unauthenticated, 4,399 bytes of JSON).

| Release field | Value |
|---|---|
| Release id | `378607152` |
| Tag | `db-latest` |
| Name | MarketLens database (rolling asset) |
| Draft / prerelease | false / false |
| Target commitish | `main` |
| Created / published | 2026-08-28T16:09:12Z / 2026-08-28T16:10:09Z |
| URL | https://github.com/mihneapetrustefan-dotcom/MarketLens/releases/tag/db-latest |
| **Asset count** | **1** |

**Exactly one asset named `marketlens.db` exists** — the identification is
unambiguous, so the audit proceeded.

| Asset field | Value |
|---|---|
| Asset id | `693916554` |
| Name | `marketlens.db` |
| Label | *(empty)* |
| Content type | `application/octet-stream` |
| State | `uploaded` |
| **Advertised size** | **303,603,712 bytes** (289.54 MiB) |
| Created / updated | 2026-10-31T00:50:44Z / **2026-10-31T00:50:53Z** |
| Download count (before) | 0 |
| Download URL | `https://github.com/.../releases/download/db-latest/marketlens.db` |

The asset's `updated_at` of 2026-10-31T00:50:53Z sits one second before the
most recent `marketlens-bot` commit on `main` (`a2281e6`, "Actualizare
automata 2026-10-31 00:50 UTC", 00:50:54Z). **ASSUMPTION:** this copy is
therefore the output of that daily run and no pipeline has written the
asset since. It is consistent with the metadata but was not independently
confirmed.

**Disk space — VERIFIED.** Drive `C:` had 11,592,331,264 bytes free
(10.80 GB) against a 289.54 MiB requirement — roughly 38× headroom, with
no second copy needed because the `.part` file was renamed rather than
duplicated.

---

## 3. Backup destination and filename — VERIFIED

| | |
|---|---|
| Directory | `C:\Users\GeorgetaS\Documents\MarketLensBackups` |
| Final file | `marketlens-db-latest-2026-10-31.db` |
| **Full path** | `C:\Users\GeorgetaS\Documents\MarketLensBackups\marketlens-db-latest-2026-10-31.db` |
| Temporary file | `marketlens-db-latest-2026-10-31.db.part` (removed by the rename) |

The directory did not exist and was created. **The final filename did not
exist beforehand** (`Test-Path` → `False`), so nothing was overwritten; the
rename was guarded by an explicit existence check that would have aborted
rather than replaced an existing backup.

**The backup is outside the Git repository — VERIFIED.** The repository
lives at `…\Documents\marketlens\claude code`; the backup at
`…\Documents\MarketLensBackups` is a sibling of `marketlens`, not a
descendant of the repository, so it cannot be picked up by `git add`.

---

## 4. Original and downloaded file sizes — VERIFIED, exact match

| Measure | Bytes |
|---|---|
| Advertised by the GitHub API | 303,603,712 |
| `.part` file after download | 303,603,712 |
| Final file after rename | 303,603,712 |

`curl` exited `0` with HTTP `200`. The rename ran only after the size
check passed, so no partial file was ever presented as a backup. The
`.part` file no longer exists.

A third, independent consistency check comes from inside the file:
`page_size × page_count = 4096 × 74122 = 303,603,712` — exactly the file
size, so the database occupies the whole file with no truncation and no
trailing bytes.

**File timestamps (local filesystem):** created 2026-10-31T10:42:46Z,
last written 2026-10-31T10:43:15Z.

---

## 5. SHA-256 hash — VERIFIED

```
af34fb88cb1dcf537144795d995a92e16565579621bb3ab39bf8f9eaa8e8e4bb
```

Taken with `Get-FileHash -Algorithm SHA256` **before** the SQLite checks
and again **after** them. Both readings are identical, and size and mtime
(`2026-10-31T10:43:15.300Z`) are byte- and millisecond-identical across the
pair.

**Limitation:** GitHub does not publish a checksum for release assets, so
this hash records *what was received*; it cannot be compared against a
publisher-side digest. Its value is as a future integrity anchor for this
backup file.

---

## 6. SQLite quick-check and integrity-check results — VERIFIED, both `ok`

Opened read-only via the URI
`file:C%3A/Users/GeorgetaS/Documents/MarketLensBackups/marketlens-db-latest-2026-10-31.db?mode=ro`
with Python's `sqlite3` (library version **3.49.1**). No write connection
was ever opened, and no migration, repair, vacuum or schema change was
attempted.

| Check | Result | Duration |
|---|---|---|
| `PRAGMA quick_check` | **`ok`** | 1.4 s |
| `PRAGMA integrity_check` | **`ok`** | 9.8 s |

Both were practical on a 289 MiB file, so both were run rather than only
the quick one.

Structural facts read in the same read-only session:

| Pragma / query | Value |
|---|---|
| `page_size` | 4096 |
| `page_count` | 74122 |
| `journal_mode` | `delete` |
| `schema_version` | 636 |
| `user_version` | 0 |
| `encoding` | UTF-8 |
| Tables in `sqlite_master` | **72** |
| Indexes in `sqlite_master` | **166** |

**Verification did not modify the backup — VERIFIED three ways.** Size
identical before and after (303,603,712 / 303,603,712); mtime identical to
the microsecond (`1793443395.3002088` both times); and **no side files were
created** — no `-wal`, `-shm` or `-journal` companion exists next to the
backup, and the directory contains exactly one file. The SHA-256 in
section 5 is the fourth, independent confirmation.

---

## 7. Commands and tools used

Tools: `git` (read-only queries), `curl` 8.x, Windows PowerShell
(`Get-PSDrive`, `Test-Path`, `New-Item`, `Get-Item`, `Get-FileHash`,
`[System.IO.File]::Move`), and Python 3 with the standard-library
`sqlite3`. **GitHub CLI was not used** — it is not installed on this
machine, as established earlier in this session.

```
# 1. identity and state
git rev-parse --show-toplevel ; git remote get-url origin
git branch --show-current ; git rev-parse HEAD ; git rev-parse origin/main
git status --porcelain

# 2. release metadata, before the download (unauthenticated, no credentials)
curl -sS -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/mihneapetrustefan-dotcom/MarketLens/releases/tags/db-latest \
  -o release.json

# 3. preflight
Get-PSDrive -Name C                       # 11,592,331,264 bytes free
Test-Path <dir> ; Test-Path <final file>  # False ; False
New-Item -ItemType Directory <dir>

# 4. download to a temporary file
curl -sS -L --fail-with-body -w '%{http_code}' \
  -o '<dir>/marketlens-db-latest-2026-10-31.db.part' \
  https://github.com/mihneapetrustefan-dotcom/MarketLens/releases/download/db-latest/marketlens.db
#   -> curl exit 0, http_code 200, 303603712 bytes

# 5. guarded atomic rename (aborts if the final name exists or the size is wrong)
[System.IO.File]::Move($part, $final)

# 6. hash before verification
Get-FileHash -Path <final> -Algorithm SHA256

# 7. read-only SQLite verification (script run with `python -I`, held
#    outside the backup directory, path passed as an argument)
sqlite3.connect("file:<path>?mode=ro", uri=True)
  PRAGMA page_size / page_count / journal_mode / schema_version /
         user_version / encoding
  SELECT COUNT(*) FROM sqlite_master WHERE type='table' / 'index'
  PRAGMA quick_check
  PRAGMA integrity_check
  os.stat() before and after; existence check for -wal / -shm / -journal

# 8. hash after verification, and release metadata re-read for comparison
Get-FileHash -Path <final> -Algorithm SHA256
curl -sS ... /releases/tags/db-latest -o release_after.json   # diffed field by field
```

---

## 8. Confirmation that the GitHub release was not modified — VERIFIED

The release metadata was re-read after the download and compared field by
field against the copy taken before it:

| Field | Before | After |
|---|---|---|
| `release.id` | 378607152 | 378607152 |
| `release.tag_name` | db-latest | db-latest |
| `release.published_at` | 2026-08-28T16:10:09Z | 2026-08-28T16:10:09Z |
| `asset.id` | 693916554 | 693916554 |
| `asset.name` | marketlens.db | marketlens.db |
| `asset.size` | 303603712 | 303603712 |
| `asset.state` | uploaded | uploaded |
| `asset.created_at` | 2026-10-31T00:50:44Z | 2026-10-31T00:50:44Z |
| `asset.updated_at` | 2026-10-31T00:50:53Z | 2026-10-31T00:50:53Z |
| Asset count | 1 | 1 |

Identity, size, state and both timestamps are unchanged. Only `GET`
requests were issued; no `POST`, `PATCH`, `PUT` or `DELETE` was made, no
tag or release was created, and no asset was uploaded or replaced.

Observation, not a concern: `asset.download_count` still reads `0` after a
successful download. The counter evidently does not reflect this fetch
path immediately. **ASSUMPTION:** GitHub's counter is lagging or does not
count redirected object fetches; either way it is a read-only statistic
and says nothing about the asset's contents, which the table above shows
unchanged.

---

## 9. Errors, limitations and unresolved concerns

| Item | Kind | Detail |
|---|---|---|
| No publisher checksum | Limitation | GitHub publishes no digest for release assets, so the SHA-256 attests to what was received, not to agreement with a publisher-side value. Size matches the advertised 303,603,712 bytes exactly, and the internal `page_size × page_count` product agrees, which together make a truncated or corrupted transfer very unlikely. |
| `download_count` still 0 | Observation | See section 8. No effect on the backup. |
| Asset provenance | ASSUMPTION | That this copy is the output of the 2026-10-31 00:50 UTC daily run is inferred from timestamps, not independently confirmed. |
| Backup is a single local copy | Risk | It lives on drive `C:` of this one machine, which had 10.80 GB free. It is not offsite and not redundant. If the machine fails, the backup fails with it. |
| Freshness window | Risk | The backup is a snapshot as of 2026-10-31T00:50:53Z. `daily.yml` runs at 13:00, 16:30 and 21:15 UTC and will replace the asset before Sunday's pipeline, so by then this backup will be one or more daily runs behind. That is acceptable for its purpose — it is a recovery floor, not a current mirror — but it is not a point-in-time copy of what the pipeline will actually start from. |
| No restore rehearsal | Unresolved | Restoring would mean uploading over `db-latest`, which is explicitly forbidden here and would defeat the purpose. The backup's *readability* is proven by `integrity_check`; its *restorability* has not been exercised. |
| `gh` unavailable | Limitation | Required the REST API and `curl` instead. No functional impact. |

No errors occurred. Nothing had to be retried, and no partial file was
produced or kept.

---

## 10. Final status

### BACKUP VERIFIED

Every check passed and each one is reproducible from section 7:

- Exactly one asset named `marketlens.db` on tag `db-latest`, identified
  unambiguously by id `693916554`.
- Downloaded **303,603,712 bytes**, matching the advertised size exactly;
  `curl` exit `0`, HTTP `200`.
- Written to a `.part` file and renamed atomically only after the size
  check, under a guard that would have aborted rather than overwrite.
- SHA-256 `af34fb88cb1dcf537144795d995a92e16565579621bb3ab39bf8f9eaa8e8e4bb`,
  identical before and after verification.
- `PRAGMA quick_check` → **`ok`**; `PRAGMA integrity_check` → **`ok`**;
  72 tables and 166 indexes readable.
- The backup was not modified by verification — size, mtime and hash
  unchanged, and no `-wal`/`-shm`/`-journal` file was created.
- The GitHub release is byte-for-byte unchanged in metadata, and the file
  sits outside the Git repository.

---

## 11. Recommended next action

Precaution R1 from `docs/PIPELINE_SAFETY_AUDIT_2026_10_31.md` is now
satisfied: a verified, readable copy of the database exists outside both
GitHub and the repository, so the pipeline's `--clobber` upload is
recoverable.

**Proceed to R1's successor — precaution 2 of that audit:** dispatch
`pipeline.yml` once manually with `include_price_cache=false` and
`train=false`, outside 13:00/16:30/21:15 UTC, and confirm the step summary
reports no `failure`. That exercises the fourteen cheap stages and the new
`experiment_schema` migration, attended, in roughly seven minutes. Then
let the Sunday 2026-11-01 02:00 UTC run proceed, and afterwards check
stage 4's duration and any `consistent = 0` row in the new
`price_cache_vintage_checks` table.

Two optional hardening steps, worth the minutes they cost: copy this
backup to a second physical location, since it is currently a single copy
on one drive; and, if an exact snapshot of what the Sunday run starts from
matters, repeat this procedure after the last `daily.yml` run on Saturday
2026-10-31 (21:15 UTC) using a `-2026-11-01` filename.

Dispatching the workflow is a write operation outside the scope of this
task and needs an explicit decision by the repository owner.

---

**Backup (full local path, outside the repository):**
`C:\Users\GeorgetaS\Documents\MarketLensBackups\marketlens-db-latest-2026-10-31.db`

**This report (repository path):**
`docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md`
