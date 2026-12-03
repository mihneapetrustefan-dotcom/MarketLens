# Canonical event identity: stability design and historical recovery feasibility — 2026-11-04

**Scope:** design and feasibility investigation only. Read-only. **Nothing was
implemented, no event was re-derived, no identifier was altered, no database was
written.** See §10 for the full statement of what ran.

---

## 1. Executive summary and recommendation

### 1.1 What the investigation found

The identity defect is **one line in a three-link hash cascade**, and the two links
either side of it are already stable:

```
article_id + event_type        →  report_id       'evt-' + sha1(…)[:16]     STABLE
sorted(report_ids)             →  canonical_id    'ce-'  + sha1(…)[:16]   ← UNSTABLE
canonical_id + instrument_id   →  observation_id  'obs-' + sha1(…)[:16]     inherits
```

Only the middle link keys identity on **mutable set membership**. Everything
downstream inherits that instability, which is why 1,166 observations are orphaned.

**Three findings change the picture materially from what the 2026-11-04 attrition
diagnostic could see:**

1. **The occurrence-level anchor the design needs already exists and is already
   persisted.** `canonical_events.fingerprint` is computed from
   `event_type | sorted(primary+secondary entity ids) | 3-day time bucket` — a property
   of the *occurrence*, not of the report set. It is non-null on 100 % of rows and
   unique on 137 of 137 in production. **No new identity primitive has to be invented.**
2. **A report-level supersession pattern already exists and is proven in production.**
   `events` carries `supersedes_event_id`, `version` and `status`, with
   `TERMINAL_STATUSES = {superseded, cancelled, retracted}` honoured by the retention
   logic. `canonical_events` has no equivalent. The recommendation extends a working
   pattern rather than introducing a foreign one.
3. **97.9 % of the orphaned observations are recoverable with cryptographically proven
   identity**, because the lost records survive in two places nobody had checked:
   a local snapshot pair, and `fusion_decisions` — which `delete_canonical_events`
   never prunes.

### 1.2 Recommendation

**Adopt Design D — fingerprint-anchored immutable identity with an explicit alias and
lineage table.** Not because it is easiest (it is not; C is easier and B is far easier),
but because it is the only option that satisfies all five Part 5 safeguards
simultaneously. Designs A, B and C each violate at least one.

| | A: immutable id, mutable membership | B: anchor on fingerprint | C: alias table only | **D: B + C (recommended)** |
|---|---|---|---|---|
| Stable when reports added/removed | ✅ | ✅ | ❌ ids still churn | ✅ |
| Stable across merge/split | ❌ undefined | ⚠️ merge silently | ✅ recorded | ✅ recorded |
| Historical ids never silently change | ⚠️ | ❌ one-off break | ✅ | ✅ |
| Old id → new identity traceable | ❌ | ❌ | ✅ | ✅ |
| Duplicate prevention | ❌ weakest | ✅ | ❌ | ✅ |
| Merges/splits auditable | ❌ | ❌ | ✅ | ✅ |
| Migration complexity | high | **low** | low | medium |
| Wrong-merge risk (measured) | low | **0.38 %** | low | **0 % with the guard** |

**The single decisive measurement:** anchoring identity on the fingerprint alone
(Design B) would have merged **4 of 1,056** distinct canonical events in the larger
snapshot — a 0.38 % wrong-merge rate. Every one of the four is an `earnings` row with
an **empty `event_time`**, because `_time_bucket(None)` returns the literal string
`"unknown"` and collapses every unknown-time event of that type and entity set into one
bucket. That is a precise, identifiable mechanism, not a vague risk — and Design D
closes it with one rule: **never assign identity by fingerprint when `event_time` is
unknown; fall back to an explicitly unresolved identity.** A missing event is then never
replaced with a guessed one, which is the Part 5 safeguard that Design B alone breaks.

### 1.3 Recovery headline

| Tier | Observations | Share | Basis |
|---|---|---|---|
| **1 — recoverable from preserved structured records** | **1,035** | **88.8 %** | present in a snapshot with complete, hash-verified membership |
| **2 — reconstructable, membership proven** | **107** | **9.2 %** | membership from `fusion_decisions`; all member reports re-derivable from retained articles |
| **3 — partially recoverable** | 20 | 1.7 % | membership record incomplete; id cannot be re-derived |
| **4 — irrecoverable identity** | 4 | 0.3 % | no membership record anywhere |
| **Tiers 1 + 2 — proven identity** | **1,142** | **97.9 %** | |

And because `observation_id = 'obs-' + sha1(event_id|instrument_id)` — verified on
**1,303 of 1,303** rows — restoring the canonical ids restores observation identity
**identically**. Recovery would **not rewrite a single observation, label or
timestamp**. That is what makes this feasible without violating the safeguards.

**Two cautions stated up front.** The snapshots are **local, gitignored and unbacked**
— one disk failure from ending this option (TD-21). And re-derivation for tier 2 is
**blocked by a code constraint**, not a data one: see §6.4.

---

## 2. The existing identity-generation mechanism

### 2.1 Report identity — `scripts/populate_events.py:94`

```python
def report_id_for(article_id: str, event_type: str) -> str:
    digest = hashlib.sha1(f"{article_id}|{event_type}".encode("utf-8")).hexdigest()
    return f"evt-{digest[:16]}"
```

A report is *one article's claim about one event type*, so `(article_id, event_type)` is
its natural key. **This link is stable**, and §6.3 shows it is also *invertible*, which
is what makes tier-2 recovery possible at all.

The extractor mints `uuid4()` internally; line 236 overwrites it with the deterministic
id before persistence.

### 2.2 Canonical identity — `scripts/fuse_events.py:112` — the defect

```python
def canonical_id_for(report_ids: List[str]) -> str:
    joined = "|".join(sorted(report_ids))
    return f"ce-{hashlib.sha1(joined.encode('utf-8')).hexdigest()[:16]}"
```

The code states the consequence itself, without euphemism:

> *"CONSEQUENCE, STATED PLAINLY: if a later run attaches an additional report to a
> group, the group's id changes. That is why `persist()` prunes canonical rows absent
> from the current run — the fusion output is a derived view over `events`."*

The reasoning is coherent **on its own premise**: if a canonical row is only a derived
view, recomputing it wholesale is sound. The premise is what failed. Four durable
consumers treat `canonical_event_id` as a **persistent key**, not a view key:
`research_observations.event_id`, `event_studies.event_id`, `signals.event_id`, and
`research_observations.observation_id` (which hashes it). A derived view cannot be a
primary key for records that outlive the derivation.

**Single mint site.** `src/fusion/engine.py:98` is the only place a canonical id is
minted (`cev-{uuid4}`), and `fuse_events.persist()` remaps every one through `id_map`
before writing. A design change therefore has exactly **one** production chokepoint.

### 2.3 Observation identity — `scripts/build_research_observations.py:117`

```python
def observation_id_for(event_id: str, instrument_id: str) -> str:
    digest = hashlib.sha1(f"{event_id}|{instrument_id}".encode("utf-8")).hexdigest()
```

Verified against production: **1,303 of 1,303** observation ids match this derivation
exactly, 0 differ.

### 2.4 How membership change propagates

| Operation | Effect on canonical id | Effect on consumers |
|---|---|---|
| A report **joins** a group | **id changes** (new hash) | every stored reference dangles |
| A report **leaves** a group | **id changes** | every stored reference dangles |
| Two groups **merge** | both old ids vanish, one new id | both reference sets dangle |
| One group **splits** | old id vanishes, N new ids | references dangle, no successor recorded |
| Group re-fused **unchanged** | **id identical** (stable) | no effect |
| Source article **archived out of `articles`** | report absent from rebuild → group shrinks → **id changes** | **this is the actual trigger** (§6.4) |

**There is no merge or split operation at the canonical level at all.** Merges and
splits are *emergent* — they happen implicitly when the hash input changes.
`src/fusion/clustering.py:179` has `split_cluster`, but `clustering.py` is not used by
the fusion engine (TD-07), so it does not participate in identity.

### 2.5 What preserves history today — partly by accident

| Mechanism | Preserves | Deliberate? |
|---|---|---|
| `events.supersedes_event_id` + `version` + `status` | **report** lineage | **Yes** — a working, honoured pattern |
| `TERMINAL_STATUSES` in `src/events/retention.py:124` | superseded/cancelled/retracted reports | Yes |
| `canonical_events.fingerprint` | the occurrence anchor | Yes, but **not used for identity** |
| **`fusion_decisions`** | **`report_id → canonical_event_id` for deleted events** | **No — an accident, see below** |
| `canonical_event_reports` | current membership only | deleted with its event |
| `event_corrections` table | corrections | **exists, 0 rows, never used** |
| alias / predecessor table | — | **does not exist** |

**The accident that saves the project.** `delete_canonical_events`
(`src/events/retention.py`) cascades across six tables:

```python
for table in ("canonical_events", "canonical_event_participants",
              "canonical_event_reports", "fusion_contradictions",
              "fusion_timeline", "fusion_review_cases"):
    conn.execute(f"DELETE FROM {table} WHERE canonical_event_id = ?", (canonical_id,))
```

`fusion_decisions` is **not in that list**. It therefore still holds
`(report_id, canonical_event_id)` for canonical events deleted weeks ago — **1,153 of
the 1,166** dangling ids. This was not designed as a lineage store; it survived because
it was forgotten. It is the single reason tier 2 exists, and **it should be promoted
from accident to invariant** (§7, stage 0).

---

## 3. Complete map of canonical event id references

### 3.1 Database tables

| Table | Column | Rows | **Dangling** | Class |
|---|---|---|---|---|
| `canonical_events` | `canonical_event_id` (PK) | 137 | — | owner |
| `canonical_event_participants` | `canonical_event_id` | 176 | 0 | child, cascaded |
| `canonical_event_reports` | `canonical_event_id` | 164 | 0 | child, cascaded |
| `fusion_timeline` | `canonical_event_id` | 207 | 0 | child, cascaded |
| `fusion_review_cases` | `canonical_event_id` | 15 | 0 | child, cascaded |
| `fusion_contradictions` | `canonical_event_id` | 0 | 0 | child, cascaded |
| **`fusion_decisions`** | `canonical_event_id` | **1,676** | **1,153 ids** | **NOT cascaded — de facto lineage** |
| **`research_observations`** | `event_id` | 1,303 | **1,166** | **durable consumer** |
| **`event_studies`** | `event_id` | 1,303 | **1,166** | **durable consumer** |
| **`signals`** | `event_id` | 545 | **421** | **durable consumer, previously unreported** |
| `research_observations` | `observation_id` | 1,303 | derived | hashes the event id |
| `event_study_returns` / `_volatility` / `_volume` | via `study_id` | 14,381 / 1,264 / 1,236 | indirect | grandchild |
| `research_features` / `research_labels` | via `observation_id` | 39,328 / 23,423 | indirect | grandchild |

**`signals` is a fourth orphaned consumer and was not identified before this
investigation: 421 of 545 signals reference a canonical event that no longer exists.**

### 3.2 Constraints — the structural root of silent failure

| Constraint type | Count in fusion/research schemas |
|---|---|
| `FOREIGN KEY` | **0** |
| `PRIMARY KEY` | 7 |
| `CREATE INDEX` | 10 |
| `UNIQUE` | 0 |

Repository-wide there are **4** `FOREIGN KEY` declarations, all in
`src/data_access/schema.py` (Phase 1/2 core). The fusion and research schemas declare
**none**. Every cross-table event reference is **implicit**. SQLite would not have
enforced them without `PRAGMA foreign_keys = ON` in any case — but the absence of even a
declaration means **nothing in the system can detect a dangling reference**, which is
exactly how 1,166 accumulated unnoticed. (Recorded as TD-27.)

### 3.3 Code paths

**196 references across 25 non-test modules.** By role:

- **Mints:** `src/fusion/engine.py` (sole site).
- **Derives/remaps:** `scripts/fuse_events.py` (`canonical_id_for`, `id_map`, `persist`).
- **Deletes:** `src/events/retention.py` (`delete_canonical_events`,
  `plan_canonical_retention`).
- **Persists as a durable key:** `scripts/build_event_studies.py`,
  `scripts/build_research_observations.py`, `scripts/generate_signals.py`.
- **Consumes:** `scripts/compute_features.py` (the five `event.*` features),
  `scripts/cache_price_candles.py`, `scripts/adaptive_event_reassessment.py`,
  `scripts/verify_phases.py`.
- **Adaptive/memory layer:** `src/adaptive/` — `corpus_funnel.py`,
  `corpus_versioning.py`, `event_assessment.py`, `event_reassessment.py`,
  `event_relevance.py`, `event_sources.py`, `event_thesis_repository.py`.
- **Domain/schema:** `src/domain/fusion_models.py`, `src/domain/event_position_models.py`,
  `src/data_access/fusion_schema.py`, `src/data_access/adaptive_event_schema.py`.
- **Fusion internals:** `blocking.py`, `corroboration.py`, `clustering.py` (unused).
- **Precedent:** `scripts/recover_historical_corpus.py` — see §7.1.

### 3.4 The feature dependency, verbatim from the data

```
source      = 'phase8_feature_engine'
calculation = 'carried from the fused canonical event (Phase 5)'
```

No canonical event → no value. This is the mechanical link from identity instability to
the five zero-coverage features.

---

## 4. Comparison of identity design alternatives

### 4.1 Design A — immutable canonical identity, mutable report membership

Mint an id once (uuid or first-report-derived); let membership change freely underneath.

- **Report churn:** ✅ stable by construction.
- **Merge/split:** ❌ **undefined.** Nothing says which id survives a merge, and
  nothing records the loser. Reintroduces the current failure by another route.
- **Duplicate prevention:** ❌ **weakest option.** Without an occurrence key, two runs
  that group the same reports differently create two permanent events for one
  occurrence. Over time the register fills with duplicates that no later run can merge.
- **Historical reproducibility:** ❌ identity depends on *when* a report first arrived,
  so the same corpus processed in a different order yields different ids. Rebuilding
  from scratch cannot reproduce the register.
- **Migration:** high — needs a durable mint-once registry plus first-seen bookkeeping.
- **Verdict: reject.** Trades a known failure for an unbounded one.

### 4.2 Design B — anchor identity on a durable source/report identifier

Two sub-variants, both tested against the data:

**B1 — anchor on the earliest report id.** `ce-{sha1(min(report_ids))}`.
- Stable while the earliest report persists; **breaks the moment it is archived or
  superseded** — which is exactly the trigger that caused this incident (§6.4). ❌

**B2 — anchor on the occurrence fingerprint.** `ce-{sha1(fingerprint)}`, the fingerprint
already stored and computed from `event_type | sorted(entity ids) | 3-day bucket`.
- **Report churn:** ✅ stable — adding a report about the same occurrence changes none
  of the three inputs.
- **Duplicate prevention:** ✅ **strongest.** Two groups describing one occurrence
  collapse to one id by construction.
- **Historical reproducibility:** ✅ order-independent and content-addressed.
- **Compatibility:** ⚠️ a **one-off** id change for all 137 live events, requiring the
  alias table of Design C to avoid re-orphaning everything.
- **Migration:** **lowest of all four** — the anchor column already exists and is
  already populated.
- **Wrong-merge risk:** ❌ **measured at 0.38 %** — 4 of 1,056 canonical events in the
  snapshot share a fingerprint. All four are `earnings` with empty `event_time`:

| fingerprint | distinct canonical events collapsed | type | `event_time` |
|---|---|---|---|
| `evt-217cb3b7f22021166e6b` | `ce-11ff40cb67dfee4d`, `ce-1c80ea982958cfa7` | earnings | **empty** |
| `evt-dc17dd852914663ab308` | `ce-e3f7996b55f2923c`, `ce-28a1df7e55c8a70b` | earnings | **empty** |

  `_time_bucket(None)` returns `"unknown"`, so every unknown-time event sharing a type
  and entity set collapses into a single bucket. Two further stability caveats: a
  genuine `event_time` that shifts across a 3-day boundary changes the fingerprint, and
  so does any change in entity resolution.
- **Verdict: necessary but not sufficient.** The right anchor, with a failure mode that
  must be guarded rather than accepted. **Silently merging two real events is worse than
  leaving one unresolved** — Part 5 says so explicitly.

### 4.3 Design C — alias / lineage table only, identity formula unchanged

Keep `canonical_id_for(report_ids)`; add `canonical_event_aliases (old_id, new_id,
reason, superseded_at)` and resolve consumer lookups through it.

- **Report churn:** ❌ **ids still churn on every membership change.** The alias table
  records the churn instead of preventing it; the chain grows without bound, and a
  volatile group accumulates a new alias every run.
- **Merge/split:** ✅ recorded and auditable — its real strength.
- **Old → new traceability:** ✅ exactly what it is for.
- **Duplicate prevention:** ❌ unaddressed.
- **Reproducibility:** ⚠️ reproducible only *with* the alias table; the ids alone are
  not.
- **Migration:** low. **Rollback:** ✅ best of the four — purely additive, drop the
  table to revert.
- **Verdict: necessary but not sufficient.** Cures the symptom, not the cause. Also the
  one design that could be **added first, alone, safely** (§7, stage 1).

### 4.4 Design D — fingerprint-anchored immutable identity with explicit lineage (**recommended**)

1. **Identity** = `ce-{sha1(fingerprint)[:16]}` — anchored on the occurrence (B2).
2. **The unknown-time guard** — if `event_time` is unknown, do **not** assign a
   fingerprint-anchored identity. Mint an explicitly unresolved identity
   (`ce-unresolved-…`) carrying its report set, and leave it unresolved until a time is
   known. This closes the entire measured 0.38 % collision class, since all four cases
   are unknown-time.
3. **Report membership** becomes **evidence**, recorded in `canonical_event_reports`,
   **never identity**. This is the conceptual correction: a report set is *what we know
   about* an occurrence, not *which* occurrence it is.
4. **An alias/lineage table** (C) records every old → new transition with a reason, and
   consumer lookups resolve through it. Nothing is ever deleted.
5. **Explicit merge and split operations** on canonical events, modelled on the existing
   `events.supersedes_event_id` + `version` + `status` pattern — extending a proven
   mechanism, not inventing one. `event_corrections` (present, unused, 0 rows) is the
   natural home for the audit record.
6. **Retention stops pruning canonical rows by absence.** A canonical row ceases to be a
   "derived view"; it becomes a record with a lifecycle, superseded explicitly or not at
   all. This is the same correction PR #3 already made for event reports.

| Criterion | Assessment |
|---|---|
| Report add/remove | ✅ stable — membership is no longer in the key |
| Merge/split | ✅ explicit, recorded, reversible |
| Duplicate prevention | ✅ occurrence-keyed |
| Historical reproducibility | ✅ content-addressed and order-independent |
| Compatibility | ⚠️ one-off remap of 137 live ids, absorbed by the alias table |
| Migration complexity | medium — the honest cost of the recommendation |
| Old → new traceability | ✅ by construction |
| Auditability / rollback | ✅ additive tables; alias table drop reverts |
| Wrong-merge risk | ✅ **0 %** on measured data, with the guard |
| Feature/observation impact | ✅ `observation_id` restored identically (1,303/1,303) |

**Why not simply the easiest option.** B2 alone is by far the cheapest — the anchor
column is already populated — and it would silently merge 4 real events. C alone is
additive and safe, and leaves ids churning forever. Each of the two is half of a
correct answer; D is the pair plus the one guard the measurement showed is needed.

---

## 5. Recommended identity architecture

```
article_id + event_type   →  report_id        evt-sha1       (unchanged, stable)
                                   │
                                   ▼  evidence, not identity
occurrence fingerprint    →  canonical_id     ce-sha1(fingerprint)
  (type | entities | 3-day bucket)            └─ event_time unknown
                                                 → ce-unresolved-…  (explicitly unresolved)
                                   │
                                   ├─ canonical_event_aliases (old_id → new_id, reason, when)
                                   ├─ canonical_event_reports  (membership as evidence)
                                   └─ supersedes / version / status  (mirrors `events`)
                                   │
canonical_id + instrument →  observation_id   obs-sha1       (unchanged; restored identically)
```

**Invariants the design must enforce:**

1. A canonical id, once issued, is **never reused for a different occurrence** and
   **never silently withdrawn**.
2. Identity depends only on occurrence properties — never on which reports happen to be
   loaded in a given run.
3. Every id transition is a **row**, not an absence.
4. An occurrence whose time is unknown is **explicitly unresolved**, never guessed into a
   bucket with another.
5. Retention may mark a canonical row superseded; it may **not** delete it for being
   absent from a rebuild.
6. `FOREIGN KEY` declarations (and a startup `PRAGMA foreign_keys = ON`) on the four
   durable consumers, so a dangling reference becomes impossible rather than merely
   undetected.

---

## 6. Historical recovery feasibility — with evidence

### 6.1 Method, and its control

Identity is content-addressed, so recovery is **verifiable, not merely plausible**:
regroup a candidate membership, recompute `ce-{sha1('|'.join(sorted(ids)))[:16]}`, and
compare to the stored id. A match proves the membership is **complete and correct** —
a single missing or extra report changes the hash.

**Controls, all passing:**

| Control | Result |
|---|---|
| Production: surviving canonical events re-derive from `fusion_decisions` | **137 / 137** |
| `corpus_v2`: canonical events re-derive from `canonical_event_reports` | **1,056 / 1,056** |
| Local Sep-11 DB: same | **581 / 581** |
| `observation_id = sha1(event_id\|instrument_id)` | **1,303 / 1,303** |

The method reproduces known-good identity perfectly in four independent settings before
being applied to anything lost.

### 6.2 Evidence inventory

| Evidence class | Location | Extent | Status |
|---|---|---|---|
| Current canonical events | `canonical_events` | 137 | intact |
| **Historical canonical events + membership** | **`data/marketlens_corpus_v2.db`** (local, 2026-10-04) | **1,056 events, 1,541 reports, 1,541 membership rows** | **intact, hash-verified** |
| **Historical canonical events + membership** | **`data/marketlens.db`** (local, 2026-09-11) | **581 events, 846 reports, 846 membership rows** | **intact, hash-verified** |
| **Membership for deleted events** | `fusion_decisions` (production) | **1,153 of 1,166 ids** | survived the cascade |
| Event reports (Phase 4) | `events` (production) | 164 of ~1,676 | **mostly destroyed** |
| Source articles | `news_articles` | 63,165 | intact |
| Source articles | `articles` (production) | 12,534 | **pruned by archiving** |
| Source articles | `articles` (snapshots) | **48,392** | intact |
| Archived articles | `data/archives/*.jsonl.gz` | 35 files, **54,497 ids**, 0 malformed | intact |
| Article→entity links | `article_entities` | 43,130 distinct ids | intact |
| Event studies | `event_studies` | 1,303 (1,166 dangling) | **intact — only the link is broken** |
| Observations / labels | `research_observations`, `research_labels` | 1,303 / 23,423 | intact |
| Attribution / memory | `attribution_evidence` 68,295; `memory_patterns` 803 | — | intact, no event refs |
| Canonical snapshots | `memory_snapshots` | **0 rows** | never used |
| Release backups | GitHub `db-latest` | **1 mutable asset** | **no history** (TD-21) |

### 6.3 The lost reports are all locatable

All **1,512** report ids needed by the recovered memberships were inverted against every
known article id × 51 event types:

| Article source | Matched | Share |
|---|---|---|
| `articles` (production, 12,534) | **0** | 0.0 % |
| Entity-linked articles (43,130) | **1,512** | **100 %** |
| `news_articles` (63,165) | **1,512** | **100 %** |
| Archive JSONL (54,497) | 1,478 | 97.8 % |
| **Union** | **1,512** | **100 %** |

**Every lost report maps back to a known `(article_id, event_type)` pair.** None is
unaccounted for.

### 6.4 But the pipeline as written cannot regenerate them

**`articles` (production) matched zero.** `load_articles_with_entities`
(`scripts/populate_events.py:122`) reads:

```sql
SELECT a.article_id, … FROM articles a
WHERE a.article_id IN (SELECT DISTINCT article_id FROM article_entities)
```

That returns **3,630** articles, and **none** of them is one of the 1,512 needed. The
snapshots' `articles` tables hold 48,392 rows; production's holds 12,534 —
`archive_old_articles.py --keep-days 60` pruned the rest.

**This is the complete causal chain of the original loss:**

```
archive_old_articles.py moves an article out of `articles`
  → populate_events.py no longer scans it (it reads `articles`, not the archive)
  → its report is absent from the rebuild
  → pre-PR#3 retention deletes the report as "stale"
  → fuse_events re-fuses the group without it
  → canonical_id changes (membership-keyed hash)
  → research_observations.event_id, event_studies.event_id, signals.event_id dangle
  → the five event.* features go null
  → _clean_rows deletes every training row
```

PR #3 inserted `archive_contains` into the **retention** decision, which stopped the
deletion. It did **not** change the **scan**: the archive is still not a source of
articles for extraction. **So re-running the pipeline today regenerates none of the
1,512 reports.** Tier-2 recovery therefore requires a code change — a scan path that
reads archived articles — which is a **separate approved implementation task** (§7,
stage 4). This is a code constraint, not a data gap: the data is all present.

### 6.5 Recoverability by evidence category

Per the required four-way distinction, measured per event and rolled up per observation
— **not assumed from article survival**:

| Tier | Events | Observations | Share | Evidence |
|---|---|---|---|---|
| **1 — recoverable from preserved structured records** | 1,035 | **1,035** | **88.8 %** | in a snapshot, membership complete, **id re-derives exactly**, all member reports present |
| **2 — reconstructable, requires new derivation** | 107 | **107** | **9.2 %** | membership from `fusion_decisions` re-derives the id; reports re-derivable from retained articles (§6.4 applies) |
| **3 — partially recoverable** | 20 | 20 | 1.7 % | some membership known; **hash does not re-derive** → incomplete, identity unprovable |
| **4 — irrecoverable identity** | 4 | 4 | 0.3 % | no membership record in any source |
| **Total** | 1,166 | **1,166** | 100 % | |

**Explicitly not claimed:** that all 1,166 are recoverable because the articles survive.
The articles survive for **100 %** of the needed reports (§6.3), yet only **88.8 %** are
tier 1 and **9.2 %** tier 2, because recovery needs the **grouping**, not just the
sources. For the 24 observations in tiers 3 and 4 the articles exist and the identity
still cannot be proven. Under safeguard "an unresolved historical identity must remain
explicitly unresolved", **those 24 must stay unresolved** — they must not be re-fused
into a guessed grouping. Their `event_studies`, labels and timestamps remain intact and
untouched either way.

---

## 7. Proposed staged migration and recovery plan

Every stage is **proposed**. Nothing here was executed. Each stage names its own
approval requirement, and each is independently abandonable.

### 7.0 The precedent to follow

`scripts/recover_historical_corpus.py` already established the correct pattern for this
project, and the plan below reuses it rather than inventing a procedure:

> *"RECOVERED HISTORY CREATES A NEW DATASET VERSION. IT DOES NOT REWRITE THE PAST
> EXPERIMENT."* — old DB opened `mode=ro`, new corpus built in **its own file**,
> manifest hashes measured from the untouched original.

### 7.1 Stage 0 — preserve the evidence (**prerequisite, blocks everything**)

The entire tier-1 option rests on two **local, gitignored, unbacked** files. A disk
failure ends it.

- Copy `data/marketlens_corpus_v2.db` and `data/marketlens.db` to durable storage;
  record SHA-256 for each.
- Export `fusion_decisions` (1,676 rows) — the only production-side lineage, surviving
  by accident.
- Snapshot the current `db-latest` asset before any later stage runs; it is **one mutable
  asset with no history** (TD-21).
- **Add `fusion_decisions` to a documented do-not-prune invariant**, so the accident
  becomes a guarantee.

**Approval: not required — purely additive copying. Recommended immediately and
independently of any design decision.** This is the only part of this report I would
suggest acting on before the architecture is agreed.

### 7.2 Stage 1 — alias and lineage table, additive only

Create `canonical_event_aliases (old_id, new_id, reason, superseded_at, evidence)` and
canonical supersession columns mirroring `events`. Write nothing yet; no consumer reads
it yet. Fully reversible by dropping the table.

**Approval required: schema change.**

### 7.3 Stage 2 — referential-integrity checks, read-only

Add the `research_observations.event_id → canonical_events` join (and the `event_studies`
and `signals` equivalents) to `audit_research_integrity.py`, which today has one orphan
check and no reference to `canonical_event` or `event_id` at all. Establishes the
before-baseline: **1,166 / 1,166 / 421** dangling.

**Approval required: code change (additive, read-only).**

### 7.4 Stage 3 — stable identity implementation

Replace `canonical_id_for(report_ids)` with the fingerprint anchor plus the unknown-time
guard; stop retention pruning canonical rows by absence; write the 137 live
`old_id → new_id` transitions into the alias table. **One chokepoint** —
`fuse_events.persist()`'s `id_map` — plus the retention change.

**Approval required: core identity change. The decision in §9.1.**

### 7.5 Stage 4 — archive-aware scan path (**required for tier 2 only**)

Give extraction a scan source that includes archived articles (§6.4). Tier 1 does not
need this; tier 2's 107 observations do.

**Approval required: code change to the extraction scan path.**

### 7.6 Stage 5 — historical reconstruction, into a new database file

Following §7.0: open every source `mode=ro`; build into a **new** file; never write the
production or snapshot databases.

1. Import the 1,035 tier-1 canonical events verbatim from the snapshots, with their
   participants and membership.
2. Re-verify every imported id by hash before accepting it. Reject any mismatch into a
   quarantine table.
3. For the 107 tier-2 events, re-derive reports from articles, then re-fuse **and accept
   only groups whose recomputed id matches the historical id**.
4. Mark the 24 tier-3/4 observations **explicitly unresolved**. Do not re-fuse them. Do
   not guess.
5. Touch no observation, label, feature or timestamp — `observation_id` is restored
   identically by construction (1,303/1,303 verified), so **no re-linking write is
   needed at all**.

**Approval required: this is the recovery itself, and the largest single decision.**

### 7.7 Stage 6 — rebuild derived layers in the new file

Rebuild event studies and the five `event.*` features **in the new file only**. Expected
effect, from the attrition diagnostic: the five columns rise from 0.00 % train coverage,
and complete-case training rows rise from **0** toward ~1,142 of 1,166 recovered
observations.

**No model may be trained or qualified from this file until stage 7 passes.**

**Approval required.**

### 7.8 Stage 7 — independent verification before any production use

| Check | Before | Target |
|---|---|---|
| `research_observations` rows | 1,303 | **1,303 — unchanged** |
| Dangling `research_observations.event_id` | 1,166 | ≤ 24 (tiers 3 + 4) |
| Dangling `event_studies.event_id` | 1,166 | ≤ 24 |
| Dangling `signals.event_id` | 421 | measured and reported |
| `canonical_events` rows | 137 | ~1,172 |
| Observation ids changed | — | **0 (hard requirement)** |
| Labels / timestamps changed | — | **0 (hard requirement)** |
| Rows deleted anywhere | — | **0 (hard requirement)** |
| `event.*` train coverage | 0.00 % | measured, not assumed |
| Complete-case train rows | 0 | measured, not assumed |
| Explicitly unresolved | — | exactly 24, enumerated |

Verification must be performed against the **untouched** original, by recomputing
hashes — the guarantee `recover_historical_corpus.py` already relies on.

**Approval required before the new file is used for anything.**

### 7.9 Rollback

| Stage | Rollback |
|---|---|
| 0 | nothing to roll back (additive copies) |
| 1 | drop the alias table and columns |
| 2 | revert the audit addition |
| 3 | revert the identity change; the alias table makes old ids resolvable either way |
| 4 | revert the scan path |
| 5–7 | **delete the new database file.** Production was never written. |

The strongest rollback property: **stages 5–7 cannot damage production, because
production is never opened writable.** That is the whole point of §7.0.

---

## 8. Risks, safeguards and rollback

### 8.1 Risks

| Risk | Severity | Evidence / mitigation |
|---|---|---|
| **Snapshot loss before stage 0** | **critical** | Two local, gitignored, unbacked files are the only tier-1 source. Mitigation: stage 0, immediately. |
| **Wrong-merge under a fingerprint anchor** | high | **Measured: 0.38 % (4/1,056)**, all unknown-`event_time`. Mitigated to 0 by the guard; verified by hash on every accepted id. |
| `fusion_decisions` pruned by a future change | high | Survives by accident today. Mitigation: documented invariant (stage 0). |
| Snapshot provenance unverified | medium | `corpus_v2` is a *recovery artefact* of an earlier phase, not a pipeline output. Its 1,056/1,056 hash control is strong but its lineage should be confirmed against `docs/PHASE_25_9I_F7_ARCHITECTURE.md` before import. |
| Fingerprint drift from entity-resolution change | medium | Would change ids again. Mitigation: alias table makes drift recorded, not silent. |
| 3-day bucket boundary | medium | A genuine `event_time` shift across a boundary changes the fingerprint. Inherent; recorded. |
| Partial recovery misread as complete | medium | 24 observations stay unresolved. Must be enumerated, never averaged away. |
| Recovery used to justify a weaker gate | medium | Explicitly out of scope; §8.2. |
| Production corrupted during recovery | low | Never opened writable (§7.0). |

### 8.2 Safeguard compliance

| Required safeguard | How the design holds it |
|---|---|
| Historical identities must not silently change | Alias table records every transition; ids stop depending on membership |
| Merges and splits must be auditable | Explicit operations + `event_corrections` + supersession columns |
| **A missing event must never be replaced with a guessed event** | Unknown-time guard; hash verification on every accepted id; tiers 3–4 refused |
| **An unresolved identity must remain explicitly unresolved** | 24 observations marked unresolved, enumerated, never re-fused |
| Observations/labels/timestamps not silently rewritten | `observation_id` restored identically (1,303/1,303); stage 5 writes none of them |
| No qualification gate weakened | `MIN_EFFECTIVE_SAMPLE = 30` untouched; recovery changes data, not thresholds |
| No imputation to make models train | No value invented anywhere; coverage changes only by restoring real records |
| No historical data deleted during recovery | Every stage additive; recovery into a new file; retention stops deleting by absence |

---

## 9. Decisions requiring approval before implementation

### 9.1 Architectural — yours to decide

1. **Adopt Design D?** Fingerprint-anchored identity + unknown-time guard + alias/lineage
   table. Accepting it means accepting a **one-off remap of all 137 live canonical ids**,
   absorbed by the alias table.
2. **Accept the 0.38 % wrong-merge class as guarded rather than eliminated?** The guard
   closes every measured case. It cannot prove no unmeasured case exists.
3. **Membership becomes evidence, not identity** — the conceptual change underneath
   everything else.
4. **Retention stops pruning canonical rows by absence** — the same correction PR #3
   made for reports.
5. **Declare `fusion_decisions` a lineage store** with a do-not-prune invariant.

### 9.2 Recovery scope — yours to decide

6. **Recover tier 1 only (1,035 / 88.8 %), or tiers 1 + 2 (1,142 / 97.9 %)?** Tier 2
   additionally requires the stage-4 scan change for 107 observations.
7. **Import from `corpus_v2`** — a prior phase's recovery artefact, hash-verified but
   provenance-unconfirmed?
8. **Confirm the 24 tier-3/4 observations stay explicitly unresolved** rather than being
   re-fused on a best guess.
9. **Confirm recovery targets a new database file**, with production read-only
   throughout.

### 9.3 Separate implementation tasks each needing its own approval

| # | Task | Blocks |
|---|---|---|
| T1 | **Preserve the snapshots and `fusion_decisions`** (stage 0) | **everything — recommend first** |
| T2 | Alias/lineage schema (stage 1) | T4 |
| T3 | Referential-integrity audit checks (stage 2) | baseline for T6 |
| T4 | Stable identity in `fuse_events` + retention (stage 3) | T5 |
| T5 | Archive-aware scan path (stage 4) | tier 2 only |
| T6 | Historical reconstruction into a new file (stage 5) | T7 |
| T7 | Rebuild studies and features in that file (stage 6) | T8 |
| T8 | Independent verification (stage 7) | any production use |

**None of T1–T8 was started.**

### 9.4 Recommended immediate step

**T1 alone — copy the two snapshots and export `fusion_decisions`, with hashes.** It is
purely additive, needs no architectural decision, and the 88.8 % tier-1 option depends
on two unbacked local files. Everything else should wait for a decision on §9.1.

---

## 10. What was and was not executed

### 10.1 Executed — read-only

- Read `scripts/fuse_events.py`, `scripts/populate_events.py`,
  `scripts/build_research_observations.py`, `scripts/recover_historical_corpus.py`,
  `src/events/retention.py`, `src/events/fingerprint.py`, `src/fusion/engine.py`,
  `src/data_access/fusion_schema.py`, `src/modeling/algorithms.py`,
  `src/modeling/engine.py`, `src/domain/model_models.py`, and searched the repository for
  all canonical-id creation, persistence and lookup paths (196 references, 25 modules).
- Opened three databases **read-only** (`file:…?mode=ro`): the production copy, and the
  two local snapshots. `PRAGMA quick_check` = `ok` on production.
- Read 35 archive files `data/archives/*.jsonl.gz` — read-only, 0 malformed lines.
- Computed SHA-1 hashes **in memory** to invert `report_id_for` and verify
  `canonical_id_for` / `observation_id_for`. Verification arithmetic only.
- Queried row counts, dangling-reference joins, fingerprint collisions and schema
  metadata.

### 10.2 Not executed

- **No** Python code, SQL schema, migration, test or workflow modified.
- **No** event population, fusion, feature computation, study building or training script
  run.
- **No** pipeline run, workflow dispatch or rerun.
- **No** database write, migration, `INSERT`, `UPDATE`, `DELETE` or `CREATE` — all three
  databases opened read-only; no `-wal`/`-shm` side-car created.
- **No** event re-derived, **no** observation re-linked, **no** identifier altered.
- **No** backup modified; the snapshots were read, never written or copied over.
- **No** model trained, **no** gate changed, **no** value imputed.
- **No** part of the design implemented. **No** recovery begun.

### 10.3 Stated limitations

1. **The 2026-10-07 regression remains unprovable.** That evaluation fit successfully
   with the same 26 columns; the release asset has been overwritten each run, so the
   intermediate state is gone (TD-21).
2. **`corpus_v2` provenance is unconfirmed.** It is a prior phase's recovery artefact.
   Its membership hashes 1,056/1,056, which proves internal consistency, not that it
   descends from the same production lineage.
3. **The inversion is exhaustive over known article sources only.** 1,512/1,512 matched,
   so nothing is missing — but a report whose article was purged from *every* source
   would be invisible to this method.
4. **Fingerprint collisions were measured on 1,193 canonical events** (1,056 + 137). The
   0.38 % rate is an estimate from that sample, not a bound.
5. **Tier 2's 107 observations are feasibility-assessed, not demonstrated.** Their
   membership re-derives and their articles exist; re-derivation was not run, by
   instruction.
6. **Recovery outcome figures in §7.8 are targets to measure, not predictions.**
7. **No decision in §9 has been made.** This report recommends; it does not choose.

---

*Prepared 2026-11-04. Production dataset: `db-latest` asset, SHA-256 `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d`, from `pipeline.yml` run #19 (`41799034857`) on commit `9c94289efe9d68f934dc195c6acebc1de88b56b4`. Snapshots: `data/marketlens_corpus_v2.db` (2026-10-04), `data/marketlens.db` (2026-09-11), both local and read-only. Design and feasibility only — awaiting explicit approval of the architecture before any implementation.*
