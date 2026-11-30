# QUANT & MODELS — TD-29 / TD-30 remediation — 2026-11-10

## Executive conclusion

**Both defects are remediated in a new, isolated, independently verified artifact.**

```
C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_research_pit_v4_2026-11-10.db
size 132,993,024 bytes · SHA-256 d5e485a62b4692edcfab2c66bcc0d66f1956de570020b6e9dc55206c8958f99a
logical fingerprint c4bfcf946779f9937b9fd12c54228efacb414df7b16c0179f1116a04050e49f0
independent verifier: PASS — 38 checks, 0 FAIL
```

**TD-29 (candle availability).** Every cached candle now has a point-in-time availability,
derived per **field** from the provider's actual semantics:
- the close becomes known when the official session close is published;
- the volume becomes known only after extended hours end.

All 15 candle-derived features were recomputed through the **existing** feature definitions,
with only their inputs corrected. **852–941 values per feature changed.** The verifier found no
post-cutoff candle in any recomputed feature. For the NVDA case, `market.return_1d` goes from
−0.015128 (contaminated) to **0.014847**.

**TD-30 (d1 label).** Neither existing definition is defensible:
- `anchor-v2` starts from a stale close for **53 of 86** after-close events, and its d1 spans
  3 sessions for pre-open events but 2 for weekend events.
- Restricted `anchor-v1` cannot give **623** pre-open events a realized start, and it shares the
  same varying horizon.

So I implemented the **minimum correction of v2**, `pit-session-v1`. It starts at the last close
published before the cutoff, uses the same two SPY closes for the benchmark, and ends at the
close of the session after the reaction session. Every eligible label spans exactly two
sessions. **895 of 1,129** observations are eligible (453 positive / 442 non-positive). The other
234 are excluded with named reasons. One label version is present.

What this does **not** do:
- It does not make T7, or this artifact, *fully* verified.
- Prices are still preserved provider data that cannot be re-obtained independently.
- The close-time rule rests on the empirical evidence in §3. It is not a provider guarantee.

---

## 1. Source inventory and hashes

| Item | Role | SHA-256 | Before / after |
|---|---|---|---|
| T7 `marketlens_research_v3_2026-11-09.db` (92,160,000 B) | **sole data input**, opened `mode=ro`, byte-copied | `00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45` | identical |
| run #19 snapshot (311,365,632 B) | origin of T7's `price_candle_cache` (hashed only, not opened) | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` | identical |
| T6B `marketlens_recovered_v3_2026-11-09.db` | not used | `4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6` | identical |
| T7 attempt-1 `…v3_2026-11-09.building.db` | not used | `d237b2fab708b074b4e38c071b2a83b540873f1f9de5bffaad3669ba6b4f3203` | identical |
| `research/protected_tests/ledger.jsonl` | read for the protected window only | recorded in `remediation_source_inventory` | unchanged (`git status` clean) |

**Are T7's inputs sufficient?** For this task, yes:
- The 15 candle-derived features need only candles. T7 holds all 162,341 cached candles,
  directly preserved from run #19.
- The d1 labels need only daily closes for the instrument and SPY.
- No news, sentiment or event feature was recomputed. Those would need the article archive.
  They are copied unchanged and not candle-derived.

No input gap blocked any computation in scope.

The source inventory, plus the hashes of all nine transformation-code files, is stored inside
the artifact in `remediation_source_inventory`.

---

## 2. TD-29 — root cause

Polygon's v2 aggregate timestamp `t` is the **start** of the aggregate window
(`src/impact/polygon_connector.py` → `datetime.fromtimestamp(t/1000, UTC)`):
- a US day bar is stamped at **New York midnight** (04:00Z in EDT, 05:00Z in EST);
- a crypto day bar is stamped at **00:00Z**.

`FeatureContext.known_candles()` (via `build_view(cutoff, candles, timestamp)`) admitted a
candle once its stamp was ≤ the cutoff. So did `EventStudyEngine.build_study`'s `view.known()`,
which feeds `pre_volatility` and `baseline_*`.

**Every caller audited:**

| Path | Consumes | Remediated |
|---|---|---|
| `compute_features.load_candles` → `FeatureContext` | daily only | 12 phase-8 features |
| `EventStudyEngine._compute_volatility` (`view.known()`) | merged daily+minute | `volatility.pre_volatility` |
| `EventStudyEngine._compute_volume` (`view.known()`) | merged daily+minute | `liquidity.baseline_mean_volume`, `_std_volume` |
| `EventStudyEngine._compute_returns` / `window_bounds` | merged | the labels (TD-30, below) |
| `EventStudyEngine._compute_gap`, `compute_market_regime` | merged / SPY | **not stored as research features** in T7 (`market_regime` is null for all rows), so nothing to recompute. The same defect applies to them and is noted in TD-29 |

No other candle-derived feature exists in T7. This was checked against the full
`research_features` name inventory.

## 3. TD-29 — semantics established from the cache, not assumed

| Question | Evidence (T7 `price_candle_cache`, read-only) | Result |
|---|---|---|
| What does a US stamp mean? | 62,708 of 62,708 US daily stamps are NY midnight of a NYSE session (`USEquityCalendar`); 0 weekend, 0 holiday, 0 wrong-DST stamps | the stamp = the session date |
| Which close is the daily close? | On 85 days the minute tape can discriminate: the daily close lies inside the **16:00 ET** bar on **83**, and differs from the last extended-hours print on **81** | the official regular close |
| Which volume is the daily volume? | 13 fully covered days: daily ÷ Σ all-minute volume = **1.037** (median); daily ÷ Σ regular-session = **1.216** | includes extended hours |
| Crypto | 10,188 daily bars, all at 00:00Z. No crypto minute bar reaches late in a UTC day, so this **cannot be checked against the tape** | stamp + 24 h. This is safe whichever end of the window the stamp marks |
| Early closes | 2025-11-28 (236 bars), 2025-12-24 (277 bars) | 13:00 ET from the calendar |

**Rule `pit-availability-v1`** (`src/marketdata/candle_availability.py`):

| Candle | `close_available_at` | `volume_available_at` |
|---|---|---|
| US equity / SPY day bar | scheduled close (16:00 ET, or 13:00 ET on early-close days, DST via `zoneinfo`, NYSE holidays via `USEquityCalendar`) **+ 15 min** | 20:00 ET **+ 15 min** |
| Crypto day bar | stamp + 24 h | stamp + 24 h |
| Minute bar | stamp + 1 min | stamp + 1 min |
| BVB / unknown venue / non-midnight stamp / non-session date / naive / other interval | **unresolved: never known** | — |

The 15-minute margin only delays availability. It allows for publication of the official
close: 2 of 85 tested days had a close outside the 16:00 bar.

**Result:** 162,341 candles inspected. All 72,896 daily and 89,445 minute candles resolved;
**0** unresolved.

**Implementation.** The builder hands the **existing** engines a corrected input set and
changes no formula:
- a daily candle is included only once its close is published;
- its volume is set to `None` until the day's full volume is published, so it is withheld,
  never zeroed.

The engines' own stamp filter then has nothing left to leak. `technical.rsi_14` still carries
its unsmoothed formula (unchanged, separate task).

## 4. TD-29 — before / after

**892 of 1,129** observations had at least one stamp-known daily candle held back.

| Feature | T7 non-null | New non-null | Values changed (of rows non-null in both) |
|---|---:|---:|---:|
| market.return_1d | 1,096 | 1,096 | 892 / 1,096 |
| market.return_5d | 1,096 | 1,096 | 892 / 1,096 |
| market.return_20d | 1,090 | 1,090 | 887 / 1,090 |
| market.distance_from_ma20 | 1,090 | 1,090 | 887 / 1,090 |
| market.drawdown_60d | 1,096 | 1,096 | 852 / 1,096 |
| volatility.realized_5d | 1,096 | 1,096 | 892 / 1,096 |
| volatility.realized_20d | 1,090 | 1,090 | 885 / 1,090 |
| volatility.percentile_20d | 1,089 | 1,089 | 869 / 1,089 |
| liquidity.relative_volume_20d | 1,090 | 1,090 | 941 / 1,090 |
| liquidity.volume_zscore_20d | 1,090 | 1,090 | 941 / 1,090 |
| technical.rsi_14 | 1,090 | 1,090 | 887 / 1,090 |
| volatility.pre_volatility | 1,095 | 1,095 | 897 / 1,095 |
| liquidity.baseline_mean_volume | 1,080 | **1,095** | 946 / 1,080 |
| liquidity.baseline_std_volume | 1,080 | **1,095** | 946 / 1,080 |
| market.return_60d | *not inspected (protected)* | 833 | — (269 withheld, 27 insufficient history) |

- **Nulls are explicit and attributed.** 33 observations have no candles: the 7 zero-candle
  instruments, plus `para`'s short history.
- **The `baseline_*` volume coverage rises 1,080 → 1,095.** T7 wrote these only when the
  study had a *post-event* candle, a coverage condition that depended on the future. The
  recomputation keeps the existing formula and the existing 20-candle minimum, and drops that
  future-dependent condition.
- **Feature-row status** (`remediation_feature_provenance`, 1:1 with all 37,257 feature rows):

  | Status | Rows |
  |---|---:|
  | recomputed_td29 | 16,131 |
  | recomputed_null | 535 |
  | withheld_protected_d20 | 269 |
  | copied_unaffected | 13,548 |
  | copied_known_defect (TD-31 / TD-32 / peer) | 6,774 |

---

## 5. TD-30 — candidate comparison

All counts below are from T7's 1,069 US-equity observations, read-only.

| Requirement | A `anchor-v2` | B `anchor-v1`, restricted | **C `pit-session-v1`** |
|---|---|---|---|
| Start realized by the cutoff | yes (strictly earlier UTC date) | only where realized: **623** pre-open events have an unrealized daily start | yes, by construction |
| Start economically meaningful | **no** for **53 / 86** after-close events: it skips the same day's published close, so the label contains a session that fully traded before the event | mixed: minute prints for 283 events, daily closes for others | the last published official close |
| Benchmark realized & aligned | SPY looked up at the instrument's base time | same; SPY after-hours prints can misalign | the **same two sessions'** closes; tolerance zero |
| End belongs to a defined window | `_trading_day_end` counts **date stamps** ≥ anchor | same | R1 = the session after the reaction session R0 |
| One interpretation | **no**: 706 pre-open events span **3** sessions, 115 weekend events span **2**, after-close events span 2 or 3 | **no**: pre-open events end 3 sessions after the base, after-close events 2 | **yes**: every one of 895 eligible labels spans exactly 2 sessions (R0, R1) |
| Closures / DST explicit | implicit via stamps | implicit via stamps | NYSE calendar plus `zoneinfo` |

Neither A nor B passes the gate. C is the **minimum correction of A**:
1. Its start uses actual publication time instead of UTC-date comparison.
2. It counts sessions from the reaction session instead of from date stamps.

The abnormal-return formula is unchanged (raw − SPY raw, β = 1). The window offsets are
unchanged too (`d1`: 0 → 1, as `test_anchoring.test_the_end_counts_sessions_not_calendar_days`
already encodes for a Friday-evening event).

### The selected definition, as semantics

> For an event published at information cutoff **C** on a US equity:
> - The **reaction session R0** is the first NYSE session that had **not yet closed** (close +
>   15 min) at C.
> - The label exists only if R0 had **not yet opened** at C. The event must arrive overnight,
>   pre-market, after the close, at a weekend or on a holiday.
> - The **base** is the official close of the session immediately before R0. It is published
>   before C by construction.
> - The **outcome** is the official close of **R1**, the session after R0.
> - `d1.raw_return = close(R1)/close(base) − 1`, and `d1.abnormal_return` subtracts SPY over the
>   same two closes.

**Why intraday events are excluded rather than given another start.** On daily data, no price
both precedes an intraday cutoff and excludes the part of R0 that has already traded. Giving
them a minute-bar start would put a second definition in the same column, which the brief
forbids.

## 6. Label eligibility

| Outcome | Rows |
|---|---:|
| **eligible** | **895** (453 abnormal > 0, 442 ≤ 0) across 273 instruments |
| cutoff during the reaction session (regular hours or 16:00–16:15 ET margin) | 144 |
| crypto: no session close to align with SPY | 55 |
| no instrument daily bar for the base session | 26 |
| venue has no verified rule (BVB) | 5 |
| no instrument daily bar for the outcome session | 4 |
| **total** | **1,129** |

- **Cutoffs:** 2026-07-06T07:00Z → 2026-09-01T21:31Z.
- **Outcome publication:** 2026-07-07T20:15Z → 2026-09-03T20:15Z.
- **Explicit nulls:** every observation has both label rows (`research_labels`, 2,258 rows).
  Excluded rows hold an explicit `null`, and the reason sits in `remediation_label_provenance`.
- **Provenance per observation:** cutoff, R0, base and outcome sessions, both legs' prices and
  publication times, and the three returns.
- **Legacy labels:** all 20,714 legacy v1 labels are **removed** from the new artifact (deleted
  by name, never read). They remain in T7. This includes the protected test's d5/d20 targets.
- **One version only:** `pit-session-v1`.

---

## 7. Independent verification

`src/research/td29_td30_verifier.py` / `scripts/verify_td29_td30_research_database.py`.

**What is independent:**
- It imports only the standard library and `zoneinfo`. A test parses its imports and fails on
  any `src.*`.
- Its NYSE calendar is an **explicit 2025–2026 table** of closures and early closes, not the
  rule-based calendar. A test proves the two agree on every day from February 2025 to December
  2026. The table also knows the 2025-01-09 unscheduled closure, which the rules calendar
  cannot know.
- Every one of the 15 feature formulas is **re-implemented** from its written definition, with
  exact rational variances so that ties stay ties.
- Labels are rebuilt from `price_candle_cache`.

**What is shared, and therefore NOT independently established:**
- the *specification*: close + 15 min, volume at 20:15 ET, crypto + 24 h, and the
  `pit-session-v1` semantics;
- the input prices.

The verifier proves that the artifact implements the specification on that data. It does not
prove the provider's semantics beyond the §3 evidence.

**Run on the published artifact: PASS, 38 checks, 0 FAIL.** Key results:

| Check | Result |
|---|---|
| availability re-derived for every candle | 0 mismatches of 162,341 |
| recomputed features re-performed (all observations, all 15) | 0 mismatches |
| latest feature input published by the cutoff | 0 violations |
| no available candle over-excluded (tightness) | 0 |
| NVDA `obs-8adbf7ace6e8b879` `market.return_1d` | 0.014847 = close(31 Aug)/close(28 Aug) − 1, not −0.015128 |
| values that differ from the stamp-based (old-rule) computation | 9,824, informational |
| protected predictor withheld in window | 269 withheld, 0 violations; window equals the ledger's |
| label eligibility / values / sessions reconstructed | 0 / 0 / 0 mismatches |
| both legs: base ≤ cutoff < R0 open, outcome > cutoff, same sessions | 0 violations |
| one label version, only d1 names | yes |
| copied data | `research_observations` (1,129) and 20,322 non-candle feature rows identical to T7; `price_candle_cache` content-identical |
| referential | no orphaned observation ids in four tables; every `event_id` resolves; feature provenance is 1:1 |
| SQLite | `integrity_check` ok, `foreign_key_check` empty. TD-27 still applies: only 4 of 44 tables declare foreign keys, so the anti-joins above are the real check |

The builder runs the same verifier on its temporary file and renames only on PASS.

**Two real defects the verifier caught in my own first attempts:**
1. The trial build was **refused**, and its temp kept as evidence. Nine
   `volatility.percentile_20d` values differed by exactly one rank, because the verifier's
   naive standard deviation broke ties differently from the definition.
2. The verifier had also omitted the definition's **6-decimal rounding** of realized
   volatility, which makes near-equal windows tie.

Both were fixed in the verifier, not by loosening the comparison, and the result is now exact.

---

## 8. Tests

| File | Tests | Covers |
|---|---:|---|
| `tests/marketdata/test_candle_availability.py` | 24 | before / after / **exactly at** the close boundary, the NVDA case, the extended-hours volume lag, DST (winter, spring-forward, fall-back, wrong-offset stamp), weekend, holiday, early closes, crypto UTC days, minute bars, mixed daily+minute, BVB / interval / naive unresolved, unresolved never known |
| `tests/impact/test_session_labels.py` | 20 | pre-market / after-close / weekend / holiday / at-publication / DST / early-close timings, **one interpretation** (every label spans R0 + R1), legs aligned, base ≤ cutoff < outcome, intraday and margin exclusions, crypto / BVB, missing bars named not filled, unresolvable stamps unused, **the two v2 defects reproduced** |
| `tests/research/test_td29_td30_remediation.py` | 33 | synthetic T7 with an NVDA replica: build plus **independent PASS**, source unchanged, no sidecars, contaminated values gone, after-close volume withheld, minute bars in phase-6, crypto day lag, explicit nulls, copied / defect flags, protected predictor withheld and recomputed outside, no d5/d20 labels, refusal before writing when the ledger window is missing, one label version, reasons for every exclusion, **identical logical fingerprint across builds**, refusals (existing out, existing temp, wrong hash), failed verification keeps temp and publishes nothing, read-only source, **five tampering cases the verifier catches**, verifier import independence, explicit-vs-rules calendar agreement |

**Focused: 77 tests (24 + 20 + 33), OK.**
**Full suite (`PYTHONPATH=src python -m unittest discover -s tests -t .`): Ran 6,121 tests in
687.8 s — OK (skipped=1)**, exit 0, 0 failures, 0 errors. Arithmetic: 6,044 after the first
baseline + **77** = **6,121**. No test was weakened or skipped to get a green result.

---

## 9. Reproducibility

```bash
PYTHONIOENCODING=utf-8 PYTHONPATH=src python scripts/build_td29_td30_research_database.py --out <NEW path>.db --report <NEW path>.json
```

```bash
PYTHONIOENCODING=utf-8 PYTHONPATH=src python scripts/verify_td29_td30_research_database.py --artifact <path>.db
```

- **Atomic build.** The builder refuses an existing output or temp file, a T7 whose hash
  differs, a changed run #19 snapshot, and a ledger without the protected window. It writes
  `<out>.building`, verifies it, and renames only on PASS.
- **Deterministic.** The run id is derived from the input hash and rule versions. The only
  wall-clock value is `remediation_run.created_at`, which the fingerprint excludes **by name**.
- **Proven on the real data.** A second, independent full build from T7 (to a scratch path,
  since deleted) produced the **same logical fingerprint** `c4bfcf94…49f0` and also verified
  PASS. Its file SHA-256 differed (`c4d29d43…`), as expected, because only `created_at`
  differs.
- **Build report:** `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json`.

---

## 10. Known limitations and remaining risks

1. **The close-time rule is empirical.** It rests on 85 discriminating days, 2 of which were
   outside the 16:00 bar, plus a conservative 15-minute margin. A late official close beyond
   16:15 ET would be admitted early. The crypto rule could not be tested against the tape.
2. **Intraday events have no d1 label** (144), and neither does crypto (55). Any study
   needing them must use a separately named intraday definition, never this column.
3. **Extended-hours trading** between the base close and an after-close or pre-market cutoff
   is inside the label window and was observable. The label measures close to close, as
   stated.
4. **Copied features keep their own issues.** TD-31 (two constant event features) and TD-32
   (fused final-state confidence) remain, flagged `copied_known_defect`. News and sentiment
   features are copied, not recomputed. Their availability rests on article `published_at`,
   since `ingestion_time` is null everywhere.
5. **Legacy tables are not remediated.** `event_studies`, `event_study_returns`,
   `event_study_volume` and `event_study_volatility` are copied legacy anchor-v1 output,
   marked so in `remediation_table_status`. They must not be used for labels or features.
   The other d-windows (d3–d20, intraday) are **not** in the artifact.
6. **Phase-6 `pre_volatility` and `baseline_*` keep the existing formula's resolution mixing.**
   The formula runs over a merged daily+minute series. Only its availability was fixed.
7. **The same defect is live in the production code paths** (`compute_features`,
   `build_event_studies`, `window_bounds`, `_compute_gap`, `compute_market_regime`).
   **Production was not touched.** Whether to switch those callers to the new availability
   rule is a separate, owner-approved change.
8. **TD-21 still applies.** The artifact sits on the same 91 %-full volume as everything else
   (about 12 GB free).
9. **T7 remains PARTIALLY VERIFIED.** The new artifact inherits that status for every price and
   every copied value.

---

## 11. Files

**Created**
- `src/marketdata/candle_availability.py`
- `src/impact/session_labels.py`
- `src/research/td29_td30_remediation.py`
- `src/research/td29_td30_verifier.py`
- `scripts/build_td29_td30_research_database.py`
- `scripts/verify_td29_td30_research_database.py`
- `tests/marketdata/test_candle_availability.py`
- `tests/impact/test_session_labels.py`
- `tests/research/test_td29_td30_remediation.py`
- `docs/QUANT_MODELS_TD29_TD30_REMEDIATION_2026_11_10.md` (this report)
- `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json`
- artifact `…\MarketLensRecovery\marketlens_research_pit_v4_2026-11-10.db`

**Modified**
- `docs/TECHNICAL_DEBT_REGISTER.md` (append only, prefix hash proven)

**No existing source file was modified.** In particular, `anchoring.py`, `calendar.py`,
`library.py`, the engines and `compute_features.py` are unchanged.

## 12. Confirmations

- No production database opened.
- No network, IBKR, broker, market-data, workflow or pipeline call.
- No model trained, tuned or promoted. No signal, order, allocation or position.
- No change to the protected D20 experiment or its ledger. Its predictor was withheld inside
  the window and never read from T7; its d5/d20 targets were deleted from the copy unread.
- T6B, T7, the attempt-1 file, run #19 and the preserved snapshots are byte-identical.
- No canonical identity changed; the fingerprint scheme was not activated.
- Nothing committed, pushed, reset, stashed or discarded. Branch `fix-historical-retention`,
  HEAD `f224abc`.
- No further phase started.
