# M10A — Owner questions

Questions that Part A cannot settle under the binding decisions E1–E15 and §1.2. Each one has a recommendation;
nothing has been decided on the owner's behalf. Work that does not depend on an answer continues. "Blocks" names the
first step that needs the answer.

| # | Question | Blocks | Recommendation |
|---|---|---|---|
| Q-M10A-1 | The exchange fee in `ibkr-tiered-v1` is an assumption (0.0030 USD a share; NOT VERIFIED) | nothing in Part A; M10B backtests | keep it as a conservative upper bound until checked on IBKR's exchange-fee table |
| Q-M10A-2 | FINRA TAF fee holiday (October–December 2026, NOT VERIFIED) | nothing | keep the published rate (conservative, cents per trade) |
| **Q-M10A-3** | **CERT\* forms, the Form 25 effective date (+10 days) and the R1 cover page as listing evidence are NOT VERIFIED** | **the full listing-forms run** | **verify on the Part B sample, inside the E14 caps, before the full run** |
| Q-M10A-4 | Listing-forms step L2 (company submissions, ≈18,000–26,000 SEC requests) | nothing | keep: it gives the listing intervals of every CIK with a listing event |
| **Q-M10A-5** | **Universe mode before 2019: `strict` has no ticker links before the dei cover era** | **M10B (the pre-registration states the mode)** | **decide after the Part B sample measures pre-2019 coverage; meanwhile `strict` is the default and `static-reference` stays a named relaxation** |
| Q-M10A-6 | Scope of the subtype documents (≈165,000 SEC requests, ≈5.7 h; the full `.txt` submission when the index names no primary document) | the full `sec-subtype-docs` run | keep the E6 scope (items 5.02, 1.01, 2.01 of linked issuers); one battery session |
| Q-M10A-7 | Multi-class issuers: one security per class title sharing the issuer's listing interval (`multi-class-shared-interval`) | nothing | accept for M10B, flagged in the security master; report the count |
| Q-M10A-8 | Listing facts read from the quarter indexes (a filing date, no acceptance time) are knowable at the end of the filing day, US/Eastern (`sec-filed-date-eod-v1`) until the exact acceptance is read | nothing | keep (conservative) |
| Q-M10A-9 | Does the ≥300-event minimum (E11) also apply to the volatility hypotheses? | M10B gate | yes: apply the same minimum (the gate applies it to direction only today) |
| Q-M10A-10 | Placebo rule: 1,000 random-entry draws, matched count per month, same universe and sizing; it is beaten when at most 5% of draws do as well | M10B gate | accept |
| **Q-M10A-11** | **Direction of a direction hypothesis: chosen by the sign of the gross CAAR (two-sided test) or fixed in advance per type** | **M10B pre-registration** | **fix the direction in advance per type where theory gives one; otherwise keep the data-chosen sign with the two-sided test (it is already counted as a variant)** |
| Q-M10A-12 | `capital-rules-draft-v1` defaults inside the §1.2 ranges: 4 positions and a 25% cap per position | nothing | accept as defaults; both are parameters |
| Q-M10A-13 | Short side: no borrow fee or availability is modelled | nothing (long/short is secondary, paper only) | keep long/short secondary; model borrow before any short is used |
| Q-M10A-14 | The M09 runbook still lists the superseded `alpaca-bars` step; it was left unchanged as an M09 record | nothing | allow a one-line, dated pointer to the M10A runbook at its top |
| **Q-M10A-15** (Part B) | **The security-master listing evidence fails on the Part B sample (finding F-B1): note and preferred listings are taken for the common stock, and the R1 cover parser misaligns multi-class covers** | **the full cover step (L3), every master build and everything after it (bars v2 targets, universe-v2, subtype documents)** | **a fix before those steps: `dei-cover-v2`, symbol validity, `class-key-v2` and class-aware listing rules from the evidence already fetched; decide on fetching the Form 25 / 8-A12B documents after the full L1+L2 counts** |

## Q-M10A-3 — Listing evidence not verified (CERT\*, Form 25, R1 cover)

**Context.** The security master (`security-master-v2`, `SECURITY_MASTER_V2_DESIGN.md` §2–3) reads the start of a
listing from exchange certifications (CERT\* form types in the quarter indexes) and 8-A12B registrations. It reads the
end from Form 25 / 25-NSE (effective 10 days after filing) and Form 15. It reads the exchange and ticker from the
`dei` cover facts of 10-K and 10-Q filings (the R1 page). Each of these was implemented from public SEC documentation
and synthetic fixtures only. Part A made no SEC request.
**Options.** (a) check them on the Part B sample first (the listing forms of the sample's CIKs, inside the 1,000-request
E14 SEC cap), then correct the rules as new versions if needed; (b) run the full step directly.
**Recommendation.** (a). The +10-day rule and the CERT\* form names change the start and end of every listing interval.

## Q-M10A-5 — Universe mode before 2019 (`strict` / `static-reference`)

**Context.** `strict` mode links a security to a ticker only through SEC-tagged evidence (`dei` cover facts), which
exists from about 2019. Before that, the strict universe is nearly empty, and the development period starts in 2016
(E9). `static-reference` adds vendor reference data (the asset master, current tickers and validated as-of links). That
data is knowable only at build time, so it is a named relaxation, labelled REFERENCE DATA, NOT POINT-IN-TIME.
**Options.** (a) `strict` only, so the effective development period starts in about 2019; (b) `static-reference` for
the primary family, labelled as a relaxation; (c) `strict` as the primary family and `static-reference` as a secondary
family; (d) fetch the 8-A12B registration documents (about 18,000 more SEC requests) to extend SEC-tagged links before
2019.
**Recommendation.** Decide after the Part B sample measures how many pre-2019 members each mode gives. Leaning (c),
or (d) if the sample shows the 8-A12B documents give tickers reliably.

## Q-M10A-11 — How a direction hypothesis picks its direction

**Context.** E11 asks for a net mean above zero with a Holm-adjusted p below 0.05. The engine takes the direction as the
sign of the gross CAAR over the development period, then tests the net return in that direction with a **two-sided**
p-value (`M10B_STAGE_B_PREREG.md` §5). Choosing the sign from the data and testing one-sided would overstate
significance. The two-sided test removes that bias but costs power.
**Options.** (a) keep the data-chosen sign with the two-sided test; (b) fix the direction per event type in the
pre-registration (for example, long after positive earnings surprises would need a surprise measure we do not have),
with a one-sided test; (c) test both directions as separate hypotheses (doubles the family; Holm absorbs it).
**Recommendation.** (a) for M10B unless the owner can state a direction per type in advance; it is already counted as
one variant per hypothesis (E10).

## Q-M10A-15 — Listing evidence fails on the Part B sample (F-B1)

**Context (Part B, 2026-12-13, VERIFIED on the sample store; SAMPLE: NOT EVIDENCE of market-wide rates).** The listing
forms of the 32 sample entries were fetched (SEC: 147 submissions, 44 quarter indexes, 261 cover pages) and a strict
master was built. Q-M10A-3 asked to verify CERT\*, Form 25 (+10 days) and the R1 cover on this sample. Result:

* **Form 25 + 10 days: consistent** with the acquisitions of the sample: CELG closed 2019-11-30, ATVI 2023-10-23,
  TWTR 2022-11-07, XLNX 2022-02-24, CTXS 2022-10-10, each ten days after the exchange's Form 25.
* **Class attribution: fails.** The forms carry no class. The sample has 132 Form 25 / 25-NSE filings but only about
  11 common-stock delistings (CELG, TWX, XLNX, ATVI, SHLD, JCP, WIN, TWTR, CTXS, Sprint, RAD); the rest are notes,
  preferred shares, rights or transfers. 15-12B filings, which corroborate a delisting in `delisting-corroborated-v1`,
  are also filed for notes (JPM 16, TWX 6, Sprint 5). So the strict master cuts JPM into several segments, gives PG a
  gap 2022-08-26..2023-05-02, closes XOM on 2026-07-12 (an 8-K item 3.01), and adds segments to Sprint. 8-A12B +
  CERTNYS clusters of NYSE-listed notes are read as exchange moves: AAPL, MSFT and BKNG show NYSE.
* **CERT\* forms:** CERTNYS, CERTNAS, CERTAMX, CERTARCA and CERTPAC occur (60 in the sample), but, like 8-A12B, mostly
  for note listings; the exchange they name is not the common stock's exchange for AAPL, MSFT and BKNG.
* **R1 cover parser (`dei-cover-v1`): fails on multi-class covers.** XOM: all 43 cover rows have no class title, so XOM
  is typed `uncertain` with an `unresolved` link and could never be a member. PG: before 2024-08 the common-stock rows
  have no exchange and one row pairs the note symbol `PG20` with the common-stock title, so PG's link starts in
  2024-08. 48 of 1,428 rows with a symbol lack a title (XOM 43, PG 4, MSFT 1). Because only parsed facts are stored,
  facts parsed wrongly by the full run could not be corrected without fetching the pages again.
* **Symbols:** JCP's cover after its 2020 delisting gives the symbol `*` (a footnote mark), AAPL's one cover a
  replacement character; both became links. **Class key:** META's title changes wording (`par value $.000006` vs
  `$0.000006 par value`), so `class-key-v1` makes two securities.
* One R1 page (an XOM 10-Q) answered HTTP 504 on every attempt; fixed in Part B (`server-error-skip-v1`, tested).

**Options.**
(a) A fix before the full cover step and the master builds, from the evidence already fetched: `dei-cover-v2` (each
class read with its own title, symbol and exchange; the inline-XBRL primary document when the R1 classes are
incomplete), a symbol-validity rule (`*` and non-ticker characters are no symbol), `class-key-v2` (par-value wording
ignored), and class-aware listing rules as `security-master-v3`: the common stock's listing from the dei covers and
trading cessation of its linked symbol; a Form 25 / 25-NSE or 15-* closes it only with cessation of that symbol or an
8-K item 2.01/3.01 and no later cover showing the class; other forms kept as evidence only. Re-verify on this sample
(no new request for the rules; a few for the R1 layouts).
(b) As (a), plus fetch one document per Form 25 / 25-NSE and 8-A12B to read the class title (the 25-NSE is a short
structured form). Exact attribution, and listing evidence before 2019 (Q-M10A-5). Requests: 276 such filings for the
29 sample CIKs with evidence (large issuers, so above the market average); the full-run count is measured by the full
L1 + L2 step, which is safe to run now.
(c) Run the steps as they are and accept the errors: not recommended (the universe would drop XOM and cut JPM and PG).
**Recommendation.** (a) as a short follow-up before the full cover step and the builds; decide (b) after the full
L1 + L2 counts. Until then the runbook runs only the 8-K step, listing forms `--steps index,submissions` and
`alpaca-actions-v2`, which store raw facts that a later rule version can reuse.

## Status after gate G1 (2026-12-13, Part B)

| # | Status |
|---|---|
| Q-M10A-3 | verified on the Part B sample: Form 25 + 10 days consistent; CERT\* / 8-A12B class attribution and the R1 parser fail; see Q-M10A-15 |
| Q-M10A-5 | open (owner addendum): recommendation with the sample evidence in `00_MISSION_REPORT.md` |
| Q-M10A-6 | OWNER DECISION (G1 addendum item 2): the subtype documents are restricted to universe-v2 members on the decision date (`subtype-scope-v2`), after universe-v2-build |
| Q-M10A-11 | open (owner addendum): recommendation with the sample evidence in `00_MISSION_REPORT.md` |
| Q-M10A-15 | new (Part B) |

## Q-M10A-15 — addendum (Part B, 2026-12-14): more sample evidence for the same decision

Measured after the question was written (details: `evidence/B1_B2_SAMPLE.md`):
* **F-B2** (reused ticker): through F-B1's false open segment, Sprint's link `S` was read as of 2026-11-30 and got
  SentinelOne's bars; `bar-validation-v1` passed them and Sprint became a static-reference member on 391 sessions.
  The vendor `asof` itself distinguishes Sprint and SentinelOne, and Sears and the later `SHLD`.
* **F-B3**: bar validation is not enforced for `sec-tagged` links, and enforcing it as it stands would drop most
  acquired companies (`covers-asof` fails between the last trade and the Form 25 effective date).
* **F-B4**: strict mode never includes a company listed before the evidence window without an 8-A12B in it (XLNX,
  CTXS) while it trades; bars start at the link, so every security waits about 50 sessions for the lookback.
* Fixed in Part B (TESTED): trading cessation was read from bars hidden by the seal.

Option (a) of Q-M10A-15 would therefore also cover: a dei cover opens or confirms the common stock's segment (knowable
at its acceptance); bars requested from 90 days before the first link, one series per (link, segment) with `asof`
inside the segment; `bar-validation-v2` (first bar near the requested start; `covers-asof` measured against the last
trade before a Form 25) enforced by universe-v2. **Recommendation unchanged:** (a) before the full cover step and the
builds; the runbook HOLD stays until then.

## Additions after the B3 independent review (2026-12-14)

| # | Question | Blocks | Recommendation |
|---|---|---|---|
| Q-M10A-15 (addendum 2) | Two more review findings belong to the same fix: trading cessation "corroborated" by a gap in what was fetched (bars are requested only inside a link's interval; review F7), and `class_key` decided from all cover facts, including later ones (a minor look-ahead in security ids) | as Q-M10A-15 | include both in option (a): cessation counts only sessions the fetched series covers; `class-key-v2` uses the cover facts knowable at each segment's start |
| Q-M10A-16 | The draft pre-registration now counts deflated-Sharpe trials under every recorded hash (it said "the current hash only", which let a new hash restart the count; review F3) | M10B pre-registration | confirm the conservative count (E10: every variant is counted) when M10B is planned |
| Q-M10A-17 | The repository owner's GitHub handle appears in three changed mission records (the M09 checkpoint and commit record, the M10A mission prompt), as in many files already on `main` | nothing | keep: it is the public handle of the repository itself; remove it only by a separate, owner-approved change across all records |
