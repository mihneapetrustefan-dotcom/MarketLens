# M09 — Data expansion: mission report

**Status: Part A COMPLETE; Part B COMPLETE up to the push.** Branch `quanonic-m09-data-expansion`, local commits above
`origin/main` `dd62954`:

1. `387026f`, the carried M08 records;
2. `f462a73`, Part A;
3. `ec4f6b0`, Part B;
4. `e319523`, the B5 merge of `origin/main` (no conflict);
5. `d7f1f1e`, the B5 review fixes;
6. the B5 records commit (this report among them; its id is in `COMMIT_RECORD.md`).

Nothing is **pushed, merged, dispatched or deployed**. The push waits for the owner to type exactly `APPROVE M09 PUSH`.
The pull request is never merged by the agent.

Evidence tags: VERIFIED (checked against the source of truth), TESTED (a test ran here), REPORTED (from the owner or an
earlier record), FIXTURE (synthetic or recorded data only), NOT VERIFIED, OWNER DECISION.

| Part | Status | Record |
|---|---|---|
| A — research store, connectors, universe, backfill command, encrypted publication, M08 carry-overs, legacy health | COMPLETE (`f462a73`); accepted at gate G1 (OWNER DECISION, 2026-12-09) | `PART_A_REPORT.md`, `CHANGE_MANIFEST.md` C-01..C-31 |
| B — live sample, verdicts, measured sizing, G1 decisions, sync, review | COMPLETE up to the push | this report, `CHANGE_MANIFEST.md` C-32..C-52, `evidence/B1_LIVE_SAMPLE.md`, `evidence/B2_VERDICTS.md`, `evidence/A1_SIZING.md`, `evidence/B5_VERIFICATION.md` |

## 1. Read this first

1. **Before the merge, the owner creates the `DB_ENCRYPTION_KEY` repository secret and its USB backup**
   (`RUNBOOK_DB_ENCRYPTION_KEY.md`). Without it, every publish after the merge refuses (fail closed); nothing plaintext
   is uploaded.
2. **The research store is local and research-only.** It is never committed or published, and the production pipeline
   reads none of it (TESTED). The full backfill is an owner step (`RUNBOOK_RESEARCH_BACKFILL.md`): about 28 hours and
   about 6.6 GB without the universe table.
3. **The universe (`universe-v1`) is not ready for research use.** It is survivorship-biased (O-M09-13), it can
   attribute an earlier company's bars to a reused ticker's current holder (O-M09-15), and its SEC confirmation path
   rests on a CIK link that is itself an open owner question (O-M09-18). Nothing in M09 uses it.
4. **News history starts 2026-04-29** with this vendor (D7 not achievable from it, O-M09-14).
5. **D6: EODHD is not recommended for bars.** 99.20% of the delisted names' listed sessions have a bar.

## 2. What was accomplished (components)

| Component | Version / rule | State |
|---|---|---|
| Research store: append-only writer, read-only reader with `as_of`, `static_reference`, guards that keep it out of the repository, the release assets and the production pipeline | `research-store-v1` | implemented; TESTED |
| SEC EDGAR connector: quarterly `master.idx` and one `.hdr.sgml` per accession (path A2.1), earnings-event rule, ≤ 8 requests/s with a declared User-Agent, 403/429 back-off, request budget | A2.1 (kept by O-M09-5) | implemented; TESTED; live sample VERIFIED |
| Alpaca connectors: daily bars (`sip`, `adjustment=raw`), headline news (no bodies), corporate actions, asset master | `news-window-v2` (Part B fix) | implemented; TESTED; live sample VERIFIED |
| Universe builder | `universe-v1` (`static-reference`, O-M09-1), `zero-volume-not-a-trade`, `sec-current-ticker-v1` (O-M09-18) | implemented; TESTED; sample run VERIFIED; research use blocked by O-M09-13, -15, -18 |
| Backfill command and runbook | `scripts/research_backfill.py`; `research-sizing-v2` (measured rates) | implemented; TESTED; full run not done (owner step) |
| Research data-quality report | `research-data-quality-v1` | implemented; TESTED; run on the sample |
| Encrypted publication of the production database | `db-publication-v2` (AES-256-GCM `.db.enc`) | implemented; TESTED; needs the key secret; not deployed |
| Workflows | §2.6 items 1–3 (key env lines, `-c constraints.txt`, the `daily.yml` reduce skip) and addendum items 4–6 (install before download in 24 jobs, `.db.enc` comments, the `archive_articles.yml` skip) | implemented; static tests; not deployed |
| M08 carry-overs | `signal-eval-v2` default, `feature-source-owner-v1`, `constraints.txt` (P14), `run-metrics-v1` (P15), `public-report-v1` (now also `version-comparison-public-v1`, O-M09-10), `stage-output-filter-v1`, the `render_page` guard, 7 user paths redacted | implemented; TESTED |
| Legacy pipeline health | `LEGACY_HEALTH.md`, owner decisions L1–L6 (L6 is owner work) | report only |

## 3. Live-sample verdicts (Part B, VERIFIED unless stated)

| Topic | Result |
|---|---|
| Request use | SEC 339 of 2,000; Alpaca 318 of 1,500; every response 2xx (no 403, 429, 5xx or network error) |
| O-M09-5: SEC path | A2.1 252 requests vs submissions 52 for the same filings, items and acceptance times: **4.85×**, below the 5× rule, so A2.1 stays; agreement 249 of 249. Full-history trade-off: O-M09-12 |
| Market-wide 8-K volume | about 17,368 accessions a quarter (three quarters measured), about 69,500 a year |
| D6: bars of delisted names | **99.20%** of 13,121 listed sessions of 10 delisted names have a bar (corrected in B5 from 99.82% over 9 names); EODHD not recommended for bars |
| Survivorship | 8 of the 10 delisted sample names are absent from the vendor asset master; 10,503 of 10,925 inactive common stocks carry today's `OTC` label (O-M09-13) |
| Reused tickers | without `asof` the bars of `S` splice Sprint and SentinelOne, `SHLD` Sears and an ETF; with an `asof` inside a company's life each request returns one company (O-M09-15) |
| News | first headline 2026-04-29T02:31:18Z; about 1,516 headlines a day; nothing earlier (O-M09-14) |
| Corporate actions | 790 distinct actions (793 stored rows) for 31 symbols; spin-offs and mergers are not requested (O-M09-16) |
| Data quality | 0 point-in-time violations over 72,649 bars and 793 action rows; RAD's 75-session gap in 2019 is unexplained (NOT VERIFIED) |
| Universe | 8 sessions, 268,824 membership rows, 17–19 sample members; a daily 2016–2026 build would be about 93 million rows (O-M09-17) |
| Sizing | full backfill about 28 h (SEC A2.1 at least 26.5 h at 8 requests/s) and about 6.6 GB without the universe; 805.7 GB free |

## 4. Implemented, experimental, deployed, not audited

- **Implemented (local commits only, not pushed):** everything in §2.
- **Experimental / opt-in:** the whole research store and its connectors (research only); `--owner-detail` on the
  report scripts (refused on a runner); `signal-eval` v1 (protected opt-in only). `QUANT_PIT_PATH` was not enabled.
- **Deployed:** nothing. The workflow changes take effect only after a merge to `main`; the encrypted publication also
  needs the `DB_ENCRYPTION_KEY` secret.
- **Not audited (NOT VERIFIED):** the encrypted publish and download on a GitHub runner; the full backfill (size and
  duration are extrapolations from the sample); per-request SEC latency; whether the vendor returns spin-offs and
  mergers; the cause of RAD's 2019 gap; the D15 check; B4 (the optional cross-check against the production database,
  not performed); the contents of the production database (protected, metadata only).

## 5. Tests: what they prove

| Run | Tree | Result |
|---|---|---|
| A0 baseline (2026-12-08) | `3887c45` + `387026f` | 7,233 tests, 1 non-ok (the known Windows capture-lock test), 155 skipped |
| A11 run 2 (2026-12-09), Part A evidence | merged tree `7a686a3` | 7,454 tests, the same 1 non-ok, 155 skipped |
| B5 run 1 (2026-12-09) | `e319523` (the merge, before the review fixes) | 7,473 tests, the same 1 non-ok, 155 skipped |
| **B5 run 2 (2026-12-09), the evidence** | **`d7f1f1e`** (merged with `origin/main` `dd62954`: the commit's own tree) | **7,476 tests, the same 1 non-ok, 155 skipped; registry collisions exit 0** |

Command: `PYTHONPATH=src python -m unittest discover -s tests -t . -v`, then `python src/check_registry_collisions.py`, in
a fresh Python 3.12.10 venv from `requirements.txt` + `constraints.txt`, on a data-free copy outside the repository.
Details: `evidence/A11_CI_PARITY.md`, `evidence/B5_VERIFICATION.md`.

The tests prove behaviour on synthetic and recorded fixtures: the guards, the refusals, the parsers, the point-in-time
rules, the workflow structure (static), the public-report rules. They do not prove real-market value or vendor
behaviour; the live sample (§3) is the only real-data evidence, and it is a sample.

## 6. Independent review (B5.4)

A fresh read-only reviewer: **APPROVE WITH FINDINGS, nothing blocking.** No guard weakened; the workflow diff is exactly
the allowed set; publish cannot upload plaintext; the store cannot be published or committed; production ingests no M09
data; no secret, e-mail or user path. Three record findings (the D6 figure, the reused-ticker claim, the CIK link's
label) and five code notes were each checked here; three code fixes with tests went into `d7f1f1e`, the records were
corrected, and O-M09-18 was added. Details: `evidence/B5_VERIFICATION.md` §4–5.

## 7. Owner questions (details and options: `OWNER_QUESTIONS.md`)

| # | Question | Blocks | Recommendation |
|---|---|---|---|
| O-M09-12 | SEC path for the full history | nothing (A2.1 runs) | keep A2.1 for 2016–2026; consider submissions for incremental updates in M10 |
| O-M09-13 | Survivorship in the security master | M10 use of the universe | label `universe-v1` survivorship-biased; build a point-in-time listing history from SEC data in M10 |
| O-M09-14 | News from 2026-04-29 only | nothing in M09 | accept; use SEC acceptance as the event clock for 2016–2026 |
| O-M09-15 | Reused tickers: bars without `asof` splice companies, and the universe can attribute them to the current holder | M10 bar features and M10 use of the universe | per-security `asof` requests in M10; a guard in a new universe version |
| O-M09-16 | Spin-offs and mergers not requested | M10 adjusted returns | add them in a new connector version |
| O-M09-17 | Universe membership storage | nothing | members plus per-reason counts per session |
| O-M09-18 | The `sec-current-ticker-v1` CIK link (added after G1) and what SEC confirmation proves | M10 use of the universe | accept it as a bounded relaxation with a quality-report count; point-in-time tickers in M10 |
| O-M09-3, -4, -8 | key rotation (deferred), old plaintext assets (option B, owner-run), dashboard v2 table (later) | nothing in M09 | as decided at G1 |
| L1–L6 | legacy pipeline fixes (`LEGACY_HEALTH.md`) | nothing in M09 | L6 is owner work |

## 8. Post-merge checklist (the pull request body, in this order)

0. **Recommended before the merge, not blocking:** the Gmail alerts account and the five SMTP secrets
   (`RUNBOOK_ALERTS_GMAIL.md` in the M08 folder), then `alert-selftest`.
1. **BEFORE merging:** create the encryption key and the GitHub secret, plus the USB backup
   (`RUNBOOK_DB_ENCRYPTION_KEY.md`). Verify with `gh secret list`.
2. Merge. Then watch the first `daily.yml` run: an encrypted publish (`.db.enc`), the ledger with both hashes, a green
   run.
3. Watch the next `pipeline.yml` run: it downloads the encrypted asset.
4. Run the full research backfill (`RUNBOOK_RESEARCH_BACKFILL.md`), then back it up to USB.
5. **Owner decision:** delete the old plaintext assets (`PROPOSAL_PLAINTEXT_ASSET_DELETION.md`, option B; proposal
   runbook only).
6. The O-M08-13 check after the full `pipeline.yml` run of 2026-12-13 (D15), and the M08 unique-index migration
   (`RUNBOOK_UNIQUE_INDEXES.md`, updated for v1 or v2 assets), if not already done.

## 9. Boundaries kept

- Protected files: metadata only; `POSTFLIGHT_HASHES.md` (Part B) equals `BASELINE_HASHES.md` for all 15 entries. The 5
  untracked protected files were never opened or staged.
- Secret files: checked by metadata only (exists, size); never opened, printed or copied. No key, contact e-mail or
  SMTP value in any output.
- Vendors: SEC and Alpaca within their budgets and rates; Alpaca **paper** keys only; no EODHD call (no
  `APPROVE EODHD`, no `eodhd.env`). No broker connection, no order.
- GitHub: no workflow dispatched, re-run or cancelled; no release, asset, ledger, secret, setting or ruleset change; run
  logs read with `gh` only.
- Git: local commits and one merge commit on the M09 branch; no push, rebase, reset, stash, amend or force; noreply on
  every commit.
- Records: the debt register is append-only (+33 / −0 in B5); no historical report edited.
