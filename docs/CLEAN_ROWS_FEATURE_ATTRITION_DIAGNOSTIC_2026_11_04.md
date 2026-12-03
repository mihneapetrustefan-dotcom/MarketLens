# `_clean_rows` feature-attrition diagnostic — 2026-11-04

**Scope:** strictly read-only. Why `_clean_rows` removes observations before model
fitting, which columns do it, and how many rows each one costs.

**Answer, in one line:** `_clean_rows` does not remove *some* training rows — it
removes **all 835 of them**, because five `event.*` columns have **0.00 % coverage in
the training split**, and they are null there because **100 % of training-split
observations point at a canonical event that no longer exists**.

---

## 1. Executive summary

| | |
|---|---|
| **Verdict** | **CAUSE IDENTIFIED AND PROVEN.** Not an inference. |
| **Complete-case training rows** | **0 of 835** (`fit_ridge` needs ≥ 2) |
| **Columns responsible** | exactly **5**, all `event.*`, each individually fatal |
| **Mechanism** | not sparsity — a **chronological disjunction**: every surviving event postdates the train/test boundary |
| **Underlying cause** | **1,166 of 1,303 observations (89.5 %) have a dangling `event_id`**; only 137 canonical events survive |
| **Is this new damage?** | **No.** The 2026-11-04 run deleted nothing. This is accumulated damage from pre-repair sweeps. |
| **Is the model gate implicated?** | **No.** `MIN_EFFECTIVE_SAMPLE = 30` is untouched and is not the binding constraint. |

Two things previously recorded as explanations are now settled, and **one of them was
wrong** — see §8.

---

## 2. Dataset identity and provenance

The local working copy `data/marketlens.db` is dated **2026-09-11** and is *not* the
production dataset. The production dataset is the `db-latest` release asset, which the
pipeline overwrites at the end of every run.

| Property | Value |
|---|---|
| Source | GitHub release `db-latest`, asset `marketlens.db` (public repo, anonymous read) |
| Asset id | `708795053` |
| Size | `311,365,632` bytes (311.4 MB), byte count verified on receipt |
| SHA-256 | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` |
| Asset `updated_at` | **2026-11-04T08:25:05Z** |
| Produced by | `pipeline.yml` run **#19**, id **`41799034857`**, `event=schedule`, attempt 1 |
| Run window | 2026-11-04T08:22:45Z → **08:25:12Z** — the asset timestamp falls inside it |
| Head SHA | **`9c94289efe9d68f934dc195c6acebc1de88b56b4`** |
| `PRAGMA quick_check` | `ok` |
| `journal_mode` | `delete` (no WAL side-car required) |

**Internal corroboration — the DB agrees with the run log on every figure:**

| Field | DB value | Run #19 log |
|---|---|---|
| `trained_models.trained_at` | `2026-11-04T08:23:58.060866+00:00` | within the run window |
| `train_sample_size` | 835 | `835 rows` |
| `model_evaluations.sample_size` | 173 | `Predictii generate: 173` |
| `abstention_rate` | 1.0 | `Rata de abtinere: 1.0` |
| `beats_all_baselines` | `NULL` | `Bate TOATE baseline-urile: None` |
| `effective_sample_size` | 79 | `Marime efectiva esantion: 79` |
| `training_notes_json` | `["insufficient data to fit …", "835 rows from only 79 clusters …"]` | identical |

**This is the exact production dataset of the November 4, 2026 run.** No substitute
dataset was used.

---

## 3. Methodology

Read-only throughout. The diagnostic **replicates** the production code path rather
than calling it, so that no tracked file is touched and no production code runs:

1. `src/modeling/algorithms.py:36` `_clean_rows` — re-implemented verbatim
   (drop a row if the label is `None` **or any** feature is `None`; no imputation).
2. `scripts/train_models.py:105` `load_dataset` — re-implemented verbatim: the same
   two SQL statements, the same `quality_level != 'invalid'` filter, the same
   `json.loads` + `isinstance(value, (int, float))` numeric test, the same
   `sorted(numeric_names)` column order, the same `.get(name)` → `None` fill.
3. `scripts/train_models.py:178` `chronological_split` — re-implemented verbatim with
   the production constants `TRAIN_FRACTION = 0.7`, `EMBARGO_DAYS = 6.0`,
   `DEFAULT_LABEL = "d5.abnormal_return"`.

The replication is validated by reproducing the persisted production figures exactly
(§2): 835 train rows, 173 test rows, 79 test clusters, 26 numeric columns.

**Isolation.** The database was opened `file:…?mode=ro` via URI. Diagnostic scripts
live in the session scratchpad, outside the repository, were run with `python -I`, and
take the DB path as an argument. Nothing was written, migrated, imputed, re-fitted or
dispatched.

---

## 4. The design matrix

| Stage | Rows |
|---|---|
| `research_observations` with `information_cutoff NOT NULL` | **1,303** |
| `quality_level` census | `high: 1,264`, `invalid: 39` |
| usable (`quality_level != 'invalid'`) | **1,264** |
| dropped: no resolved `d5.abnormal_return` label | **70** |
| **design-matrix rows (`X`)** | **1,194** |
| → train (cutoff < 2026-08-15T07:07:32) | **835** |
| → embargoed (6-day window, dropped from both) | **186** |
| → test | **173** |

Columns: **26 numeric** out of 33 distinct `qualified_name` values.

The seven non-numeric names are excluded from the matrix **by design** and cost
nothing: `entity.ticker`, `entity.exchange_id`, `entity.asset_class`,
`event.event_type`, `event.category` (categorical — deliberately not integer-encoded),
and `peer.dispersion_5d`, `peer.relative_return_5d` (see §8.2).

---

## 5. Per-feature coverage

Coverage over the **1,194 design-matrix rows**. The right-hand column is the figure
stage 7 prints, whose denominator is all **1,303** observations — both are given so the
two sources reconcile instead of appearing to disagree.

| Column | Rows | Non-null | Null | Coverage (/1194) | Stage 7 (/1303) |
|---|---|---|---|---|---|
| `event.confidence` | 1194 | 102 | 1092 | **8.54 %** | 10.1 % |
| `event.independent_source_count` | 1194 | 102 | 1092 | **8.54 %** | 10.1 % |
| `event.novelty_365d` | 1194 | 102 | 1092 | **8.54 %** | 10.1 % |
| `event.days_since_last` | 1194 | 105 | 1089 | **8.79 %** | 10.8 % |
| `event.quality_confidence` | 1194 | 105 | 1089 | **8.79 %** | not listed |
| `sentiment.dispersion_7d` | 1194 | 1169 | 25 | 97.91 % | 97.5 % |
| `market.return_60d` | 1194 | 1186 | 8 | 99.33 % | — |
| `volatility.percentile_20d` | 1194 | 1186 | 8 | 99.33 % | — |
| `liquidity.relative_volume_20d` | 1194 | 1188 | 6 | 99.50 % | — |
| `liquidity.volume_zscore_20d` | 1194 | 1188 | 6 | 99.50 % | — |
| `market.distance_from_ma20` | 1194 | 1188 | 6 | 99.50 % | — |
| `market.return_20d` | 1194 | 1188 | 6 | 99.50 % | — |
| `technical.rsi_14` | 1194 | 1188 | 6 | 99.50 % | — |
| `volatility.realized_20d` | 1194 | 1188 | 6 | 99.50 % | — |
| `event.count_30d` | 1194 | 1194 | 0 | 100.00 % | — |
| `event.count_7d` | 1194 | 1194 | 0 | 100.00 % | — |
| `liquidity.baseline_mean_volume` | 1194 | 1194 | 0 | 100.00 % | — |
| `liquidity.baseline_std_volume` | 1194 | 1194 | 0 | 100.00 % | — |
| `market.drawdown_60d` | 1194 | 1194 | 0 | 100.00 % | — |
| `market.return_1d` | 1194 | 1194 | 0 | 100.00 % | — |
| `market.return_5d` | 1194 | 1194 | 0 | 100.00 % | — |
| `news.article_count_7d` | 1194 | 1194 | 0 | 100.00 % | — |
| `news.source_diversity_7d` | 1194 | 1194 | 0 | 100.00 % | 100.0 % |
| `sentiment.mean_7d` | 1194 | 1194 | 0 | 100.00 % | 100.0 % |
| `volatility.pre_volatility` | 1194 | 1194 | 0 | 100.00 % | — |
| `volatility.realized_5d` | 1194 | 1194 | 0 | 100.00 % | — |

### 5.1 The decisive table — coverage *within each split*

Aggregate coverage hides the whole problem. Split apart:

| Column | TRAIN (835 rows) | TEST (173 rows) |
|---|---|---|
| `event.confidence` | **0.00 %** (0 non-null) | 58.96 % (102) |
| `event.independent_source_count` | **0.00 %** (0) | 58.96 % (102) |
| `event.novelty_365d` | **0.00 %** (0) | 58.96 % (102) |
| `event.days_since_last` | **0.00 %** (0) | 60.69 % (105) |
| `event.quality_confidence` | **0.00 %** (0) | 60.69 % (105) |
| `sentiment.dispersion_7d` | 98.80 % (825) | 91.33 % (158) |
| all other 20 columns | **100.00 %** | 96.53 – 100.00 % |

**Five columns are empty in the training split — not sparse, empty.** Twenty of 26
columns are perfect there. Complete-case deletion over the union cannot survive a
single empty column, so the training set is annihilated.

---

## 6. Cumulative attrition

Columns are required in the order the code builds them, `sorted(numeric_names)`.

### 6.1 TRAIN — the fit set

| After requiring | Remaining | Removed | Cumulative |
|---|---|---|---|
| *(start: label non-null)* | **835** | — | — |
| `event.confidence` | **0** | **835** | 835 |
| `event.count_30d` | 0 | 0 | 835 |
| `event.count_7d` | 0 | 0 | 835 |
| `event.days_since_last` | 0 | 0 | 835 |
| `event.independent_source_count` | 0 | 0 | 835 |
| `event.novelty_365d` | 0 | 0 | 835 |
| `event.quality_confidence` | 0 | 0 | 835 |
| *the remaining 19 columns* | 0 | 0 each | 835 |
| **FINAL complete-case TRAIN** | **0** | | |

`event.confidence` happens to sort first and therefore absorbs the entire loss. This is
an artefact of ordering, not of that column being special — §6.3 corrects for it.

### 6.2 TEST — for contrast, the same columns behave normally

| After requiring | Remaining | Removed | Cumulative |
|---|---|---|---|
| *(start: label non-null)* | **173** | — | — |
| `event.confidence` | 102 | **71** | 71 |
| `event.count_30d` … `market.return_5d` | 102 | 0 each | 71 |
| `market.return_60d` | 100 | **2** | 73 |
| `news.article_count_7d`, `news.source_diversity_7d` | 100 | 0 | 73 |
| `sentiment.dispersion_7d` | 86 | **14** | 87 |
| `sentiment.mean_7d` … `volatility.realized_5d` | 86 | 0 each | 87 |
| **FINAL complete-case TEST** | **86** | | |

86 of 173 test rows survive, so the model *can* be scored — it just has no fitted
coefficients, hence 173 abstentions and `abstention_rate = 1.0`.

### 6.3 Order-independent blame, TRAIN

| Column | Kills alone | Sole blame | Rows surviving if only *this* column were dropped |
|---|---|---|---|
| `event.confidence` | 835 | 0 | **0** |
| `event.days_since_last` | 835 | 0 | **0** |
| `event.independent_source_count` | 835 | 0 | **0** |
| `event.novelty_365d` | 835 | 0 | **0** |
| `event.quality_confidence` | 835 | 0 | **0** |
| `sentiment.dispersion_7d` | 10 | 0 | **0** |
| *the other 20 columns* | 0 | 0 | — |

Read this carefully: each of the five kills all 835 rows **on its own**, no column has
**sole** blame, and dropping any **one** of them restores **zero** rows. They overlap
perfectly. **All five must be out of the union before a single row survives** — which
is precisely why the three features recovered to ~100 % on 2026-11-04 changed the fit
outcome not at all.

### 6.4 Counterfactual — measurement only, not a proposal

| Split | Rows | Complete-case now | If the 5 `event.*` columns were not in the union |
|---|---|---|---|
| TRAIN | 835 | **0** | **825** |
| TEST | 173 | 86 | 152 |

825 of 835 training rows are otherwise intact. **No change was made, and none is
recommended here** — see §10.

---

## 7. Why those five columns are null — the actual root cause

### 7.1 It is a chronological disjunction, not thin data

| | |
|---|---|
| Train window | **2026-07-06 → 2026-08-15** |
| Split boundary | **2026-08-15T07:07:32Z** (index 835 of 1,194) |
| Test window | 2026-08-21 → 2026-10-21 |
| Dates where numeric `event.*` values exist | **2026-09-03 → 2026-10-21** |

Every numeric `event.*` value in the entire database postdates the boundary. The
intersection of "training window" and "has an event feature" is **empty by
construction**. A larger dataset will not fix this by itself; it moves the boundary
later only as fast as it adds rows on both sides.

### 7.2 The feature is null because its event was destroyed

`research_features.calculation` states the dependency verbatim:

```
source      = 'phase8_feature_engine'
calculation = 'carried from the fused canonical event (Phase 5)'
```

No canonical event, no value. And the events are mostly gone:

| | |
|---|---|
| `research_observations` rows | **1,303** |
| `canonical_events` rows | **137** |
| Observations whose `event_id` resolves | **137** (cutoffs 2026-09-03 → 2026-11-03) |
| Observations whose `event_id` is **dangling** | **1,166 (89.5 %)** (cutoffs 2026-07-06 → 2026-10-26) |

The cross-tab is almost a perfect 2 × 2 — the feature is numeric **if and only if** its
event survives:

| | event present | event **GONE** |
|---|---|---|
| `event.confidence` **numeric** | **132** | **0** |
| `event.confidence` **null** | 5 | **1,166** |

And in the training split there is no ambiguity at all:

| Split | Rows | `event_id` resolves | **Dangling** |
|---|---|---|---|
| **TRAIN** | 835 | **0 (0.0 %)** | **835 (100.0 %)** |
| TEST | 173 | 105 (60.7 %) | 68 (39.3 %) |

**Every single training observation is orphaned from its event.** All 137 surviving
canonical events are dated 2026-09-03 or later; the training window ends 2026-08-15 and
therefore contains no surviving event whatsoever.

This is the downstream consequence of **TD-20** (canonical event ids are content-
addressed over a mutable report set, so re-fusion renames events) compounded by the
pre-repair blanket sweeps. The PR #3 retention repair **stopped the bleeding** — run #19
deleted 0 rows — but it restores nothing already lost, exactly as its own report said.

### 7.3 Two distinct missingness mechanisms, not one

The task asked that missing data be distinguished from unavailable definitions and
from other filtering. The database distinguishes them clearly:

| Mechanism | What the row looks like | Affected | Interpretation |
|---|---|---|---|
| **Computed, unavailable** | row **exists**, `value_json = 'null'` | `event.confidence` / `.independent_source_count` / `.novelty_365d` 1,171 each; `event.days_since_last` 1,162; `peer.*` 1,303 each | The engine ran and recorded *"cannot compute"*. This is a **MissingPolicy** outcome — the honest `missing ≠ 0` distinction `_clean_rows` is built to preserve. |
| **Never written** | **no row at all** | `event.quality_confidence` absent for 1,130 of 1,264; `liquidity.baseline_*` absent for 28; `event.category` / `event.event_type` absent for 1,130 | Feature never produced for that observation. |
| **Excluded by type** | row exists, value is a **string** | `entity.ticker`, `entity.exchange_id`, `entity.asset_class` (1,264 each), `event.category`, `event.event_type` | Deliberate: categorical, never integer-encoded. |
| **Other filtering** (before `_clean_rows`) | — | `quality_level = 'invalid'` **39**; no resolved label **70**; embargo window **186** | Three separate upstream filters, all working as designed. |

**No feature definition is missing from the registry.** All five fatal columns are
defined, computed and written on every observation; four of them are written as an
explicit null, which is a data fact, not a definition gap.

---

## 8. Two prior statements settled — and one correction

### 8.1 The Nov 1 audit's "833 of 835 rows discarded" was close but not exact

`MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md` recorded 833 of 835 discarded. The
true figure on the Nov 4 production dataset is **835 of 835 — all of them**. The
difference matters: at 2 surviving rows `fit_ridge` would clear its `len(clean_X) < 2`
guard; at 0 it cannot.

### 8.2 **Correction: the two `peer.*` features are NOT part of this problem**

`TECHNICAL_DEBT_REGISTER.md` TD-26 (written 2026-11-04, earlier today) recorded
`peer.dispersion_5d` and `peer.relative_return_5d` at 0.0 % coverage as *"a second
contributor to the union-of-columns problem"*. **That is wrong, and this is the
correction.**

Both features have a row for all 1,303 observations with `value_json = 'null'` in
**every single one**. They are therefore **never numeric anywhere**, so they never enter
`numeric_names`, so they are **not columns in the design matrix at all**. They remove
**zero** rows. A feature that is uniformly unavailable is harmless under this
construction; the dangerous case is the opposite one — a feature available on a *few*
rows, which does enter the union and then nullifies every row it is missing from.

That inverts the intuition and is worth stating plainly: **partial availability is what
destroys the fit set; total unavailability costs nothing.** The earlier claim was
labelled an unproven explanation at the time; it has now been tested and failed.

### 8.3 **Correction of scope: "zero dangling references" was narrower than it read**

`POST_RETENTION_REPAIR_PRODUCTION_VERIFICATION_2026_11_04.md` reported *"zero dangling
references (`orphan_attributions 0`, `orphan_evidence 0`)"*. Those two counters are
genuinely zero, and they are what the pipeline checks. But they cover the attribution
and evidence tables only — **not** the `research_observations.event_id →
canonical_events.canonical_event_id` join, where **1,166 of 1,303 references dangle**.

The counters were reported accurately; the phrase "zero dangling references" implied a
breadth they do not have. **No pipeline stage checks this join**, which is why three
weeks of investigation never surfaced it.

---

## 9. The cluster-count diagnostic — affected, and now located exactly

The task asked whether the reported effective sample and cluster diagnostic are also
distorted. They are, and the defect is two lines of wiring:

- `scripts/train_models.py:336-337` computes **both** counts correctly:
  `train_clusters = 274`, `test_clusters = 79`.
- `scripts/train_models.py:384` passes **only one** of them —
  `cluster_count=test_clusters` — into `engine.train_and_evaluate`, for both the model
  record and the evaluation.
- `src/modeling/engine.py:259` stores that single value as
  `train_cluster_count=cluster_count`.
- `src/modeling/engine.py:267-269` builds the note from
  `f"{len(X)} rows from only {cluster_count} clusters"`, where `len(X)` is the **835
  train rows** and `cluster_count` is the **79 test clusters**.

Consequences, all confirmed against the persisted row:

| Field | Persisted | Truth |
|---|---|---|
| `trained_models.train_cluster_count` | **79** | **274** — the test count stored under a name that says train |
| `training_notes_json` | `"835 rows from only 79 clusters"` | pairs train rows with test clusters; the real ratios are 835/274 and 173/79 |
| `model_evaluations.cluster_count` / `effective_sample_size` | 79 | **correct** — the evaluation describes the test set |
| `train_clusters = 274` | **never persisted** | computed at line 336, printed, discarded |

So `effective_sample_size = 79` is *right for what it measures*, and `small_sample = 0`
is a correct verdict (79 ≥ `MIN_EFFECTIVE_SAMPLE = 30`). The distortion is confined to
`train_cluster_count` and the note's wording — which is exactly what made the diagnostic
misleading for three weeks: it blamed clustering for a failure that was caused by
orphaned events. **This is the eighth consecutive confirmation** of the mislabelling
first recorded in `MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md`.

**The qualification gate is not implicated.** `MIN_EFFECTIVE_SAMPLE = 30`,
`small_sample`, and `is_deployable` are unmodified and read correctly; the model is
unqualified because `beats_all_baselines` is `None`, which is itself a consequence of
having no coefficients. Nothing here argues for touching the gate.

---

## 10. Conclusions

1. **`_clean_rows` is behaving exactly as written and as documented.** It is not the
   defect. It is the messenger — a correct listwise-deletion filter whose only fault is
   that it reports nothing about what it dropped.
2. **The fit fails because the training split has 0 complete cases out of 835**, and
   `fit_ridge` returns `insufficient_data` on `len(clean_X) < 2`.
3. **Five columns cause it**, all `event.*`, each fatal alone, all five overlapping
   perfectly: `event.confidence`, `event.days_since_last`,
   `event.independent_source_count`, `event.novelty_365d`, `event.quality_confidence`.
4. **The cause of their nullity is destroyed event history, not thin data.** 1,166 of
   1,303 observations are orphaned from `canonical_events`; in the training split it is
   835 of 835, 100 %.
5. **It is a chronological disjunction.** All 137 surviving events postdate 2026-09-03;
   the training window ends 2026-08-15. The two sets cannot intersect.
6. **This explains why the 2026-11-04 repair changed nothing about the fit.** It
   restored three *article*-derived features to ~100 % and stopped further deletion, as
   designed. It was never capable of resurrecting deleted events — and the five fatal
   columns are all event-derived.
7. **The damage is pre-existing and static.** Run #19 deleted 0 rows. Nothing about the
   Nov 4 run caused or worsened this.
8. **The binding constraint is TD-20**, canonical event identity. Until event ids are
   stable, re-deriving the destroyed events would simply orphan the record again under
   new ids.

---

## 11. Limitations — stated plainly

1. **One dataset, one point in time.** Everything here describes the 2026-11-04
   production snapshot. No earlier snapshot was available.
2. **The 2026-10-07 regression is explained but not proven.** That evaluation fit
   successfully (746 train rows, `abstention_rate = 0.0294`) with the **same 26
   columns**, including all five fatal ones — so the column set never changed, and the
   values must have been present in the train window then and null now. That is
   consistent with every observation here, but **the Oct 7 database no longer exists**,
   the release asset having been overwritten each run, so it cannot be demonstrated
   directly. Treated as the strongest available explanation, not as fact.
3. **The code path is replicated, not executed.** No production script was run, by
   instruction. The replication reproduces all nine persisted production figures
   exactly (§2), which is strong but not identical to instrumenting the real call.
4. **`feature_version` was not analysed.** Whether the null `event.*` rows carry a
   different `feature_version` from the numeric ones was not examined; it would not
   change the attrition arithmetic.
5. **The 5 anomalous rows** where the event exists but `event.confidence` is still null
   were not individually investigated. They are immaterial to the 835.
6. **Coverage denominators differ between sources by design.** Stage 7 reports over
   1,303 observations; this report over the 1,194 design-matrix rows. Both are shown in
   §5 so the figures reconcile rather than appear to conflict.
7. **No fix was implemented, tested or proposed in code**, per instruction.

---

## 12. Recommended next action — one step, not performed

**Decide the canonical-event identity question (TD-20) before anything else. Nothing
downstream can be repaired while event ids are unstable.**

That is a design decision, not an implementation task, and it is yours to make. The
evidence now says the choice is between:

- **(a)** Make canonical event ids **stable** under re-fusion, then re-derive events and
  re-link the 1,166 orphaned observations. Only this recovers the training history.
- **(b)** Accept the loss and **fit on event-independent features only** — 825 of 835
  train rows are already complete without the five `event.*` columns. A modelling
  decision about the feature set, explicitly *not* a gate change and *not* imputation.
- **(c)** Treat the research record as beginning 2026-09-03 and discard the orphaned
  period as unrecoverable.

**Two small, strictly additive diagnostics are worth doing whichever path is chosen**,
because both convert silent failures into loud ones:

1. Have `_clean_rows` (or its callers) record rows dropped **per column** in
   `training_notes`. The 0-of-835 collapse would have been visible on 2026-10-11
   instead of after three weeks and six failed runs.
2. Add the `research_observations.event_id → canonical_events` join to the pipeline's
   orphan checks. 89.5 % of the record dangles and no stage says a word (§8.3).

**Not recommended, and not performed:** any change to `_clean_rows`, the feature
registry, feature definitions, thresholds, model gates or training logic; any
imputation; any removal of features from the model; any new training experiment; any
re-derivation of events before TD-20 is settled.

---

## 13. Safety attestation

| Constraint | Status |
|---|---|
| Strictly read-only | **Held.** Database opened `file:…?mode=ro`; GET requests only. |
| No pipeline execution or workflow dispatch | **Held.** No run triggered; run #19 is `event=schedule`, attempt 1. |
| No database writes or migrations | **Held.** No `INSERT`/`UPDATE`/`DELETE`/`CREATE` issued; production DB never opened writable. |
| No change to `_clean_rows`, features, registry, gates, thresholds, training logic | **Held.** `git status` shows no modification under `src/`, `scripts/`, `tests/`, `.github/`. |
| No imputation, no feature removal | **Held.** Both measured as counterfactuals only (§6.4). |
| No new training experiment | **Held.** Nothing fitted. |
| Diagnostic code outside tracked files | **Held.** Scripts live in the session scratchpad, outside the repository; run with `python -I`, DB path passed as an argument. |
| Production dataset labelled, no substitution | **Held.** Identified by SHA-256 and asset timestamp (§2); the stale local copy was explicitly rejected. |
| No secrets, tokens or signed URLs exposed | **Held.** The release asset is public; no credential was used or printed. |
| No existing report overwritten | **Held.** This filename did not previously exist. |

**Retrieved artefact, for disclosure:** the 311.4 MB production database copy is at
`C:\Users\GEORGE~1\AppData\Local\Temp\claude\C--Users-GeorgetaS-Documents-marketlens-claude-code\9f00b951-97bd-4c04-801c-7a22eb0e61df\scratchpad\prod_db\marketlens_prod_2026_11_04.db`
— outside the repository, in session temp, read-only in use, and safe to delete.

---

*Prepared 2026-11-04. Dataset: `db-latest` asset, SHA-256 `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d`, produced by `pipeline.yml` run #19 (`41799034857`) on commit `9c94289efe9d68f934dc195c6acebc1de88b56b4`. Evidence only; no fix implemented.*
