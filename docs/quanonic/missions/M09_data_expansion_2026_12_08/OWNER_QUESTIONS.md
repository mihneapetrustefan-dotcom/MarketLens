# M09 — Owner questions

Questions the mission cannot settle under the binding decisions D1–D15. Each has a recommendation. Work that does
not depend on an answer continues.

| # | Question | Blocks | Recommendation |
|---|---|---|---|
| O-M09-1 | Universe classification mode | M10 use of the universe | `static-reference`, labelled |
| **O-M09-2** | **Workflow step order: the download runs before `pip install`** | **the merge** | **(a) move the install step before the download** |
| O-M09-3 | Key rotation | nothing in M09 | defer to a later mission |
| O-M09-4 | The old plaintext release assets | nothing in M09 | option B of `PROPOSAL_PLAINTEXT_ASSET_DELETION.md` |
| O-M09-5 | SEC backfill path for the full run | B3 (full-backfill plan) | decide after the Part B measurements |
| O-M09-6 | News `knowable_at` rule | nothing (already conservative) | keep `max(created_at, updated_at)` |
| O-M09-7 | Workflow comments that still describe `.db` assets | nothing | allow comment-only edits in a later change |
| O-M09-8 | The dashboard still reads the v1 `signal_evaluations` table | nothing in M09 | switch it to `signal_evaluations_v2` in a later change |
| O-M09-9 | `archive_articles.yml` still calls `reduce_database_size.py` with no archive directory | nothing | the same explicit skip as `daily.yml`, in a later change |
| O-M09-10 | The version-comparison report in the public run summary and artifact | nothing | apply `public-report-v1` to it in a later change |
| O-M09-11 | `--owner-detail` on the two report scripts (information) | nothing | keep |

## O-M09-1 — Universe classification mode (`universe-v1`)

**Context.** The security type, listing exchange and symbol intervals come from vendor and SEC reference files fetched
**today** (`fetched_at` = `knowable_at` = the fetch time). A strict point-in-time reading therefore knows nothing
about 2016–2025 reference data, and the universe would be empty for every past date.

`universe-v1` has two modes (`src/research_store/universe.py`, TESTED on synthetic cases):

- `static-reference` (the default): treat those attributes as time-invariant reference data. Prices, volumes and SEC
  filings stay strictly point-in-time.
- `strict`: only reference rows knowable at the cutoff.

**Risk of `static-reference`.** An attribute that changed over time is read with its current value: a reclassified
security type, an exchange move, or a symbol interval revised later. This is a named, bounded relaxation of point-in-time.
It is not a look-ahead on prices or events.

**Recommendation.** Use `static-reference` for research stage A. Label every universe row with its mode, which is
already stored as an input. Revisit when a point-in-time security master exists.

## O-M09-2 — BLOCKING FOR THE MERGE: the download step runs before `pip install`

**Finding (VERIFIED, static inventory of `.github/workflows/`, 2026-12-08).** In all 24 jobs that run
`scripts/db_publication.py download`, the download step runs **before** `pip install -r requirements.txt`, on a fresh
`actions/setup-python` interpreter. The publish steps (19) and the bootstrap step (1) run after the install.

**Consequence.** Decrypting a `db-publication-v2` asset needs the `cryptography` package:

1. The first run after the merge downloads the v1 pointer, which needs no package, and publishes v2.
2. **Every later download is refused:** `REFUSED (dependency_missing)`, exit 3, nothing used (TESTED,
   `TestDependencyOrder`).

The pipeline would stop from the second run after the merge. A8 makes this case fail closed with a clear reason
instead of a traceback. It cannot make it work: §2.6 allows only `env:` lines, install-line changes, the
`reduce_database_size` step and P15 steps, not a step reorder.

**Options.**

| Option | Change | Note |
|---|---|---|
| **(a)** | Move the existing "Install dependencies" step above the download step in the 24 jobs | a pure reorder: no trigger, schedule, concurrency, permission or pin changes; the install line itself is the P14 line |
| (b) | Add `pip install -c constraints.txt cryptography==51.0.1` to each download step's `run:` | two installs per job |
| (c) | Do not merge the encryption yet | the plaintext publication continues (contradicts D3) |

**Recommendation:** (a). If approved, it can be done in Part B (B5) before the PR, with a static test that the install
precedes every download.

## O-M09-3 — Key rotation

The code uses **one** key both to read the current asset and to write the next one. Replacing the key, for example
after a suspected leak, needs a read-old/write-new publish. That is not implemented. **Recommendation:** defer to a later
mission. Until then, `RUNBOOK_DB_ENCRYPTION_KEY.md` says that rotation is unsupported and that losing the key needs an
architect mission.

## O-M09-4 — The old plaintext release assets

Every database published before M09 remains downloadable in plaintext from the public release `db-latest`. See
`PROPOSAL_PLAINTEXT_ASSET_DELETION.md` (A8.10): options A, B and C, and a procedure. **Recommendation:** option B, which
deletes every plaintext asset after at least 3 consecutive successful v2 publishes. Nothing is executed in M09.

## O-M09-5 — SEC backfill path for the full run

A2.1 prescribes the quarterly `master.idx`, then **one header request per 8-K/8-K/A accession**, for the acceptance
datetime and the items. That is implemented (`sec_edgar.py`). The request count is 1 + accessions kept per quarter
(`sizing.py`).

Alternative: the per-CIK submissions JSON (`data.sec.gov/submissions/CIK##########.json`). It lists each filing's
form, accession, acceptance datetime and items: one request per CIK, plus its older pages. For a universe-filtered
backfill it may need far fewer requests. NOT VERIFIED: the counts. The Part B sample measures both.

**Recommendation:** keep the A2.1 path as the reference implementation. Decide in B3 from the Part B measurements. If
the submissions path is chosen, it becomes a new connector version beside the first.

## O-M09-6 — News `knowable_at` (information; a stricter rule than the brief)

A1.4 says "for news: `created_at`". The store uses **`max(created_at, updated_at)`**. The stored headline and summary
are the version as of `updated_at`, so dating an edited text at `created_at` would let a later edit appear earlier, a
look-ahead. For unedited items the two are equal. **Recommendation:** keep it. A revision-aware model, with each text
version knowable at its own time, would be a later version (`news-knowable-v2`).

## O-M09-7 — Workflow comments that still describe `.db` assets

The publish steps' comments say "uploads marketlens-<sha256>.db". From the first v2 publish the asset is `.db.enc`.
§2.6 allows no change outside the listed ones, so the comments were not edited (TD entry). **Recommendation:** allow
comment-only edits in a later change.

## O-M09-8 — The dashboard still reads the v1 `signal_evaluations` table

`signal-eval-v2` (A9.3, O-M08-14) writes `signal_outcomes_v2` and `signal_evaluations_v2` and leaves the v1 tables as
they are. `src/dashboard.py` (`_collect_signals`) still reads `signal_evaluations` (v1), with protection rule v2 in its
SQL. Nothing changes in M09: `evaluate_signals.yml` is never dispatched here, so the v2 tables stay empty until a run
fills them. **Recommendation:** once a v2 run exists, switch the dashboard to `signal_evaluations_v2` in a later
change, with an `EXPOSURE_MANIFEST.md` update.

## O-M09-9 — `archive_articles.yml` still calls `reduce_database_size.py` with no archive directory

A9.7 changed only `daily.yml` (§2.6 item 3). `archive_articles.yml` is dispatch-only (its schedule was removed earlier)
and keeps the same step. Without `--archive-dir` the M03 guard (QB-025) prunes nothing, so the step only runs VACUUM;
no row changes. **Recommendation:** the same explicit skip in a later change, or leave it.

## O-M09-10 — The version-comparison report in the public run summary and artifact

`version_comparison.yml` appends `version_comparison_*.md` to the public run summary and uploads the folder as an
artifact. The report holds counts and agreement rates. For a section that fails, it also holds up to 300 characters of
the database error text. The A9.5 scope names the data-health and model-monitoring reports only, so this one was not
changed (NOT VERIFIED whether a real run ever produced such a section). **Recommendation:** apply `public-report-v1` to
it in a later change. No workflow change is needed.

## O-M09-11 — `--owner-detail` on the two report scripts (information)

A9.5 makes the files that `pipeline.yml` uploads counts-only by default (`data-health-public-v1`,
`model-monitoring-public-v1`). To keep the full diagnostic report available, both scripts accept `--owner-detail`. That
writes the full report, as before M09. It is refused on a GitHub runner (`GITHUB_ACTIONS=true`) before the database is
opened, and no workflow passes it (tested). **Recommendation:** keep it. The alternative is to remove the full report
entirely.
