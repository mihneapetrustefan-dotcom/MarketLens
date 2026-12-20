# Runbook — the full research-store backfill (owner-run, D1)

> **Pointer (2026-12-15, Q-M10A-14):** superseded for the research backfill by the [M10A runbook](../M10A_research_framework_2026_12_13/RUNBOOK_RESEARCH_BACKFILL.md); never run the M09 `alpaca-bars` step.
>
> **Pointer (2026-12-20, M10A3 WP5):** after the M10A3 merge the SEC steps `sec`, `sec-cover-v2` and `sec-subtype-docs` accept `--sec-concurrency N` (`sec-fetch-parallel-v1`, the same data under the same 8/s cap); see section 5 of the [M10A2 v3 runbook](../M10A2_listing_evidence_2026_12_15/RUNBOOK_RESEARCH_BACKFILL_V3.md). Without the option every SEC command runs as written.

**Who runs it:** the owner, on the owner's laptop, **after M09 is merged** (D1). No workflow runs it.
**What it does:** fills the **local** research store `$env:USERPROFILE\Documents\marketlens\_research_store\research.db`.
It holds SEC 8-K/8-K/A filings and items from 2016, Alpaca raw daily bars, corporate actions, the asset master
(inactive included) and Benzinga headlines (no article body, D7). The store is never published, never committed and
never read by the production pipeline (D2, tested).
**Durations:** the figures below come from `--plan` (`research-sizing-v2`) with rates **measured** on the live sample
of 2026-12-09 (`evidence/A1_SIZING.md`). The full-history totals are extrapolations (NOT VERIFIED until you run it).

Everything is typed in **PowerShell**. Never paste a key or the contact e-mail into a chat or a file in the repository.

## 0. Prerequisites

1. M09 is merged and your copy is up to date:

   ```powershell
   cd "$env:USERPROFILE\Documents\marketlens\claude code"
   git switch main
   git pull --ff-only origin main
   $py = "$env:USERPROFILE\Documents\marketlens\claude code\.venv\Scripts\python.exe"
   & $py -m pip install -r requirements.txt -c constraints.txt
   ```

2. The two secret files exist (made at gate G1). Check by metadata only; never open them here:

   ```powershell
   $s = "$env:USERPROFILE\Documents\marketlens\_secrets"
   foreach ($f in "alpaca.env", "sec_contact.env") { "{0}: exists={1} size={2}" -f $f, (Test-Path "$s\$f"), $(if (Test-Path "$s\$f") { (Get-Item "$s\$f").Length } else { 0 }) }
   ```

   Expected: both `exists=True` with a size above 0.
3. Free disk space and the estimate (no request is made):

   ```powershell
   & $py scripts\research_backfill.py --plan
   ```

   Expected: a table per source, then `free on the store drive ... ENOUGH`. Stop if it says `NOT ENOUGH`.

## 1. Keep the laptop awake

The runs take about 28 hours in total, almost all of it the SEC step, spread over several sessions (resume is safe at
any point).

1. Plug the laptop in.
2. **Settings** → **System** → **Power & battery** → **Screen, sleep & hibernate timeouts** (on some versions,
   **Screen and sleep**). Set **When plugged in, put my device to sleep after** to **Never**.
3. **Control Panel** → **Hardware and Sound** → **Power Options** → **Choose what closing the lid does**. Set **When I
   close the lid / Plugged in** to **Do nothing**, then click **Save changes**.
4. When the backfill is finished, set both back to what they were.

## 2. The commands, in order

Run them **one at a time**, in one PowerShell window. **Do not run two sources at the same time:** they write the same
store file, and SQLite lets only one writer in at a time. Each command prints one line of **counts** per window, and a
final `{"run": "finished", ...}`.

| # | Command | What | Expected time (measured rates, B3) |
|---|---|---|---|
| 1 | `& $py scripts\research_backfill.py --source alpaca-assets` | the asset master, inactive included | about 1 minute |
| 2 | `& $py scripts\research_backfill.py --source sec --from 2016-01-01` | 8-K/8-K/A filings, items and earnings events (8 requests a second; about 764,500 requests) | **at least 26.5 hours** |
| 3 | `& $py scripts\research_backfill.py --source sec-symbology` | current tickers and former names per filing CIK | about 20 minutes per 10,000 CIKs |
| 4 | `& $py scripts\research_backfill.py --source alpaca-bars --from 2016-01-01` | raw daily bars (`adjustment=raw`, feed `sip`), common-stock and `uncertain` types | about 15 minutes |
| 5 | `& $py scripts\research_backfill.py --source alpaca-actions --from 2016-01-01` | splits, dividends and name changes | about 5 minutes |
| 6 | `& $py scripts\research_backfill.py --source alpaca-news --from 2016-01-01` | Benzinga headlines (no article body) | about 45 minutes |
| 7 | `& $py scripts\research_data_quality.py` | the local data-quality report (A6) | a few minutes |

**Step 6 finds nothing before 2026-04-29, as expected.** The news source returned no headline for any window before
that day (measured 2026-12-09, owner question O-M09-14). The yearly windows 2016–2025 finish quickly with 0 items. That
is normal, not a failure.

Before each command, run `cd "$env:USERPROFILE\Documents\marketlens\claude code"` (once per window is enough).

## 3. Progress, stopping and resuming

- **Progress, in a second window** (it only reads):

  ```powershell
  & $py scripts\research_backfill.py --status
  ```

  It prints row counts per table and, per source, how many windows are `done`, `in-progress` or `stopped`.
- **To stop:** press **Ctrl+C**. Everything up to the last checkpoint is kept, and nothing half-written is used.
- **To resume:** run the **same command** with `--resume` added. Without `--resume`, a source with unfinished windows
  is refused (`REFUSED: ... pass --resume`), so a resume is always deliberate. Finished windows are never requested
  again.

| Exit | Meaning | What to do |
|---|---|---|
| 0 | finished | next command |
| 2 | refused (the message says why: store location, `--resume` needed, a missing prerequisite) | fix what it says |
| 3 | a secret file is missing or malformed (the message names the **variable**) | check the file (gate G1 format), then resume |
| 4 | a request cap was reached | resume (caps apply to sample runs or `--max-requests`) |
| 5 | the vendor refused repeatedly (403) or the network failed | see section 4, then resume |
| 130 | interrupted (Ctrl+C) | resume when ready |

## 4. 403 or 429

- **429 (too many requests)** is handled automatically: the run waits (2–32 seconds, or up to 5 minutes if the vendor
  says so) and continues. Do nothing.
- **403 (forbidden)**, after 3 in a row the run stops with exit 5:
  - **SEC:** usually a missing or blocked User-Agent, or too many requests. Wait **at least 10 minutes**. Check that
    `sec_contact.env` exists and is not empty (section 0.2), then resume. If it stops again with a 403, **stop for the
    day** and send the architect the last 5 lines (they hold counts only).
  - **Alpaca:** usually wrong keys, or a plan that does not allow the requested data. Check `alpaca.env` (section 0.2;
    it must hold the **paper** account keys). Do not retry more than once; send the architect the last 5 lines.

## 5. Back up the store to the USB drive

When every command has finished (or at the end of a long session), with **no** backfill running. Replace `E:` with
your USB drive letter:

```powershell
$src = "$env:USERPROFILE\Documents\marketlens\_research_store"
$dst = "E:\quanonic_research_store"
robocopy $src $dst /E /COPY:DAT /R:1 /W:1
(Get-FileHash "$src\research.db").Hash -eq (Get-FileHash "$dst\research.db").Hash
```

Expected: robocopy's summary shows `Failed 0`, and the last line prints `True`. The estimate says the store needs about
7 GB (measured rates, `evidence/A1_SIZING.md`).

## 6. What to send the architect at the end

Only **counts**, never a key, the contact e-mail, a headline or a file from `_research_store`:

1. the output of `& $py scripts\research_backfill.py --status`;
2. the Markdown report written by step 7 (`_research_store\reports\`, counts and rates only);
3. the final `{"run": ...}` line of each command, and any exit code other than 0.
