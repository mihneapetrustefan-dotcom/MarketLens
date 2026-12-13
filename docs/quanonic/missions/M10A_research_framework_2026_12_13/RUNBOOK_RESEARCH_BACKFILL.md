# Runbook — the research-store backfill, v2 (owner-run; M10A update)

**This is the M10A update of the M09 runbook** (`../M09_data_expansion_2026_12_08/RUNBOOK_RESEARCH_BACKFILL.md`,
left unchanged as an M09 record). Where the two differ, **this one applies**. Sections 4–6 of the M09 runbook
(403/429, the USB backup and what to send the architect) still apply as written.

**Who runs it:** the owner, on the owner's laptop, **after M10A is merged**. No workflow runs it.
**What it adds:** the research-store-v2 data of M10A: SEC listing forms, the point-in-time security master,
as-of daily bars v2, corporate actions v2, the 8-K subtype documents and universe-v2, all in the **local** store
`$env:USERPROFILE\Documents\marketlens\_research_store\research.db`. Never published, never committed, never read by
the production pipeline.
**Durations:** the v2 figures are `--plan` **estimates** (`SECURITY_MASTER_V2_DESIGN.md` section 6; NOT VERIFIED until
the Part B sample measures them). The SEC 8-K figure is the M09 extrapolation from measured rates.

Everything is typed in **PowerShell**. Never paste a key or the contact e-mail into a chat or a file in the repository.

## 0. Prerequisites

1. M10A is merged and your copy is up to date (as in M09 section 0.1):

   ```powershell
   cd "$env:USERPROFILE\Documents\marketlens\claude code"
   git switch main
   git pull --ff-only origin main
   $py = "$env:USERPROFILE\Documents\marketlens\claude code\.venv\Scripts\python.exe"
   & $py -m pip install -r requirements.txt -c constraints.txt
   ```

2. The two secret files exist: check them by metadata only, exactly as in M09 section 0.2.
3. The estimate and the free-disk check (no request is made, no store is opened):

   ```powershell
   & $py scripts\research_backfill.py --plan
   ```

   The second table, `PLAN research-store-v2 sources`, lists every v2 step.
4. The additive v2 migration (idempotent; every v2 step also does it; no request):

   ```powershell
   & $py scripts\research_backfill.py --migrate
   ```

## 1. Daytime sessions on battery (you never leave the laptop plugged in unattended or overnight)

Work in **sessions of 6–7 hours on battery, while you are near the laptop**. Every step can stop at any moment and
resume later without losing finished work, so a session simply ends when the battery says so.

### 1.1 Before each session: keep the laptop awake on battery

Windows puts a laptop on battery to sleep after a few idle minutes, and a sleeping laptop stops the backfill. The
setting that prevents it is **Settings → System → Power & battery → Screen, sleep & hibernate timeouts → "On battery
power, put my device to sleep after" → Never** (on some versions the section is called **Screen and sleep**; where the
page also shows **"On battery power, put my device to hibernate after"**, set that to **Never** too). Leave **"turn
off my screen"** as it is: a dark screen saves battery and does not stop the run. **Keep the lid open** (closing the
lid on battery normally puts the laptop to sleep).

The same change from PowerShell, which first **saves your current values** so that they can be restored exactly. It
works on any Windows language (it reads the numbers, not the labels). If `powercfg` says "access denied", open
PowerShell with **Run as administrator** and repeat:

```powershell
function Get-DcSeconds($sub, $setting) { $m = [regex]::Matches((powercfg /query SCHEME_CURRENT $sub $setting | Out-String), '0x[0-9a-fA-F]{8}'); [Convert]::ToInt64($m[$m.Count - 1].Value, 16) }
$saved = "$env:USERPROFILE\Documents\marketlens\_research_store\power_on_battery_before.json"
if (-not (Test-Path $saved)) { @{ sleep = Get-DcSeconds SUB_SLEEP STANDBYIDLE; hibernate = Get-DcSeconds SUB_SLEEP HIBERNATEIDLE } | ConvertTo-Json | Set-Content -Encoding utf8 $saved }
powercfg /setdcvalueindex SCHEME_CURRENT SUB_SLEEP STANDBYIDLE 0
powercfg /setdcvalueindex SCHEME_CURRENT SUB_SLEEP HIBERNATEIDLE 0
powercfg /setactive SCHEME_CURRENT
```

`0` means **Never**. The saved file holds only two numbers (seconds); it is written once, so a second session does
not overwrite the original values. The battery's **critical** action (hibernate at a very low charge) is not touched
and stays as the last safety net.

### 1.2 During a session: stop cleanly before the battery runs low

In a **second** PowerShell window, a watcher beeps once a minute when the charge is at or below 25 %:

```powershell
while ($true) { $b = (Get-CimInstance Win32_Battery | Select-Object -First 1).EstimatedChargeRemaining; if ($b -le 25) { [console]::beep(880, 700); "BATTERY $b % - press Ctrl+C in the backfill window" }; Start-Sleep -Seconds 60 }
```

**At 20–25 %**, go to the backfill window and press **Ctrl+C once**. Wait for the final line
`{"run": "stopped", ...}` and exit code **130** (`... (resumable: run again with --resume)`). Everything up to the last
checkpoint is kept, and nothing half-written is used (facts and checkpoints are committed together). Then close the
watcher with Ctrl+C. A session should end after **6.5 hours** at the latest even if the battery is still higher (the
plan's session count assumes 6.5 h).

### 1.3 After each session: restore the sleep settings

Put back the values saved in 1.1 (or set the same Settings page back to what it showed before):

```powershell
$saved = "$env:USERPROFILE\Documents\marketlens\_research_store\power_on_battery_before.json"
$before = Get-Content $saved -Raw | ConvertFrom-Json
powercfg /setdcvalueindex SCHEME_CURRENT SUB_SLEEP STANDBYIDLE $before.sleep
powercfg /setdcvalueindex SCHEME_CURRENT SUB_SLEEP HIBERNATEIDLE $before.hibernate
powercfg /setactive SCHEME_CURRENT
```

After the **last** session of the whole backfill, delete the saved file (`Remove-Item $saved`) so that a future backfill
saves fresh values. Charge the laptop while you are present, as usual.

### 1.4 Resuming in the next session

Repeat 1.1, then run the **same command** as before with **`--resume`** added. Without `--resume`, a step with unfinished
windows is refused (`REFUSED: ... pass --resume`), so a resume is always deliberate. Finished windows, quarters, targets
and days are never requested or rebuilt again. `--status` (in a second window; it only reads) shows, per source, how
many scopes are `done` and how many are not.

## 2. The steps after the M10A merge, in order

Run them **one at a time** in one window (they write the same store file; SQLite allows one writer). Each prints one
line of **counts** per window or target and a final `{"run": "finished", ...}`. Before the first command of a window:
`cd "$env:USERPROFILE\Documents\marketlens\claude code"`.

| # | Command | What | Requests (estimate) | Time |
|---|---|---|---:|---|
| 1 | `& $py scripts\research_backfill.py --source sec --from 2016-01-01` | **Only if not already done with the M09 code** (`--status` shows every `sec-edgar` window `done`). The 8-K/8-K/A filings and items; the data written by the M09 code is compatible (M10A §A1.4) | ≈764,500 (M09, measured rate) | ≥26.5 h ≈ **5 sessions** |
| 2 | `& $py scripts\research_backfill.py --source sec-listing-forms` | listing forms: one EDGAR index per quarter from 1996 (L1), the submissions of the CIKs with a listing event (L2) and their cover facts (L3) | 80,124 | ≈2 h 46 min |
| 3 | `& $py scripts\research_backfill.py --source security-master-build --mode strict` | the point-in-time security master (`security-master-v2`) and its ticker links; reads the store | 0 | CPU (NOT VERIFIED) |
| 4 | `& $py scripts\research_backfill.py --source alpaca-bars-v2` | raw daily bars v2, one **as-of** series per linked security and candidate, plus SPY; validated (`bar-validation-v1`) | ≈12,000 | ≈1 h 20 min |
| 5 | `& $py scripts\research_backfill.py --source alpaca-actions-v2` | corporate actions v2: all 16 action types, month by month, 2016-01 to 2026-11 | ≈528 | ≈3 min |
| 5a | `& $py scripts\research_backfill.py --source security-master-build --mode strict` | **the master again**: a new build that adds the trading-cessation evidence of the v2 bars (development dates only), which corroborates delistings. A strict build reads no vendor data | 0 | CPU |
| 5b | `& $py scripts\research_backfill.py --source alpaca-bars-v2` | bars for any target the new build changed (finished targets are skipped; usually few or none) | small | minutes |
| 6 | `& $py scripts\research_backfill.py --source sec-subtype-docs` | one primary document per 8-K with item 5.02, 1.01 or 2.01 of a linked issuer (subtype rules; refused before step 1 is done) | ≈165,000 | ≈5 h 43 min |
| 7 | `& $py scripts\research_backfill.py --source universe-v2-build --mode strict` | universe-v2 for every development session 2016-01-01..2025-11-30 (the end is clamped to 2025-11-30, with a note); reads the store | 0 | CPU (NOT VERIFIED; owner question on its speed) |
| 8 | `& $py scripts\research_data_quality.py --report both` | the local data-quality reports v1 and **v2** (counts and rates only; the holdout shows one count) in `_research_store\reports\` | 0 | minutes |
| 8a | `& $py scripts\research_owner_view.py` then `& $py scripts\build_owner_dashboard.py` | the "Research (local)" section of the local owner view (counts only) | 0 | seconds |

**Totals for steps 2–7:** about **257,650 requests** and **≈9 h 54 min** of request time = **2 sessions** of 6.5 h
(SEC 8 requests a second, Alpaca 150 a minute). With step 1, about **7 sessions** in all.

Step 3, 5a and 7 use the **strict** mode (the default). The **static-reference** mode is a named relaxation awaiting
your decision (owner question Q-M10A-5); do not build it until that is answered. Steps 3 and 5a each make a **new**
build; steps 5b and 7 use the latest build of the mode unless `--build-id` is given.

## 3. M09 steps NOT to run any more

| M09 step | Why |
|---|---|
| `--source alpaca-bars` (M09 runbook step 4) | **Superseded** by `alpaca-bars-v2`. It fetches unscoped current-symbol bars (`bars-v1-unscoped`), which no M10 engine reads. If it already ran, leave its rows: they are marked and kept. |

Needed only for the **static-reference** mode (Q-M10A-5), where they feed the master's vendor reference data:
`alpaca-assets` (about 1 minute) and `sec-symbology`; the strict mode does not read them. `alpaca-news` and `alpaca-actions` (v1) are not used by M10.

## 4. Exit codes, 403/429, backup, and what to send

Exit codes are those of the M09 runbook section 3 (0 finished; 2 refused; 3 secret file; 4 cap; 5 vendor 403s;
130 interrupted). A v2 run is refused (exit 2) when its period reaches past **2026-11-30** (E9). Sections 4 (403/429),
5 (USB backup, with **no** backfill running) and 6 (counts only to the architect, now including the `research-data-quality-v2`
Markdown report) of the M09 runbook apply unchanged.
