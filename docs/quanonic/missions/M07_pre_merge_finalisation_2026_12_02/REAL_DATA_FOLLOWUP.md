# M07 — Real data: the current published database (G)

Counts only. Full outputs stay outside the repository in `_m07_realdata\20261202T125410Z\reports\G\`. Every
comparison applies protection rule v2 (`protected-content-exclusion-v2`) in the SQL of the reports themselves.

## 1. The copy (VERIFIED)

| Item | Value |
|---|---|
| Source | the asset the deployed workflows use: release `db-latest`, `marketlens.db`, one HTTPS GET (`curl.exe -sS -L --fail --proto =https`, no token), 2026-12-02T12:54:24Z → 12:54:49Z, HTTP 200 |
| Header requests (before / after) | identical: `ETag "0x8DF5069229171F3"`, `Last-Modified Wed, 02 Dec 2026 11:40:59 GMT`, `Content-Length 319688704` |
| Size / SHA-256 | 319,688,704 B / `3536544d2c906d2889996682a79bdff179738a6c0659eb3256e17e14cb755af5`; SQLite header OK |
| vs M06 | **changed**: M06 saw `483b63d7…3c6e`, 319,500,288 B, Last-Modified 2026-12-01 09:58:42 GMT. The new upload's time equals the time of `main`'s latest bot commit (`cc5bbcf`, "Actualizare automata 2026-12-02 11:40 UTC") |
| Pristine copy | `pristine\published_copy.db`, read-only attribute; guard `protected_category()` (from the commit-A code copy, path string only) → `None` (control: `data/marketlens.db` → `canonical_db`) |
| Code | `code_A` = `git archive 03ccc38` (merge commit A), no overlay |
| Runs | `data_health_report.py`, `diagnose_missing_canonical_refs.py`, `model_monitoring_report.py`, each `--db <pristine> --out <reports>`, network black-holed (§3.7); all exit 0; the pristine copy's SHA-256 and mtime unchanged after each |
| Cleanup | the pristine copy and every other database copy deleted at the end of Phase 3 |

## 2. What changed in production since M06

Compared leaf by leaf with M06's G2 outputs (same report versions; timestamps ignored):

| Report | Differing leaves | What differs |
|---|---|---|
| `missing-canonical-refs-v1` | **0** | identical: 1,173 distinct missing ids over all relations, the same (b)/(d) split as M06 (`REAL_DATA_FOLLOWUP.md` of M06 §3); 0 rows excluded by the protection rule |
| `model-monitoring-v2` | **0** | identical: 5 monitored models, every one `ridge_abnormal_return:v1`, status `evaluated` (several trained models share one qualified id — the situation 4B ends for new models) |
| `data-health-v3` | 30 | **articles only**: canonical articles 67,967 → **68,139** (+172), legacy articles 10,730 → **10,694** (−36; the legacy table is the rolling live window); the per-source rows shift accordingly. Every other section identical: events 226 (all with NULL `ingestion_time`, TD-36), 26 open review cases, 0 pending outcomes, 352 instruments with daily bars and 0 price gaps, 10,018 `unknown` attributions (0 on non-settled outcomes), unique-index readiness `ready` / `ready` with 0 duplicate groups |

**Reading (REPORTED, from the counts and the commit history):** between M06's download and this one, production ran
`daily.yml` (news collection, archive, dashboard, upload) but **not** `pipeline.yml` (stages): no event, signal,
prediction, model or outcome count moved. The last `pipeline.yml` commit on `main` is 2026-11-29 (Sunday); the
Wednesday 2026-12-02 run had not committed by the fetch time (`MAIN_INTEGRATION_ANALYSIS.md` §2.2).

## 3. What this does NOT show

* Anything about stages 4–16 on this copy (G runs read-only reports only).
* Whether production's next `pipeline.yml` run changes these counts.
* Any predictive or trading value.
