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

---

# Part B (2026-12-09)

## Decisions recorded at gate G1 (OWNER DECISION, owner addendum)

| # | Decision | Part B status |
|---|---|---|
| O-M09-1 | `static-reference`. Every membership row records its mode, and the bounded relaxation is documented in `RESEARCH_STORE_DESIGN.md` | done (B2; design document) |
| O-M09-2 | (a) APPROVED: the install step moves above the download step in all 24 jobs (a pure reorder), with a static test | done (B3a, TESTED) |
| O-M09-3 | rotation DEFERRED | nothing done |
| O-M09-4 | option B, later and owner-run; an owner step in the PR checklist | nothing executed |
| O-M09-5 | measure both SEC paths; `sec-submissions-v1` only if ≥ 5× fewer requests | measured 4.85×: A2.1 kept (`evidence/B1_LIVE_SAMPLE.md`); see O-M09-12 |
| O-M09-6 | keep `max(created_at, updated_at)` | unchanged |
| O-M09-7 | APPROVED: comment-only edits so workflow comments describe `.db.enc` | done (B3a). One comment inside the `concurrency:` block of `daily.yml` was left unchanged, because the frozen trigger and concurrency fingerprint covers that block (§2.6: no concurrency change) |
| O-M09-8 | dashboard switch later; nothing in M09 | nothing done |
| O-M09-9 | APPROVED: the explicit, logged skip in `archive_articles.yml` | done (B3a, TESTED) |
| O-M09-10 | APPROVED: `public-report-v1` for the version-comparison report, no workflow change | done (B3a, TESTED) |
| O-M09-11 | keep `--owner-detail` | unchanged; O-M09-10 gives the version-comparison report the same flag, refused on a runner |

## New questions

| # | Question | Blocks | Recommendation |
|---|---|---|---|
| O-M09-12 | SEC path for the full history: A2.1 (kept by the O-M09-5 rule) or submissions | nothing (A2.1 runs as planned) | keep A2.1 for the 2016 backfill; consider submissions for incremental updates in M10 |
| O-M09-13 | Survivorship in the security master (`static-reference`) | M10 use of the universe | label `universe-v1` survivorship-biased; build a point-in-time listing history from SEC data in M10 |
| O-M09-14 | News history starts 2026-04-29 (D7 not achievable from this source) | nothing in M09 | accept; use SEC acceptance as the event clock for 2016–2026 |
| O-M09-15 | Reused tickers: bars without `asof` splice two companies | M10 bar-based features | per-security `asof` requests in M10 |
| O-M09-16 | Corporate actions: spin-offs and mergers are not requested | M10 adjusted returns | add the types in a new connector version in M10 |
| O-M09-17 | Universe membership storage: every evaluated security, every session | nothing (no runbook step builds it) | store members plus per-reason counts per session |
| O-M09-18 | The `sec-current-ticker-v1` CIK link (added in Part B, after G1) and what SEC confirmation proves | M10 use of the universe | accept the link as a bounded relaxation; count members admitted through SEC confirmation in the quality report |

## O-M09-12 — SEC path for the full history

**Measured** (`evidence/B1_LIVE_SAMPLE.md`). On the sample's 32 CIKs and three quarters, path B (submissions JSON)
needed 52 requests and A2.1 needed 252: 4.85×, below the 5× threshold. So A2.1 stays the default and
`sec-submissions-v1` was not implemented. Both paths agree on all 249 accessions, forms, items and acceptance
datetimes. Without the two controls that file no 8-K the ratio is 5.04×.

**Over the full history the ratio is far larger.** For the same 32 CIKs over all 44 quarters, path B needs 106
requests. A2.1 needs about 44 index files plus about 3,650 headers (the sample's 83 accessions a quarter × 44).

**Why A2.1 still fits the 2016 backfill.** Path B needs a list of CIKs first. The only lists available today are
survivorship-biased: the vendor asset master misses most delisted names (O-M09-13), and SEC's current ticker file
lists no ticker for a delisted CIK. A2.1 enumerates every 8-K filer from the quarterly index, including filers that no
longer exist, so it is survivorship-free by construction. Its cost is about 26.5 hours, run once by the owner.

**Options.** (a) Keep A2.1 for the backfill (as decided by the rule). (b) Implement `sec-submissions-v1` in M10 for
incremental updates of known universe CIKs, where the CIK list comes from the A2.1 backfill itself. (c) Switch the
backfill to submissions now. That needs a code change and recorded-fixture tests, and loses the survivorship-free
enumeration. **Recommendation:** (a) now and (b) in M10.

## O-M09-13 — Survivorship in the security master (`static-reference`)

**Measured** (`evidence/B2_VERDICTS.md` §2):

- 8 of the sample's 10 delisted or reorganised names are absent from the vendor asset master: TWX, ATVI, JCP, WIN,
  TWTR, CTXS, RAD and Sears' SHLD. Today `SHLD` is an ETF.
- Of 10,925 inactive common stocks, 10,503 carry the current exchange label `OTC`. Under `static-reference` they are
  excluded as `exchange-not-allowed`, even on dates when they were listed on NYSE or Nasdaq.
- Bar coverage itself is good: 99.20% of the 10 delisted names' listed sessions, by symbol (corrected in B5 from
  99.82%, which left RAD out). D6 therefore does not recommend EODHD for bars.

Consequence: `universe-v1` in `static-reference` mode is survivorship-biased. It keeps delisted names only when the
vendor still lists them with their old exchange (in the sample, CELG and XLNX).

**Options.**

- (a) Accept for M09. Label the universe survivorship-biased in `RESEARCH_STORE_DESIGN.md` and in every research
  report that uses it.
- (b) M10: a point-in-time listing history from SEC data (the A2.1 8-K filer enumeration, Form 25 delisting filings,
  former names), plus bars requested by symbol and `asof` for those filers. A new rule version (`universe-v2`).
- (c) EODHD's delisted-ticker list. This needs `APPROVE EODHD` and the key file; NOT VERIFIED whether it carries the
  historical exchange.
- (d) Also fetch, in the full bars run, inactive common stocks labelled `OTC` (about +10,500 symbols, about +1,500
  requests, about 10 minutes), so that (b) has the data later. This needs a small change in `FULL_RUN_TYPES` or in
  the exchange filter.

**Recommendation:** (a) now, (b) in M10, and (d) before the owner runs the backfill if the owner agrees. (d) is
cheap, and the data cannot be re-labelled later.

## O-M09-14 — News history starts 2026-04-29

**Measured.** No headline came back for any window from 2015 to 2026-04-28. The first item is 2026-04-29T02:31:18Z. The
market-wide rate is 1,516 a day. D7 (headlines from 2016) cannot be met from this source on the current plan. Whether
a paid plan has deeper history is NOT VERIFIED.

**Options.** (a) Accept: headline research runs from 2026-04-29 only, and SEC 8-K acceptance times are the event clock
for 2016–2026. (b) Check a paid Alpaca plan (cost, depth NOT VERIFIED). (c) Another news vendor (a new connector
and a new owner approval). **Recommendation:** (a).

## O-M09-15 — Reused tickers and `asof`

**Measured** (`evidence/B2_VERDICTS.md` §3). With the vendor's default `asof` (the current day) or with `asof=-`
(mapping skipped):

- the bars for `S` splice Sprint (to 2020) and SentinelOne (from 2021);
- the bars for `SHLD` splice Sears and an ETF;
- `FB` returns another security from 2025.

With an `asof` date inside the company's own life, each request returns exactly one company. The M09 bars run
requests by symbol without `asof`. `universe-v1` excludes a symbol that two vendor securities hold
(`ambiguous-symbol`), but the stored series exist, and a reader could use them.

**The universe is affected too (B5 correction, independent review).** `ambiguous-symbol` needs two vendor holders.
The vendor's symbol intervals carry no dates, and the asset master lacks most delisted companies (O-M09-13). When a
ticker's earlier company is absent and one current security holds the ticker, a request without `asof` can return
the earlier company's bars, and `universe-v1` attributes them to the current holder: it can be a member on dates
before it existed. The earlier text said that `universe-v1` never mixes two companies' bars; that holds only when
both are vendor securities. Nothing in M09 uses the universe, so no stored result depends on it except the 8 sample
sessions (where the sample's 31 symbols show no such case: `S` is ambiguous, `SHLD` is an ETF).

**Recommendation:** in M10, request bars per security with an explicit `asof` inside the security's symbol interval
(a new connector version beside v1), and mark the M09 symbol-level series of reused tickers as unusable in the quality
report. Until then, add a guard in a new universe version (for example, no membership before the first SEC filing of
the linked CIK, or before the first bar fetched with a per-security `asof`); `universe-v1` stays as it is beside it.
**Blocks:** M10 bar-based features **and** M10 use of the universe.

## O-M09-16 — Spin-offs and mergers are not requested

`alpaca.ACTION_TYPES` asks for splits, dividends and name changes only. GE's 2023 and 2024 spin-offs are therefore
absent, and so are cash and stock mergers, which tell an acquisition apart from a bankruptcy. The PCLN → BKNG rename
(2018) is also absent from what the vendor returned. The vendor documents these types: `spin_off`, `cash_merger`,
`stock_merger`, `stock_and_cash_merger`, `redemption`, `worthless_removal`, `rights_distribution`, `partial_call`,
`reorganization` (`docs.alpaca.markets/reference/corporateactions-1`, read 2026-12-09). Whether it returns them for
2016–2026 is NOT VERIFIED.

**Recommendation:** in M10, add `spin_off`, `cash_merger`, `stock_merger`, `stock_and_cash_merger` and
`worthless_removal` in a new connector version, with recorded-fixture tests. Treat delisting reasons from SEC (Form 25,
8-K item 2.01) as the primary source.

## O-M09-17 — Universe membership storage

`write_membership` stores every evaluated security, member or not: 33,603 rows a session (B2: 268,824 rows for 8
sessions). A daily build for 2016–2026 would be about 93 million rows, about 20 GB (`evidence/A1_SIZING.md`). No
runbook step builds the universe today.

**Options.** (a) Members only, plus per-session counts by reason. (b) Every row, but monthly rebalance sessions only.
(c) Keep as is. **Recommendation:** (a) in M10, as a storage rule beside `universe-v1` (the membership rule itself
does not change).

## O-M09-18 — The `sec-current-ticker-v1` CIK link and what SEC confirmation proves (B5, independent review)

**What it is.** `universe-v1` admits an `uncertain` vendor security only when its CIK filed an 8-K before the cutoff.
Vendor securities carry no CIK. Part B (C-34) added `sec-current-ticker-v1`: an **active** vendor security takes the
CIK of an exact match of its **current** ticker in SEC's current ticker list, when exactly one CIK holds that ticker.
Inactive securities are never linked. After the B5 review the link uses the current ticker only, never an older symbol
of the same security (TESTED).

**Why it is a question.** The link uses today's SEC ticker list for past dates: a second use of current-state data
beside the three attributes of the O-M09-1 decision (security type, exchange, symbol intervals). The G1 decision
covered those three only. `RESEARCH_STORE_DESIGN.md` §2.3 first listed the link under the OWNER DECISION label; it is
now marked as pending this question.

**What confirmation proves.** An 8-K filer is a domestic SEC registrant. Most registered funds and foreign private
issuers do not file 8-K, but some royalty trusts, partnerships and commodity trusts do. A confirmed `uncertain` name
is therefore a registrant, not proven common stock. In B2, 2,099 active `uncertain` securities on NYSE, Nasdaq or NYSE
American could be confirmed this way; how many of them are not common stock is NOT VERIFIED.

**Related (fails closed).** With zero-volume bars ignored, a full-day halt that the vendor reports as a zero-volume
bar makes the name `insufficient-history` until the 60-session window passes it.

**Options.** (a) Accept the link as a bounded relaxation of `static-reference` (fourth attribute), labelled in every
membership row (`inputs.cik_link`, already stored). (b) Drop the link: `uncertain` names then enter only with a CIK
from another source, so most NYSE common stocks stay out (B2 §2). (c) Replace it in M10 with point-in-time ticker
history from SEC filings.

**Recommendation:** (a) for M09, with a count in the quality report of members admitted through SEC confirmation, and
(c) in M10. **Blocks:** M10 use of the universe.
