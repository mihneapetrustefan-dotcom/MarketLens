# QUANT & MODELS — First predictive baseline — 2026-11-10

**Conclusion: NO DEMONSTRATED PREDICTIVE ADVANTAGE.** On 243 genuinely out-of-sample
observations, the event-derived model does not beat a trivial constant benchmark. Its
probability forecasts are *worse* than the benchmark's (Brier 0.2684 vs 0.2563), and its
ranking ability is indistinguishable from chance (ROC-AUC 0.519; final-holdout 95 % CI
0.408–0.617). The experiment is also **low-powered**: 243 rows over 21 trading days cannot
detect an AUC below about 0.57. A modest effect is therefore not ruled out. It is simply
not demonstrated.

Before anything was fitted, the experiment found **two point-in-time defects in T7**. They
cut the usable dataset from 1,129 observations to 421, and they matter more than the model
result (§2, §3). Both are registered as new technical debt.

| | |
|---|---|
| Source | T7 `marketlens_research_v3_2026-11-09.db`, SHA-256 `00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45`, **identical before and after every run** |
| Access | `file:…?mode=ro` only. No production DB, no network, no broker, no workflow |
| Code | `src/modeling/first_baseline.py`, `scripts/run_first_baseline.py` (new) |
| Tests | `tests/modeling/test_first_baseline.py` (new, 51 tests) |
| Result | `docs/QUANT_MODELS_FIRST_BASELINE_2026_11_10_results.json`, SHA-256 `0ebcd2715972f6d8f1bb581f7376e7e52b9ee4f4f249ee89f97e0b70957a216c` |
| Result digest | `26fd11fa456e74272764a3a90a5feb1d64c9f1deb09e9cf3b93190e4ae1f1de3` (three runs, byte-identical) |
| Status of T7 | **PARTIALLY VERIFIED**, unchanged. Nothing here upgrades it |

---

## 1. Selected target

**`d1.abnormal_return > 0`**, restricted to observations whose label starts from a price
that had actually been realized when the event was published (§3). The target is binary
classification.

Exactly as stored in T7 (`anchor-v1`, `label_version v1`), the label is:
*price_after* (the daily close of the d1 end session) ÷ *price_before* (the last price at or
before the event) − 1, minus SPY over the same window (market-adjusted, β = 1).

### Why this target

| Criterion | d1 abnormal (chosen) |
|---|---|
| Economic meaning | The event's next-session price impact net of the market. This is the most direct test of whether event information predicts the reaction. The market-wide component, which no event feature can know, is removed |
| Coverage | 1,079 labelled; **421** clean after the §3 timing rules |
| Timestamps | `information_cutoff` = canonical `first_reported_at` (1,129 / 1,129). The label end time is resolved per row from `measured_at` |
| Feature compatibility | The surviving features are all trailing windows ending at the cutoff |
| Chronological OOS | The label resolves 1.67–4.49 days after the cutoff (median 2.47), so purging removes only a few days per fold |

### Rejected alternatives

| Alternative | Reason |
|---|---|
| `d3`/`d5`/`d10`/`d20` | All observations lie in **2026-07-07 → 2026-09-01** (8 weeks). A d20 label resolves ~4 weeks later, so purging would remove about half of every training set. d20 coverage is 771. d20 − d5 is also the **protected** D20 test's target (§9) |
| `intraday_*` | `anchor-v1` intraday windows snap across market closures (documented defect 2 in `src/impact/anchoring.py`). A "5-minute" return can span a weekend |
| Raw return (`d1.raw_return`) | Same timing, but adds the market move, which is pure noise for event features |
| Regression on the return value | ~400 rows of heavy-tailed returns. The sign is the more robust first question. Regression is a later step, not a rescue |
| Combining horizons or label definitions | Forbidden by the brief. §3 shows the d1 column itself carries **two** definitions, and only one is used |

---

## 2. Feature eligibility

### The leak that excludes every candle-derived feature

Daily candles in `price_candle_cache` are **stamped at the session date** and **priced at the
session close**:
- US listings: 04:00 UTC in EDT, 05:00 UTC in EST.
- Crypto: 00:00 UTC.

The feature engine (`FeatureContext.known_candles`) treats a candle as known once
`timestamp <= cutoff`. So for any event published before a session closes, that session's
close (still in the future) enters the feature.

**Proof on a stored value.** `obs-8adbf7ace6e8b879` is NVDA, cutoff `2026-09-01T12:50:57Z`,
which is pre-market. Its stored `market.return_1d` is **−0.015128**. That equals
close(1 Sep) / close(31 Aug) − 1 = 217.44 / 220.78 − 1. The 1 Sep close was printed at about
20:00 UTC, **seven hours after the cutoff**, and that session is also inside the d1 label
window.

| Observations with a daily candle known at the cutoff | Count |
|---|---:|
| Latest known candle's close is **after** the cutoff (US) | 836 |
| … (crypto) | 44 |
| Latest known candle already closed (clean) | 216 |
| No candle known | 33 |

**880 of 1,096** observations have contaminated candle features. This covers all
`market.*`, `volatility.*`, `liquidity.*` and `technical.*` features. The phase-6
`volatility.pre_volatility` and `liquidity.baseline_*` read the same merged "known" view and
are contaminated too. All 15 are **excluded**. They are not repaired, because recomputing
them would mean new derived data and needs its own authorization (TD-29).

### Final feature set (all existing definitions, nothing new)

| Feature | Basis | Treatment |
|---|---|---|
| `event.count_7d`, `event.count_30d` | canonical events with `first_reported_at` ≤ cutoff | log1p (fixed, no fitted state) |
| `event.novelty_365d` | same | as is |
| `news.article_count_7d` | articles with `published_at` ≤ cutoff | log1p |
| `news.source_diversity_7d` | same | as is |
| `sentiment.mean_7d`, `sentiment.dispersion_7d` | same; per-article sentiment is a function of the text | as is |
| `event.event_type` | canonical type = earliest report's type in **1,210 / 1,210** checks | one-hot. The vocabulary is learned per training fold: types with ≥ 10 training rows get an indicator, the rest share `__other__` |

### Excluded, with reason

| Feature(s) | Reason |
|---|---|
| 12 phase-8 candle features + 3 phase-6 event-study statistics | the post-cutoff close leak above |
| `event.confidence`, `event.quality_confidence` | Final state of the fused canonical event. 228 events absorbed reports published **after** the cutoff (`last_updated_at > cutoff` for the same 228), so the point-in-time value is unverified |
| `event.independent_source_count` | **0 for all 1,129 rows**, although 266 events have more than one report. This is a default, not an observation (TD-31) |
| `event.days_since_last` | **0.0 for all 1,129 rows**. The definition counts the event itself as its own most recent prior event (TD-31) |
| `event.category` | A coarse function of `event_type`, 95 % `corporate` |
| `entity.ticker`, `entity.exchange_id` | identifiers |
| `entity.asset_class` | instrument-class proxy, 1:1 with exchange, not event information |
| `peer.*` | unavailable for every row |

The loader **fails closed**: a feature present in the database that is neither used nor
listed here raises an error. Only the used features' **values** are ever read. Excluded
features, including the protected test's `market.return_60d`, are known by name only.

**Missingness:** complete-case only. One row is dropped for a null
`sentiment.dispersion_7d` (stdev undefined for a single article). Nothing is imputed,
nothing becomes zero, and the model abstains (`None`) on any missing value. Abstentions in
the run: **0**.

---

## 3. The label defect, and the eligible dataset

`anchor-v1` takes the label's start price as the latest **merged** (daily + minute) candle at
or before the event. Combined with date-stamped daily candles, the d1 column holds two
different quantities. I reconstructed the base candle for every observation from
`price_candle_cache` and matched it to the stored `price_before`, with **0 reconstruction
mismatches**:

| d1 base | Rows | What the label measures |
|---|---:|---|
| Event-day **daily** candle, close realized **after** the cutoff | **624** | event-day close → d1 close. It **starts in the future** and omits the event-day reaction |
| Last price realized by the event, or the minute bar containing it | **443** | last pre-event price → d1 close (the intended meaning) |
| Realized before the event, but a newer price had also been realized | 12 | includes a move already known at the cutoff |
| no d1 label | 50 | — |

Only the 443 are kept. The same test is applied to the **benchmark leg**: SPY's base must
have been realized by the cutoff and must start within 5 minutes of the instrument's base
(`anchoring.DEFAULT_INTRADAY_TOLERANCE`). That removes 13 (SPY base after the cutoff) and 8
(misaligned).

*Disclosed design change:* my first draft of the benchmark rule demanded that SPY's base be
the *latest* SPY price at the cutoff. That rejected 194 after-close events where both legs
start at the same 16:00 ET close and only SPY happened to have after-hours prints. Those
windows are aligned. I corrected the rule on label-definition grounds, **before any model
was fitted**.

| | |
|---|---:|
| T7 observations | 1,129 |
| **Eligible** | **421** (397 US, 24 crypto, 0 BVB) |
| Instruments | 182 |
| Cutoff span | 2026-07-07T10:23Z → 2026-09-01T21:31Z |
| Positive rate (d1 abnormal > 0) | 0.539 |
| Eligible per week (Mon) | 07-06: 10 · 07-13: 5 · 07-20: 19 · 07-27: 68 · 08-03: 76 · 08-10: 88 · **08-17: 128** · 08-24: 21 · 08-31: 6 |

**This is a selected sample.** It is weighted toward events published after the close or
during sessions with minute data. Pre-market and intraday events on daily-only instruments
are largely absent. Results describe this subset only.

---

## 4. Model and baseline

| | Specification |
|---|---|
| **Trivial benchmark** | Majority class of the training fold (`fit_majority_class_baseline`). Its probability is the training base rate, a constant |
| **Model** | L2-regularized logistic regression (`algorithms.fit_logistic`, existing code), lr 0.1, 2,000 iterations, l2 0.1, standardization fitted on the training fold and stored |
| Tuning | **None.** Hyperparameters fixed in advance. No feature selection on any evaluation period |
| Reuse | `algorithms.fit` / `predict_one` / `ModelFamily`. The fold builder follows `splits.py`'s purge-then-embargo order, but purges on each row's **own** label resolution time instead of a fixed horizon |

---

## 5. Chronological design

- **Folds.** Expanding window, weekly test blocks starting Monday 00:00 UTC. Training uses
  eligible rows with cutoff < test start, minus three groups:
  1. **purge**: any row whose own label resolves after the test start (end-session close:
     +16 h US, +24 h crypto);
  2. **embargo**: any row with a cutoff within 1 day of the test start;
  3. **relation purge**: any row sharing a report id or source article with a test row. T7
     has 194 observation pairs that share an article.
- **Holdout.** A single block from **2026-08-17** to the end of the data, fitted **once** on
  everything before it. It was not used for any decision. Its start was chosen from row
  **counts** only: a 24 Aug start would leave 27 rows.
- **Thresholds.** A fold with fewer than 100 clean training rows is **skipped and reported**,
  never run with weakened constraints.
- **Verification.** An independent `verify_fold` re-checks every fold, and the run aborts on
  any violation. All folds: **0 problems**.

| Fold | Test window | Train cutoffs | Test cutoffs | Train | Test | Purged (label) | Embargo | Related | Train pos. | Test pos. | Status |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| dev1 | 07-27 → 08-03 | 07-07 → 07-22 | 07-27 → 08-02 | 18 | 68 | 16 | 0 | 0 | 0.611 | 0.426 | **skipped**: 18 < 100 |
| dev2 | 08-03 → 08-10 | 07-07 → 07-31 | 08-03 → 08-09 | 74 | 76 | 28 | 0 | 0 | 0.541 | 0.447 | **skipped**: 74 < 100 |
| **dev3** | 08-10 → 08-17 | 07-07 → 08-05 | 08-10 → 08-16 | **145** | **88** | 33 | 0 | 0 | 0.476 | 0.511 | evaluated |
| **final holdout** | 08-17 → 09-02 | 07-07 → 08-14 | 08-17 → 09-01 | **214** | **155** | 51 | 0 | **1** | 0.467 | **0.626** | evaluated once |

The latest training label resolution in each evaluated fold is ≤ its test start:
08-08T00:00Z for dev3, 08-17T00:00Z for the holdout. Embargo removed nothing beyond purging,
because every label resolves ≥ 1.67 days after its cutoff.

**Only one development fold is evaluable.** The data begins in earnest in late July, so the
dataset supports two out-of-sample evaluations in total. That is reported as it is, not
padded.

---

## 6. Results

### Fold level and aggregate (model vs benchmark on identical rows)

| Block | n | Pos. rate | AUC model | AUC base | Bal.acc model | Bal.acc base | Brier model | Brier base | Brier skill | Log-loss model / base |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| dev3 | 88 | 0.511 | 0.500 | 0.500 | 0.528 | 0.500 | 0.2717 | **0.2511** | **−0.082** | 0.741 / 0.695 |
| final holdout | 155 | 0.626 | 0.523 | 0.500 | 0.469 | 0.500 | 0.2665 | **0.2593** | **−0.028** | 0.727 / 0.712 |
| all OOS (pooled) | 243 | 0.584 | 0.519 | (0.446)* | 0.487 | 0.500 | 0.2684 | **0.2563** | **−0.047** | 0.732 / 0.706 |

\* The pooled benchmark AUC is an artifact: two folds, two different constants, ordered by
base rate. Per fold it is exactly 0.5.

| | Precision | Recall | PR-AUC (prevalence) | Predicted-positive rate |
|---|---:|---:|---:|---:|
| dev3 | 0.560 | 0.311 | 0.504 (0.511) | 0.284 |
| final holdout | 0.559 | 0.196 | 0.639 (0.626) | 0.219 |

**Day-clustered bootstrap** (whole cutoff dates resampled, 2,000 draws, seed 20261110):

| Block | Days | AUC 95 % CI | Brier-skill 95 % CI | P(AUC > 0.5) | P(skill > 0) |
|---|---:|---|---|---:|---:|
| dev3 | 7 | 0.316 – 0.653 | −0.216 – 0.014 | 0.55 | 0.09 |
| final holdout | 14 | 0.408 – 0.617 | −0.078 – 0.005 | 0.65 | 0.05 |

**Calibration (all OOS):**

| Bin | n | Mean predicted | Observed |
|---|---:|---:|---:|
| [0.2, 0.4) | 55 | 0.353 | 0.527 |
| [0.4, 0.6) | 180 | 0.470 | 0.611 |
| [0.6, 0.8) | 8 | 0.674 | 0.375 |

The model is systematically **too pessimistic**. The positive rate rose from 0.467 in
training to 0.626 in the holdout, a base-rate shift that neither the model nor the benchmark
anticipated. The benchmark's majority class was "down" throughout the holdout, so its
accuracy there is only 0.374. That is why balanced accuracy and Brier score, not accuracy,
are the comparison metrics.

### Does the model beat the trivial benchmark?

**No.**
- On the probabilistic metrics the model loses in both evaluated blocks: Brier, log-loss,
  and 91–95 % of bootstrap draws.
- On ranking (AUC) it is indistinguishable from 0.5.
- Balanced accuracy is above the benchmark in dev3 (0.528) and below it in the holdout
  (0.469).

### Stability

**By week (OOS):**

| Week | n | Pos. rate | AUC | Brier model / base |
|---|---:|---:|---:|---|
| 08-10 | 88 | 0.511 | 0.500 | 0.272 / 0.251 |
| 08-17 | 128 | 0.633 | 0.515 | 0.263 / 0.260 |
| 08-24 | 21 | 0.619 | 0.538 | 0.282 / 0.259 |
| 08-31 | 6 | 0.500 | 0.333 | 0.286 / 0.251 |

There's no week in which the model clearly works.

**Coefficients are unstable** (standardized; dev3 → holdout):
- `sentiment.dispersion_7d` +0.370 → +0.073
- `sentiment.mean_7d` −0.185 → −0.082. The sign is counter-intuitive, which is consistent
  with noise.
- `event.novelty_365d` −0.054 → +0.080
- Every other coefficient is |β| < 0.13.

**By instrument.** 144 instruments in OOS. **None has ≥ 15 OOS rows**, so no per-instrument
metric is reported. The largest are `crypto-btc` 10 and `us_and_intl-nvda` 10. The top 10
instruments hold 22 % of OOS rows. There's no evidence of concentration, and equally no
power to detect it.

**By event type (n ≥ 15):**

| Type | n | Pos. rate | AUC | Brier model / base |
|---|---:|---:|---:|---|
| acquisition | 60 | 0.550 | 0.572 | 0.258 / 0.254 |
| litigation | 48 | 0.563 | 0.485 | 0.269 / 0.255 |
| earnings | 42 | 0.619 | 0.305 | 0.272 / 0.259 |
| partnership | 15 | 0.867 | 0.346 | 0.312 / 0.273 |
| product_launch | 15 | 0.600 | 0.593 | 0.286 / 0.259 |

The model loses on Brier in **every** type with enough rows. The AUC values on 15–60 rows are
too noisy to read anything into, and none of these subgroups is a finding.

**Power.** All OOS has 142 positives and 101 negatives. The Hanley–McNeil standard error at
AUC ≈ 0.52 is ≈ 0.038. The smallest AUC distinguishable from 0.5 at 95 % is therefore about
**0.57**.

---

## 7. Reproducibility

```bash
PYTHONIOENCODING=utf-8 PYTHONPATH=src python scripts/run_first_baseline.py
```

```bash
PYTHONIOENCODING=utf-8 PYTHONPATH=src python scripts/run_first_baseline.py --out <new path>.json
```

```bash
PYTHONIOENCODING=utf-8 PYTHONPATH=src python -m unittest tests.modeling.test_first_baseline
```

- The script refuses any database whose SHA-256 is not T7's. `--allow-unexpected-db` exists
  only for synthetic tests.
- It refuses an existing `--out` path and writes via `<out>.partial` + rename.
- The result carries `result_digest`, a SHA-256 over canonical JSON. No wall-clock value
  enters it, every ordering is sorted, and the bootstrap seed is fixed.
- Three runs gave `26fd11fa…1de3`, and the output files were **byte-identical**.

---

## 8. Tests (`tests/modeling/test_first_baseline.py`, 51)

| Area | What is proven |
|---|---|
| **Temporal split integrity** | Training cutoffs < test start. Every training label resolves ≤ test start, using per-row horizons. Embargo removes boundary rows. Final holdout is one disjoint block. Insufficient history is **skipped, not weakened**. Ineligible rows never enter a fold |
| **Leakage prevention** | The NVDA pre-market case classifies as post-cutoff. Stale and mismatched bases are rejected. Misaligned or post-cutoff benchmark legs are rejected. No forbidden namespace or label is in the feature set. An unreviewed DB feature fails closed. A **planted perfect leak** (an excluded feature equal to the label) never becomes a column, and OOS AUC stays < 0.75. Rows sharing an article are purged. The verifier catches planted future, late-label and shared-article rows |
| **Preprocessing isolation** | Fitted model, encoder and baseline are **identical** after test rows are mutated or added. Scaling means equal the training means. An unseen test type maps to `__other__`. log1p is fixed |
| **No imputation** | A null feature removes the row and is counted. The model abstains on a missing value |
| **Reproducibility** | Re-run digest is identical. One changed label changes the digest. Bootstrap is deterministic |
| **Honest nulls** | Pure-noise data gives AUC within 0.35–0.65. A real planted signal is detected (AUC > 0.8, positive Brier skill) |
| **Safety** | Read-only connection cannot write. The DB is byte-identical after a run. The hash gate refuses a foreign DB. An existing output is never overwritten |

---

## 9. Protected D20 test — not touched

`research/protected_tests/ledger.jsonl` registers `exp-d20-reversal-anchor-v2-protected`:
`market.return_60d` vs the (d20 − d5) abnormal return, protected window 2026-08-15 →
2026-08-27, state **REGISTERED**.

This experiment's holdout **overlaps that window in time**. It computed nothing about that
hypothesis:
- no d20 or d5 label was read;
- `market.return_60d` values are never read (the SQL filters by name);
- the ledger file is unchanged (`git status` clean for `research/`).

The owner may still want to rule on whether a time overlap with a different hypothesis is
acceptable for future work.

---

## 10. Known limitations and unresolved risks

1. **The candle-stamping leak (TD-29)** contaminates 880 of 1,096 observations' candle
   features in T7. **Any past or future model that used `market.*`/`volatility.*`/
   `liquidity.*`/`technical.*` on T7 or production data is suspect**, including any
   in-sample result that looked good.
2. **The `anchor-v1` label mixes two definitions in one column (TD-30).** 624 of 1,079 d1
   labels start at a post-cutoff close. `anchor-v2` exists in code but is not what T7
   stores.
3. **Sample.** 421 eligible rows over 8 weeks, of which 243 were evaluated out of sample
   across only 21 trading days. One evaluable development fold. Low power, a single market
   regime, and a selected subset (§3).
4. **Base-rate shift** between training and holdout (0.47 → 0.63). Every model trained on
   July–early-August data is mis-calibrated for late August.
5. **Provenance.** Prices are preserved but **not independently re-obtainable**; every label
   inherits that. `events.ingestion_time` is null everywhere, so article and event
   availability is established by **publication time only**, not by when MarketLens could
   have ingested them. Adjusted closes may embed later corporate-action adjustments.
6. **Fused event attributes** have no point-in-time snapshot (TD-32). That is why
   `confidence` and `quality_confidence` were excluded.
7. **The d1 window length varies.** "d1" ends at the close of the second session stamped
   after the event. A pre-market event spans three sessions; an after-close event spans two.
   This is the existing label definition, unchanged and documented.
8. **Relation purge** uses report and article ids. Same-story coverage under different
   articles is not detectable, so related-observation leakage is reduced, not eliminated.

---

## 11. What was not done

- No production database opened.
- No network, IBKR, broker or market-data request.
- No workflow or pipeline run.
- No signal, order intent, allocation or portfolio output.
- No model promoted or deployed. `promote_model.py` is untouched.
- T6B and T7 are byte-identical.
- No fingerprint identity scheme activated; no canonical identity modified.
- `technical.rsi_14` not changed, only excluded.
- No feature or label recomputed or persisted.
- Nothing committed, pushed, reset, stashed or discarded; every pre-existing uncommitted
  change is preserved.
- No further phase started.

---

## 12. Recommendations — each a separate owner decision

1. **Fix the candle availability rule (TD-29).** A candle should become known at its
   *close* time, not its stamp. Then recompute features into a **new** artifact. This is the
   prerequisite for testing any market-state feature honestly.
2. **Adopt one label definition (TD-30).** Use `anchor-v2`, or v1 restricted to pre-event
   bases, for every future d-window experiment. Never mix them.
3. **Re-run this exact baseline** when more history exists. The code, design and tests are
   in place. Only the date constants need to change, and they must be set from counts
   before any result is seen.
4. Treat any earlier model result built on T7 or production candle features as
   **unverified** until (1) is done.
