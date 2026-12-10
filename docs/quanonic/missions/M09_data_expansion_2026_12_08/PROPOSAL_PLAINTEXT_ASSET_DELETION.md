# Proposal — deleting the old plaintext database assets (OWNER QUESTION O-M09-4)

**Status: proposal only. Nothing in M09 deletes, renames or changes a release asset** (§2.3: "Never delete any
release asset"). This page sets out the decision and a procedure the owner may choose to run later.

## The situation

- The repository is public. Before M09, every publish uploaded the database **in plaintext** to the release `db-latest`:
  the legacy mutable `marketlens.db` and one immutable `marketlens-<sha256>.db` per publication (TD-35 scope B).
  REPORTED: the number of such assets is not counted here. Counting them needs `gh release view db-latest --json assets`
  (read-only), which Part B may run on request.
- From the first `db-publication-v2` publish on, every new asset is `marketlens-<sha256>.db.enc`. Without the key,
  these assets are unreadable (A8, TESTED on synthetic data).
- **Encrypting new assets does not make the old ones private.** Anyone can still download every plaintext asset
  already published. Deleting them stops new downloads. It cannot recall copies already downloaded, cached or
  mirrored. NOT VERIFIED: whether anyone has downloaded them.

## What deletion would break (and what it would not)

| Item | Effect of deleting the plaintext assets |
|---|---|
| The current pointer (once it is v2) | none: it names a `.db.enc` asset |
| **The latest v1 asset before the first v2 publish** | **needed until the first v2 publish succeeds.** It is the parent the first encrypted publish downloads (A8.4). Delete it only after at least one successful v2 publish. |
| The ledger branch `db-publication-ledger` | unchanged. Its v1 entries keep naming the deleted assets (append-only history), and `download` only ever fetches the pointer. |
| A historical download of an old digest | becomes impossible (`asset_missing`). No workflow does this today: VERIFIED by `scripts/db_publication.py`, which only resolves the pointer. |
| The rollback design (O-M06-3: never republish an older digest) | unchanged: a rollback is a new publication |

## Options for the owner

| Option | What | Recommendation |
|---|---|---|
| A | Keep every plaintext asset (status quo) | not recommended: the plaintext history stays public |
| **B** | **After at least 3 consecutive successful v2 publishes, delete every plaintext asset (`marketlens.db` and every `marketlens-<sha>.db`), keeping every `.db.enc`** | **recommended** |
| C | Delete everything except the newest plaintext asset, as a fallback copy | not recommended: the fallback is a plaintext database in a public repository |

Not covered here: copies of the database that may exist in the **git history** of the public repository (for example
from the period before the release-based publication). That is a separate audit and decision. REPORTED in earlier
records: the branch `backup-before-redact` exists, and it is never pushed or touched.

## Procedure for option B (for the owner to run later; NOT run in M09)

PowerShell, with `gh` signed in. Steps 1–2 are read-only. Step 3 deletes and **cannot be undone**.

1. Confirm that the pointer is encrypted and that at least 3 publications are v2:

   ```powershell
   cd "$env:USERPROFILE\Documents\marketlens\claude code"
   git fetch origin db-publication-ledger
   git show origin/db-publication-ledger:ledger/db-publications.jsonl | ForEach-Object { $_ | ConvertFrom-Json } | Where-Object { $_.type -eq "publication" } | Select-Object -Last 4 schema, asset
   ```

   Expected: the last 3 lines show `db-publication-ledger-v2` and names ending in `.db.enc`. Stop if not.
2. List the plaintext assets (read-only):

   ```powershell
   $repo = "mihneapetrustefan-dotcom/MarketLens"
   $plain = (gh release view db-latest --repo $repo --json assets | ConvertFrom-Json).assets.name | Where-Object { $_ -match '^marketlens(-[0-9a-f]{64})?\.db$' }
   $plain.Count
   $plain
   ```

   Check that no name ends in `.enc`, then write down the count.
3. Delete them (**irreversible**):

   ```powershell
   foreach ($name in $plain) { gh release delete-asset db-latest $name --repo $repo --yes }
   ```

4. Confirm: repeat step 2. Expected count: `0`. Then confirm that the next scheduled run downloads and publishes
   normally (`DOWNLOADED verified marketlens-<sha>.db.enc`).

## Decision needed

O-M09-4 (in `OWNER_QUESTIONS.md`): choose A, B or C, and if B, when.
