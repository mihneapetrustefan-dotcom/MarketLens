# QUANONIC — TD-35 Stage 0: owner decisions and architecture freeze — 2026-11-10

**Status:** owner-approved decisions recorded, and the architecture frozen. **This document does
not authorize Stage 1 or any other implementation stage.** No code, schema, data, workflow,
model, broker or protected-D20 artifact was changed.

It freezes the decisions taken on:
- `docs/QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md` (the "design");
- `docs/QUANONIC_TD35_REVISED_IMPLEMENTATION_ROADMAP_2026_11_10.md` (the "roadmap").

Where an approved decision differs from a roadmap default, **the approved decision governs**.
Those points are listed in §5.

**Repository state.** Branch `fix-historical-retention`, HEAD
`f224abc5689ae8b99680c19d16064ca80726d767`, 0 stashes, 84 uncommitted paths before this task.
All are preserved.

---

## 1. Approved owner decisions

| ID | Decision | Approved terms |
|---|---|---|
| **D1** | Model decision clock | **Scheduled.** For platform experiments, the decision time is the actual `predictions.predicted_at`. Event availability does **not** imply a decision |
| **D2** | Computation latency and clock skew | **Evidence-based timing.** <ul><li>Use actual processing and run-confirmation timestamps wherever they exist. No invented latencies.</li><li>Historical replay may use a measured stage duration **only** where surviving evidence supports it.</li><li>The **5-minute skew tolerance is for flagging and investigation only**. It never shifts a timestamp and never makes otherwise-unavailable data eligible.</li><li>Missing or inconsistent temporal evidence **fails closed**.</li></ul> |
| **D3** | Canonical identity | **Retain `report_set`** for the initial stages. <ul><li>No production switch to `fingerprint`.</li><li>Every temporal version records its `identity_basis`.</li><li>Lineage uses the TD-20 transitions and aliases.</li><li>Any identity migration needs a separate design and approval.</li></ul> |
| **D4** | Bounded historical reconstruction | **Never verified history.** <ul><li>No invented commit times, and publication time is never a substitute.</li><li>`reconstructed_bounded` is allowed only as a separately labelled sensitivity category in a future replay.</li><li>It is never pooled with verified history, and never used to claim live realizability.</li><li>Unknown stays unavailable for strict platform-basis experiments.</li></ul> |
| **D5** | `fusion_timeline` | **Freeze and retain as a diagnostic.** <ul><li>Existing rows are preserved, and the table is never deleted.</li><li>The lossy mechanism is not extended.</li><li>New writes stop once Stage 4 canonical versioning is approved and implemented.</li></ul> |
| **D6** | Immutable report versions | **Required.** <ul><li>Versions are keyed by (report identity, content hash), and the first availability of each report is preserved.</li><li>Unchanged re-extraction creates no version. Changed content creates a new version with later availability. History is immutable.</li><li>The canonical hash recipe must be **finalized and versioned before Stage 3**.</li></ul> |
| **D7** | `news_articles.stored_at` | **Not added for now.** <ul><li>Existing article clocks plus the pipeline run ledger are used.</li><li>Collection, persistence, processing and usability stay distinct.</li><li>Revisit only if the legacy table is retired or the evidence proves insufficient.</li></ul> |
| **D8** | Preserve first-seen timestamps | **Approved as an architectural requirement.** Re-executions must not overwrite first-seen extraction or fusion evidence **for unchanged content**. This does **not** authorize Stage 1 code or deployment |
| **D9** | Isolated V5 platform replay | **Approved in principle, subject to a separate task approval**, after Stages 2–6 pass. <ul><li>All reconstructed outputs are `simulated_replay`.</li><li>Verified, reconstructed-bounded and unknown provenance stay distinct.</li><li>Replay is never presented as observed history.</li><li>T6B, T7, V4, run #19 and the snapshots stay immutable.</li></ul> |
| **D10** | Run-local versus durable | **Durable for official history and platform research.** <ul><li>Run-local confirmed outputs may feed later stages of the same job, as today.</li><li>Official availability requires a **subsequent** run to download the published `db-latest` and verify that the confirmed run is present.</li><li>Committed-but-never-published outputs are not platform history.</li><li>Reconciliation never backdates.</li></ul> |

## 2. Frozen mandatory constraints

**A. Commit-confirmed availability.** The protocol keeps five steps distinct:
1. Run start.
2. Output transaction.
3. A separate post-commit confirmation.
4. Crash reconciliation.
5. Durable publication, followed by verification in a subsequent run.

A timestamp written inside the output transaction is never proof of commit. A crash or an
ambiguous result fails closed.

**B. Immutable report versions.**
- `report_availability` (first availability per report id) and `report_versions` (immutable
  content per `report_id` + `content_hash`) are separate responsibilities.
- Content changes never overwrite or backdate a version.
- Canonical-event versions reference the exact `(report_id, content_hash)` pairs they used.

**C. Actual decision time.**
- The model decision time is distinct from article collection, report availability,
  event-version availability and feature availability.
- Every predictor in a platform experiment must be demonstrably available by the actual
  decision time.
- A basis change needs a separately validated outcome interval. `pit-session-v1` is **not**
  reused for platform-basis evaluation.

## 3. Additional precision requirements (frozen)

1. A run's post-commit confirmation is **not** written inside the output transaction.
2. Run-local confirmation is **not** durable publication.
3. `predictions.predicted_at` records the actual model evaluation time. It is not
   interchangeable with event availability.
4. A feature's availability accounts for **all** required inputs **and** the actual completion
   of its computation.
5. Article collection does not imply completion of sentiment scoring, event extraction or any
   downstream processing.
6. Unknown timestamps remain unknown.
7. Current-state tables remain compatible. Temporal history is additive and append-only.
8. Historical artifacts remain immutable.

## 4. Read-only verification against the code (this task)

| Decision | Code fact | Consistent? |
|---|---|---|
| D1 | `predicted_at = datetime.now(UTC)` set immediately after `algorithms.predict_batch` returns (`src/modeling/engine.py:300`). Each `Prediction` gets a fresh uuid, and `src/modeling/inference.py:417` inserts it, so **re-runs append**; earlier `predicted_at` values are never overwritten | yes. `predicted_at` is an evaluation clock, not commit evidence. Under D10, a decision counts as platform history only once its run is durable |
| D3 | `fuse_events.py` keeps `--identity-scheme report_set` as the default; TD-20 transition/alias schema unchanged | yes |
| D5 | `fusion_timeline` is written by `fuse_events.py` (stable-key `INSERT OR REPLACE`) | yes; the freeze takes effect at Stage 4 |
| D7 | legacy `stored_at` and `collected_at` exist; canonical `ingested_at` has no `stored_at` companion | yes |
| D10 | DB persisted via `gh release upload db-latest --clobber`, `if: always()` (`.github/workflows/pipeline.yml`) | yes |

## 5. Discrepancies with the roadmap, now resolved by the approved decisions

1. **D2 versus the roadmap's skew default.** The roadmap proposed "flag, don't exclude, below ε;
   exclude above ε". That would let small inconsistencies pass eligibility. **Superseded:** ε now
   only flags. Eligibility is decided by platform clocks alone, and any inconsistency among
   platform clocks fails closed, whatever its size. Publication time never takes part in an
   availability decision, so publication-versus-collection skew is flagged but cannot change
   eligibility.
2. **D2 versus the roadmap's replay latency default.** The roadmap allowed "measured stage
   duration of the run" in replay. **Narrowed:** only where surviving evidence supports the
   measurement. Otherwise the feature is unavailable.
3. **D8 versus the roadmap's Stage 1 scope.** The roadmap preserved `created_at` /
   `detection_time` whenever the report id already existed, regardless of content. **Corrected:**
   the requirement is preservation **for unchanged content**. Stage 1 therefore needs a defined
   content-equality test (see Q1).
4. **D5 versus the roadmap's Stage 1 scope.** The roadmap allowed Stage 1 to stop overwriting
   `fusion_timeline.occurred_at` "if D5 = freeze". **Superseded:** D5 forbids extending the
   current mechanism and stops writes only at Stage 4. **Stage 1 must not change `fusion_timeline`
   behaviour.**
5. **The canonical `ingested_at` meaning.** The roadmap listed "freeze `ingested_at` = collection"
   as a Stage 0 item, but no decision above approves it explicitly. D7 and precision requirement
   5 are consistent with it, and the code is inconsistent (§6, Q3). **Recorded as open
   question Q3, not frozen.**

## 6. Remaining implementation questions (for the Stage 1 and Stage 3 approvals)

- **Q1. Content equality in Stage 1.** D8 applies "for unchanged content", but the canonical hash
  recipe (D6) is only required "before Stage 3".
  - **Option (a):** finalize and version the recipe before Stage 1, and use it in Stage 1.
  - **Option (b):** Stage 1 uses an interim, documented field-wise comparison that Stage 3 later
    replaces.
  - **Recommendation:** (a), so one definition is used throughout.
  - **A related question:** before `report_availability` exists (Stage 3), what does Stage 1 do
    with a *changed* re-extraction? The recommendation is that `created_at` keeps the id's first
    sighting and `detection_time` reflects the current content's extraction, documented as interim
    semantics.
- **Q2. What counts as "unchanged" for a fusion decision.** Proposed: identical
  `(canonical_event_id, state, method, candidate_count)` with `score` equal after fixed rounding.
  It's needed for Stage 1's `decided_at` preservation.
- **Q3. Freezing canonical `ingested_at` as collection time.** The code is inconsistent:
  `src/domain/news_models.py:129` says "first stored", `src/news/normalizer.py:181` uses
  `raw.fetched_at` (collection), and `scripts/migrate_news_to_canonical.py:169` uses
  `collected_at or stored_at`. Removing the `stored_at` fallback is required either way, but the
  documented meaning needs explicit owner confirmation. **Recommended: collection.**
- **Q4. Sentiment recomputation evidence (precision requirement 5).** The archive notes that rows
  were re-archived after sentiment was recomputed. The historical completion time of a stored
  sentiment value is therefore not evidenced, and sentiment features cannot be platform-verified
  for history without a processing record. This is to be addressed in the Stage 2 ledger scope
  (a stage for sentiment scoring) and accepted as unknown for history.
- **Q5. One-run lag of durability (D10).** The most recent run can never be durable until another
  run downloads `db-latest`. Official history therefore always lags by one run. This is accepted
  as a consequence and noted, with no decision needed unless the owner wants a dedicated
  verification job.
- **Q6. Historical features under D2 + D4.** Features computed retrospectively have no historical
  completion evidence. In strict platform-basis experiments on pre-Stage-2 history they are
  unavailable, and in V5 they are `simulated_replay`. This is a consequence, recorded so that
  expectations are explicit.

## 7. Authorization status

| Item | Status |
|---|---|
| D1–D10 | **recorded as approved** (this document) |
| Constraints A, B, C and precision requirements 1–8 | **frozen** |
| Stage 1 (writer changes) | **NOT authorized**; awaits separate explicit approval, and Q1–Q3 should be answered with it |
| Stages 2–8, V5 | **NOT authorized** |
| TD-37, TD-38, TD-39 | **proposed workstream identifiers only**; not registered as debt |

## 8. Files

- **Created:** `docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md` (this document).
- **Modified:** `docs/TECHNICAL_DEBT_REGISTER.md` (append only).
- **Inspected read-only:** the design, the roadmap, `src/modeling/engine.py`,
  `src/modeling/inference.py`, and the earlier-cited `fuse_events.py`, `pipeline.yml`,
  `news_models.py`, `normalizer.py` and `migrate_news_to_canonical.py`.

**No source code, schema, database, migration, workflow, model, broker, protected-D20 or ledger
change occurred.** No branch, commit, push, reset, stash, discard or overwrite. No rebrand.
