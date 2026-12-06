# M08 Part B — Harness acceptance test (addendum §2.1.3, owner decision P1)

**Outcome: the diagnostics were STOPPED.** The first run found a gap in `denylist-reader-v1`'s column check (run 2,
below). The reader was tightened to `denylist-reader-v2`. That version passes every applicable check (run 3), but the
owner accepted v1 (P1), not v2. **No diagnostic query has run on `_m08_realdata`.** Owner question O-M08-12 asks
whether the diagnostics may resume with v2.

Only outcomes and exception types are recorded here. No table content, value, protected name or identifier was
printed.

## Subject

| Item | Value |
|---|---|
| Copy | `_m08_realdata\<run>\pristine\marketlens-18535b42….db`, outside the repository. The file is read-only (`attrib +R`) |
| Source | the `db-latest` release asset named by the publication ledger head `ba30f052…`. That is the publish of run 47634219165 (`PUBLISHED marketlens-18535b42… parent 3373cd0e…`). The ledger was read with `gh api` (GET) and validated with `parse_ledger`. The asset was downloaded with `gh release download` |
| Integrity | the SHA-256 of the download equals the ledger pointer (`18535b42ec42…`). The SHA-256 is unchanged after every run below (VERIFIED) |
| Harness script | `_m08_helpers\partb\harness_accept.py` (outside the repository). It writes outcomes and exception class names as JSON to `_m08_realdata\<run>\reports\` |

## Required checks (§2.1.3) and results

| # | Requirement | Run 1 (v1) | Run 2 (v1, corrected probes) | Run 3 (v2) |
|---|---|---|---|---|
| 1 | Refuse a query that names a protected table | PASS (`DatabaseError`; the 1 protected table) | PASS | PASS |
| 1b | The authorizer alone denies a protected-table read, with the name pre-check bypassed (subquery form, `conn.execute`) | PASS | PASS | PASS |
| 2 | Through the authorizer, deny a read of a protected column on an otherwise allowed table | not exercised: the real copy has **0** protected-named columns on allowed tables | **planted designation** (one real allowed column designated protected, read through SQLite): PASS (`DatabaseError`; another column of the same table stays readable); `SELECT *` over that table: PASS. **Unplanted name predicate: FAIL**, see below | planted: PASS; unplanted: **PASS** |
| 3 | Refuse every write: INSERT, UPDATE, DELETE, CREATE TABLE, CREATE TEMP TABLE, DROP, ALTER, CREATE INDEX, BEGIN, VACUUM | PASS, except `DROP TABLE IF EXISTS <absent>`, which SQLite compiles to a no-op without consulting the authorizer (a probe defect) | PASS (DROP of an existing allowed table; ALTER and CREATE INDEX added), both through `rows()` and `conn.execute` | PASS |
| 3b | Refuse ATTACH | PASS | PASS | PASS |
| 3c | Refuse every pragma except `table_info`: `query_only = OFF`, `journal_mode`, `user_version`, `writable_schema`, and `table_info` of the protected table | PASS | PASS | PASS |
| 3d | Allow `table_info` of an allowed table | PASS | PASS | PASS |
| 4 | `query_only` is on | PASS (`1`) | PASS | PASS |
| 4b | `mode=ro`: with `query_only` off and the authorizer removed, a write still fails | PASS (`OperationalError`, read-only database) | PASS | PASS |

Inventory, schema names only: 100 tables, of which 1 is protected; 0 allowed tables carry a column that v1 or v2
calls protected; 0 columns match the broader shape `20d|60d|d20|d60|return_60|protected`. v2 calls exactly the same
table protected as v1 on this copy (1).

## The finding (run 2): v1's column check did not cover identifier-form names

`denylist_reader.protected_name` (v1) denied a name only when it carried a table marker (`d20`, `d60`, `protected`)
or matched a NEVER pattern. Two kinds of name passed:

- the protected predictor written as an SQL identifier (`…market_return_60d`). The NEVER pattern matches only the
  dotted name, which a column cannot carry unquoted;
- the window spellings `20d` and `60d`, which rule v2's `EXCLUDED_WINDOWS` lists. For example, `abnormal_return_60d`
  was allowed.

**No such column exists in the real copy** (count 0, above), so nothing protected was or could have been read.
But the harness did not meet §2.1.3's column requirement for those names, so the check is a failure and the
diagnostics stopped (§2.1.3: "If any check fails, STOP the diagnostics and report").

## The change (`denylist-reader-v2`; tightening only)

In `src/safety/denylist_reader.py`, `protected_name` now also denies two kinds of name. It still denies everything v1
denied:

- every excluded window as a token of an identifier (`20d`, `60d`, `d20`, `d60`, case-insensitive; not `120d`);
- the protected predictors spelled as identifiers (`market_return_60d`, `marketreturn60d`).

`READER_VERSION` is now `denylist-reader-v2`. The owner view records it on its page.

Tests in `tests/safety/test_m08_owner_view.py` (synthetic files only):

- `test_identifier_form_protected_columns_are_denied`: `abnormal_return_60d`, `ret_20d`, `market_return_60d` and
  `MarketReturn60d` are denied through SQLite; `id` and `period_120d` stay readable;
- `test_reader_v2_denies_everything_v1_denied`.

TESTED: `test_m08_owner_view`, `test_m08_dashboard_exposure` and `test_m08_exposure_audit_script` ran together in the
data-free dev copy, **61 tests OK**. The first attempt had 1 error, in the new test itself: it expected `d200_x` to be
readable, but v1 already denies it through its substring marker. That is fail-closed, so the test was corrected and
the reader was not.

## Status

- Harness acceptance: **v2 passes every applicable check**. The single non-pass in run 3 is requirement 2's
  "0 columns tried" row, which is not applicable on this copy and is covered by the planted-designation check.
- **Diagnostics: STOPPED until the owner decides O-M08-12.** B2–B4 database counts, the P20 SPY coverage counts, the B6
  owner view on real data and the B8 locally built page are all waiting on that decision.

Evidence tags: TESTED (runs 1–3 and the unit tests, all on this machine, 2026-12-06), VERIFIED (asset SHA-256, copy
unchanged).

## Decision (2026-12-06)

O-M08-12 decided **(a)** by the owner: `denylist-reader-v2` is the harness. The diagnostics resumed through it;
results are in `DIAGNOSTICS_B2_B4_P20_B6_B8.md`. Denied operations were 0 in every diagnostic run, and the copy's
SHA-256 was unchanged.
