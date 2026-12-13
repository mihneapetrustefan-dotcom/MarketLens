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
