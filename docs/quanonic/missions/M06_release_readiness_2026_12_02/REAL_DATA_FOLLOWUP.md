# M06 — Real-data follow-up (G): missing references (D) and protection rule v2

Counts only. No id, article text, title, URL, individual price or personal data is reproduced here; the full outputs
(with at most 10 ids per category) stay outside the repository in `_m06_realdata\20261201T231844Z\reports\G\`.
Nothing here is evidence of trading performance.

## 1. The copy (VERIFIED, 2026-12-01/02)

| Field | Value |
|---|---|
| Asset | `db-latest/marketlens.db` (the asset the deployed workflows use; the ledger is not bootstrapped) |
| Mechanism | `curl.exe -sS -L --fail --proto =https` HTTPS GET, no token; header requests before and after (O-M05-12a); the redirect target was never printed |
| Time (UTC) | 2026-12-01T23:23:46Z → 23:24:08Z |
| Server metadata | `ETag "0x8DF4F91AE56E3A4"`, `Last-Modified Tue, 01 Dec 2026 09:58:42 GMT`, `Content-Length 319500288` — identical before and after, and identical to M05's download |
| HTTP status / bytes | 200 / 319,500,288 |
| Header | `SQLite format 3\0` (first 16 bytes) |
| **SHA-256** | `483b63d79fc8d79f627925e22679f95ad665179772b5ae14768c3f0c14c83c6e` (= M05: the published database has not changed since 2026-12-01 09:58 UTC) |
| Pristine copy | `_m06_realdata\20261201T231844Z\pristine\published_copy.db`, read-only attribute; every run below re-hashed it afterwards (unchanged) |
| Guard proof | `src.safety.protected_paths.protected_category(<that path>)` → `None`, run from the code copy against the path string only; no `--allow-protected-db` was ever passed |
| Deleted | 2026-12-01 after G–I, with every other copy (`CHECKPOINT.md`) |
| Repeated (G2) | after the review fixes changed rule v2 and the D script: HTTPS GET 2026-12-02T10:24:53Z → 10:25:15Z, same ETag and Last-Modified, **same SHA-256**; the same five entry points from a rebuilt code copy; outputs identical to G apart from the renamed D field (0 in both); copy deleted |
| Observation | the asset's `Last-Modified` stayed 2026-12-01 09:58:42 GMT for 24 h although `daily.yml` is scheduled 3×/day (cause NOT VERIFIED; GitHub was not queried) |

## 2. Code that ran

`code_new` = `git archive d15421e` (allowed paths) + the 22 M06 files of the working tree overlaid, hashes in
`_m06_realdata\…\code_new.overlay.json`. Entry points (vetted): `scripts/diagnose_missing_canonical_refs.py`,
`data_health_report.py`, `version_comparison_report.py`, `model_monitoring_report.py`,
`audit_duplicate_comparisons.py`, each `--db <pristine> --out <dir>`, cwd = the code copy, network black-holed. All
exit 0 in 0.5–1.6 s.

## 3. D — missing canonical-event references (`missing-canonical-refs-v1`, rule v2)

Known id sets on the copy: `canonical_event_aliases` 0 old ids, `canonical_event_identity` 0 ids (the tables are
absent or empty on the published database), `fusion_decisions` 1,338 distinct canonical ids, `events` 226 report ids.

| Relation | Referencing rows | Dangling rows = distinct missing ids | (b) canonical id still named by a fusion decision | (d) canonical scheme, no trace | (a) legacy `evt-` id | (c) alias / identity | Excluded by the protection rule (counted only) |
|---|---|---|---|---|---|---|---|
| observation → canonical event | 1,358 | 1,173 | **1,153** | 20 | 0 | 0 | 0 |
| event study → canonical event | 1,358 | 1,173 | **1,153** | 20 | 0 | 0 | 0 |
| signal → canonical event | 592 | 428 | **418** | 10 | 0 | 0 | 0 |

* The observation and event-study sets are the same 1,173 ids; the signals' 428 are a subset of them
  (`shared_missing_ids`: 1,173 / 428 / 428). No NULL reference.
* Created-at ranges (referencing rows): observations 2026-11-29 09:52 for both categories (the rebuilt research
  snapshot kept by O-M05-6);
  event studies (b) 2026-09-04 → 2026-10-31, (d) 2026-08-28 → 2026-11-25; signals (b) 2026-08-29 → 2026-11-01,
  (d) 2026-09-09 → 2026-11-25.
* **Reading (REPORTED, from schema and code, not from rows):** `scripts/fuse_events.py` `canonical_id_for` derives a
  canonical id from the SET of reports it fuses and `persist()` prunes canonical rows absent from the current run;
  `fusion_decisions` rows are keyed by report and rewritten only for reports in the run. A canonical id that a decision
  still names but `canonical_events` lacks is therefore an id from an earlier fusion run whose group changed or whose
  reports left the run (retention). That accounts for 98.3 % of the missing ids. The 20 untraced ids are of the same
  scheme with no decision left. Nothing is repaired (OG-4); the new code writes `canonical_event_identity` (110 rows in
  the H rehearsal), so future regroupings become traceable as (c).
* Answers M05 F-R1 / O-M05-1 (b): the orphans are a canonical-identity history effect, not legacy ids.
* "Protected window": the script counts the referencing rows that protection rule v2 excludes (0 here). Whether a
  referencing row falls inside a protected TIME window of the protected experiment (`autoresearch_protected_windows`)
  is not counted: that table is protected and is never read — **DEFERRED** (a boundary of §3.1).

## 4. The four reports under protection rule v2 vs M05 (rule v1), same database

| Report | Version | Differing leaves vs M05 (`_rerun`, rule v1) |
|---|---|---|
| data health | `data-health-v2` → `data-health-v3` | **0** |
| version comparison | `version-comparison-v2` → `version-comparison-v3` | **0** |
| model monitoring | `model-monitoring-v1` → `model-monitoring-v2` | **0** |
| duplicate comparisons | (no version) → `duplicate-comparisons-v2` | **0** |

Every JSON leaf (numbers, strings, list lengths) is identical except `generated_at`, the version and the rule label.
**On the published database, rule v2 excludes nothing that v1 did not already exclude from these reports** — no
anchor-v2 label row, no experiment whose definition JSON names protected content, and no `anchor-v2` label version
reaches a counted section. v2's effect is TESTED on synthetic fixtures (`test_m06_protection_v2.py`).
The unique-index readiness section still shows both indexes ready (0/0); `events.ingestion_time` is still NULL on all
226 events (M05 F-R2).

## 5. Evidence classes

VERIFIED: the download, the SHA-256, the pristine copy unchanged after every run, the exit codes and the counts above
(read from the reports' own JSON). REPORTED: the reading in §3 (code and schema). NOT VERIFIED: anything about the
copies the workflows will download after the release.
