# `train_models.py` Persistence Failure — `int(None)` on `beats_all_baselines`

**Repository** MarketLens · `mihneapetrustefan-dotcom/MarketLens`
**`origin/main`** `ab94e065f3fe44ebb9275215ea855b1deb5b921d` (fetched 2026-10-31;
tip = the bot's "Pipeline run 2026-10-31 10:55 UTC" on top of the PR #1
merge `23e1f1f`)
**Historical version** run #16's commit `1547c6af9514511e4979676a395c6db41b05655b`,
`scripts/train_models.py` blob `8d63830`
**Current version** `origin/main`, same path, blob `d2c82d2`
**Date** 2026-10-31
**Mode** Strictly read-only offline inspection. No source, test or schema
was edited; no commit, no push; `train_models.py` was **not** run; no
training or evaluation was executed; no provider was contacted; the
production database was not opened; no workflow was dispatched; the
protected D20 experiment and its data were not touched; and no model was
promoted or qualified. This report is the only file written.

**Method** Both blobs were read directly from git, the `persist()` region
was diffed byte-for-byte, and `beats_all_baselines` was traced from its
definition through evaluation construction, persistence, the database
schema and every consumer. Statements are **VERIFIED** when a command in
section 9 produced them, **INFERRED** when they follow necessarily from
verified code, and **ASSUMPTION** otherwise.

---

## 1. Historical failure and exact traceback

### 1.1 What the reported failure says, checked against the code

| Reported | Verified against `1547c6a` |
|---|---|
| Stage `8/16 Train models`, `scripts/train_models.py`, `persist()` | **Confirmed** — `persist()` begins at line 211 |
| **Line 242** | **Confirmed exactly** |
| Failing expression `int(evaluation.b****s_all_baselines)` | **Confirmed in substance.** Line 242 reads `int(evaluation.beats_all_baselines), evaluation.abstention_rate,` |
| `TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'` | **Consistent** — this is precisely what `int(None)` raises in CPython |

Line 242 at commit `1547c6a`, in context:

```python
238    """, (
239        evaluation.evaluation_id, evaluation.trained_model_id, evaluation.model_qualified_id,
240        evaluation.window_label, evaluation.sample_size, evaluation.cluster_count,
241        evaluation.effective_sample_size, int(evaluation.small_sample),
242        int(evaluation.beats_all_baselines), evaluation.abstention_rate,
243        json.dumps(evaluation.metrics), json.dumps(evaluation.notes), _iso(evaluation.evaluated_at),
244    ))
```

**Two corrections to the reported details**, stated as facts rather than
quibbles because they matter for anyone searching the code:

1. The field is **`beats_all_baselines`**, not `boosts_all_baselines`. No
   identifier `boosts_all_baselines` exists anywhere in the repository.
   **ASSUMPTION:** a transcription slip in the report, not a second field.
2. "Primary AUC: None" cannot be literally right for the model this stage
   trains. `primary_metric_name()` (`src/modeling/engine.py:170`) returns
   `"directional_accuracy"` for `PredictionTask.DIRECTION` and **`"mae"`**
   for everything else; the stage trains `ridge_abnormal_return`
   (`PredictionTask.ABNORMAL_RETURN`), so the primary metric was **`mae`**,
   and no metric named AUC is computed anywhere in `compute_metrics`. The
   *substance* of the observation — the primary metric was `None` — is
   exactly what the code predicts.

**Note on the traceback itself:** the exception text was supplied in the
task description. This analysis could not read run #16's log (the previous
investigation established that Actions logs require `actions:read`, which
is not available here), so the traceback is **taken as given** and then
checked for consistency against the code. Everything about it that *can* be
checked offline — the file, the function, the line number, the expression,
the exception type, and the state that produces it — checks out.

### 1.2 The state that produces it, reconstructed from the code — VERIFIED

```
compute_metrics(...)  →  {}            # every metric omitted, never zeroed
          ↓
model_score = evaluation.metrics.get("mae")  →  None      # engine.py:361
          ↓
BaselineComparison(model_score=None, baseline_score=…)    # engine.py:375
          ↓
.improvement  →  None                                      # model_models.py:290
          ↓
.beats_baseline  →  None                                   # model_models.py:296
          ↓
beats_all_baselines = all([]) if [] else None  →  None     # model_models.py:389
          ↓
int(None)  →  TypeError                                    # train_models.py:242
```

Every reported symptom sits on this path: metrics `{}`, abstention rate
1.0 (every prediction `None`, so no `(actual, predicted)` pair survives and
every metric is omitted), baseline comparisons with "unavailable model
values" (`model_score=None` on all of them), and the primary metric `None`.

---

## 2. Historical versus current implementation

### 2.1 `persist()` — byte-identical. The defect is untouched.

`scripts/train_models.py` did change in PR #1: 39 insertions, 12 deletions
between `1547c6a` and `origin/main`. **But the `persist()` region
(lines 211–255) is byte-identical** — both extracts hash to
`1a8429f4796b9e28…`, and `diff` reports no differences.

In current `origin/main` the offending lines are still at the **same line
numbers**:

```
241:        evaluation.effective_sample_size, int(evaluation.small_sample),
242:        int(evaluation.beats_all_baselines), evaluation.abstention_rate,
```

### 2.2 What PR #1 actually changed in this file

| Region | Change | Bearing on the defect |
|---|---|---|
| `main()`, argument parsing | adds `--family {ridge,logistic}`, **default `ridge`** | None. `pipeline.yml` does not pass `--family`, so the trained specification is unchanged from the historical run |
| `main()`, specification construction | the single `ModelSpecification(...)` becomes an `if args.family == "logistic": … else: …` | None. The `else` branch reproduces the historical specification exactly — `ridge_abnormal_return`, `alpha 1.0` |
| `persist()` | **no change** | The defect survives verbatim |
| guards before `persist()` | **no change** | Reachability of `persist()` is unchanged |

### 2.3 Evaluation result construction and serialization

- **Construction** (`src/modeling/engine.py`, `train_and_evaluate`): PR #1
  changed `compute_metrics`, `directional_accuracy` and `hit_rate` to take a
  `prediction_threshold`, so a probability-emitting family is read at 0.5
  instead of 0. It did **not** change how `ModelEvaluation` is built, how
  `baseline_comparisons` are appended, or the `if not Y_clean: return
  evaluation` early exit.
- **Serialization**: unchanged. `metrics` and `notes` go through
  `json.dumps`; `small_sample` and `beats_all_baselines` go through `int()`.
- The new threshold plumbing does not remove the `None` route. It changes
  *which* predictions count as "up", not whether a metric can be omitted.
  `compute_metrics`'s own contract, reinforced by PR #1's docstring, is that
  **"Values that cannot be computed are OMITTED, never defaulted to zero."**

### 2.4 `int(evaluation.small_sample)` on line 241 is safe — VERIFIED

`small_sample` is a property returning `self.effective_sample_size <
self.MIN_EFFECTIVE_SAMPLE`, and `effective_sample_size` is
`self.cluster_count or self.sample_size` — an `int` in every case. It is
therefore always a `bool` and never `None`. **Only line 242 is exposed.**

---

## 3. Origin and semantics of `beats_all_baselines`

### 3.1 Definition — `src/domain/model_models.py:389`

```python
@property
def beats_all_baselines(self) -> Optional[bool]:
    results = [c.beats_baseline for c in self.baseline_comparisons if c.beats_baseline is not None]
    return all(results) if results else None
```

**`None` is deliberate, declared in the type, and load-bearing.** The
surrounding class makes the three-way distinction explicit:

```python
@property
def is_deployable(self) -> Optional[bool]:
    """
    Requires: beats every baseline AND has a large enough effective
    sample. Returns None when it cannot be judged -- which is
    different from False, and both are different from True.
    """
    if self.beats_all_baselines is None:
        return None
```

and `honest_summary()` has a dedicated branch for it:

> `"No baseline comparison available — this result cannot be interpreted."`

### 3.2 Exactly when it is `None` — VERIFIED, two independent routes

1. **No usable baseline comparison.** `beats_baseline` is `None` whenever
   `improvement` is `None`, which happens when either `model_score` or
   `baseline_score` is `None`. With the model abstaining on every test row,
   `metrics == {}`, so `model_score` is `None` for *all* mandatory
   baselines (`BASELINE_HISTORICAL_MEAN`, `BASELINE_MAJORITY_CLASS`) and the
   filtered list is empty. **This is the run #16 route.**
2. **No comparisons at all.** `train_and_evaluate` returns early at
   `if not Y_clean: evaluation.notes.append("no usable test observations");
   return evaluation`, before any baseline is fitted. The returned
   evaluation has `baseline_comparisons == []`, so the property is `None`
   again — and `main()` still proceeds to `persist()`.

So the crash is reachable by two distinct paths, only one of which the
reported symptoms describe.

### 3.3 Is `None` an intentional representation of an unavailable metric?

**Yes — VERIFIED, from four independent places in the repository:**

1. The property's own return type is `Optional[bool]` and
   `is_deployable`'s docstring spells out that `None` ≠ `False` ≠ `True`.
2. `compute_metrics`'s contract: values that cannot be computed are
   **omitted, never defaulted to zero**.
3. `src/modeling/promotion.py:116` already persists the same field
   correctly, preserving the distinction:
   ```python
   None if verdict.beats_all_baselines is None else int(verdict.beats_all_baselines),
   ```
4. `src/adaptive/model_inventory.py:358` **reads the stored column back
   expecting NULL to be possible**:
   ```python
   beats_all_baselines=(bool(beats) if beats is not None else None),
   ```

`persist()` is the outlier. The correct idiom exists one module away.

### 3.4 Why writing `0` would be wrong — VERIFIED, with a concrete consumer

`src/autoresearch/observations.py` finds models that **lost** to their
baselines with:

```sql
SELECT … FROM model_evaluations WHERE beats_all_baselines = 0
```

and reports them as `detail="beats_all_baselines=0, …"`. Writing `0` for
"could not be judged" would therefore not merely lose information — it
would **manufacture a false factual claim** that the model was compared to
its baselines and lost. That is precisely the conflation the task's
semantic constraint forbids, and it is enforced here by a real query, not
by style preference.

---

## 4. Database schema and nullability — the second half of the defect

| Table | Column | Definition | Source |
|---|---|---|---|
| `model_evaluations` | `beats_all_baselines` | **`INTEGER NOT NULL DEFAULT 0`** | `src/data_access/model_schema.py:97` |
| `model_promotions` | `beats_all_baselines` | `INTEGER` (nullable) | `src/data_access/model_promotion_schema.py:58` |

The two tables disagree about the same field. The nullable one is written
by the code that handles `None` correctly; the `NOT NULL` one is written by
the code that crashes on `None`.

**This means a Python-only fix is not sufficient.** Passing `None` through
to the current `model_evaluations` would exchange the `TypeError` for an
`sqlite3.IntegrityError: NOT NULL constraint failed`. There are two further
complications, both verified:

- `initialize_model_schema` creates the table with
  `CREATE TABLE IF NOT EXISTS`, so **editing that DDL would not change the
  existing production table** — only databases created from scratch
  afterwards.
- SQLite cannot drop a `NOT NULL` constraint with `ALTER TABLE`. Relaxing
  it on the live database requires the twelve-step table rebuild
  (create new, copy, drop, rename), guarded and idempotent, which is a
  materially larger change than a one-line fix and is not something this
  read-only analysis should design unilaterally.

Also note `src/data_access/model_schema.py:140` indexes the column
(`idx_evals_beats`), which is unaffected by nullability but means the
column is queried by value in practice.

---

## 5. Relevant existing test coverage

| Concern | Covered? | Evidence |
|---|---|---|
| `beats_all_baselines is None` at the **domain** level | **Yes** | `tests/modeling/test_modeling.py::test_no_baselines_means_the_result_is_uninterpretable` builds a `ModelEvaluation` with no comparisons and asserts `beats_all_baselines is None`, `is_deployable is None`, and that `honest_summary()` says "cannot be interpreted" |
| Metrics omitted rather than zeroed | **Yes** | `test_negative_r_squared_is_reported_not_clamped`, plus `compute_metrics`'s contract |
| `train_models.py --apply` end to end | **Yes, but only on healthy data** | `tests/scripts/test_train_models.py::TestTrainEndToEnd` — the fixture seeds 25 clusters, so metrics compute and `beats_all_baselines` is a real `bool`. Tests cover model+evaluation persisted, 2 baseline comparisons persisted, `small_sample` persisted as 1, cluster count, and test-set predictions |
| Refusal before training on too little data | **Yes** | `test_refuses_when_too_few_rows` and `test_refuses_when_no_labels_exist` assert exit code 2 and zero rows — but these fire at the `len(X) < 10` / empty-test-set guards, **before** evaluation |
| **Persisting an evaluation whose `beats_all_baselines` is `None`** | **NO** | No test anywhere calls `persist()` — or runs `--apply` — with an evaluation lacking usable baseline comparisons |
| **Total abstention carried through `persist()`** | **NO** | Abstention is tested in `tests/modeling/*` at the engine/domain level only |
| Nullable metric round-trip through `model_evaluations` | **NO** | `tests/modeling/test_model_quality_gate.py` inserts rows directly with `int(beats)` where `beats` is always a `bool`; nothing inserts or reads NULL |

**This is the coverage gap that let the defect ship.** The `None` case is
tested exactly where it is handled correctly (the domain model) and nowhere
near the one call site that mishandles it.

---

## 6. Does the bug remain in current `main`?

**Yes. Unchanged, at the same line, with the same reachability.**

| Check | Result |
|---|---|
| `persist()` identical between `1547c6a` and `origin/main` | **Yes** — byte-identical, both hash `1a8429f4796b9e28…` |
| `int(evaluation.beats_all_baselines)` still present | **Yes** — `origin/main` line 242 |
| `beats_all_baselines` can still return `None` | **Yes** — property unchanged; both routes of 3.2 intact |
| Any new guard between evaluation and `persist()` | **No** — `main()`'s only early exits are `len(X) < 10` → 2, empty test set → 2, and `not args.apply` → 0 |
| Does PR #1 make the `None` state more or less likely? | **Unresolved.** The threshold work changes which predictions count as "up", so it can change whether `directional_accuracy` is computable. For the ridge path the primary metric is `mae`, which the change does not touch. **ASSUMPTION:** likelihood is materially unchanged for `ridge` |

**Attribution of run #16 to this defect (task 12): high confidence.** The
file, function, line number, expression and exception type all match, and
every piece of reported evaluation state is exactly what the code produces
on the way to that line. The one reservation is that the traceback was
supplied rather than read from the log, so this is corroboration of a
reported trace against the code, not independent observation of it.

**Runs #11–#15 (task 13): NOT attributed.** Their logs were not readable,
and nothing here establishes their cause. What is known from the previous
investigation is only that each had exactly one hidden stage failure with
the same shape. Stage 8 *did* run in all six, which makes the same defect a
plausible candidate — but plausible is not supported, and this report does
not claim it.

---

## 7. Smallest correct fix

The defect is that `persist()` applies `int()` to a value its own domain
model declares `Optional[bool]`, while the correct idiom already exists in
`src/modeling/promotion.py:116`. The honest minimum has **two parts**,
because the column forbids the only correct value.

**Part 1 — the call site (one line).** In `scripts/train_models.py:242`,
mirror the existing idiom:

```python
#   from:
int(evaluation.beats_all_baselines),
#   to:
None if evaluation.beats_all_baselines is None else int(evaluation.beats_all_baselines),
```

This preserves all four states the task requires: measured `True` → 1,
measured `False` → 0, unavailable/not-applicable → NULL. It weakens no
gate, promotes nothing, and invents no number.

**Part 2 — the column must accept NULL.** `model_evaluations.beats_all_baselines`
is `INTEGER NOT NULL DEFAULT 0`, so Part 1 alone converts a `TypeError`
into an `IntegrityError`. Because `initialize_model_schema` uses
`CREATE TABLE IF NOT EXISTS`, the live database needs an explicit guarded
migration (SQLite table rebuild) in addition to the DDL edit. Existing rows
are all 0 or 1 and carry over unchanged; readers are already prepared —
`model_inventory.py:358` maps NULL to `None` today — and
`observations.py`'s `WHERE beats_all_baselines = 0` keeps working and
*stops* mistakenly counting uninterpretable evaluations as losses.

**Also worth fixing in the same change, and no larger:** add the missing
test. A single case that builds an evaluation with no usable baseline
comparison, persists it, and asserts the stored value is NULL — not 0 —
would have caught this and will stop it returning.

**A cheaper alternative, offered for the decision rather than recommended.**
If relaxing the constraint is judged too invasive for now, `main()` could
refuse to persist an evaluation the repository's own semantics call
uninterpretable — detect `evaluation.beats_all_baselines is None`, print the
reason, and return a non-zero code *before* `persist()`. That turns an
unhandled `TypeError` into a stated refusal and needs no schema change, but
it also discards the trained-model row, so the run would record nothing at
all about an attempt that did happen. **Part 1 + Part 2 is the
semantically correct fix; this is a containment measure.**

**Explicitly rejected:** `int(bool(...))`, `or 0`, `if … else 0`, or a
`DEFAULT 0` fallback. Each records "unavailable" as "lost to baselines",
which `observations.py` would then report as a factual loss.

---

## 8. Risks and unresolved questions

| # | Item | Severity | Note |
|---|---|---|---|
| R1 | The defect is live on `main` and stage 8 runs unconditionally on a scheduled pipeline | **High** | The next scheduled run trains and persists. If the data still produces total abstention, stage 8 fails again — silently, because `continue-on-error: true` reports it as success |
| R2 | A Python-only fix converts `TypeError` into `IntegrityError` | **High** | The `NOT NULL` column must be addressed in the same change, or the fix is not a fix |
| R3 | Relaxing `NOT NULL` on the live table needs a table rebuild | Medium | `CREATE TABLE IF NOT EXISTS` will not do it. A guarded, idempotent migration is required, and it touches a table other components read |
| R4 | Second `None` route is untested too | Medium | `if not Y_clean: return evaluation` reaches `persist()` with zero comparisons. Any fix and test should cover both routes, not just total abstention |
| R5 | Runs #11–#15 unattributed | Open | See 6. Do not assume one cause across six runs without their logs |
| R6 | Whether the triggering data condition still holds | Open | Cannot be checked — it needs the production database, which is out of bounds here, and stage 8 was **skipped** in the green manual run #17, so #17 proves nothing about it |
| R7 | The traceback was supplied, not read | Low | Every offline-checkable element of it matches the code |
| R8 | Field-name and metric-name discrepancies in the report | Low | `boosts_all_baselines` → `beats_all_baselines`; "AUC" → `mae`. Recorded so a search for the wrong identifier does not conclude the code is absent |

---

## 9. Evidence, inspected files and commands

**Inspected (read-only):** `scripts/train_models.py` at both
`1547c6a` (blob `8d63830`) and `origin/main` (blob `d2c82d2`);
`src/domain/model_models.py` (`BaselineComparison`, `ModelEvaluation`);
`src/modeling/engine.py` (`train_and_evaluate`, `compute_metrics`,
`primary_metric_name`, `higher_is_better`, `MANDATORY_BASELINES`);
`src/modeling/promotion.py`; `src/data_access/model_schema.py`;
`src/data_access/model_promotion_schema.py`;
`src/adaptive/model_inventory.py`; `src/autoresearch/observations.py`;
`tests/scripts/test_train_models.py`; `tests/modeling/test_modeling.py`;
`tests/modeling/test_model_quality_gate.py`.

```
# state
git fetch --no-tags origin main ; git rev-parse origin/main       # ab94e06
git branch --show-current ; git rev-parse HEAD ; git status --porcelain
git cat-file -t 1547c6af9514511e4979676a395c6db41b05655b          # commit

# the two versions of the file
git ls-tree 1547c6a  -- scripts/train_models.py                   # blob 8d63830
git ls-tree origin/main -- scripts/train_models.py                # blob d2c82d2
git cat-file -p 8d63830 | sed -n '205,260p'                       # line 242 confirmed
git cat-file -p d2c82d2 | grep -n 'int(evaluation\|beats_all_baselines\|small_sample'

# proof that persist() is untouched
diff <(git cat-file -p 8d63830 | sed -n '211,255p') \
     <(git cat-file -p d2c82d2 | sed -n '211,255p')               # no differences
sha256sum of both regions                                         # 1a8429f4796b9e28…
git diff --stat 1547c6a origin/main -- scripts/train_models.py    # 39 +, 12 -

# tracing the field
grep -rn 'beats_all_baselines' src/ scripts/ tests/ --include=*.py
sed -n '350,425p' src/domain/model_models.py                      # property, is_deployable, honest_summary
grep -n -A28 'class BaselineComparison' src/domain/model_models.py # improvement, beats_baseline
sed -n '330,392p' src/modeling/engine.py                          # evaluation construction
grep -rn -A14 'def primary_metric_name' src/modeling/engine.py    # 'mae' for ABNORMAL_RETURN
grep -n -A5 'MANDATORY_BASELINES *=' src/modeling/engine.py       # two baselines
git diff <merge-base>..3eb8436 -- src/modeling/engine.py          # threshold work only

# schema and consumers
sed -n '80,115p' src/data_access/model_schema.py                  # NOT NULL DEFAULT 0
sed -n '50,65p' src/data_access/model_promotion_schema.py         # nullable twin
sed -n '385,400p' src/autoresearch/observations.py                # WHERE beats_all_baselines = 0
sed -n '350,362p' src/adaptive/model_inventory.py                 # reader already maps NULL -> None

# tests
sed -n '235,262p' tests/modeling/test_modeling.py
sed -n '136,200p' tests/scripts/test_train_models.py
sed -n '95,125p' tests/modeling/test_model_quality_gate.py
grep -rln 'abstention\|abstain' tests/ --include=*.py
```

---

## 10. Final status

### BUG CONFIRMED

`scripts/train_models.py:242` calls `int()` on
`evaluation.beats_all_baselines`, a property whose declared type is
`Optional[bool]` and whose `None` value the surrounding domain model treats
as a distinct, meaningful state ("this result cannot be interpreted"). The
`persist()` function is **byte-identical** between run #16's commit and
current `origin/main`, both `None` routes remain reachable, and no guard
was added between evaluation and persistence. PR #1 changed this file only
by adding a `--family` option that defaults to the historical behaviour and
that `pipeline.yml` does not pass.

Run #16's reported failure is attributed to this defect with **high
confidence**: file, function, line 242, expression, exception type and
every item of reported evaluation state all agree with what the code
produces. Runs #11–#15 are **not** attributed — their logs were not
readable and nothing here supports a claim about them.

The fix is small but not one-sided: the call site must stop coercing
`None`, **and** `model_evaluations.beats_all_baselines` must stop being
`NOT NULL DEFAULT 0`, because `src/autoresearch/observations.py` reads `0`
as "the model lost to its baselines" and would otherwise be told something
untrue.

---

## 11. Recommended next action

**Decide Part 2 before writing Part 1.** The one-line change at
`train_models.py:242` is correct and ready, but on its own it trades a
`TypeError` for a `NOT NULL` `IntegrityError`, so the real decision is
whether to make `model_evaluations.beats_all_baselines` nullable — which,
because `initialize_model_schema` is `CREATE TABLE IF NOT EXISTS`, means a
guarded SQLite table rebuild against a database other components read.

Concretely, as one small change set when you authorise it: relax the
column, apply the `promotion.py:116` idiom at line 242, and add the one
missing test — persist an evaluation with no usable baseline comparison and
assert the stored value is **NULL, not 0** — covering both `None` routes
from section 3.2.

Until that lands, stage 8 will keep failing on the same data condition and
keep reporting as green, because `continue-on-error: true` hides it. If
Sunday's scheduled run matters more than the fix, the interim option is to
dispatch the pipeline with `train=false`, which skips stage 8 entirely —
the same configuration that made run #17 pass.

No code, test or schema was changed by this analysis, and no model was
promoted or qualified.
