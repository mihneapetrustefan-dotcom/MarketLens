# Runbook — the research-store backfill, v3 (owner-run; M10A2 update)

> **Pointer (2026-12-20, M10A3 WP5):** the SEC steps (`sec`, `sec-cover-v2`, `sec-subtype-docs`) accept
> `--sec-concurrency N` (`sec-fetch-parallel-v1`): see section 5. **Valid only after PR M10A3 is merged**; until then,
> and whenever the option is left out, every command below runs exactly as written (N = 1, the serial path).

**This is the M10A2 update of the M10A runbook** (`../M10A_research_framework_2026_12_13/RUNBOOK_RESEARCH_BACKFILL.md`).
Where the two differ, **this one applies**. Section 1 of the M10A runbook (daytime sessions on battery: keep the laptop
awake, the battery watcher, a clean Ctrl+C, restoring the sleep settings, resuming) applies **unchanged**, and so do
sections 4–6 of the M09 runbook (403/429, the USB backup, what to send the architect).

**Who runs it:** the owner, on the owner's laptop. No workflow runs it.
**When:** the steps in section 2 that were held by Q-M10A-15 become runnable **only after M10A2 is merged**. Until
then, run only the steps already allowed on `main` (section 0.1): their raw facts are reused unchanged by v3.
**What it adds:** the class-aware listing evidence of M10A2 in the **local** store
`$env:USERPROFILE\Documents\marketlens\_research_store\research.db`: per-class cover facts (`dei-cover-v2`), the
security master v3 (one segment per listed common class), bars per segment (`bars-window-v2`), their validation
(`bar-validation-v2`), `universe-v3` and the subtype documents of universe-v3 members. Never published, never
committed, never read by the production pipeline.
**Durations:** `--plan` **estimates** (NOT VERIFIED): at the rate caps (SEC 8/s, Alpaca 150/min) and at the rates the
M10A Part B sample measured (SEC covers ≈2.0/s, Alpaca bars ≈1.5/s, subtype documents ≈2.0/s). The M10A2 Part B
sample re-measures them.

Everything is typed in **PowerShell**. Never paste a key or the contact e-mail into a chat or a file in the repository.

## 0. Prerequisites

### 0.1 Allowed now, before the M10A2 merge (unchanged; prompt §4.3)

These steps keep their tables, keys and meaning; v3 reads their raw facts and never rewrites them. Run them as in the
M10A runbook, with `--resume` to continue:

```powershell
& $py scripts\research_backfill.py --source sec --from 2016-01-01
```

```powershell
& $py scripts\research_backfill.py --source sec-listing-forms --steps index,submissions
```

```powershell
& $py scripts\research_backfill.py --source alpaca-actions-v2
```

### 0.2 After the M10A2 merge

1. Update your copy and the packages (as in M09 section 0.1):

   ```powershell
   cd "$env:USERPROFILE\Documents\marketlens\claude code"
   git switch main
   git pull --ff-only origin main
   $py = "$env:USERPROFILE\Documents\marketlens\claude code\.venv\Scripts\python.exe"
   & $py -m pip install -r requirements.txt -c constraints.txt
   ```

2. The two secret files exist: check them by metadata only, exactly as in M09 section 0.2.
3. The estimate and the free-disk check (no request, no store opened). The third table is `PLAN research-store-v3
   sources`:

   ```powershell
   & $py scripts\research_backfill.py --plan
   ```

4. The additive migrations (v2 and v3 tables; idempotent; every step also runs them; no request):

   ```powershell
   & $py scripts\research_backfill.py --migrate
   ```

5. Step 0.1 must be **finished** first: `--status` shows every `sec-edgar`, `sec-listing-index`,
   `sec-listing-submissions` and `alpaca-actions-v2` scope `done`.

   ```powershell
   & $py scripts\research_backfill.py --status
   ```

## 1. Sessions on battery

Exactly as section 1 of the M10A runbook: before each session keep the laptop awake on battery (1.1), run the watcher
in a second window and press **Ctrl+C once** at 20–25 % (1.2; exit code **130**, `resumable`), restore the sleep
settings afterwards (1.3), and resume with the **same command plus `--resume`** (1.4). Without `--resume`, a step with
unfinished scopes is refused. Finished filings, builds, series and sessions are never requested or rebuilt again.

## 2. The v3 steps, in order (after the M10A2 merge)

Run them **one at a time** in one window (one writer per store). Each prints one line of **counts** and a final
`{"run": "finished", ...}`. Before the first command of a window: `cd "$env:USERPROFILE\Documents\marketlens\claude code"`.
`--mode strict` is the default: **strict is the primary family** (Q-M10A-5, owner-approved 2026-12-15, provisional).

| # | Command | What | Resume unit | Requests (estimate) | Time at the caps / at measured rates |
|---|---|---|---|---:|---|
| 1 | `& $py scripts\research_backfill.py --source sec-cover-v2` | per-class cover facts (`dei-cover-v2`) of the `cover-selection-v2` filings from 2019-06-15: the XBRL instance, else the inline primary document. First, the submissions of target issuers that L2 did not fetch (`"step": "submissions-for-covers"`, one request each, the same rows as L2) | one issuer, then one filing | ≈67,800 | ≈2 h 21 min / ≈9 h 25 min |
| 2 | `& $py scripts\research_backfill.py --source security-master-v3-build` | `security-master-v3`: one segment per listed common class; closures (a) and (b); `coverage_gap`; `closure_unconfirmed_sealed`. Reads only development evidence (≤ 2025-11-30). Each run makes a **new** build | one build | 0 | CPU (NOT VERIFIED) |
| 3 | `& $py scripts\research_backfill.py --source alpaca-bars-v3` | raw daily bars, one `bars-window-v2` series per (segment, symbol run) of the latest build, + SPY; bars outside the window are never stored | one series | ≈8,000–12,000 | ≈1 h 20 min / ≈2 h 13 min (upper bound) |
| 4 | `& $py scripts\research_backfill.py --source bar-validation-v2` | validates every series (8 checks, first failing session kept); refused until `alpaca-actions-v2` has run (splits need it) | one build | 0 | CPU |
| 5 | `& $py scripts\research_backfill.py --source universe-v3-build` | `universe-v3` for every development session from **2019-07-01** (strict; earlier dates are clamped, with a note) to 2025-11-30 | one session | 0 | CPU (≈1.2 ms per security and session measured for v2; ≈4 h for 8,000 segments; NOT VERIFIED) |
| 6 | `& $py scripts\research_backfill.py --source sec-subtype-docs` | **after step 5** (`subtype-scope-v3`): one document per original 8-K with item 5.02, 1.01 or 2.01 of a universe-v3 member on the decision session; an issuer with several member classes is excluded (`multi-class-ambiguous`). Its **first line** (`"step": "scope"`) prints the exact count **before any request**: Ctrl+C there costs nothing | one document | ≈53,300 (range 43,600–63,000) | ≈1 h 51 min / ≈7 h 24 min |
| 7 | `& $py scripts\research_data_quality.py --report v3` | the evidence tables (`research-evidence-v3`): members per month, the first non-empty month, segments per issuer, closures (a)/(b), coverage gaps, sealed closures, bar-validation failures by reason. Read-only | — | 0 | seconds |
| 8 | `& $py scripts\research_data_quality.py --report option-b` | the counts for option (b) (`option-b-counts-v1`): Form 25 / 25-NSE / 8-A12B per year, on common-stock issuers, segments without a corroborating Form 25, and the SEC request and session estimate of fetching those documents. Read-only; **option (b) is not implemented** (Q-M10A-15) | — | 0 | seconds |
| 9 | `& $py scripts\research_owner_view.py` then `& $py scripts\build_owner_dashboard.py` | the "Research (local)" section of the local owner view (counts only; the v3 tables and the latest `stage-gate-e11-v2` verdict) | — | 0 | seconds |

**Totals for steps 1–6 (strict):** about **133,100 requests**: ≈5 h 32 min at the caps (**1 session**), ≈19 h 03 min at
the rates measured on the M10A sample (**3 sessions** of 6.5 h). The CPU of steps 2, 4 and 5 comes on top (plan one
more session for them; NOT VERIFIED). Steps 7–9 make no request.

Steps 3–6 use the latest build of the mode unless `--build-id sm3-...` is given. If you make another master build
(step 2) later, run steps 3, 4 and 5 again before step 6: step 6 reads the universe of the build it uses. A
`security-master-v2` build id (`sm2-...`) is refused.

### 2.1 The secondary family (optional; labelled `static-reference`, secondary)

Only for the labelled secondary family (Q-M10A-5): steps 2–5 with `--mode static-reference`. Its series start at
2016-01-01 − 90 days where the first link date is unknown, so step 3 fetches separate series (≈8,000–12,000 more
Alpaca requests). Step 6 in this mode would fetch ≈82,400 documents (estimate): run it only if the owner asks for the
secondary family's subtypes.

## 3. Steps NOT to run any more (refused by the code)

| Step | Why | Instead |
|---|---|---|
| `--source alpaca-bars` (M09) | **never run**: unscoped current-symbol bars (`bars-v1-unscoped`) | `alpaca-bars-v3` |
| `--source sec-listing-forms --steps cover` | `dei-cover-v1` (positional R1 parser; misaligns multi-class covers, F-B1) — superseded | `sec-cover-v2` |
| `--source security-master-build` | `security-master-v2` — superseded | `security-master-v3-build` |
| `--source alpaca-bars-v2` (daily series) | `bars-v2-asof` — superseded (`--minute-pairs` stays allowed) | `alpaca-bars-v3` |
| `--source universe-v2-build` | `universe-v2` — superseded | `universe-v3-build` |

Rows these steps already wrote stay in the store, unchanged and labelled; the v3 engines refuse them.

## 4. Exit codes, 403/429, backup, and what to send

Exit codes as in the M09 runbook section 3 (0 finished; 2 refused; 3 secret file; 4 cap; 5 vendor 403s; 130
interrupted). A v3 step is refused (exit 2) when its period reaches past 2025-11-30 for bars validation and the
universe (the holdout is built only after the one-time unseal in M10B), or past 2026-11-30 for the bars (E9). Send the
architect counts only: the Markdown reports of steps 7 and 8 (no identifiers beyond the regression tickers).

## 5. SEC transport: `--sec-concurrency N` (M10A3; valid only after PR M10A3 is merged)

**What it is.** `sec-fetch-parallel-v1` keeps up to N SEC requests in flight instead of one, under the same cap:
never more than 8 requests started in any rolling second, at most 6 in flight, one store writer, the same headers.
The stored data, the counts, the checkpoints, the messages and the exit codes are the same as with N = 1 (tested
offline; the live sample of M10A3 Part B checks it on real EDGAR). Design: `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`.

**Which steps.** Only `--source sec` (the M09 8-K step), `--source sec-cover-v2` and `--source sec-subtype-docs`. Any
other source with N above 1 is refused (exit 2). N outside 1-6 is refused (exit 2). Leaving the option out means
N = 1: the serial path, unchanged. **The owner's commands use `--sec-concurrency 4`** on these three steps (M10A3
Gate G1, 2026-12-20, option A; the owner confirms the final N at the M10A3 push approval, from the Part B rate).

**How.** Add the option to the command, and keep it on every `--resume` of that step (a resume with another N is
allowed and stores the same data):

```powershell
& $py scripts\research_backfill.py --source sec --from 2016-01-01 --to 2026-11-30 --sec-concurrency 4
```

```powershell
& $py scripts\research_backfill.py --source sec-cover-v2 --sec-concurrency 4
```

```powershell
& $py scripts\research_backfill.py --source sec-subtype-docs --sec-concurrency 4
```

`--plan` prints one line naming the transport and N. With N above 1 the final line carries `"sec_concurrency": 4`
(the N used). Each step keeps its own order and prerequisites from sections 2-4; only the option is added.

**Rules that do not change.** One SEC-calling process at a time (two would each get 8/s). Ctrl+C once: with N above 1
the run stops within about 6 seconds (exit 130, `STOPPED: interrupted (resumable: run again with --resume)`), and
every filing already written is whole. 403 x3 still stops everything (exit 5) with the same message; 429 and back-offs
pause every request, except the short back-off of a single filing in the `sec` step (next paragraph).

**When one filing keeps answering HTTP 5xx (M10A4, `sec` step only).** The run skips it, goes on, and asks for it again
at the end of the originals and at the end of the amendments of its quarter (up to about 15 minutes a quarter, with no
output; Ctrl+C works). The final line shows `headers_skipped`, `headers_recovered` and `headers_missing`. If a
filing is still missing, the run stops with exit 5 and
`STOPPED: sec-edgar: HTTP 504 persisted for 2 filing(s) at the end of 2016Q1`: run the same command again with
`--resume`, later if it repeats. The next quarter does not start before that. A message that says
`3 documents in a row failed with HTTP 503 (an outage?)` means that EDGAR itself is in trouble: wait longer first.

**Expected sessions (ESTIMATE, NOT VERIFIED until M10A3 Part B measures the live rate)**, 6.5-hour sessions:

| Step | Requests | N = 1 (measured ~2.8/s on the main store; ~2.38/s for covers on the M10A2 sample) | N above 1 (5-8/s: the range until Part B) |
|---|---:|---|---|
| `sec` (8-K) | ≈764,544 | ≈75.8 h ≈ 12 sessions | ≈26.5-42.5 h ≈ 4-7 sessions |
| `sec-cover-v2` | ≈67,800 | ≈7.9 h ≈ 1.2 sessions | ≈2.4-3.8 h |
| `sec-subtype-docs` | ≈53,300 | ≈5.3-6.2 h ≈ 1 session | ≈1.9-3.0 h |
| **Total** | **≈885,644** | **≈88 h ≈ 14 sessions** | **≈31-49 h ≈ 5-8 sessions** |
