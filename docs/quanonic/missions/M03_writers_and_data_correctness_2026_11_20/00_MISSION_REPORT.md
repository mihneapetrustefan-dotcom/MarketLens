# Mission M03 — Regression baseline, append-only writers (WP-2), data and price-input correctness (WP-3), data-health report

> Everything below is **implemented locally**. It is preserved only by the local commit in
> [`COMMIT_RECORD.md`](COMMIT_RECORD.md) (never pushed) and is **not deployed**: no workflow selects a new version,
> nothing ran on GitHub. Evidence tags: TESTED = hermetic unittest in a disposable copy on this laptop; VERIFIED =
> checked statically here; NOT VERIFIED = not checked; OWNER DECISION = left to the owner.

## 1. Status

**COMPLETE WITH GAPS.** All five phases ran in order. 44 backlog items were addressed: WP-2 **14 CLOSED / 7 PARTIAL**,
WP-3 **18 CLOSED / 5 PARTIAL**, none DEFERRED whole; QB-254 verified. Every PARTIAL names its deferred part and
why ([`CLOSURE_MATRIX.md`](CLOSURE_MATRIX.md)).

## 2. Integrity and snapshots

Pre-flight equalled M02's post-flight (HEAD `f224abc`, branch `fix-historical-retention`, 6 branches, stash 0,
staged 0, 303 status entries, 366 hashed files). Snapshot `..\_snapshots\pre_M03_2026_11_20\` (366 files,
`MANIFEST.sha256` verified 366/366, `tracked_changes.patch` of 160 tracked files); `pre_M02_2026_11_18` untouched and
re-verified. Protected metadata (size, mtime via `Get-Item`, content never read) unchanged throughout: VERIFIED in
pre-flight and post-flight ([`CHECKPOINT.md`](CHECKPOINT.md), [`COMMIT_RECORD.md`](COMMIT_RECORD.md)).

**Boundary note (disclosed).** `docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md` names `docs/QUANT_MODELS_V4_*` as
where the protected V4 result is documented. M02's post-flight and this mission's pre-flight baseline treated the
three files (`.md`, `_results.json`, `_FEATURE_ELIGIBILITY_MANIFEST.json`) as ordinary untracked docs: they were
hashed and copied into the `pre_M02`/`pre_M03` snapshots. M03 then took the conservative reading: the three files
were not scanned, not staged and not listed in `postflight_hashes.txt`. One exception: the post-flight byte-identity
check (10.4) hashed every baseline file, so it read these three again to compute their SHA-256 (all three unchanged).

## 3. Regression baseline (Phase 0)

234 test modules, minus the 20 protected-touching ones (17 with the M02 opt-in guard + 3 T7/T8) = **214** run, in
one process per package, in disposable copies ([`REGRESSION_REPORT.md`](REGRESSION_REPORT.md) §1–3). Run 1:
5,928 tests, 7 failures, 36 errors, 1 skip. Triage: **5 M02 regressions (a)**, fixed — `gateway.py` (a transport
error during paper verification now refuses with that error's code), `td29_td30_verifier.py` (ledger guard parity,
hermetic refusal), the workflow-text test's folded scalars, a `tests.yml` comment, the mock transport's realized
P&L; **5 intended contract changes (b)**, tests updated to the safe M02 contract; **29 environmental (c)** ids (no
`.git`, `config/`, `deploy/`, `docs/` in the copy; one Windows launcher timing case), recorded. New
`tests/safety/test_m03_regression_fixes.py`. Re-runs 2–4: no (a) left.

## 4. A3 — `data/archives` on CI

Tracked: 35 files, 24,532,677 B (names and sizes only), at HEAD and on the local `origin/main`; CI uses a full
`actions/checkout@v4`, so `compute_features.py --archive-dir data/archives` finds the directory. **Not blocking.**
Residual: the stage refuses if a future change untracks it.

## 5. WP-2 and WP-3 closure

Counts above. Non-closed items and the reason:

| Item | Deferred part |
|---|---|
| QB-030 | D6 report versions / QB-043 changed-content handling (OG-4) |
| QB-045, QB-046 | review/resolution state does not follow a canonical identity transition (`report_set` scheme) or the pre-existing retention cascade (D3 / OG-4; O-M03-12/13) |
| QB-120 | the scheduled run still uses attribution v1 (owner / M04) |
| QB-189 | other workflow scripts still connect directly after the M02 path check; `transaction()` unused (M04) |
| QB-193 | the UNIQUE-index migration was not applied to any real database (O-M03-4) |
| QB-196 | `risk_decisions` / `risk_violations` / `order_intents` keep `INSERT OR REPLACE` with revisions; `trade_outcomes`, `fusion_decisions` unchanged (O-M03-2) |
| QB-026 | AV/Finnhub assumptions with a citation need provider documentation (no network) |
| QB-033 | title-position roles not wired into extraction/fusion (OG-1) |
| QB-037 | legacy links stay without provenance (never invented); readers not switched |
| QB-038 | entity-specific context terms and name-independent ids change canonical identities (D3) |
| QB-039 | the tier-table version per report enters the report content hash (D3/D6, OG-4) |

## 6. Default vs versioned

[`VERSIONING_DECISIONS.md`](VERSIONING_DECISIONS.md). **Default now** (prevents loss or misrecording, records more):
history-preserving writes and revision logs, deterministic contradiction ids and tie-breaks, append-only audit and
governance, fills that never delete, URL-less refusals, provider/publisher/channel, link first-seen provenance,
per-source fetch outcomes, failed fetches never coverage, partial bars not stored, vintage checks on every overlapping
fetch, minute refusal under an open vintage, the SPY benchmark fix, archive-before-prune, the verifier calendar.
**New opt-in versions** (v1 unchanged, coexisting in separate tables or version-keyed rows): `corroboration-v2`,
`denial-markers-v2`, `attribution-v2`, `memory-v2`, `cluster-v1`, `url-normalization-v2`, `taxonomy-v2`,
`resolver-context-v2`, `roles-title-position-v1`, `entity-links-v2`, `source-tiers-v2` (v1 table frozen),
`valuation-v2` (fingerprint only when not v1), `research-sources-v1`, `feature-inputs-v2`.

## 7. The data-health report

`scripts/data_health_report.py --db <copy> --out <dir>` → `data_health_<UTC>.json` / `.md`. Opened through the M02
guard read-only (`mode=ro`) plus `PRAGMA query_only`; missing tables and columns are reported "absent", never created;
exit 0 (1 only if a section cannot be computed, 2 on refusal). Covers QB-188 orphans (17 relations), price gaps,
studied instruments without bars, open vintages (SPY flagged), failed/forbidden fetches, NULL
`events.ingestion_time`, duplicate contradiction groups, review cases, the PENDING backlog by method, UNKNOWN
attributions on non-settled outcomes, mock execution rows, unique-index readiness, articles per source and URL-less
refusals. Tests (`tests/safety/test_data_health_report.py`, 11, TESTED): one orphan per relation reported and a clean
DB zero; known answers per section; a mostly-absent DB; **the database file byte-identical** and no side file; no
schema object created; the guard refusals. Documented in `OPERATIONS_AND_RUNBOOKS.md` R13. Not wired into any
workflow (M04).

## 8. Final regression, static checks, independent review

**Final regression** ([`REGRESSION_REPORT.md`](REGRESSION_REPORT.md) §4): 219 modules (214 + the 5 M03 modules).
Run 1: 6,045 tests — one real M03 regression found and fixed (the incremental price plan's overlap could miss every
stored bar, so a split restatement stored new-basis bars: `plan_daily_fetch` now anchors at the last stored
session), three (b) contract updates, one M03 test-parser bug. Run 2: 6,048 tests, only the 29 (c) ids. After the
review fixes, run 3: 6,065 tests — the 29 (c) ids plus two run-ledger tests whose fixture had no archive
directory (a (b) consequence of the QB-042 review fix; fixture updated, re-run 13: 226 tests OK). No production
code changed after run 3. **No (a) regression remains.**

**Static checks** ([`STATIC_CHECKS.md`](STATIC_CHECKS.md)): ALL PASS — every modified file and workflow parses; no
control bytes; M02 checks C–I re-run; writer inventory 344 → 365 sites, `INSERT OR REPLACE` 143 → 132, three new
destructive-looking history sites each preceded by a revision or limited to additive markers; every new table behind
its owner's write path; no `DROP`/rename added; one-writer-per-table test (with declared dynamic writers); no
secret or account identifier outside the documented synthetic placeholders.

**Independent review** (one read-only subagent, Section 3 verbatim, 17 findings; each re-verified by reading the code):

| # | Finding | Disposition |
|---|---|---|
| 1 | QB-025: implicit archive dir beside the DB; `reduce_db_size.yml` publishes without committing it; dir unguarded | **fixed**: explicit `--archive-dir` only, protected refused; workflow wiring O-M03-5 / M04 |
| 2 | contradiction/review state lost across canonical identity transitions and the retention cascade | **confirmed, not fixed** (identity scheme D3 / OG-4; cascade pre-existing): QB-045/046 → PARTIAL, O-M03-12/13 |
| 3 | a fetch overlapping no stored bar compares nothing (mixed basis) | **fixed**: range widened to reach a stored session |
| 4 | partial extended-hours volume stored as final; unresolved bars kept | **fixed** (volume); unresolved bars kept by design — readers never treat them as known, dropping them would change which venues are cached |
| 5 | backtest risk/sizing priced with v1 under valuation-v2 | **fixed** (`PortfolioService(valuation_version=…)`, risk history filtered); `RunIdentity` via the fingerprint |
| 6 | outcome subjects narrowed by default (population change) | **fixed**: only through explicit supersession after the migration; pending ones still measured |
| 7 | attribution write rule changed for v1 too | **classification corrected**: a default fix against two primaries, history logged; v1 diagnoses unchanged |
| 8 | fills: zero commission overwrite, catch-all integrity error, legacy-id duplicates | **fixed** (all three) |
| 9 | QB-189 overstated | **accepted**: PARTIAL |
| 10 | QB-050 test vacuous | **fixed**: a decisive blocking-index test |
| 11 | retention ignored `--archive-dir`; missing archive = "nothing archived" | **fixed**; an existing empty directory stays valid evidence (original design) |
| 12 | cluster-v1 cleared same-source duplicates | **fixed** |
| 13 | PIT baseline: endless identical revisions; inconsistent merged row | **fixed**: final row kept whole, each divergence logged once |
| 14 | owner scan blind to f-string tables; lenient owner test | **fixed**: strict test + `DYNAMIC_WRITERS` |
| 15 | raw archives would break the T7 rebuild's manifest count | **fixed**: refused in the article archive directory |
| 16 | `fusion_decisions` REPLACE; risk revision compared counts only; same-microsecond audit rows | risk **fixed**; `fusion_decisions` is an earlier mission's D8 recipe (listed); identical audit ids in one microsecond are the same row (unchanged) |
| 17 | non-UTC cutoff; data-health `subject_kind`; retrying 401/403; `transaction()` commits an open transaction | first three **fixed**; `transaction()` behaviour is documented and unused (unchanged) |

The reviewer found **no weakened M02 guard** and no v1 fingerprint/identity change.

## 9. Commit record

All conditions of 10.1–10.4 held, so the mission made **one local commit** on the new branch
`quanonic-local-m01-m03` (parent `f224abc`): 420 explicitly listed files; excluded the 2 `docs/recovery/` files and
the 3 `docs/QUANT_MODELS_V4_*` files (plus everything ignored: `data/`, `research/`, `.venv/`, databases); secret and
account-identifier scans clean apart from the documented synthetic placeholders. Never pushed; no upstream set. The
commit id, the line-ending inspection of the staged diff and the post-commit checks are in
[`COMMIT_RECORD.md`](COMMIT_RECORD.md) §5–§7 (written after the commit, so this report cannot quote the id).

## 10. Operator-visible changes, new tables, owner questions

Without any flag: URL-less articles refused and recorded; news fetches retried (a down source is slower) and every
source's outcome recorded; failed price fetches no longer marked covered (retried, listed); bars not final are not
cached; fusion re-runs no longer duplicate contradictions or reopen resolved cases; revision tables appear; retention
suspends "article gone" deletions while the archive is unreadable or missing; `reduce_database_size.py` prunes raw
payloads only with an explicit `--archive-dir` (the current workflows pass none). New tables and owners:
`DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md` §8. Owner questions O-M03-1 … O-M03-14 and every named constant:
[`OWNER_DECISIONS_TOUCHED.md`](OWNER_DECISIONS_TOUCHED.md).

## 11. Limitations

* Only hermetic copies were tested: nothing ran against a real or protected database, IBKR, a gateway or the
  network; no workflow ran. The 20 protected-touching modules were not run (owner-run only).
* The copy excludes `.git`, `config/`, `deploy/`, `docs/`: 29 test ids cannot run there (static substitutes noted).
* The opt-in versions are tested on synthetic fixtures only; their research value is NOT VERIFIED.
* The IBKR realized-P&L commission convention is NOT VERIFIED (O-M03-1).
* Dynamic-table writes are declared, not table-checked; redirect URLs cannot be canonicalised offline.
* The independent review read code only; its scenarios were re-verified by reading, and the fixes by the tests named.
