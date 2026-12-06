# M08 Part B: Polygon `SPY` 403 diagnosis (owner decision P20, addendum §2.5)

**Scope and rules.** No API call was made. No key was read or printed. No vendor, plan or secret was changed. The
inputs were the code, the public Actions logs of four runs (saved outside the repository under
`_m08_realdata/<run>/reports/B1/`), the existing register entry TD-25, and the vendor's public documentation. The
database part ran after owner decision O-M08-12 (a), through `denylist-reader-v2`.

## What the log shows (run 47634219165, 2026-12-06, the only full run of the four)

| Line (stage 4, `cache_price_candles.py`) | Value |
|---|---|
| `Polygon minute fetch failed for 'SPY': HTTP Error 403: Forbidden` | **1** occurrence. 0 in the other three runs, which skipped stage 4 (refresh runs) |
| Benchmark (SPY) | 1 daily request, **6 new minute requests** |
| Minute requests, all instruments | 12 new, 159 already cached |
| Minute rows written | 2,643 |
| Instruments without events added (`--include-unstudied`) | 4 |
| "of which skipped (not covered by Polygon)" | **32**. This is not a subset of the 4 above: see defect 2 |

Evidence tag: VERIFIED (public log, counts only).

## Root cause (probable)

1. **Display-only anchors reach the benchmark.** Before this change, `cache_benchmark` requested `SPY` minute bars
   around **every** anchor of every instrument. That included the display-only anchors at "now", which exist only
   to keep a recent daily price series for the dashboard. So every full run asked for `SPY` minute bars for the
   **current day**. VERIFIED (code reading: `main` built `all_anchors` from every entry, `display_only` included,
   and passed them to `cache_benchmark`).
2. **The plan does not serve the current day.** The vendor (Polygon, now Massive) documents that its Basic plan
   gives end-of-day access: data for the current day is not available before the day ends, and such a request is
   answered `403`. REPORTED (vendor knowledge base). The plan in use was not read or checked: no key, no account
   page.
3. Together, these explain TD-25's pattern: **exactly one** `SPY` minute 403 on every full run, and none on refresh
   runs. REPORTED/consistent; the request that failed is not named in the log (the connector logs the ticker only).

**Database check (after O-M08-12 (a); `DIAGNOSTICS_B2_B4_P20_B6_B8.md`):**

- the single `forbidden` fetch in `price_fetch_outcomes` covers 2026-12-06 08:34 → 10:44. It was attempted at 09:50
  and is centred on the run's start (the "now" anchor). This **confirms** points 1 and 3 (VERIFIED);
- `SPY` minute bars cover 99 days, 2026-07-06 → 2026-12-05;
- the 9 days on which other instruments have minute bars and `SPY` has none are all weekends or US Labor Day. Each
  has a recorded `SPY` request. So no US trading day lacks benchmark minute bars (VERIFIED);
- which intraday labels used the benchmark was not re-checked row by row (NOT VERIFIED). No gap on a trading day was
  found.

## What changed (code, P20; tests TESTED in the data-free dev copy)

- **Defect 1, benchmark anchors.** `cache_benchmark(..., minute_anchors=None)` now takes the minute anchors
  separately. `main` passes only the **event** anchors (`display_only` entries excluded). Daily `SPY` bars still
  cover every anchor. Without the parameter, the old behaviour is kept. Tests: a fake connector shows minute requests
  only around event anchors, and a source check on `main` (`tests/safety/test_m08_part_b.py`, `TestP20Benchmark`).
  The change was not run against Polygon: no API call. Whether the 403 disappears on the next full run is **NOT
  VERIFIED** until that run (`POST_MERGE_WATCH.md`).
- **Defect 2, misleading message.** The line "of which skipped (not covered by Polygon)" now reads "Instruments
  WITHOUT events NOT ADDED (not covered by Polygon)". It is not a subset of the line above it. Test: a dry run on a
  synthetic database with 3 unstudied instruments shows added + skipped = 3 and no "of which"
  (`TestP20SkipMessage`).
- No connector, vendor, plan, key or secret change. No stage was run.

## Owner question O-M08-13 (see `OWNER_QUESTIONS.md`)

If `SPY` minute bars are still missing for event days after the anchor fix, what should be done? Options and
costs:

| Option | Cost | Effect |
|---|---|---|
| (a) Accept the plan's limits; mark intraday benchmark coverage as insufficient where bars are missing, and exclude those labels with a named reason (never impute) | none | Intraday windows lose rows. Daily windows unaffected |
| (b) A free alternative source for `SPY` minute bars | none in money; a vendor and terms review | Not identified or evaluated here (no vendor change in M08) |
| (c) A paid Polygon/Massive stocks plan: Starter $29, Developer $79 or Advanced $199 per month | per month | REPORTED (vendor's published plans, read 2026-12-06, not re-checked). Which plan covers what is not verified here |

A vendor notice of a timestamp change dated 2026-12-07 was seen during the research. Its content and any effect on
`src/impact/polygon_connector.py` are **NOT VERIFIED**.

## Evidence tags

VERIFIED (log counts, code reading) · TESTED (P20 unit tests, dev copy, 2026-12-06) · REPORTED (vendor documentation
and prices) · VERIFIED (database: the forbidden range, coverage days) · NOT VERIFIED (effect of the fix on a real run, the 2026-12-07 notice).
