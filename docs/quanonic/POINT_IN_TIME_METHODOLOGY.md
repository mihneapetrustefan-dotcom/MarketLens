# Point-in-time methodology

> Canonical page for every temporal-correctness contract: `pit-availability-v1`, `pit-session-v1`,
> `pit-study-v1`, `price-basis-v1`, `pit-features-v1`, outcome method `v2`, availability timestamps,
> decision cutoffs, reaction sessions, horizons, `resolved_at`, input digests, exclusion reasons,
> final-bar rules and corporate-action vintages — and what remains look-ahead-biased on the legacy path.
> Primary source: `docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md` (local, uncommitted).

## 1. The principle

`src/pointintime/view.py` states the rule the whole platform rests on:

| | Meaning | Allowed use |
|---|---|---|
| **Information set at T** | what was knowable at T | may drive a decision (features, model input) |
| **Outcome after T** | what happened later | may **only** evaluate that decision (labels, outcomes) |

A `PointInTimeView` anchored at T raises `LookAheadViolation` on any read timestamped after T — a
barrier, not a convention. [VERIFIED; TESTED: `tests/pointintime/test_view.py`]

The later contracts below exist because "timestamped after T" turned out to be the wrong test for
price bars: a bar's **stamp** is not the moment its values became known.

## 2. Status: two paths side by side

| Path | Labels | Studies | Features | Training | Outcomes | Deployed? |
|---|---|---|---|---|---|---|
| **Legacy (scheduled default)** | `v1` in `research_labels` | `src/impact/engine.py` (stamp-based) | `pit-availability-v1` in local code; legacy on GitHub | `--label-version v1` | method `v1` | Yes (legacy) |
| **Point-in-time (opt-in)** | `pit-session-v1` in `pit_event_labels` | `pit-study-v1` | `pit-availability-v1` + `pit-features-v1` | `--label-version pit-session-v1` | method `v2` | **No** — local, uncommitted, gated by `QUANT_PIT_PATH` (not set) |

Both paths write side by side; nothing legacy is rewritten. Adopting the PIT path is an
**OWNER DECISION** ([ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md](ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md)).

## 3. `pit-availability-v1` — when a candle became knowable

Source: `src/marketdata/candle_availability.py` (`AVAILABILITY_RULE_VERSION`). Origin: TD-29.

* Polygon's aggregate stamp `t` is the **start** of the window; a US day bar is stamped at New York
  midnight. The legacy engines treated a candle as known once its stamp ≤ cutoff, so a pre-market or
  intraday event "knew" a close that had not happened (TD-29: 880 of 1,096 T7 observations). [REPORTED]
* Rule, per field:

| Field | Available at |
|---|---|
| US equity daily **close** | scheduled session close (16:00 ET, 13:00 ET on early-close days; DST via `zoneinfo`) **+ `CLOSE_DISSEMINATION_MARGIN` (15 minutes)** |
| US equity daily **volume** | 20:00 ET (end of extended hours) + 15 minutes — daily volume includes extended hours |
| Crypto daily bar | stamp + 24 h (UTC day); not verifiable against the minute tape — reported as such |
| Minute bar | stamp + 1 minute |
| Anything unresolvable (non-midnight stamp, non-session date, BVB/unknown venue, unsupported interval) | `None` with a named reason = **never known at any cutoff** |

The margin can only make a value later, never earlier. [VERIFIED; TESTED: `tests/marketdata/test_candle_availability.py`]

## 4. `pit-session-v1` — the label definition

Source: `src/impact/session_labels.py` (`LABEL_DEFINITION`). Origin: TD-30.

For an event published at information cutoff **C** on a US equity:

1. The **reaction session R0** is the first NYSE session not yet closed (close + margin) at C.
2. The event is **eligible only if R0 had not yet opened at C** — overnight, pre-market, after the
   close, weekend or holiday. Events during regular hours or inside the close-dissemination margin
   are **excluded with that reason** (no realized price both precedes C and excludes the traded part
   of R0 on daily data).
3. **Base** = official close of the session immediately before R0 (published before C by construction).
4. **Outcome for `dN`** = official close of **R_N**, the N-th session after R0.
5. **Benchmark (SPY)** uses the official closes of exactly the same two sessions (zero alignment tolerance).
6. `raw = close(R_N) / close(base) − 1`; `abnormal = raw − SPY raw` (market-adjusted, beta 1).

Consequences that must be stated wherever labels are used:

| Window | `sessions_after_reaction` | `sessions_in_interval` |
|---|---|---|
| `d1` | 1 | **2** (R0 and the next session) |
| `d3` | 3 | 4 |
| `d5` | 5 | 6 |
| `d10` | 10 | 11 |

Both counts are stored with every label so the name cannot be misread. This is the existing
definition also used by the research database and the protected D20 design; it was not changed.
Crypto and BVB are excluded with named reasons. [VERIFIED; TESTED: `tests/impact/test_session_labels.py`]

## 5. `pit-study-v1` — the point-in-time event study

Source: `src/impact/pit_study.py`; stage `scripts/build_pit_labels.py` (6b, opt-in).

* Labels are resolved **only** through `resolve_session_label` (`pit-session-v1`), once per window:
  **d1, d3, d5, d10. d20 is never produced** (it is the target of the protected D20 experiment).
* Three guards the legacy path lacks:
  * **Availability** — a close is used only once published; volume only after extended hours.
  * **Finality** — a bar fetched before its own close was published is a partial snapshot and is
    never used as an official close (the cache never overwrites stored bars).
  * **Basis** — prices from different split vintages are never combined (`price-basis-v1`).
* Pre-event baselines use only sessions published before the cutoff (`BASELINE_SESSIONS = 60`).
* Each label is `resolved`, `pending` (outcome session not yet in the data) or `excluded` (with a
  reason). Nothing is filled, shifted or estimated.
* Every row stores its sessions, both counts, availability times, `resolved_at` and an **inputs
  digest**. Resolved labels are **immutable**; a differing recomputation goes to
  `pit_label_revisions`.
* `METHODOLOGY` in `pit_study.py` records `study_version`, `label_definition`,
  `availability_rule`, `price_basis_rule`, windows, `baseline_sessions`, `min_baseline_sessions`.

Named exclusion reasons (exact constants):

| Constant | Module | Meaning (abridged) |
|---|---|---|
| `EXCLUDE_DURING_SESSION` | `session_labels.py` | cutoff during the reaction session (regular hours or close-dissemination margin) |
| `EXCLUDE_NOT_US_EQUITY_CRYPTO` | `session_labels.py` | crypto: no session close to align with SPY |
| `EXCLUDE_NOT_US_EQUITY_OTHER` | `session_labels.py` | venue has no verified session calendar or close-time rule (e.g. BVB) |
| `EXCLUDE_NO_BASE_BAR`, `EXCLUDE_NO_OUTCOME_BAR` | `session_labels.py` | missing instrument bar for base / outcome session |
| `EXCLUDE_NO_BENCH_BASE`, `EXCLUDE_NO_BENCH_OUTCOME` | `session_labels.py` | missing SPY bar for base / outcome session |
| `EXCLUDE_UNRESOLVABLE` | `session_labels.py` | outcome session beyond the available calendar horizon |
| `EXCLUDE_BAD_PRICE` | `session_labels.py` | non-positive or missing price |
| `EXCLUDE_BAR_NOT_FINAL` | `pit_study.py` | a required bar was fetched before its session's close was published |
| `EXCLUDE_NO_BASELINE` | `pit_study.py` | insufficient point-in-time history for the pre-event baseline |
| `EXCLUDE_BASIS_BREAK` | `price_basis.py` | the two prices were fetched on different adjustment bases | [VERIFIED; TESTED: `tests/impact/test_pit_study.py` (26),
`tests/scripts/test_build_pit_labels.py` (10)]

## 6. `price-basis-v1` — corporate-action vintages

Source: `src/marketdata/price_basis.py`. See [DATA_PROVENANCE_AND_SOURCE_CATALOG.md §5](DATA_PROVENANCE_AND_SOURCE_CATALOG.md#5-prices-and-corporate-actions).
In short: a recorded inconsistent vintage check is a basis break at a time T; two prices may be
combined only if no break lies between their `fetched_at` values; unknown `fetched_at` with a break
present = crossing (fail closed). Locally, `cache_price_candles.py` now keeps new-basis bars whole in
`price_candle_vintages`, does not extend the main series and does not record the request as coverage;
SPY is checked the same way. **Instruments with a break stop advancing until re-based — an OWNER
DECISION.** [VERIFIED; TESTED: `tests/marketdata/test_price_basis.py` (13)]

## 7. `pit-features-v1` — the feature policy shared by training and scoring

Source: `src/modeling/dataset.py` (`PIT_FEATURE_POLICY`; legacy `all-numeric-v1`). Excluded, with
the reason recorded per row:

| Exclusion | Reason constant |
|---|---|
| Legacy Phase 6 statistics that include the event session (replaced by `volatility.pre_volatility_pit`, `liquidity.baseline_mean_volume_pit`, `liquidity.baseline_std_volume_pit`) | `REASON_PHASE6` |
| Final fused-state features `event.confidence`, `event.quality_confidence`, `event.independent_source_count` (may include reports after the cutoff — TD-32) | `REASON_FINAL_STATE` |
| Feature-store rows computed before `pit-availability-v1` was applied | `REASON_UNTAGGED` |
| Any feature whose `as_of` is after the observation's cutoff | `REASON_AS_OF` |

`dataset.pit_exclusion_reason` and `pit_baseline_features` are used by **both** training and
`src/modeling/inference.py`, removing training/serving skew (M5). [VERIFIED]

## 8. Purging, embargo and `resolved_at` in validation

`walk-forward-v1` (`src/modeling/walk_forward.py`) excludes, per row and per fold, with reasons
`label_unresolved` (label not yet resolved at the test boundary — exact, from `resolved_at`),
`embargo`, `shared_information` (shares an event, report or article with a test row),
`missing_features`. `verify_fold` re-derives every rule independently. The legacy single split
(`src/modeling/splits.py`, used by `train_models.py --validation single`) purges by label end date
with `EMBARGO_DAYS = 6.0` (`scripts/train_models.py`); the 2026-11-12 fix purges
training rows whose `research_labels.measured_at` is not before the first test cutoff.
Detail: [MODELING_AND_EVALUATION.md](MODELING_AND_EVALUATION.md).

## 9. Outcome method `v2` — point-in-time outcomes

Source: `src/outcomes/measurement_v2.py` (`OUTCOME_METHOD_VERSION_PIT = "v2"`); `v1` stays the default.

| Aspect | `v1` | `v2` |
|---|---|---|
| Reference price | first bar **stamped** at/after the cutoff → skips the claim's own session for pre-market/intraday claims | first official close **published** at/after the cutoff |
| Horizon `Nd` | "the next N bars in the cache" (a missing bar shifts the window silently) | exactly N calendar sessions; missing bar → `PENDING` or `INSUFFICIENT_DATA`, never substituted |
| Excursions (MFE/MAE) | include the reference bar's own high/low | sessions after the reference only |
| Forecast error | one forecast scored against every horizon | scored only on its own horizon and target; for `pit-session-v1` models, on the label's own interval |
| Benchmark | none | SPY leg over the same sessions → abnormal return |
| Rescoring | `--rescore` overwrote settled rows | never overwrites; differences appended to `outcome_measurement_revisions` |
| Reproducibility | — | `inputs_digest` on every row; decision timing `before_window`/`during_window`/`after_window` |

[VERIFIED; TESTED: `tests/outcomes/test_outcome_method_v2.py` (32)]

## 10. What remains look-ahead-biased on the legacy path

The **scheduled default** still runs stages 5–6 (`build_event_studies.py`,
`build_research_observations.py`) on `src/impact/engine.py`, which treats a daily bar as known from
its New York-midnight stamp. Reproduced defects (quant engine report §2.1):

| # | Defect |
|---|---|
| L1 | `price_before` is the event day's own close for events between midnight and the published close |
| L2 | pre-event volatility includes the event session |
| L3 | pre-event volume baseline includes the event session |
| L4 | `dN` ends one session later for a pre-market event than for an after-close one (two horizons, one name) |
| L5 | a bar fetched before its close is used as an official close |
| L6 | "post volatility" spans every later bar, so it changes as the cache grows |

Default training (`--label-version v1`) learns on these labels, so its evidence — walk-forward in
the local code, single split in the committed `[HEAD]` workflows — is measured on look-ahead-biased
targets. Historical scheduled results are **not comparable** with any
PIT result (labels L1–L4, baselines on a different population M2, invalid regression baseline M3).
Stored `v1` outcomes may be mis-measured (wrong reference date, cross-horizon error);
`suspect_reference_gaps()` counts them read-only. [REPORTED: quant engine report, 2026-11-12 report]

## 11. Earlier label methods (historical)

* `anchor-v1` / `anchor-v2` (`src/impact/anchoring.py`, Phase 25.9B): two reproducible anchor methods.
  `anchor-v2`'s base can skip an already-published event-day close for 16:00–20:00 ET events, and both
  end windows by comparing session date stamps; `pit-session-v1` replaced both for new work.
  `anchor-v2` labels (`scripts/build_anchor_v2_labels.py`) are written **beside** `v1` with distinct
  names and feed the protected D20 readiness checks (`src/impact/label_readiness.py`).
* TD-29/TD-30 were first remediated in an **isolated artifact** (`src/research/td29_td30_remediation.py`)
  before the scheduled-path transformation of 2026-11-13.

## 12. M03 point-in-time versions (2026-11-20/29)

**Status: implemented locally, committed only locally, not deployed.** Verification: hermetic test modules run in a disposable copy (`TESTED`) and static checks; results in [`docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md`](missions/M03_writers_and_data_correctness_2026_11_20/00_MISSION_REPORT.md). Nothing here ran against a real or protected database, a broker or the network, and no workflow selects a new version.

| Version | Rule | Default? | Where |
|---|---|---|---|
| bar finality (QB-062) | a daily bar fetched before its official close (or before its extended-hours volume is complete) is not final and is not stored | **default** (cache) | `scripts/cache_price_candles.py` |
| `valuation-v2` (QB-067) | a valuation/backtest mark reads the latest bar whose **close** was knowable (`close_available_at` ≤ moment); a bar with no verified close rule is never used | opt-in; in the backtest/paper fingerprint only when not v1, so every v1 identity is unchanged | `src/backtest/calendar.py`, `src/backtest/engine.py`, `src/portfolio/valuation.py`, `src/domain/backtest_models.py` |
| `feature-inputs-v2` (QB-092) | bar finality at feature time (fetched before close or unknown fetch time → not used) + the price-basis guard (a window across a recorded split-basis break is not used) | opt-in; values in `research_features_inputs_v2` | `scripts/compute_features.py` |
| `entity-links-v2` (QB-037) | the link universe at a cutoff = links first produced at or before it; legacy links without provenance are UNKNOWN and excluded | opt-in (readers unchanged) | `src/entities/link_provenance.py` |
| `research-sources-v1` (QB-070) | studies read only the research price source | opt-in | `scripts/build_event_studies.py --price-sources` |
| `attribution-v2` / `memory-v2` (QB-120, QB-123) | an attribution made on a non-settled outcome is re-diagnosed; an "unknown" primary from a non-settled outcome is INCOMPLETE memory | opt-in | `src/attribution/pipeline.py`, `src/memory/experience.py` |

Example (`valuation-v2`): at 15:00 UTC on a US session day the day's own bar (stamped at New York midnight) is
not yet closed; v1 returns it, v2 returns the previous session (`tests/safety/test_m03_data_correctness.py`
`TestValuationV2`). The TD-33 verifier's explicit NYSE table now runs through 2028-12-31 (QB-250); a static
test requires it to reach at least a year ahead and fails, by design, once it does not.
