# Runbook — the research-store backfill, v2 (owner-run; M10A update)

> **Pointer (2026-12-15, M10A2 WP10):** after the M10A2 merge the held steps run as in the [M10A2 v3 runbook](../M10A2_listing_evidence_2026_12_15/RUNBOOK_RESEARCH_BACKFILL_V3.md); its section 3 lists the v2 steps that are now superseded and refused.
>
> **Pointer (2026-12-20, M10A3 WP5):** after the M10A3 merge the SEC steps `sec`, `sec-cover-v2` and `sec-subtype-docs` accept `--sec-concurrency N` (`sec-fetch-parallel-v1`, the same data under the same 8/s cap); see section 5 of the [M10A2 v3 runbook](../M10A2_listing_evidence_2026_12_15/RUNBOOK_RESEARCH_BACKFILL_V3.md). Without the option every SEC command runs as written.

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

> **HOLD (Part B finding F-B1, owner question Q-M10A-15).** On the Part B sample the security-master listing evidence
> takes note and preferred listings for the common stock, and the R1 cover parser misaligns multi-class covers. Until
> Q-M10A-15 is resolved, run **only**: step 1 (the 8-K step), step 2 **with `--steps index,submissions`** (quarter
> indexes and company submissions: raw facts that a corrected rule version reuses), and step 5 (`alpaca-actions-v2`,
> independent of the master). **Do not run** the cover part of step 2 (`--steps cover`, or step 2 without `--steps`):
> its parsed facts are stored without the page, so wrong facts could only be replaced by fetching every page again.
> Steps 3, 4, 5a, 5b, 6 and 7 wait for the corrected master.

| # | Command | What | Requests (estimate) | Time |
|---|---|---|---:|---|
| 1 | `& $py scripts\research_backfill.py --source sec --from 2016-01-01` | **Only if not already done with the M09 code** (`--status` shows every `sec-edgar` window `done`). The 8-K/8-K/A filings and items; the data written by the M09 code is compatible (M10A §A1.4) | ≈764,500 (M09, measured rate) | ≥26.5 h ≈ **5 sessions** |
| 2 | `& $py scripts\research_backfill.py --source sec-listing-forms --steps index,submissions` (HOLD above: the cover part waits) | listing forms: one EDGAR index per quarter from 1996 (L1) and the submissions of the CIKs with a listing event (L2); later, after Q-M10A-15, their cover facts (L3, `--steps cover`) | L1 + L2 ≈22,124; L3 ≈58,000 later | L1 + L2 ≈46 min; L3 ≈2 h later |
| 3 | `& $py scripts\research_backfill.py --source security-master-build --mode strict` | the point-in-time security master (`security-master-v2`) and its ticker links; reads the store | 0 | CPU (NOT VERIFIED) |
| 4 | `& $py scripts\research_backfill.py --source alpaca-bars-v2` | raw daily bars v2, one **as-of** series per linked security and candidate, plus SPY; validated (`bar-validation-v1`) | ≈12,000 | ≈1 h 20 min |
| 5 | `& $py scripts\research_backfill.py --source alpaca-actions-v2` | corporate actions v2: all 16 action types, month by month, 2016-01 to 2026-11 | ≈528 | ≈3 min |
| 5a | `& $py scripts\research_backfill.py --source security-master-build --mode strict` | **the master again**: a new build that adds the trading-cessation evidence of the v2 bars (development dates only), which corroborates delistings. A strict build reads no vendor data | 0 | CPU |
| 5b | `& $py scripts\research_backfill.py --source alpaca-bars-v2` | bars for any target the new build changed (finished targets are skipped; usually few or none) | small | minutes |
| 6 | `& $py scripts\research_backfill.py --source universe-v2-build --mode strict` | universe-v2 for every development session 2016-01-01..2025-11-30 (the end is clamped to 2025-11-30, with a note); reads the store | 0 | CPU (NOT VERIFIED; owner question on its speed) |
| 7 | `& $py scripts\research_backfill.py --source sec-subtype-docs` | **after step 6** (gate G1 addendum, `subtype-scope-v2`): one document per original 8-K with item 5.02, 1.01 or 2.01 whose CIK is a **universe-v2 member on the event's decision session** (allowed link confidence). Refused before step 1, and for any development decision session step 6 did not build. Its **first line** (`"step": "scope"`) prints the exact number of documents and the old-scope number (`v1_targets`) **before any request**: Ctrl+C there costs nothing | ≈53,300 (estimate, range 43,600–63,000; was ≈165,000 before G1) | ≈1 h 51 min |
| 8 | `& $py scripts\research_data_quality.py --report both` | the local data-quality reports v1 and **v2** (counts and rates only; the holdout shows one count) in `_research_store\reports\` | 0 | minutes |
| 8a | `& $py scripts\research_owner_view.py` then `& $py scripts\build_owner_dashboard.py` | the "Research (local)" section of the local owner view (counts only) | 0 | seconds |

**Totals for steps 2–7:** about **145,950 requests** and **≈6 h 01 min** of request time (before gate G1: 257,650 and
≈9 h 54 min), SEC 8 requests a second, Alpaca 150 a minute. Plan **2 sessions** of 6.5 h: the CPU time of steps 3, 5a
and 6 comes on top (see the measured sample times in `00_MISSION_REPORT.md`). With step 1, about **7 sessions** in all.

Step 7's estimate is the Part A figure (≈165,000) × the share of its months that can have strict members
(2019-07..2025-11: 77 of 131) × an assumed member share of 0.45–0.65 (mid 0.55): NOT VERIFIED; the run prints the
exact count. In the static-reference mode (Q-M10A-5) it would be ≈82,400. **Holdout filings** (decision session from
2025-12-01) are counted, not fetched: their universe is sealed. After the one-time unseal in M10B, the holdout
universe is built and their documents fetched (≈8,300 requests, estimate).

Step 3, 5a and 6 use the **strict** mode (the default). The **static-reference** mode is a named relaxation awaiting
your decision (owner question Q-M10A-5); do not build it until that is answered. Steps 3 and 5a each make a **new**
build; steps 5b, 6 and 7 use the latest build of the mode unless `--build-id` is given. If you ever make another master
build after step 6, run step 6 again before step 7: step 7 reads the universe of the build it uses.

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

## Measured on the Part B sample (2026-12-14; appended)

The table above uses the plan's assumed rates (SEC 8/s, Alpaca 150/min). Measured on the sample (sequential, one
process per run): SEC quarter indexes 0.9/s, submissions 4.8/s, cover pages 2.0/s, subtype documents ≈2.0/s; Alpaca
daily bars ≈1.5/s; corporate actions 3.2 pages a month (≈418 requests for 2016–2026). Universe-v2-build CPU: ≈1.2 ms
per security and session (≈8 h per 10,000 securities over the development period; NOT VERIFIED on the full store;
resumable per day). At these rates the strict steps take about 19 h of requests (about 4 daytime sessions), not 6 h.
**Allowed now (HOLD above):** step 1, step 2 with `--steps index,submissions` (≈22,100 requests, ≈1 h 20 min) and
step 5 `alpaca-actions-v2` (≈418 requests, ≈8 min in one run).
