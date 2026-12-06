# M08 Part B — database diagnostics, owner view and local page (after O-M08-12 (a))

| Item | Value |
|---|---|
| Decision | O-M08-12 (a), 2026-12-06: `denylist-reader-v2` is the harness |
| Copy | `_m08_realdata\20261206T122939Z\pristine\marketlens-18535b42….db`, read-only file; the same copy as `HARNESS_ACCEPTANCE.md` |
| Access | Only through `DenylistReader` (v2), protection rule v2 in every query. Scripts are outside the repository in `_m08_helpers\partb\`: `diagnostics.py`, `diagnostics2.py`, `build_public_page.py`. Their JSON output is in `_m08_realdata\…\reports\` |
| Printed | counts, dates, weekdays, state labels, column and run names only; no stored value, feature name or protected identifier |
| Integrity | SHA-256 of the copy unchanged after every script (VERIFIED). Denied operations: 0 in every diagnostic run |
| Stages run | none |

## B2 — signals (run 47634219165)

| Question | Answer | Tag |
|---|---|---|
| Are the 629 duplicates by design? | **Yes.** A duplicate is the same strategy, versions, instrument and information state (`src/signals/engine.py`). It is counted and not written, so regenerating over unchanged information is idempotent: 632 candidates = 3 created + 629 duplicates | VERIFIED (code, log) |
| Why did the first new-code run (47183532210, 2026-12-03) create 0? | Its 629 candidates were **628 duplicates and 1 suppressed** (the model abstained). No candidate carried a new information state that was not abstained. The database holds that one row as `suppressed` (created 2026-12-03), with 1 suppression reason | VERIFIED (log, database) |
| Rows of the run day (2026-12-06) | 3 created, all `signal-identity-v2`. 2 `active`; 1 `superseded`, by another signal created the same day. That is the log's "inlocuite: 1" | VERIFIED (database) |
| Does any signal link to a protected model (rule v2)? | **No.** 0 of the run day's signals are excluded by the rule-v2 predicate; the 7 most recent creation days also show 0 excluded | VERIFIED (database) |
| Informational (addendum §2.9) | The signals are generated from a model whose verdict is FAILED. Not a code change and not an owner question | REPORTED (owner addendum) |

## B3 — feature revisions: steady state or churn?

Revisions kept by rule v2. A further 1,365 rows in `research_feature_revisions` are excluded by the rule and were
neither counted below nor read.

| Run | Writer | Revisions | Value changed | `source` only changed | Only the calculation text changed |
|---|---|---|---|---|---|
| 2026-12-03 19:19 (first new code) | stage 6 `build_research_observations` | 188 | — | 188 | — |
| 2026-12-03 19:19 | stage 7 `compute_features` | 31,304 | 12,469 (1,362 observations) | 189 | **18,646** |
| 2026-12-06 09:50 | stage 6 | 193 | 4 (volatility) | 189 | 0 |
| 2026-12-06 09:51 | stage 7 | 233 | 41 (market 20, volatility 11, liquidity 6, technical 4) | 192 | 0 |

`as_of` and `feature_version` changed on 0 rows in every run. There are no label revisions (`research_label_revisions`:
0 rows).

**Finding — churn, and a defect: stages 6 and 7 flip the `source` of one `event.*` feature every run.**

- On 2026-12-06 stage 6 changed the `source` of 189 rows of one `event.*` feature (one feature, 189 observations).
  Stage 7 then changed it back: on **189 of 189** rows, stage 7's new digest equals the digest stage 6 started from.
- On 2026-12-03, likewise: 188 of 188 rows have stage 7's previous `source` equal to stage 6's new one, and the
  reverse.
- Across runs, stage 6 of 2026-12-06 undid stage 7 of 2026-12-03 on **189 of 189** rows.
- The value never changes. The append-only revision table gains about 380 rows a run and will keep growing. After
  two runs those rows sit at revision 4.

VERIFIED (database, counts of digest equality only).

**The rest of the steady state:** 41 + 4 value changes a run, with `as_of` unchanged, in the price-derived namespaces.
They fit new price bars filling lookback windows (stage 4 of the same run wrote 300 daily and 2,643 minute rows).
NOT VERIFIED row by row.

**The first new-code run:** 18,646 rows changed only in a field outside value, `as_of`, `source` and
`feature_version`. The only remaining digested field is the calculation text, so this is a one-time re-stamp by
the new code (an inference from the digest columns). 12,469 rows changed value on 1,362 observations; their cause
is NOT VERIFIED.

**Not fixed.** The addendum's "defect conditions as before" refers to the original brief, whose Part B text this
session does not have. It also allows stage-script changes only for P20 and P21. Under the stricter reading, M08
records the defect and changes no stage. Owner question **O-M08-15**.

## B4 — stage 3 deletions (run 47634219165)

| Check | Value | Tag |
|---|---|---|
| Staged manifest of populate run `run-f09e95751ad7d84c700b5880` (`pipeline_run_staging`) | recipe `populate-manifest-v2`; produced 133, retained 100, **deleted 0** (`deleted_count` 0); links 133 | VERIFIED |
| Run state | `populate_events`: `confirmed` | VERIFIED |
| `events` now | 233 = 133 produced + 100 retained | VERIFIED |
| Every staged run in the database | 2 staging rows, total deletions **0** | VERIFIED |

**Confirmed: 0 deletions.** The 100 retained reports are those whose source article is archived; the log shows
"100 PASTRAT: articolul sursa e arhivat".

## P20 — `SPY` minute data

| Check | Value | Tag |
|---|---|---|
| `price_fetch_outcomes`, `benchmark-spy` 1m | 1 `forbidden` (HTTP 403), 4 `ok`, 1 `ok_empty`; all attempted 2026-12-06 (the table records attempts since M03) | VERIFIED |
| The forbidden range | 2026-12-06 08:34 → **10:44**, attempted at 09:50 | VERIFIED |
| Interpretation | The range is centred on **09:39**, the run's start: the display-only "now" anchor ± the minute margin. It ends after the attempt time, on the current day. This **confirms** the root cause in `POLYGON_DIAGNOSIS.md` | VERIFIED (database) + code |
| Every forbidden fetch in the database | 1, and the only one (1m, 1 instrument) | VERIFIED |
| `SPY` minute bars | 49,359 bars on 99 days, 2026-07-06 → 2026-12-05; daily bars 277, 2025-10-29 → 2026-12-04 | VERIFIED |
| Days with other instruments' minute bars but none for `SPY` | **9 of 108**: 2026-08-02, 08-08, 08-15, 08-22, 08-23, 09-07, 09-19, 10-04, 11-14. Each is a Saturday or Sunday, except 09-07 (Monday, US Labor Day). Every one has 1–2 recorded `SPY` minute requests; on these days only round-the-clock markets have minute bars | VERIFIED (dates); holiday REPORTED |

**Conclusion.** No US trading day lacks `SPY` minute bars, and the only 403 is the current-day request that P20
removes. O-M08-13 is therefore expected to need no action. Confirm on the first full run after the merge
(`POST_MERGE_WATCH.md`).

## B6 — owner view on the real copy

`scripts/build_owner_dashboard.py --db <copy> --ledger <ledger copy>`, output `…\marketlens\_owner_view\owner_view.html`
(outside every git working tree; never committed).

- Result: exit 0; 144,503 bytes; **0 NEVER hits; 0 items withheld; 0 denied reads; 0 sections withheld**.
- Section 7 shows all 15 moved sections:
  - signals (40 rows);
  - outcomes (2 tables);
  - attribution (2 tables);
  - memory (3 tables);
  - ratings (one table, first 50 companies);
  - the legacy recommendations;
  - the eight P10 sections (available or empty);
  - cached prices.
- One rendering fix during B6: ratings (a dict per company) are now one table, not one table per company.

TESTED (real copy, read-only).

## B8 — public page built locally from the real copy (P13 measurement)

`_m08_helpers\partb\build_public_page.py` calls `DashboardGenerator().generate_report(conn=…, watchlist=…)` exactly
as stage 16 does. Differences from the real stage:

- it runs on the reader's connection;
- it writes to `…\_m08_realdata\…\B8_page\` (outside the repository; never `docs/`);
- stage 16 itself was not run.

The reader denies `PRAGMA page_count`, which `_collect_health` uses for the database size (a correct denial: only
`table_info` is allowed). The helper therefore answers the two size pragmas as "unavailable" without reaching the
database, and the page shows no size. No reader change.

| Check | Value |
|---|---|
| NEVER hits (`pe.never_hits`, and `scripts/public_exposure_audit.py --file`) | **0** (1 INFO: the rule name) |
| OWNER-ONLY sections or fields present | **none** (0 of 14 sections, 0 of 9 fields); 23 entries listed as unpublished; 0 instrument-named patterns left |
| Denied reads | 0 |
| **P13 size** (`--sizes`) | **423,313 bytes raw** (was 800,412 at `a7a5cc7`), gzip 85,758. Template 271,498, data 151,815. Largest data keys: `experiments` 74,085, `universe` 33,889, `memory` 13,250. Target 350 KB: **not met**, so the data-file split is still needed (deferred, P13) |

TESTED (real copy, read-only). Evidence tags as marked; nothing here is evidence of predictive or trading value.
