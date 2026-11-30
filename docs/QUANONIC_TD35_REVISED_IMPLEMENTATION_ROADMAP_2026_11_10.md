# QUANONIC — TD-35 revised implementation roadmap — 2026-11-10

**Status: PLANNING ONLY.** Nothing in this document is implemented or approved. It revises
`docs/QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md` (the "design")
with three mandatory corrections and turns it into bounded stages, each needing separate owner
approval.

---

## 1. Executive recommendation

Keep the design's **Option B′**: additive, append-only temporal side tables next to unchanged
current-state tables, reusing the TD-20 identity lineage. Tighten it in three places:

- **A. Availability is commit-*confirmed*, not commit-*timestamped*.** A run's outputs become
  available only after a separate transaction records that the output transaction committed. In
  production there is a second gate on top: the database file must also be durably published to
  the `db-latest` release, or the outputs never existed for future runs.
- **B. Reports get immutable versions.** `report_versions` is keyed by
  `(report_id, content_hash)`, alongside `report_availability` (first availability per report
  id). Deterministic report ids plus `INSERT OR REPLACE` currently make content changes
  invisible; versions make them explicit and never back-dated.
- **C. The decision time is the time the model actually evaluated.** The platform already
  records it: `predictions.predicted_at`, written by `predict.py` on the **scheduled** pipeline
  (Sunday and Wednesday 02:00 UTC). It is never assumed equal to event availability.

**Approve Stage 1 first, after Stage 0.** It prevents further *irreversible* loss of temporal
evidence (every scheduled run currently overwrites first-seen times), needs no schema change, and
is fully reversible.

---

## 2. The three mandatory architectural corrections

### A. Commit-confirmed availability

**Why a timestamp in the same transaction isn't enough.** A `completed_at` written inside the
output transaction proves only that the write was *attempted*. It is identical whether or not the
transaction later commits. If the transaction rolls back, the row disappears with it; if the
process dies mid-commit, there's nothing to show which. Proof of commit must come *after* the
commit.

**Two durability scopes exist in this platform (verified):**
1. **Run-local.** SQLite commit on the GitHub runner. Later stages of the *same* job read it,
   because each stage is `continue-on-error` and runs on what earlier stages committed.
2. **Durable.** The DB is downloaded from release `db-latest`, mutated, and re-uploaded by
   `gh release upload --clobber` (`if: always()`, 3 retries). If the upload fails, every output of
   the run is lost to history, while the dashboard push may already reflect it.

**Run states and allowed transitions:**

```
            ┌────────────► failed            (exception before T1 commit; T1 rolled back)
started ────┤
            └─ (T1 commit) ─► committed_unconfirmed ─(T2)─► confirmed ─(next-run verify)─► durable
                                     │                                   ▲
                                     └─(crash)─► reconciliation ─────────┘  reconciled_confirmed
                                                    └─► orphaned (digest mismatch → never available)
```

- `started` — T0: inserted and committed **before** any output is written.
- `committed_unconfirmed` — not stored. It is the *inferred* state of a `started` run whose
  outputs exist.
- `confirmed` — T2, a separate transaction after T1's `commit()` returned. It records
  `confirmed_at` and `output_digest`.
- `reconciled_confirmed` — set by a reconciliation pass, with `confirmed_at` = **reconciliation
  time**. That is conservative: never the unknown original commit time.
- `durable` — set by the **next** run that downloads the release DB and finds the run confirmed.
  `durable_at` = that download time, also conservative.
- `failed`, `orphaned` — outputs are never available.

**Transaction boundaries:**

| Tx | Contents | Committed by |
|---|---|---|
| T0 | `INSERT pipeline_runs(run_id, stage, state='started', started_at, code_commit, input_digest)` | before work |
| T1 | the stage's existing single transaction: all current-state writes **plus** every history row, each tagged `run_id`, plus `output_digest` stored in a T1-local staging row | the stage's existing `conn.commit()` (`populate_events.py:668`, `fuse_events.py:327`, …) |
| T2 | `UPDATE pipeline_runs SET state='confirmed', confirmed_at=now() WHERE run_id=? AND state='started'` and a re-verified `output_digest` | immediately after T1 returns |

**Crash recovery:**
- At the start of every stage (and in a standalone `reconcile_runs` step), any run still
  `started` is examined.
- Recompute the digest of rows tagged with its `run_id`. If they equal the T1-staged digest,
  mark it `reconciled_confirmed` with `confirmed_at = now()`. Otherwise mark it `orphaned` and
  report it.
- Rows of orphaned runs are **never** made available. Deleting them is a separate,
  owner-approved retention action.

**Idempotency and retries:**
- A retried stage gets a **new** `run_id`.
- First-availability rows (`report_availability`, version rows) are written with
  `INSERT … ON CONFLICT DO NOTHING` on their natural key. A retry can only *add* a later
  observation; it can never move a first-availability earlier or later.
- `first_available_at` is read from the confirming run's `confirmed_at`, never from the retry.

**How a downstream stage checks its input:**
- History consumers (temporal read APIs, research builders, replay) join through
  `pipeline_runs.state IN ('confirmed', 'reconciled_confirmed', 'durable')`, and through
  `durable` only, if D10 selects durable scope.
- Current-state consumers keep today's behaviour unchanged (compatibility). Their outputs simply
  inherit "unavailable" in the history layer if an input run is unconfirmed.

**Fail-closed:** an unknown state, a missing run, or a digest mismatch means unavailable.

### B. Immutable report versions

**Today:**
- A report id is a deterministic `report_id_for(article_id, event_type)`.
- `EventRepository.save` is `INSERT OR REPLACE`.
- Every re-extraction rewrites the row in place, `created_at` and `detection_time` included.
- A changed extraction (new attributes, participants, confidence or wording) overwrites the old
  content under the **same id**, leaving no trace.
- A changed *event type* yields a **new** id, and retention may later delete the old one.

**Two tables are both required:**

| Table | Grain | Purpose |
|---|---|---|
| `report_availability` | one row per `report_id` | first time the id became available: `first_run_id`, `first_available_at` (= that run's confirmation), `source_article_id`, `source_collected_at`. Never updated |
| `report_versions` | one row per `(report_id, content_hash)` | the exact content of each distinct extraction: `content_json`, `first_run_id`, `first_available_at`, `last_seen_run_id`, `extraction_code_commit`, `provenance ∈ {observed, simulated_replay}` |

**`content_hash`** is a SHA-256 of canonical JSON over the *claim*:
- event_type, category, subtype, title, description, event_time, publication_time;
- participants (sorted entity_id + role + resolution_confidence);
- attributes; confidence components; extraction_tier;
- evidence (article_id, source, published_at, excerpt).

Clocks are excluded (`detection_time`, `created_at`, `updated_at`, `ingestion_time`). They are
provenance and are stored on the version row instead.

**The cases:**

| Case | Effect |
|---|---|
| First availability | `report_availability` row and `report_versions` v1, both with the run's `confirmed_at` |
| Re-extraction, same content | `report_versions.last_seen_run_id` advances. No new version. First availability unchanged |
| Re-extraction, changed content | a new `report_versions` row with **its own** run's `first_available_at`. The old version stays untouched and is never re-dated |
| Extraction failure (run `failed` / `orphaned`) | nothing becomes available. Existing versions are unaffected |
| Article no longer yields the report (type changed / retracted) | the old report's versions remain. A `report_retirements(report_id, run_id, reason)` row records the observation. Retention deletes only the current-state `events` row |
| Retrospective reconstruction | rows with `provenance='simulated_replay'`, written only into an isolated artifact (Stage 7), never production |

**Links:**
- `report_versions.report_id → report_availability.report_id → source_article_id`
  (article clocks).
- `first_run_id → pipeline_runs`.
- Each canonical-event version stores the **`(report_id, content_hash)` pairs** it used
  (`canonical_event_version_reports`), so a canonical version is tied to exact report content.

### C. Actual decision time versus event availability

| Clock | Source | Owner |
|---|---|---|
| article collection | `collected_at` / canonical `ingested_at` | collector |
| article processing completion | confirmation of the run that linked or scored it | `pipeline_runs` |
| report availability | `report_availability.first_available_at` / version `first_available_at` | extraction run confirmation |
| canonical-event version availability | `canonical_event_versions.available_at` | fusion run confirmation |
| feature availability | `max(input availabilities) + L_f`; live: the feature run's confirmation | Stage 5 API |
| **actual model decision time** | `predictions.predicted_at` (`src/modeling/engine.py:300`, `datetime.now` when the model evaluated), from the **scheduled** `predict.py` step | modelling stage |
| outcome measurement interval | label definition (base session → outcome session) | label |
| outcome availability | publication of the outcome close (`instrument_outcome_available_at` in V4) | label |

**Event-triggered versus scheduled:**
- **Event-triggered:** decide as soon as a canonical-event version becomes available. That
  minimizes latency, but the platform does not do this today. Simulating it would credit the
  model with reactions it never had.
- **Scheduled:** decide at each `predict` run, using everything available by then. This is what
  the platform actually does: two runs a week, plus `daily.yml` stages that don't predict.

**Recommended default:** scheduled, with `decision_time` = the run's actual `predicted_at`. In
replay, it is the scheduled step's recorded confirmation (Stage 7).

**The platform-experiment proof obligation.** For every row and every predictor,
`avail(predictor) ≤ decision_time`. Changing the basis from `public` to `platform` **requires** a
separately validated outcome interval. `pit-session-v1` is anchored on the public cutoff, so it
**is not reused**. A new, separately named definition anchored on `decision_time` must pass its
own independent verification (Stage 6 gate).

---

## 3. Revised architecture

```
                    T0 start ─────────────────────────────── pipeline_runs ──────── T2 confirm ── next run: durable
                         │                                         ▲  ▲  ▲
collect ─► articles / news_articles (published · collected/ingested · stored; first-wins) │  │
   │                                                                                       │  │
extract ─► events (current, INSERT OR REPLACE — unchanged)  ── T1 ──► report_availability ─┘  │
   │                                                            └──► report_versions (report_id, content_hash)
   │                                                            └──► report_retirements
fuse ────► canonical_events (current cache — unchanged)     ── T1 ──► canonical_event_versions ─────────────┘
   │                                                            └──► canonical_event_version_reports (report_id, content_hash)
   │                                                            └──► canonical_event_transitions / _aliases (TD-20, unchanged schema)
predict ─► predictions(predicted_at = ACTUAL decision time; information_cutoff = public)
research ► observations + decision_time/basis (side table) ─► features(as_of) ─► labels validated @ basis
read API ► article_available_at · report_available_at · event_state_at · feature_available_at  (fail closed)
```

---

## 4. Independent implementation stages

Every stage:
- runs only on this branch's working tree and **disposable** SQLite fixtures;
- is reported in `docs/QUANONIC_TD35_STAGE<N>_…_<date>.md` with an append-only register entry;
- never touches T6B, T7, V4, run #19 or the preserved snapshots;
- never touches the protected D20 data or ledger;
- leaves production untouched until Stage 8.

### Stage 0 — Owner decisions and architecture freeze

- **Objective:** settle D1–D10 (§6) and freeze the three corrections as constraints.
  - Freeze the meaning of canonical `ingested_at` as **collection**. Today
    `news_models.py:129` says "first stored", while `normalizer.py:181` uses fetch time.
  - Freeze the report `content_hash` field list.
- **Changes:** none. Deliverable: a decision record appended to the register.
- **Stop:** any decision left open past its last safe stage (§6).
- **Approval:** owner.

### Stage 1 — Prevent temporal evidence erasure

- **Objective:** re-runs must stop overwriting first-seen evidence, with no schema change.
- **Files:**
  - `src/data_access/event_repository.py`: `save` gains an opt-in `preserve_first_seen` that
    keeps the stored `created_at` / `detection_time` when the `event_id` exists.
  - `scripts/populate_events.py`: passes the option.
  - `scripts/fuse_events.py`: keeps the first `decided_at` per `decision_id` (read before
    `INSERT OR REPLACE`). It stops overwriting `fusion_timeline.occurred_at` only if D5 = freeze.
  - `scripts/migrate_news_to_canonical.py:169`: `ingested_at = collected_at` only; a missing
    value stays NULL.
  - `src/domain/news_models.py:129`: docstring aligned with the frozen meaning.
  - Tests.
- **Must first re-examine:**
  - retention (`src/events/retention.py`): a deleted then recreated report legitimately gets a
    new first-seen, and this must be documented, not hidden;
  - the T5 archive path;
  - idempotency: a re-run must become byte-stable for unchanged rows;
  - the `canonical_events` `INSERT OR REPLACE` and side-table lesson.
- **Unchanged:** ids, classification, fusion results, current-state semantics other than these
  timestamps, schemas, features, labels.
- **Tests and acceptance:**
  - (1) A second `populate_events --apply` on a fixture leaves `created_at` / `detection_time`
    byte-identical.
  - (2) `fuse_events` twice keeps `decided_at`.
  - (3) Migration of a legacy row with NULL `collected_at` and set `stored_at` gives NULL
    `ingested_at`.
  - (4) A row with valid `collected_at` is copied exactly.
  - (5) The full suite passes.
  - (6) Run against the pre-fix code, the new tests fail. That proves they detect the erasure.
- **Rollback:** revert the three files; no data migration is involved.
- **Stop:**
  - any existing test depends on refreshed timestamps;
  - retention behaviour would change;
  - a reader treats `created_at` as "last extraction" (must be checked first).
- **Approval:** owner (D8).

### Stage 2 — Pipeline run ledger with commit confirmation

- **Objective:** `pipeline_runs`, the T0/T1/T2 protocol, reconciliation, and next-run
  durability marking.
- **Files:**
  - new `src/data_access/pipeline_runs_schema.py`;
  - new `src/pipeline/run_ledger.py` (`start_run`, `stage_output_digest`, `confirm_run`,
    `reconcile_runs`, `mark_durable`);
  - opt-in wiring in `populate_events.py`, `fuse_events.py`, and later the research stages;
  - a reconciliation entry point `scripts/reconcile_runs.py`.
- **Schema (additive):**
  - `pipeline_runs(run_id PK, stage, state CHECK IN ('started','confirmed','reconciled_confirmed','durable','failed','orphaned'), started_at, confirmed_at, durable_at, code_commit, input_digest, output_digest, parent_run_id, attempt, note)`;
  - `pipeline_run_staging(run_id PK, output_digest, row_counts_json)`, written inside T1.
- **Depends on:** Stage 0 (D10).
- **Unchanged:** workflows (wiring is behind a flag, default off); current-state writes.
- **Tests and acceptance:**
  - a crash injected between T1 and T2 leaves the run `started`;
  - reconcile → `reconciled_confirmed` with `confirmed_at` > the crash time;
  - a tampered output → `orphaned`;
  - a rollback in T1 → no outputs, run `failed`;
  - a retry creates a new `run_id`;
  - `confirmed_at` is never written inside T1 (static and behavioural check);
  - the durable mark only follows a simulated download.
- **Rollback:** drop the two tables; the flag stays off.
- **Stop:** SQLite isolation mode prevents a clean T1/T2 separation, or WAL/journal behaviour
  differs on the runner; investigate before continuing.
- **Approval:** owner.

### Stage 3 — Report availability and immutable report versions

- **Objective:** `report_availability`, `report_versions`, `report_retirements`, written in T1 by
  `populate_events`.
- **Files:** new `src/data_access/report_history_schema.py`, new
  `src/events/report_versions.py` (content hashing), `scripts/populate_events.py` (writer), tests.
- **Schema (additive):** the three tables of §2B, with natural keys and
  `ON CONFLICT DO NOTHING`; `first_available_at` is filled from the confirming run via a view or
  a post-T2 update.
- **Depends on:** Stage 2 (and Stage 1 recommended).
- **Unchanged:** the `events` table, report ids, retention verdicts (history rows are exempt from
  retention).
- **Tests and acceptance:**
  - first extraction → v1;
  - an unchanged re-run → no new version, `last_seen` advances;
  - changed content → v2 with a later `first_available_at`, and v1 byte-identical;
  - a failed run → nothing;
  - a type change → old report retired, versions kept;
  - retention deleting an `events` row never deletes history;
  - TD-36 `ingestion_time` lands on the version row;
  - the hash excludes clocks (a test toggles `detection_time`, same hash).
- **Rollback:** drop the tables; the writer is behind a flag.
- **Stop:** the hash field list is unstable across code versions without a semantic change;
  version the hash recipe, don't change it silently.
- **Approval:** owner (D6).

### Stage 4 — Canonical-event versions and identity lineage

- **Objective:** immutable canonical snapshots plus TD-20 transitions/aliases for every identity
  change.
- **Files:** new `src/data_access/canonical_history_schema.py`, new
  `src/fusion/versioning.py`, `scripts/fuse_events.py` (writer), `src/events/identity.py`
  (read-only use), tests.
- **Schema (additive):**
  - `canonical_event_versions(canonical_event_id, version_no, run_id, content_hash, state_json, identity_basis, supersedes_version_no; PK(id, version_no); UNIQUE(id, content_hash, run_id))`;
  - `canonical_event_version_reports(canonical_event_id, version_no, report_id, report_content_hash)`.
  - The existing `canonical_event_transitions` / `_aliases` are reused; no schema change to
    them.
- **Identity:**
  - It does **not** switch the scheme. Each version records `identity_basis`.
  - Under `report_set`, membership growth yields a new id, recorded as a `rename` transition
    with alias edges.
  - Ambiguous lineage (partial overlap) is recorded as `state='proposed'`, never `applied`
    automatically.
- **Depends on:** Stage 3, and D3.
- **Fusion order.** `fuse_events` processes `publication_time DESC`. Versions capture the run's
  result whatever the order, but whether to change the order is a separate decision (not in
  scope).
- **Tests and acceptance:**
  - a new report at run k appears only in the version at run k;
  - an earlier version is byte-identical after later runs;
  - a re-classification makes a new version;
  - a rename transition plus aliases resolve both ids correctly at T before and after;
  - an unchanged re-run adds no version;
  - a merge/split resolves without cycles (T2 checks);
  - versions survive retention.
- **Rollback:** drop the tables; writer flag off.
- **Stop:** identity lineage cannot be decided deterministically for a material share of events;
  report this rather than guess.
- **Approval:** owner (D3, D5).

### Stage 5 — Temporal read APIs and availability contract

- **Objective:** `article_available_at`, `report_available_at`, `event_state_at`,
  `feature_available_at`, all fail-closed.
- **Files:** new `src/pointintime/platform_availability.py`; `src/research/temporal.py` and
  `InformationSnapshot` used **unchanged** with the new timestamp getters; tests.
- **Rules:**
  - Each result carries a provenance class (`verified`, `reconstructed_bounded`,
    `simulated_replay`, `unknown`).
  - Unknown, inconsistent or unconfirmed evidence returns `UNAVAILABLE`, never a fallback.
  - ε skew reuses the `normalizer.py:208` drift check pattern.
- **Depends on:** Stages 2–4.
- **Tests:** §8 items 1–8, 11–17.
- **Rollback:** module removal.
- **Stop:** any API needs publication time to return a value.
- **Approval:** owner.

### Stage 6 — Decision-time and experiment validation

- **Objective:** `decision_time` + `decision_basis` side table for observations (linking to
  `predictions.predicted_at` for real decisions); experiment digests include the basis; a gate
  requiring the label to be validated at `decision_time`. **No new label and no experiment.**
- **Files:** new `src/research/decision_basis.py`, `src/modeling/v4_baseline.py`-style runners
  gain a basis assertion (new code paths only), tests.
- **Schema:** additive `observation_decisions(observation_id, decision_time, decision_basis, source)`.
- **Tests:**
  - a platform experiment with any predictor `avail > decision_time` is refused;
  - mixing bases is refused;
  - a `pit-session-v1` label under the platform basis is refused;
  - a public-basis experiment still reproduces the existing V4 digest bit-for-bit.
- **Stop:** the existing V4 or first-baseline digests change; that would be a regression.
- **Approval:** owner.

### Stage 7 — Isolated V5 platform replay (plan only here)

Covered in §9. Approval: owner (D4, D9), as a separate task.

### Stage 8 — Production adoption

Covered in §10. Approval: owner, explicitly, per sub-step.

---

## 5. Stage dependencies and approval gates

```
Stage 0 ─► Stage 1 ─┐
        └► Stage 2 ─┴► Stage 3 ─► Stage 4 ─► Stage 5 ─► Stage 6 ─► Stage 7 (isolated)
                                                       └──────────► Stage 8 (production, per sub-step)
```

- Stage 1 depends only on Stage 0 (D8) and can ship alone.
- Stage 2 is independent of Stage 1, but both precede Stage 3.
- Each arrow is an owner gate. No stage starts on the strength of a previous stage's approval.

## 6. Owner decision matrix

| ID | Question, in plain language | Consequence | Recommended default | Risk of alternatives | Last stage it may stay open |
|---|---|---|---|---|---|
| **D1** | Does the model "decide" when an event appears, or at fixed times? | defines `decision_time` and the platform population | **Scheduled**: actual `predicted_at` of each `predict` run (Sun/Wed 02:00 UTC today) | event-triggered simulates a capability the platform lacks and overstates timeliness | Stage 6 |
| **D2** | How long may a feature take to compute, and how much clock disagreement is tolerated? | `avail(f) = max(inputs) + L_f`; skew ε flags | `L_f = 0` **only** when the feature run's actual confirmation is ≤ decision time; for replay `L_f` = the measured stage duration of the run; ε = 5 min (flag, don't exclude, below ε; exclude above) | too small overstates realizability; too large shrinks the sample | Stage 5 |
| **D3** | Should canonical ids stop changing whenever a report is added (fingerprint) or stay as today (report_set)? | report_set: a rename transition per growth; fingerprint: remaps live ids (production migration) | **Keep report_set for Stages 4–6.** Record `identity_basis` per version. Decide T4 separately with its own migration plan | switching silently remaps every id and breaks lineage; staying adds alias volume | Stage 8 (before production adoption of Stage 4) |
| **D4** | Is a bounded reconstruction of past commit times acceptable? | historical rows get `stored_at + Δ` as `reconstructed_bounded`, or are unavailable | **Not acceptable for platform-basis conclusions.** Allowed in V5 only as labelled `reconstructed_bounded` sensitivity, never pooled with `verified` | accepting it turns assumptions into "history" | Stage 7 |
| **D5** | What happens to `fusion_timeline`? | keep writing (lossy) or freeze | **Freeze**: stop writing in Stage 4, keep existing rows read-only as a diagnostic | keep writing: two contradictory histories; drop it: loses Sep-11/run-19 evidence | Stage 4 |
| **D6** | Version report content? | `report_versions` required by correction B | **Yes** (mandatory per correction B); the decision is only the hash field list | without it, content changes are back-dated silently | Stage 3 |
| **D7** | Carry `stored_at` into canonical `news_articles`? | adds a persistence clock to canonical rows | **No** for now. The run ledger plus the legacy `stored_at` suffices; revisit if the legacy table is retired | adding it widens the migration; lacking it matters only if legacy is dropped | Stage 8 |
| **D8** | Should production writers preserve first-seen timestamps on re-runs? | Stage 1 | **Yes, as soon as possible**: every scheduled run destroys evidence | delaying loses more first-seen times irrecoverably | Stage 1 (now) |
| **D9** | Build an isolated V5 platform replay later? | Stage 7 | **Yes, after Stages 2–6**, labelled `simulated_replay` throughout | building it before the contract exists produces untestable "history" | Stage 7 |
| **D10** *(new, from correction A)* | Is "available" run-local (committed on the runner) or durable (uploaded to the release)? | which `pipeline_runs` state history queries accept | **History and research: durable only. In-run consumers: confirmed** (today's behaviour) | run-local history would record outputs that were never persisted when the upload fails | Stage 2 |

**None of these defaults is approved.** They are recommendations.

## 7. Risks and rollback considerations

- **Schema migration:** every structure is additive, in new side tables, and behind flags.
  Rollback is "flag off, drop tables". No existing table changes shape.
- **Existing readers:** none read the new tables until Stage 5/6. Stage 1 changes timestamp
  *values* only, so any reader assuming `created_at` = last run must be found first (Stage 1 stop
  condition).
- **Legacy and canonical articles:** they keep their clocks. The only change is that the
  migration fallback goes (Stage 1), so NULLs become possible in canonical `ingested_at`. Readers
  (`normalizer.py:208`) already handle None.
- **Archive and retention:** archives keep every clock verbatim. Retention must exempt every
  history table; tested in Stages 3 and 4.
- **Reprocessing and retries:** a new `run_id` per attempt; first-availability by
  `ON CONFLICT DO NOTHING`; reconciliation is conservative.
- **Canonical identity:** report_set churn increases alias volume. Ambiguous lineage stays
  `proposed`. The T4 switch stays a separate decision.
- **Release-asset race:** `--clobber` is delete-then-upload, and ~20 workflows write the asset
  (concurrency group `marketlens-data-write`). A lost race can drop a run's outputs, which is
  exactly why D10 = durable is recommended.
- **Storage and performance:** versions are written only on a hash change; reports ~1 row per
  distinct content; canonical ~1–3 versions per event. That is MBs per year at current scale.
  Indexes are on (id, available_at).
- **Irrecoverable history:** pre-Stage-2 commit times, canonical content before versioning,
  first-seen times already overwritten, 18 unlocated source articles, anything before
  2026-08-04.
- **Decision-time change without redefining the outcome:** the largest scientific risk. A
  public-anchored label scored at a platform decision time measures already-known returns. The
  Stage 6 gate is mandatory.

## 8. Test and acceptance strategy

**Approach:** every stage uses disposable SQLite fixtures and the real CLIs, and asserts
**persisted** values. Each stage demonstrates its tests **fail on the pre-change code** (as in
TD-36), runs the full suite, and records exact counts.

**Required scenarios:**
1. Published before T, collected after T → excluded at T.
2. Collected before T, processing run confirmed after T → excluded as an event input at T.
3. Feature `as_of` ≥ its latest input + `L_f`.
4. A later report never appears in an earlier canonical version.
5. A later fusion decision never alters an earlier version.
6. A missing `collected_at` never becomes a guessed timestamp (collector → migration → archive →
   extraction → replay).
7. Identity aliases are traceable across rename, merge and split.
8. Historical queries are byte-reproducible.
9. Public and platform experiments are distinguishable and unpoolable.
10. A decision-basis change without a label validated at that basis is refused.
11. A crash between T1 and T2 leaves outputs unavailable until reconciliation; reconciliation
    time ≥ the crash time.
12. A rolled-back T1 exposes nothing.
13. A retry never creates an earlier first availability.
14. Changed report content creates a new version with a later availability; the old one is
    byte-identical.
15. Unchanged re-extraction creates no version.
16. Retention never deletes history.
17. The durable mark appears only after a next-run download.
18. `confirmed_at` is never written inside the output transaction.
19. The existing V4 and first-baseline digests are unchanged.
20. No new writer touches `market.return_60d`, d5/d20 labels, or the protected ledger.

## 9. Historical replay boundaries (Stage 7)

- **Location:** a new isolated artifact,
  `MarketLensRecovery\marketlens_research_platform_replay_v5_<date>.db`, built from read-only
  inputs: the T7/V4 candles, the archive, the Sep-11/corpus-v2/run-19 snapshots for processing
  evidence.
- **Ordering:** extraction and fusion replayed in **collection order** (not publication order),
  using the Stage 3–4 writers.
- **Labelling:**
  - every replayed run, report version and canonical version is `simulated_replay`;
  - verified clocks (`collected_at`, `stored_at`, Sep-11 `created_at`, `decided_at` as an upper
    bound) are carried as `verified`;
  - anything else is `unknown` and excluded.
- **Decision times:** the actual historical scheduled pipeline runs where they can be evidenced
  (commit history of `Actualizare automata` / pipeline runs). Otherwise none: no invented
  schedule.
- **Never:** written into production; presented as observed history; built before Stages 2–6
  pass; built without D4 and D9.

## 10. Production adoption strategy (Stage 8)

1. Pass in isolation: all stage tests plus the full suite on this branch.
2. Owner approval per sub-step: 8a Stage 1 writers → 8b ledger → 8c report history → 8d canonical
   history → 8e research basis.
3. Each sub-step ships behind a flag, defaulting **off**.
4. Enable it in `daily.yml` / `pipeline.yml` only by an explicitly approved workflow change.
5. The first production runs are observe-only: history tables are written and compared against
   current state; nothing downstream reads them.
6. A downgrade is "flag off". History tables remain read-only evidence.
7. No production backfill of history, ever. History starts at enablement, and the past is served
   by V5.

## 11. Files

**Inspected (read-only):**

| Area | Files |
|---|---|
| Reports | `docs/QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md`, `docs/QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md`, `docs/QUANT_MODELS_TD35_PLATFORM_AVAILABILITY_AUDIT_2026_11_10.md`, `docs/TECHNICAL_DEBT_REGISTER.md` |
| Pipeline | `.github/workflows/pipeline.yml` (DB download/upload, `continue-on-error`, schedules), `.github/workflows/daily.yml` (schedules; migration step) |
| Event writers | `scripts/populate_events.py` (commit points, retention plan), `scripts/fuse_events.py` (fresh engine, `DESC` order, single commit, stable-key overwrites), `src/events/retention.py` (verdicts), `src/data_access/event_repository.py` (`INSERT OR REPLACE`) |
| Articles | `scripts/migrate_news_to_canonical.py:169`, `src/domain/news_models.py:129`, `src/news/normalizer.py:181,208` |
| Modelling | `src/modeling/engine.py:300` (`predicted_at`), `src/data_access/model_schema.py` (`predictions`) |
| Research | `scripts/build_research_observations.py`, `scripts/compute_features.py` (delete-then-insert per observation) |

**Changed:**
- **Created:** this report.
- **Modified:** `docs/TECHNICAL_DEBT_REGISTER.md` (append only).

## 12. Confirmation

No source code, schema, database, migration, backfill, artifact, feature, model, workflow,
configuration, broker, protected-D20 or ledger change occurred. The repository was inspected
read-only. No rebrand, branch, commit, push, reset, stash, discard or overwrite. TD-37, TD-38
and TD-39 remain **proposed** workstream identifiers only. **No implementation has begun.**
