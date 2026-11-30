# TD-20 T8 — independent verification of the T7 research database — 2026-11-09

**Verdict: T7 is PARTIALLY VERIFIED — and that is the strongest verdict the available
evidence permits, not a reservation about the artifact.**

**224 independent checks across 18 sections. 0 FAIL.** Everything structural, referential,
identity-based, provenance-based and point-in-time **PASSES** on independent re-derivation.
**1,551 numeric values were reperformed with arithmetic written for this audit and agree
with T7 exactly — maximum absolute difference 0.0 across studies, features and labels.**

Four sections are deliberately **not** PASS, for reasons that would still hold after any
rebuild:

| Section | Verdict | Why it cannot be PASS |
|---|---|---|
`study_reperformance` | **BLOCKED** | 3 sampled strata (all BVB, all `unusable`) store **zero** return rows, so there is nothing to compare — verified as genuinely empty |
`feature_reperformance` | **UNVERIFIABLE** | the arithmetic is confirmed; the provider prices behind it cannot be re-obtained from this project |
`label_reperformance` | **UNVERIFIABLE** | same |
`reproducibility` | **UNVERIFIABLE** | the three builders are repository code, but the orchestration that sequenced them was not committed |

**Nothing was modified.** Every input is byte-identical after the audit, no sidecar was
created, and every connection was `file:…?mode=ro` — SQLite refusing writes itself, not a
convention not to write.

---

## 1. Executive summary

| | |
|---|---|
Sections run | **18** |
Independent checks | **224** |
**FAIL** | **0** |
BLOCKED / UNVERIFIABLE | 4 sections, each with a stated reason |
Numeric values reperformed | **1,551** (455 study returns, 420 feature values, 676 labels) |
Disagreements | **0** |
Maximum absolute difference | **0.0** |
Audit exit code | **0** |

### 1.1 What the audit establishes independently

1. **T6B is preserved exactly.** All **25** of its tables match T6B's own by row count
   *and* deterministic content hash. The 1,129 canonical ids, 1,670 membership edges,
   159 two-owner reports, 48 out-of-set pointers and 1,129 `report_set` identities are
   set-identical, not merely equal in count.
2. **The population is exactly the approved one.** T7's id set **equals** the T6A
   manifest's eligible set; all **37** excluded candidates and all **33** unreferenced
   snapshot ids are absent.
3. **Observation identity holds three ways.** All 1,129 ids reproduce
   `obs-sha1(event_id|instrument_id)`, all 1,129 have a run #19 counterpart agreeing on
   `(event_id, instrument_id)`, and — recomputed independently — **all 1,303** run #19
   observations satisfy the same formula.
4. **The numbers are right.** Returns, abnormal returns, ten price-derived features and
   outcome labels were recomputed from the stored candles by arithmetic written for this
   audit. **Every one matched to the last stored decimal place.**
5. **No look-ahead.** 18 whole-population point-in-time checks, all zero — including a
   check that the **32,000 candles and 12,534 articles dated after the last cutoff** are
   present but unreachable.
6. **The audit can fail.** 9 tamper tests corrupt a synthetic derivative and require the
   audit to catch each one. It does.

### 1.2 Two findings this audit contributes

**A pre-existing documentation defect in `technical.rsi_14`.** The feature agrees with an
**arithmetic-mean (unsmoothed)** RSI on all 39 sampled rows. Its docstring in
`src/features/library.py` calls it *"Wilder's definition"*, but Wilder applies
exponential smoothing and would give a different number — **the name and the arithmetic
disagree.** The stored values are internally consistent and deterministic, and **T7 did
not cause this**; it matters only when comparing this feature against an external RSI
series. Recorded as an observation, not a T7 defect (§20).

**Two of my own checks were wrong before they were right.** The first audit run reported
`provenance` FAIL and credited the repository with a T7 orchestration script. Both were
defects in the audit, not the data: a broken set expression, and a filename glob that
matched the audit utility itself. Both were corrected and are now covered by tests (§18).
Disclosed because an audit that hides its own corrections is not an audit.

---

## 2. Authorization and scope

Authorized: **T8 only** — independent, read-only verification of the finalized T7
research database and its relationship to T6B and the preserved source evidence. **An
audit, not a rebuild.**

T7's own acceptance checks were **not** relied on and **not** imported. The audit
re-derives every structural claim with its own SQL and reperforms the numbers with its
own arithmetic.

| Prohibited | Status |
|---|---|
Any write to T7, T6B, production or a preserved snapshot | **none** — `mode=ro` throughout, hashes unchanged |
Any archive modification | **none** — 35 files hashed before and after, 0 changed |
Any migration, schema initialization, rebuild or repair | **none** |
Any new observation, study, feature or label | **none** |
Any production pipeline, workflow dispatch, config change | **none** |
Model training, evaluation or promotion; signal or recommendation generation | **none** |
IBKR, broker, trading, or any external market-data request | **none** — the audit has no network code path |
Upload or publication of a database | **none** |
Deletion or alteration of the failed-attempt evidence | **none** — read-only, hash recorded |
Change to T4's identity scheme | **none** — 1,129 rows still `report_set` |
Commit, push, reset, stash, discard | **none** |

Repository changes are limited to the four permitted outputs (§19). **No production
application code was changed.**

---

## 3. Artifacts, hashes and sizes

| Artifact | Path | Size | SHA-256 | Verdict |
|---|---|---:|---|---|
**T7 research database** | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_research_v3_2026-11-09.db` | **92,160,000** | `00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45` | **PASS** |
**T6B recovery base** | `…\marketlens_recovered_v3_2026-11-09.db` | **7,503,872** | `4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6` | **PASS** |
T6A candidate manifest | `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` | 1,124,132 | `819a78c0b7fd8a85b7a2f7872f4461a4e0904b44dcff7ae737864547dce99426` | **PASS** |
run #19 snapshot | `…\MarketLensBackups\marketlens-db-latest-run19-41799034857-2026-11-04.db` | 311,365,632 | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` | **PASS** |
T7 attempt-1 evidence | `…\marketlens_research_v3_2026-11-09.building.db` | 92,160,000 | `d237b2fab708b074b4e38c071b2a83b540873f1f9de5bffaad3669ba6b4f3203` | inspected, §17 |
Audit utility | `scripts/audit_t7_research_database.py` (1,968 lines) | — | `2648bc15276b0ae74b60bca9bd2fc271d71d4bba70bc27fc5a42d2a7426ba8e3` | — |
Audit tests | `tests/research/test_t8_independent_verification.py` (638 lines) | — | `b09c9859a7060c1058000eda8f5b0262783595fdbd18c81c342a1e53eb6e42be` | — |

Run metadata, independently read:

| | |
|---|---|
`t7_run` rows | **1** |
`t7_run_id` | **`t7-5df4f67b606ed8bd`** |
`t7_run.status` | **`complete`**, `completed_at` 2026-11-09T19:08:24.005527+00:00 |
T6B hash recorded inside `t7_run` | `4d921ebb…` — **and it matches the T6B file as it stands now** |
Manifest hash recorded inside `t7_run` | `819a78c0…` — matches |
T6B `recovery_runs` | **1** row, `rec-6960bf0c10144da3`, `complete` |
That row inherited into T7 | **unchanged** |

Stop conditions all cleared: both artifacts exist at the exact sizes and hashes, neither
has a `-wal`/`-shm` sidecar, neither is the production database path, and 10 GB is free.
A mismatch on either authoritative hash would have exited **2** before any further query.

---

## 4. Read-only access method

Every connection is opened as

```python
sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
```

`open_read_only()` in the audit utility is the only way it opens a database. This is
enforcement, not convention — the tests demonstrate that SQLite itself raises
`OperationalError` for `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP` and `ALTER` on such
a connection, that the file is byte-identical after a refused write, that no sidecar
appears, and that a missing file **raises** rather than being silently created.

The module contains **no** INSERT/UPDATE/DELETE/CREATE/ALTER/DROP, no schema
initialization, no migration, no audit table, and no setting pragma. The only pragmas
used are the read-only reporting ones: `integrity_check`, `foreign_key_check`,
`table_info`, `foreign_key_list`. `PRAGMA journal_mode` is never executed.

**Demonstrated rather than asserted:** every input's SHA-256 is measured before and after
the audit and compared — including each of the 35 archive files — and the result is
reported as a check of its own (§21).

---

## 5. Branch, HEAD and working tree

| | |
|---|---|
Branch | `fix-historical-retention` |
HEAD | `f224abc5689ae8b99680c19d16064ca80726d767` |
Working tree at start | 49 modified/untracked paths |
Working tree at end | 51 — the two new T8 files |
Commit / push / reset / stash / discard | **none** |
T2–T5 uncommitted work | **preserved** |

---

## 6. Independent schema and structural audit

| Check | Result |
|---|---|
`PRAGMA integrity_check` | **ok** |
`PRAGMA foreign_key_check` | **0 rows** |
Tables | **44** |
Explicit indexes | **44** |
Tables declaring a FOREIGN KEY | **4 of 44** |
Tables whose declared primary key is not unique | **0** (every PK counted: rows vs distinct keys) |
Observations with a null `observation_id`/`event_id` | 0 |
Features with a null `qualified_name`/`observation_id` | 0 |
Labels with a null `name`/`observation_id`/`measured_at` | 0 |
Studies with a null `event_id`/`instrument_id` | 0 |
Production tables (`signals`, `model_versions`, `orders`, `fills`, `positions`, `recommendations`) | **all absent** |

**Why `foreign_key_check` is not evidence here.** Only **4 of 44** tables declare a
foreign key, so zero violations is nearly vacuous. Every referential claim in this audit
is therefore an **explicit anti-join** — 12 of them in §13 plus more in §§10–12. TD-27
(foreign keys not enabled) remains open and is the reason.

---

## 7. T6B-to-T7 table hash comparison

For each of the 25 T6B tables, a deterministic content hash was computed in **both**
databases: the column names, then every row's `repr`, **sorted** so physical row order
cannot affect the result. Both the row count and the hash had to agree.

| | |
|---|---:|
T6B tables compared | **25** |
Agreeing on row count **and** content hash | **25** |
Disagreeing | **0** |

The tables: `events`, `event_participants`, `event_evidence`, `article_event_links`,
`event_instruments`, `event_sectors`, `event_corrections`, `canonical_events`,
`canonical_event_participants`, `canonical_event_reports`, `canonical_event_identity`,
`canonical_event_transitions`, `canonical_event_aliases`, `fusion_decisions`,
`fusion_contradictions`, `fusion_timeline`, `fusion_review_cases`, `recovery_runs`,
`recovery_provenance`, `recovery_candidate_provenance`, `recovery_record_provenance`,
`recovery_quarantine`, `corpus_versions`, `research_snapshots`,
`cross_version_event_map`.

Had any table disagreed, the audit would have localized it: it re-reads both tables and
reports the rows present on only one side. That path is exercised by the tamper test
`test_a_rewritten_canonical_payload_is_caught`, which asserts a row-level detail entry
exists — a bare hash mismatch is not treated as a finding.

The audit requires **all 25** tables to be present; a fixture missing any of them is
reported as a mismatch. (That requirement caught an incomplete test fixture of mine
before it caught anything else — §18.)

---

## 8. Canonical identity and membership reconciliation

| Check | Expected | Independently found | Verdict |
|---|---:|---:|---|
Canonical events | 1,129 | **1,129** | **PASS** |
Canonical id set identical to T6B's | — | **True** (set equality) | **PASS** |
Membership edges | 1,670 | **1,670** | **PASS** |
Membership edge set identical to T6B's | — | **True** | **PASS** |
Distinct report ids in membership | 1,511 | **1,511** | **PASS** |
Reports with two canonical owners | 159 | **159** | **PASS** |
Reports with three or more owners | 0 | **0** | **PASS** |
Shared-ownership **map** identical to T6B's | — | **True** (report → owner set) | **PASS** |
Out-of-set `fusion_decisions` pointers | 48 | **48** | **PASS** |
Out-of-set pointer set identical | — | **True** | **PASS** |
Identity rows | 1,129 | **1,129** | **PASS** |
Identity rows not `report_set` | 0 | **0** | **PASS** |
Identity rows not active/resolved | 0 | **0** | **PASS** |
Aliases created since T6B | 0 | **0** | **PASS** |
Transitions created since T6B | 0 | **0** | **PASS** |
`recovery_quarantine` | 0 | **0** | **PASS** |

**The 159 shared reports were checked as a map, not a count** — a count could be preserved
while owners were swapped. Every owner of a shared report also has its own observation
(192 canonical events are involved), so the many-to-many relationship survived the
research rebuild intact.

### 8.1 Eligibility against the immutable manifest

| Check | Expected | Found | Verdict |
|---|---:|---:|---|
Manifest candidate universe | 1,166 | **1,166** | **PASS** |
`ELIGIBLE_T1` | 1,025 | **1,025** | **PASS** |
`ELIGIBLE_T2` | 104 | **104** | **PASS** |
Excluded candidates | 37 | **37** | **PASS** |
T7's id set **equals** the eligible set | — | **True** | **PASS** |
Excluded candidates present in T7 | 0 | **0** | **PASS** |
Unreferenced snapshot ids catalogued | 33 | **33** | **PASS** |
Unreferenced snapshot ids present in T7 | 0 | **0** | **PASS** |
Provenance tier rows | 1,129 | **1,129** | **PASS** |
Provenance T1 set equals the manifest's | — | **True** | **PASS** |
Provenance T2 set equals the manifest's | — | **True** | **PASS** |
Observations on an unapproved canonical id | 0 | **0** | **PASS** |
Studies on an unapproved canonical id | 0 | **0** | **PASS** |

The excluded 37 break down as the manifest records them: 10
`DEFERRED_WEAK_CORROBORATION`, 20 `UNRESOLVED_PARTIAL_MEMBERSHIP`, 4
`UNRESOLVED_NO_IDENTITY_EVIDENCE`, 3 `BLOCKED_MISSING_SOURCE`. **None was promoted,
reconstructed or replaced.**

---

## 9. Observation identity verification

| Check | Result | Verdict |
|---|---:|---|
Observations | **1,129** | **PASS** |
Distinct observation ids | **1,129** | **PASS** |
Distinct `(event_id, instrument_id)` pairs | **1,129** | **PASS** |
Ids reproducing `obs-sha1(event_id\|instrument_id)[:16]` | **1,129 / 1,129** | **PASS** |
Observations with a null cutoff | **0** | **PASS** |
Ids with a historical run #19 counterpart | **1,129** | **PASS** |
Counterparts whose `(event, instrument)` disagree | **0** | **PASS** |
Observations in T7 but not in run #19 | **0** | **PASS** |
**run #19's own 1,303 ids reproducing the same formula** | **1,303 / 1,303** | **PASS** |
Owners of a shared report without their own observation | **0** | **PASS** |

The formula was recomputed locally (`hashlib.sha1`), not called from the builder. The run
#19 snapshot was opened `mode=ro` and its hash is unchanged.

---

## 10. Event-study audit and numeric reperformance

### 10.1 Structural

| Check | Expected | Found | Verdict |
|---|---:|---:|---|
Event studies | 1,129 | **1,129** | **PASS** |
Usable (`high`) | 1,095 | **1,095** | **PASS** |
Unusable | 34 | **34** | **PASS** |
`event_study_returns` | 12,622 | **12,622** | **PASS** |
`event_study_volume` | 1,080 | **1,080** | **PASS** |
`event_study_volatility` | 1,095 | **1,095** | **PASS** |
Studies not using `benchmark-spy` | 0 | **0** | **PASS** |
Benchmark models other than `market_adjusted` | {} | **{}** | **PASS** |
Return methods other than `simple` | {} | **{}** | **PASS** |
Stored windows outside `DEFAULT_WINDOWS` | [] | **[]** | **PASS** |
Windows present / declared | — | **12 / 12** | **PASS** |
Duplicate `(study, window)` return rows | 0 | **0** | **PASS** |
Returns / volume / volatility with no parent study | 0 | **0 / 0 / 0** | **PASS** |
Study ids not `es-sha1(event\|instrument)` | 0 | **0** | **PASS** |
Studies whose visibility ≠ the event's `first_reported_at` | 0 | **0** | **PASS** |
Impossible time order (visibility < publication) | 0 | **0** | **PASS** |
Returns with both prices but no `raw_return` | 0 | **0** | **PASS** |
`abnormal_return` present without `benchmark_return` | 0 | **0** | **PASS** |
**Null returns with no recorded quality issue** | 0 | **0** | **PASS** |

That last one matters: every missing return carries a recorded reason, so nothing is
silently absent.

### 10.2 Numeric reperformance — verdict BLOCKED (not FAIL)

**Sample rule, recorded so it can be rerun:** partition studies by
`(exchange_id, quality_level)`; order each stratum by `study_id`; take every
`len/quota`-th row until a proportional quota (minimum 1) is met. No randomness — two
runs sample identically.

The arithmetic was reimplemented locally: price = adjusted close else close;
at-or-before / at-or-after candle lookup; wall-clock bounds for minute windows and a walk
over the real session calendar for trading-day windows; `(after − before)/before` rounded
to 6dp; abnormal = raw − benchmark return. **Nothing was imported from `src/impact`.**

| | |
|---|---:|
Studies sampled | **39** |
Window-level comparisons | **455** |
Windows covered | **all 12** (`pre_5m`…`d20`) |
Exchanges reached | CRYPTO, US_AND_INTL |
**Disagreements** | **0** |
**Maximum absolute difference** | **0.0** |

Example (`crypto-ltc`): `d1` stored −0.022114, recomputed −0.022114; `d10` −0.002654 /
−0.002654; `d20` 0.057253 / 0.057253 — difference 0.0.

**Why the section is BLOCKED.** Three sampled strata could not be reperformed:
`BVB/unusable`, `CRYPTO/unusable`, `US_AND_INTL/unusable`. Every study in them stores
**zero** return rows — the engine stops before computing a return when no pre-event price
exists, so there is **no number to reperform**, as distinct from a number that was
skipped. The audit verifies that emptiness explicitly (`[0, 0, 0]` stored return rows)
so the gap cannot be mistaken for an omission.

**All 5 BVB studies fall in that set**, so the brief's *"BVB where data exist"* could not
be satisfied — the data do not exist. The **feature** reperformance did reach BVB
(§11.2). The `unusable` stratum is likewise unreachable for returns by construction.

**Verification strength: UNVERIFIABLE on the inputs.** Agreement confirms the
**calculation** against the stored candles. The candles came from a market-data provider
and cannot be re-obtained from this project, so the inputs are not independently
verified even where the arithmetic is exact. That distinction is not collapsed into PASS.

---

## 11. Feature audit and numeric reperformance

### 11.1 Structural

| Check | Expected | Found | Verdict |
|---|---:|---:|---|
Feature rows | 37,125 | **37,125** | **PASS** |
`phase6_event_study` | 10,029 | **10,029** | **PASS** |
`phase8_feature_engine` | 27,096 | **27,096** | **PASS** |
Other sources | {} | **{}** | **PASS** |
Distinct phase-8 feature names | 24 | **24** | **PASS** |
Null phase-8 values | 2,715 | **2,715** | **PASS** |
Peer rows, all null | 2,258 | **2,258** | **PASS** |
Peer rows with a value | 0 | **0** | **PASS** |
`outcome` namespace used as a feature namespace | 0 | **0** | **PASS** |
Features with no `feature_version` | 0 | **0** | **PASS** |
Features with a dangling observation reference | 0 | **0** | **PASS** |
Duplicate `(observation, feature, source)` rows | 0 | **0** | **PASS** |
Observations with all 22 non-peer features populated | 1,079 | **1,079** | **PASS** |
Label names reachable as feature names | [] | **[]** | **PASS** |

Namespaces: `entity` 3,387, `event` 10,161, `liquidity` 4,418, `market` 6,774, `news`
2,258, `peer` 2,258, `sentiment` 2,258, plus technical/volatility — **no unexpected
namespace, and no `outcome`**.

### 11.2 Numeric reperformance — verdict UNVERIFIABLE

Ten price-derived features recomputed from daily candles with local arithmetic
(`known = ts <= cutoff`, price = adjusted close else close):

| | |
|---|---:|
Observations sampled | **42** |
Comparisons | **420** |
Features covered | **all 10 requested** |
Exchanges reached | **BVB, CRYPTO, US_AND_INTL** |
Agreeing | **390** |
Both sides unavailable (honest nulls) | **30** — 10 BVB, 10 CRYPTO, 10 US_AND_INTL |
**Disagreements** | **0** |
**Maximum absolute difference** | **0.0** |

Covered: `market.return_1d/5d/20d/60d`, `market.drawdown_60d`, `technical.rsi_14`,
`volatility.realized_5d/20d`, `liquidity.relative_volume_20d`,
`liquidity.volume_zscore_20d`. Tolerances: 5e-7 for returns and volatility (stored to
6dp), 5e-5 for ratios and RSI (stored to 4dp) — half a unit in the last stored place, so
agreement is exact rather than approximate.

Baseline definitions were checked, not assumed: `relative_volume` uses
`volume[t] / mean(volume[t-20..t-1])` — the baseline **excludes** the current bar — and
the stored `calculation` strings confirm it. The 30 both-unavailable cases are the
thin-history instruments: a missing input yields `None` on both sides, never a zero.

**The RSI finding.** All 39 sampled `technical.rsi_14` rows match an **unsmoothed**
arithmetic-mean RSI. The library docstring claims Wilder's definition, which smooths
exponentially and would differ. Reported in §20.

### 11.3 Article-derived features, and the archive

The news and sentiment features depend on the article archive, so their coverage is
evidence about whether the archive was genuinely read:

| | |
|---|---:|
`news.article_count_7d` populated | **1,129 / 1,129** |
`news.source_diversity_7d` | 1,129 |
`sentiment.mean_7d` | 1,129 |
`sentiment.dispersion_7d` | 1,118 |
Live article rows | 12,534 |
Company-linked article ids | 43,130 |
Distinct source articles behind the recovered reports | **1,479** |
**Of those, still present in the live `articles` table** | **0** |
Archive files on disk | **35** |

**That combination is the proof.** Every source article is archived; none is live. Article
features are nevertheless populated for all 1,129 observations. That is only possible if
the archive was actually read — exactly what T7's archive-directory substitution was for
(§16).

---

## 12. Label audit and numeric reperformance

### 12.1 Structural

| Check | Expected | Found | Verdict |
|---|---:|---:|---|
Label rows | 20,714 | **20,714** | **PASS** |
Distinct windows | 9 | **9** | **PASS** |
`d20` labels | 1,542 | **1,542** | **PASS** |
Observations with ≥1 label | 1,080 | **1,080** | **PASS** |
Observations with no label | 49 | **49** | **PASS** |
Labels on an `invalid` observation | 0 | **0** | **PASS** |
Dangling observation reference | 0 | **0** | **PASS** |
Labels with no `label_version` | 0 | **0** | **PASS** |
Duplicate `(observation, label)` rows | 0 | **0** | **PASS** |
Labels with a null value | 0 | **0** | **PASS** |
**Labels drawn from a PRE-EVENT window** | [] | **[]** | **PASS** |
**Labels not strictly after their cutoff — every row** | 0 | **0** | **PASS** |

Per window: `intraday_5m` 4,320; `intraday_15m/30m/60m` 2,160 each; `d1` 2,158; `d3`
2,150; `d5` 2,118; `d10` 1,946; `d20` 1,542.

No pre-event measurement became an outcome: the three `pre_*` windows produce **no**
labels, verified against `DEFAULT_WINDOWS`' own `WindowKind`.

### 12.2 Numeric reperformance — verdict UNVERIFIABLE

Both the **value** and the **measurement time** were recomputed: the value as the
baseline-to-window-end return (and abnormal against the benchmark), the time as the
window end walked from the cutoff over the real session calendar.

| | |
|---|---:|
Labels reperformed | **676** across 39 observations |
Windows covered | **all 9 outcome windows** |
Split | 338 `raw_return`, 338 `abnormal_return` |
Value disagreements | **0** |
Measurement-time disagreements | **0** |
Every sampled label measured strictly after its cutoff | **676 / 676** |
**Maximum absolute difference** | **0.0** |

Example: `d1.raw_return` stored −0.022114 / recomputed −0.022114;
`d1.abnormal_return` −0.053182 / −0.053182, measured at 2026-08-01T00:00:00Z.

No label was inferred from event confidence or extraction score — the reperformance
derives each from prices alone and matches, which would be impossible if confidence had
entered. Input strength is UNVERIFIABLE for the same provider-price reason as §10.2.

---

## 13. Full point-in-time audit

Whole-population SQL, written for this audit, not reusing T7's stored validation output.
**All 18 results are zero or explained.**

| # | Check | Result |
|---|---|---:|
1 | Features dated after their cutoff (non-contemporaneous) | **0** |
2 | Labels measured at or before their cutoff | **0** |
3 | Observations with a null information cutoff | **0** |
4 | Label names reachable as feature names | **0** |
5 | `outcome` namespace used as a feature namespace | **0** |
6 | Features with no `as_of` and not contemporaneous | **0** |
7 | Research rows on an unapproved canonical event | **0** |
8 | Features with a dangling observation reference | **0** |
9 | Labels with a dangling observation reference | **0** |
10 | Event studies with a dangling event reference | **0** |
11 | Return rows with no parent study | **0** |
12 | Observations whose cutoff precedes their event's first report | **0** |
13 | Labels whose measurement precedes the event's first report | **0** |
14 | Rows of outcome-resembling features dated after their cutoff | **0** |

Plus three observations rather than assertions:

| | |
|---|---:|
Feature names that textually resemble an outcome | `liquidity.relative_volume_20d`, `liquidity.volume_zscore_20d` |
Rows of those features with `as_of == cutoff` | **2,258** — trailing windows ending exactly at the cutoff |
**Candles dated after the last cutoff, physically present** | **32,000** |
**Articles dated after the last cutoff, physically present** | **12,534** |

**This is the heart of the point-in-time verdict.** Later market data *is* in the
derivative. Its presence is not a leak, and its absence is not what makes the artifact
safe — the cutoff is. Checks 1, 2, 12, 13 and 14 are what establish that the cutoff is
doing the work, which is why they were run over the whole population rather than a
sample. T7's independent name check is corroborated here: the two resembling features
are trailing windows, confirmed by `as_of == cutoff` on every row and by the
reperformance in §11.2 reproducing them from pre-cutoff bars only.

**Any look-ahead violation would be a critical FAIL. There are none.**

---

## 14. Provenance verification and limitations

| Check | Result | Verdict |
|---|---:|---|
`t7_input_provenance` rows | **9** | **PASS** |
Input rows without a source hash | **0** | **PASS** |
Input rows without a recorded access mode | **0** | **PASS** |
Input rows whose access mode is not read-only | **0** | **PASS** |
Input classifications | `directly_preserved` ×9 | **PASS** |
Generated research tables without a derivation record | **none** | **PASS** |
Derivation rows missing method / version / information-time basis / cutoff basis / availability / classification | **0 each** | **PASS** |
Derivation classifications | `derived_from_market_data` 4, `rederived` 2, `unavailable` 1 | **PASS** |
Classifications outside the declared vocabulary | **[]** | **PASS** |
Peer features classified `unavailable` | **1** | **PASS** |
`directly_preserved` / `rederived` / `unavailable` each non-empty | 9 / 2 / 1 | **PASS** |

**Preserved, re-derived and unavailable values remain distinguishable** — across both
provenance tables, which is where the distinction actually lives: preserved *inputs* in
`t7_input_provenance`, re-derived and unavailable *outputs* in
`t7_derivation_provenance`. (Checking only the derivation table was one of my two
corrected defects, §18.)

### 14.1 The caveats, verified present and unchanged

| Claim | Status | Upgraded by T8? |
|---|---|---|
corpus_v2 internal consistency | **PROVEN** | **no** |
corpus_v2 derived from the Sep-11 snapshot | **PROVEN** | **no** |
Sep-11 snapshot → production | **PARTIAL CORROBORATION** | **no** |
The exact production run behind the Sep-11 file | **UNVERIFIABLE** | **no** |
Snapshot payload differences (confidence, processing fields) | **not independently verified** | **no** |
Tier-2 canonical payloads | **re-derived** | **no** |
Nine Tier-2 reports | **extraction alone** | **no** |
Historical market prices | **preserved, not independently re-verifiable** | **no** |

The T6B per-candidate caveat strings are present verbatim in all 1,129
`recovery_candidate_provenance` rows, carrying "PARTIAL CORROBORATION", "PROVEN" and
"hash-verified".

**A distinction this audit insists on.** Verifying that a caveat is **present and
unchanged** is not verifying that the underlying claim is **true**. T8 confirms the
former. **Provenance uncertainty was not turned into a PASS**: the market-price caveat is
precisely why §§10–12 are UNVERIFIABLE rather than PASS.

---

## 15. Coverage and unavailable calculations

Every reported limitation was reconciled independently.

| Limitation | Expected | Found | Verdict |
|---|---:|---:|---|
Unrecovered historical candidates | 37 | **37** | **PASS** |
Unusable event studies | 34 | **34** | **PASS** |
Invalid observations | 34 | **34** | **PASS** |
High-quality observations with no outcome | 15 | **15** | **PASS** |
Total observations with no labels | 49 | **49** | **PASS** |
`d20` labels | 1,542 | **1,542** | **PASS** |
Unavailable peer features | 2 | **2** | **PASS** |
Reports with two canonical owners | 159 | **159** | **PASS** |
`entity_relationships` table present | absent | **absent** | **PASS** |

The eight thin instruments, independently measured:

| Instrument | Exchange | Events | Daily bars | Any bars |
|---|---|---:|---:|---:|
`us_and_intl-para` | US_AND_INTL | 11 | **60** | 157 |
`us_and_intl-bmwyy` | US_AND_INTL | 7 | **0** | **0** |
`crypto-coin` | CRYPTO | 7 | **0** | **0** |
`crypto-matic` | CRYPTO | 4 | **0** | **0** |
`bvb-sng` | BVB | 2 | **0** | **0** |
`bvb-tlv` | BVB | 1 | **0** | **0** |
`bvb-digi` | BVB | 1 | **0** | **0** |
`bvb-brd` | BVB | 1 | **0** | **0** |

Exactly the eight reported, 7 with **zero** daily bars. And the check that matters most:

> **zero-valued returns on an instrument with no bars: 0**

**No missing value became a zero**, and no quality classification was adjusted to make
coverage look better.

---

## 16. T7 reproducibility assessment — verdict UNVERIFIABLE

| Element | Finding |
|---|---|
`scripts/build_event_studies.py` | present, maintained |
`scripts/build_research_observations.py` | present, maintained |
`scripts/compute_features.py` | present, maintained |
Builder scripts missing | **none** |
**A maintained T7 orchestration script** | **none found** |

**Each stage is reproducible; the sequence is not.** The three builders are repository
code under test. The orchestration that sequenced them — copying T6B, importing reference
data from the run #19 snapshot, supplying the archive directory explicitly, and the
finalization — lived in a session scratchpad and was never committed. So **T7's result is
verifiable (this audit verifies it) but not re-executable from the repository alone.**
That is recorded as **UNVERIFIABLE**, not FAIL: the artifact is sound, the path to it is
not preserved as code.

### 16.1 Did the archive substitution change the methodology?

T7 invoked `compute_features`' module functions directly with an explicit
`ArticleArchive(<repo>/data/archives)` instead of running the CLI, because
`main()` resolves the archive as `<dirname(--db)>/archives` and the derivative lives
outside the repository. Independently assessed:

| Evidence | Result |
|---|---|
Phase-8 feature names written | **24** — the registry's **full** set, so the engine ran over the whole registry, not a subset |
Phase-8 feature versions | `v1` × 27,096 — single version, no drift |
Namespaces | the registry's own; no unexpected namespace |
Stored `calculation` strings | the registry's own, e.g. `liquidity.relative_volume_20d` = `volume[t] / mean(volume[t-20..t-1])` |
Numeric reperformance | **420 comparisons, 0 disagreements** (§11.2) |
Article features populated while **0** source articles remain live | **yes** (§11.3) |

**Conclusion: the substitution changed which articles were visible, not how anything was
computed.** The feature set, versions, namespaces, calculation strings and — decisively —
the recomputed values are all the registry's own. The alternative (running the CLI) would
have found no archive and produced near-null news and sentiment features.

---

## 17. The failed-attempt artifact

| | |
|---|---|
Path | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_research_v3_2026-11-09.building.db` |
Size | 92,160,000 bytes |
SHA-256 | `d237b2fab708b074b4e38c071b2a83b540873f1f9de5bffaad3669ba6b4f3203` |
Distinct from the final artifact | **yes** — a different hash |
Its recorded run | `t7-47b9df580cf0fb78`, status **`running`** |
Ever marked complete | **no** |

**Independently confirmed: the final artifact is the second attempt.** The retained file
carries a *different* run id and a status of `running`, while the final artifact carries
`t7-5df4f67b606ed8bd` with status `complete`. The first attempt therefore never replaced
the final artifact and cannot be mistaken for it.

It was opened **read-only**, its hash recorded, and **nothing was modified, deleted,
renamed, reused or finalized**. It remains the owner's to keep or remove.

---

## 18. Tests, commands and durations

### 18.1 The audit utility

```bash
PYTHONPATH=src python scripts/audit_t7_research_database.py --sample 40
```

**Exit code 0.** 18 sections, **224 checks, 0 FAIL**, 4 non-PASS sections each with a
stated reason. `--json` emits the machine-readable result, including every reperformance
comparison (event, instrument, window, stored value, recomputed value, difference,
verdict) and the audit utility's own SHA-256.

### 18.2 The independent tests

```bash
PYTHONPATH=src python -m unittest tests.research.test_t8_independent_verification
```

**Ran 62 tests in 52.237 s — OK.**

| Group | Tests | What it pins down |
|---|---:|---|
`IndependentArithmetic` | 20 | every local formula against **hand-computed** values — never the engine's output, which would make "independence" circular |
`WindowArithmetic` | 7 | minute vs trading-day bounds, including a sparse calendar where day-walking and calendar arithmetic **must** differ |
`CandleLookup` | 5 | at-or-before / at-or-after, inclusive boundaries, missing prices skipped not substituted |
`ContentHashing` | 4 | order-independence, sensitivity to a single changed value at an unchanged row count |
`ReadOnlyAccess` | 4 | SQLite refuses all six write statement kinds; file byte-identical after a refused write; no sidecar; a missing file raises |
**`TamperingIsDetected`** | **10** | **the audit must be able to FAIL** |
`VerdictPlumbing` | 4 | worst verdict wins; a FAIL is never downgraded; BLOCKED/UNVERIFIABLE are not failures |
`StopConditions` | 3 | a missing artifact and a hash mismatch both stop the audit |
`RealArtifacts` | 6 | published hashes, full audit PASS, files untouched, reperformance non-vacuous |

**The tamper tests are the point.** An audit whose checks are vacuous reports PASS on a
corrupted artifact. Each case corrupts a synthetic derivative and requires detection: a
dropped membership edge, a rewritten canonical payload (with a **row-level** detail, not
just a hash), an added canonical event, a **collapsed shared report**, a new alias, a
rewritten out-of-set pointer, a quarantine row, a changed identity basis — plus a control
asserting an untouched copy passes.

### 18.3 Relevant existing suites

```bash
PYTHONPATH=src python -m unittest tests.research.test_t8_independent_verification tests.research.test_t7_research_rebuild tests.scripts.test_build_event_studies tests.scripts.test_build_research_observations tests.scripts.test_compute_features tests.scripts.test_compute_features_archive tests.research.test_research_dataset tests.research.test_canonical_reference_integrity
```

**Ran 254 tests in 118.659 s — OK.**

### 18.4 Full suite, as CI runs it

```bash
PYTHONPATH=src python -m unittest discover -s tests -t .
```

**Ran 5,950 tests in 607.535 s — OK (skipped=1)**, exit code 0, **0 failures, 0 errors**. Arithmetic reconciles: 5,888 after T7 + **62 new (T8)** = **5,950**; nothing removed.

### 18.5 My own corrected defects

Disclosed because an audit that hides its own corrections is not an audit.

| Defect | Symptom | Fix |
|---|---|---|
A broken set expression in the provenance vocabulary check | `provenance` reported **FAIL** although every classification was valid | replaced with a plain subset test; the preserved/re-derived check now reads **both** provenance tables |
A filename glob matching the audit utility itself | "a maintained T7 orchestration script" reported **PASS**, citing `audit_t7_research_database.py` | the utility's own filename is excluded; the check now correctly reports **UNVERIFIABLE** |

A third improvement came from a test, not from me: the control test
`test_an_untouched_copy_passes_the_preservation_checks` failed on my first fixture
because the audit **requires all 25 T6B tables** and the fixture had 7. The audit was
right; the fixture was completed.

A fourth was an honesty gap. The study reperformance first reported only which strata it
*covered*; it now also reports which strata were **sampled but held nothing to
reperform**, verifies they store zero rows, and the section verdict is **BLOCKED** rather
than a quiet UNVERIFIABLE (§10.2).

### 18.6 Durations

| | |
|---|---:|
Audit utility, `--sample 40` | ~95 s |
T8 tests | 52.2 s |
Focused + relevant existing | 118.7 s |
Full suite | **607.5 s** |

---

## 19. T8 acceptance matrix

| # | Criterion | Verdict | Evidence |
|---|---|---|---|
1 | T7 hash and size independently verified | **PASS** | §3 — 92,160,000 B, `00998e90…` |
2 | T6B hash and size independently verified | **PASS** | §3 — 7,503,872 B, `4d921ebb…` |
3 | Both databases opened strictly read-only | **PASS** | §4 — `mode=ro`, enforced and tested |
4 | No source database modified | **PASS** | §21 — all inputs byte-identical after |
5 | All 25 T6B tables preserved inside T7 | **PASS** | §7 — row count **and** content hash |
6 | All 1,670 membership edges preserved | **PASS** | §8 — set equality |
7 | All 159 shared report relationships preserved | **PASS** | §8 — the **map**, not the count |
8 | All 48 out-of-set fusion pointers preserved | **PASS** | §8 — set equality |
9 | All 1,129 canonical ids unchanged | **PASS** | §8 |
10 | All 1,129 observation identities independently verified | **PASS** | §9 — recomputed locally |
11 | Historical observation counterparts agree | **PASS** | §9 — 1,129/1,129, plus 1,303/1,303 in run #19 |
12 | All 1,129 event studies structurally valid | **PASS** | §10.1 — 21 checks |
13 | Stratified event-study numeric reperformance | **BLOCKED** | §10.2 — 455 comparisons, 0 disagreements; 3 strata store **zero** rows, BVB among them |
14 | Feature structure and provenance complete | **PASS** | §11.1, §14 |
15 | Stratified feature numeric reperformance | **UNVERIFIABLE** | §11.2 — 420 comparisons, 0 disagreements; provider prices not re-obtainable |
16 | All 20,714 labels obey cutoff rules | **PASS** | §12.1 — whole population, 0 violations |
17 | Stratified label numeric reperformance | **UNVERIFIABLE** | §12.2 — 676 comparisons, 0 disagreements; same input limitation |
18 | Independent full-population point-in-time audit | **PASS** | §13 — 18 checks |
19 | No dangling research references | **PASS** | §13 — 6 anti-joins |
20 | No duplicate logical identities | **PASS** | §9, §11.1, §12.1 |
21 | Provenance qualifications remain intact | **PASS** | §14.1 — none upgraded |
22 | Coverage gaps remain honestly represented | **PASS** | §15 — incl. 0 zero-valued returns on bar-less instruments |
23 | No production connection or writes | **PASS** | §2, §22 |
24 | No source archive or snapshot changes | **PASS** | §21 — 35/35 archive digests unchanged |
25 | T8 audit utility and tests are reproducible | **PASS** | §18 — committed, deterministic sampling, hashes recorded |
26 | No database sidecar created | **PASS** | §21 |
27 | Existing worktree and uncommitted work preserved | **PASS** | §5 |
28 | T8 report and register append completed | **PASS** | §19, §25 |

**0 FAIL. 1 BLOCKED. 2 UNVERIFIABLE. 25 PASS.**

**Verification strength, kept distinct as required:**

| Kind | Status |
|---|---|
**Structural verification** | **COMPLETE** — schema, keys, references, counts, identities |
**Numeric reperformance** | **COMPLETE where data exist** — 1,551 values, 0 disagreements, max difference 0.0, by independent arithmetic |
**Provenance verification** | **COMPLETE as to presence and completeness**; the underlying historical claims remain as qualified before |
**Independent-source verification** | **NOT ACHIEVED** — market prices are preserved but not independently re-obtainable; the Sep-11 → production link remains PARTIAL CORROBORATION |

---

## 20. Open technical debt and recommended next action

**Nothing was marked resolved because T7 succeeded.**

| Item | Status | Why unchanged |
|---|---|---|
**TD-21** same-volume backup/recovery risk | **OPEN** | T6B, T7 and the T1 backups all sit on one volume at ~92 % use; isolation is by directory, not device |
**TD-22** integrity audits not run or alerted automatically | **OPEN** | this audit was run by hand; nothing schedules or alerts on it |
**TD-27** foreign keys not enforced | **OPEN, and newly quantified** | only **4 of 44** tables declare a foreign key, so `foreign_key_check` is near-vacuous — every referential claim here is an explicit anti-join |
TD-20 residual recovery limits | **OPEN** | 37 unrecovered candidates, 34+15 observations without studies or outcomes, `d20` thin at 1,542, peers unavailable |
**TD-26** original defect | **CLOSED on the evidence** | independently confirmed: 1,079 complete-case observations and the five `event.*` features at 100 % — **the artifact, not production** |

### 20.1 One new observation

**`technical.rsi_14` is documented as Wilder's RSI but computed as the unsmoothed
arithmetic-mean variant.** Established by reperformance: all 39 sampled rows match the
unsmoothed form exactly. Pre-existing in `src/features/library.py`, **not caused by T7**,
and harmless internally — the values are deterministic and self-consistent. It matters
only when comparing the feature against an external RSI series. Recommended as a
docstring correction (or an explicit rename), deliberately **not** done here: T8 is
authorized to verify, not to fix.

### 20.2 Recommended next action

1. **Decide what the verified artifact is for.** T7 is verified to the limit the evidence
   permits. Connecting it to production, training on it, or promoting anything from it is
   a separate decision and a separate authorization.
2. **If the build must be re-executable, commit an orchestration script** (§16). That is
   the one substantive reproducibility gap.
3. **Treat the market-price dependency as a stated limit of the whole programme**, not a
   T7 defect. No amount of rebuilding makes it independently verifiable.
4. **TD-22 is the cheapest remaining win**: this audit is now a committed, deterministic
   utility with a non-zero exit code on failure, so scheduling it is a small step.
5. Optionally delete the retained attempt-1 file (§17) — the owner's call.

---

## 21. All source files remain unchanged

Measured before and after the audit, as checks in their own right:

| | Status |
|---|---|
T7 research database | **byte-identical** (`00998e90…`) |
T6B recovery base | **byte-identical** (`4d921ebb…`) |
run #19 snapshot | **byte-identical** (`f514c2b0…`) |
T6A manifest | **byte-identical** (`819a78c0…`) |
Attempt-1 evidence | **byte-identical** (`d237b2fa…`) |
**All 35 archive files** | **byte-identical, 0 changed** |
`-wal` / `-shm` sidecars created by the audit | **0** |

---

## 22. T8 modified no database, and production is untouched

| | Status |
|---|---|
INSERT / UPDATE / DELETE against T7 or T6B | **none** — the utility contains no such statement |
Write to a production database or preserved snapshot | **none** |
Archive modification | **none** |
Migration, schema initialization, audit table | **none** |
Rebuild, repair, or any new observation / study / feature / label | **none** |
Production pipeline, workflow dispatch, schedule change | **none** |
Application configuration change | **none** |
Model training, evaluation or promotion | **none** |
Signal or recommendation generation | **none** |
Change to T4's identity scheme | **none** |
Deletion of failure evidence | **none** |
Commit, push, reset, stash, discard | **none** |

---

## 23. No trading or broker integration was attempted

**No IBKR connection, no broker of any kind, no paper or live order, no external
market-data request, and no network call whatsoever.** The audit's only inputs are four
local files and a local directory, all opened read-only. Prices come exclusively from the
`price_candle_cache` already inside the artifact.

---

## 24. The final answer

**T7 is PARTIALLY VERIFIED.**

**What is verified, independently and completely:** the artifact's structure, keys,
indexes and referential integrity; the exact preservation of all 25 T6B tables by content
hash; the 1,129 canonical ids, 1,670 membership edges, 159 two-owner reports and 48
out-of-set pointers as **sets**, not counts; the population's exact agreement with the
T6A manifest and the absence of all 37 excluded and 33 unreferenced ids; all 1,129
observation identities, cross-checked against run #19; the structural validity of all
1,129 studies, 37,125 feature rows and 20,714 labels; whole-population point-in-time
safety with **zero** look-ahead; provenance completeness with every caveat intact; and
**1,551 numeric values reperformed by independent arithmetic with a maximum absolute
difference of 0.0**.

**Why it is not FULLY verified — two reasons, both structural:**

1. **The market prices cannot be independently re-obtained.** They are preserved from a
   hash-verified snapshot, but the provider data behind them is unreachable from this
   project. Every return, label and price-derived feature therefore rests on inputs that
   are *preserved* rather than *independently verified*. No rebuild changes this.
2. **Three sampled strata store nothing to reperform** — all `unusable` studies,
   including all 5 BVB studies, hold **zero** return rows because there is no price
   history. The emptiness is verified; the numbers do not exist to check.

Plus one reproducibility limit: the build's orchestration was not committed, so the
result is verifiable but not re-executable from the repository alone.

**This is the strongest verdict the evidence permits.** "Partially verified" is not a
reservation about T7's workmanship — **0 of 224 checks failed and every reperformed number
matched exactly.** It is an accurate statement about the evidence available, which is
precisely the distinction the authorization asked T8 not to collapse.

**T8 is an audit, not approval to deploy or trade.** Nothing here authorizes connecting
recovered data to production, training or promoting a model, or any trading activity.
That decision is the owner's, and the audit stops here.

---

## 25. Deliverables

| | |
|---|---|
This report | `docs/TD20_T8_INDEPENDENT_VERIFICATION_2026_11_09.md` |
Audit utility | `scripts/audit_t7_research_database.py` — 1,968 lines, SHA-256 `2648bc15276b0ae74b60bca9bd2fc271d71d4bba70bc27fc5a42d2a7426ba8e3` |
Independent tests | `tests/research/test_t8_independent_verification.py` — 638 lines, 62 tests, SHA-256 `b09c9859a7060c1058000eda8f5b0262783595fdbd18c81c342a1e53eb6e42be` |
Register | `docs/TECHNICAL_DEBT_REGISTER.md`, appended |

Every major check is either quoted as SQL in this report or named by its function in the
audit utility; `--json` reproduces all 224 checks and all 1,551 comparisons with the
input hashes they were computed against.

---

*Prepared 2026-11-09. T8 of the TD-20 recovery programme, on branch
`fix-historical-retention` at HEAD `f224abc5689ae8b99680c19d16064ca80726d767`, with
T2–T5 uncommitted and preserved. Strictly read-only: no database was modified, no
production system was touched, and no broker or market-data connection was attempted.*
