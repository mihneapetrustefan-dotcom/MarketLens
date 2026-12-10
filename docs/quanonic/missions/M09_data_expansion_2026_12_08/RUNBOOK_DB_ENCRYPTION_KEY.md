# Runbook — the database encryption key (`DB_ENCRYPTION_KEY`)

**Who runs it:** the owner, by hand, on the owner's own machine. Claude Code never creates, reads, prints or sets the
key or the secret.
**When:** **before the M09 pull request is merged.** This is mandatory, and the PR checklist repeats it. If the merge
happens first, every workflow that publishes the database refuses (`REFUSED (key_missing)`), so nothing is published
until the secret exists. Nothing leaks: the refusal happens before any upload.
**What it is:** M09 (owner decision D3) encrypts the published production database with AES-256-GCM
(`db-publication-v2`, `src/pipeline/db_encryption.py`). One 32-byte key, written as base64, lives in two places:

- the GitHub secret `DB_ENCRYPTION_KEY`, which the workflows read;
- the local file `$env:USERPROFILE\Documents\marketlens\_secrets\db_encryption.key`, which local tools read with
  `--key-file`, as in `RUNBOOK_UNIQUE_INDEXES.md`.

> **Losing the key makes every encrypted database unreadable, and the pipeline cannot continue.** Every download of an
> encrypted asset is refused, and there is no fallback in the code. Recovering from that would need a new architect
> mission. Keep the three copies described in step 4.

Everything is typed in **PowerShell**. Expected duration: 10 minutes. **Never** paste the key into a chat, an issue, a
commit, an e-mail or a file inside the repository folder.

## 0. Before you start

1. `gh` is installed and signed in with your account (an administrator of the repository):

   ```powershell
   gh auth status
   ```

   Expected: `Logged in to github.com account <owner>`.
2. Check whether the secret already exists:

   ```powershell
   gh secret list --repo mihneapetrustefan-dotcom/MarketLens
   ```

   If a line starts with `DB_ENCRYPTION_KEY`, **stop**. A key already exists. Do not make a second one: an encrypted
   database can only be opened with the key it was published under. Ask the architect.

## 1. Generate the key and set the secret (one block, nothing is displayed)

Paste the whole block at once. It writes 32 random bytes as base64 to the key file and sets the GitHub secret **from that
file**. The key is never shown on screen, and it is not kept in the command history: only the commands are.

```powershell
& {
    $repo = "mihneapetrustefan-dotcom/MarketLens"
    $dir  = "$env:USERPROFILE\Documents\marketlens\_secrets"
    $key  = Join-Path $dir "db_encryption.key"
    New-Item -ItemType Directory -Force $dir | Out-Null
    if (Test-Path $key) { Write-Host "STOP: $key already exists. Nothing was changed."; return }
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    [System.IO.File]::WriteAllText($key, [Convert]::ToBase64String($bytes), [System.Text.Encoding]::ASCII)
    [Array]::Clear($bytes, 0, $bytes.Length)
    Get-Content -Raw $key | gh secret set DB_ENCRYPTION_KEY --repo $repo
}
```

Expected: one line like `✓ Set Actions secret DB_ENCRYPTION_KEY for mihneapetrustefan-dotcom/MarketLens`. If it prints
`STOP`, a key file already exists: do not delete it, ask the architect. (PowerShell adds a line ending when it pipes the
text to `gh`. The loader ignores it, TESTED in `tests/scripts/test_m09_db_encryption.py`.)

## 2. Verify, by metadata only

```powershell
$key = "$env:USERPROFILE\Documents\marketlens\_secrets\db_encryption.key"
(Get-Item $key).Length
gh secret list --repo mihneapetrustefan-dotcom/MarketLens
```

Expected: `44` (32 bytes in base64), and a line `DB_ENCRYPTION_KEY` with today's date. `gh` never shows a secret's
value.

Optional: check that the project can read the file. It prints only the **key id**, a short hash of the key. The key id
is not the key, and the ledger records it publicly.

```powershell
cd "$env:USERPROFILE\Documents\marketlens\claude code"
& .\.venv\Scripts\python.exe -c "import os; from src.pipeline.db_encryption import load_key; k = load_key(key_file=os.path.join(os.environ['USERPROFILE'], 'Documents', 'marketlens', '_secrets', 'db_encryption.key')); print('key file OK, key id', k.key_id)"
```

Expected: `key file OK, key id <32 hex characters>`. Write the key id down: after the merge it must equal the `key_id`
of the first encrypted ledger entry (step 5).

## 3. Never

- Never open the key file in an editor, `cat` it, `Get-Content` it to the screen, or attach it to a message.
- Never copy it into the repository folder (`claude code\`). `_secrets` sits outside the repository, and
  `.gitignore` also ignores the name.
- Never set the secret from a value you typed. Always set it from the file, as in step 1, so the file and the secret
  hold the same key.

## 4. The two backup copies

1. **USB drive** (the same drive as the research-store backup). Replace `E:` with your USB drive letter:

   ```powershell
   $key = "$env:USERPROFILE\Documents\marketlens\_secrets\db_encryption.key"
   $usb = "E:\quanonic_keys"
   New-Item -ItemType Directory -Force $usb | Out-Null
   Copy-Item $key "$usb\db_encryption.key"
   (Get-FileHash $key).Hash -eq (Get-FileHash "$usb\db_encryption.key").Hash
   ```

   Expected: `True`. Keep the USB drive somewhere other than the laptop.
2. **Password manager** (if you have one). Create a secure note named `Quanonic DB_ENCRYPTION_KEY`. If the password
   manager accepts file attachments, attach `db_encryption.key`. Otherwise copy the key to the clipboard without
   displaying it, paste it into the note, save, then clear the clipboard:

   ```powershell
   Get-Content -Raw "$env:USERPROFILE\Documents\marketlens\_secrets\db_encryption.key" | Set-Clipboard
   ```

   (paste into the note and save)

   ```powershell
   Set-Clipboard -Value " "
   ```

   If Windows clipboard history is on (**Win+V** shows a list), open it with **Win+V** and choose **Clear all**.

## 5. After the merge: confirm the first encrypted publish

1. Open the first publishing run after the merge (for example *MarketLens Daily Pipeline*, `daily.yml`). Its publish
   step must print `PUBLISHED marketlens-<sha>.db.enc parent <sha> ...`.
2. Compare key ids. The ledger is public metadata. This prints the `key_id` of the latest publication entry:

   ```powershell
   cd "$env:USERPROFILE\Documents\marketlens\claude code"
   git fetch origin db-publication-ledger
   git show origin/db-publication-ledger:ledger/db-publications.jsonl | ForEach-Object { $_ | ConvertFrom-Json } | Where-Object { $_.type -eq "publication" } | Select-Object -Last 1 -ExpandProperty key_id
   ```

   Expected: the same 32 hex characters as in step 2. If they differ, the GitHub secret and the file are not the same
   key. **Stop and ask the architect**, and keep every copy you have.

## If something goes wrong

| Symptom | Meaning | What to do |
|---|---|---|
| A workflow prints `REFUSED (key_missing)` at publish | the secret is not set | do steps 1–2; nothing was uploaded |
| `REFUSED (key_invalid)` | the secret or file is not base64 of exactly 32 bytes | do not create a new key if anything was already published with the old one; ask the architect |
| `REFUSED (wrong_key)` / `REFUSED (key_id_mismatch)` / `REFUSED (authentication_failed)` at download | the key differs from the one the asset was published with, or the asset was altered | stop; nothing was used; ask the architect |
| `REFUSED (dependency_missing)` at download | the step ran before `pip install` (owner question O-M09-2) | see `OWNER_QUESTIONS.md` |

**Key rotation** (replacing the key with a new one) is **not supported in M09**: the code uses one key both to read the
current asset and to write the next. Rotation is an owner question for a later mission (O-M09-3).
