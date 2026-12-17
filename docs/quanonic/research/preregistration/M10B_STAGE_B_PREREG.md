# M10B Stage B — pre-registration (`prereg-m10b-v1`)

**Status: DRAFT written in M10A (no data was read to write it).** It contains no data, no result and
no estimate from data. Its SHA-256 is recorded in the research store (`rs_prereg_registry`) **when
M10B starts**, before any development run. Until then, it may change. The items marked
**OWNER DECISION** must be settled before the hash is recorded. After the hash is recorded, any change
creates a new version with a new hash. The variant registry counts it (section 11), and the engines
refuse a development run whose file hash differs from the latest recorded hash (`prereg.check_run`).

**M10A2 update (2026-12-15, still a DRAFT; its hash is neither computed nor recorded).** The owner decisions
approved on 2026-12-15 are written in: Q-M10A-5 (**provisional**, to be confirmed at M10B start), Q-M10A-9,
Q-M10A-11 and Q-M10A-16, each marked "owner-approved 2026-12-15", and the accepted M10A recommendations Q-M10A-1, 2, 4, 8, 10, 12
and 13 (section 12). The inputs are the class-aware `research-store-v3` versions (`security-master-v3`,
`universe-v3`, `bars-v3-segment`, `bar-validation-v2`).

**M10A2 gate G1 update (2026-12-16, still a DRAFT; no hash computed or recorded).** The owner decisions approved
on 2026-12-16 ("da la toate") are written in (section 12): Q-M10A-7 is **superseded by Q-M10A2-1** (the class-aware
rule stays); option (c) of Q-M10A2-2 is the **planned** M10B rule for events of multi-class issuers (section 2; not
implemented yet: until M10B implements it, those events are excluded as `multi-class-ambiguous`); every
secondary-family (`static-reference`) month before 2019-07-01 is labelled "survivorship-biased: descriptive only, never a gate input" (Q-M10A2-3; sections 1, 4, 6).

Code that implements this document: `src/research_store/` (`events_m10`, `subtypes`, `event_clock`,
`event_study_v2`, `backtest_v2`, `costs`, `stage_gate`, `holdout`, `prereg`, and since M10A2
`security_master_v3`, `universe_v3`, `bars_v3`, `engine_runner`). The detailed spec of the
event study, with worked examples, is `docs/quanonic/research/EVENT_STUDY_V2_SPEC.md`.

## 1. Periods and data

| Item | Value |
|---|---|
| Development period | 2016-01-01 .. 2025-11-30 (US/Eastern dates) |
| Sealed holdout (E9) | 2025-12-01 .. 2026-11-30 (US/Eastern dates); blocked in code (`holdout-seal-m10-v1`) |
| After 2026-11-30 | never used in M10 |
| Universe | `universe-v3` (M10A2; membership at T uses only data knowable at the T−1 session): one security per listed common-stock class **segment** of `security-master-v3` (class-aware: `dei-cover-v2`, `class-key-v2`, `symbol-validity-v1`; segments close by rule (a) a later cover inside coverage without the class, or (b) an 8-K item 2.01/3.01 with no later cover listing the class; Form 25 + 10 days dates a closure); exchange on T−1 from the per-class cover: NYSE, NASDAQ or AMEX (or several of them); a valid symbol on T−1; `bar-validation-v2` without a failure up to T−1; prior raw close ≥ $5; at least 50 bars in the 60 sessions; median 60-session dollar volume ≥ $5M (`bars-v3-segment` only). An 8-K of an issuer with several member classes on the session is excluded as `multi-class-ambiguous` (section 12). `universe-v2` and `security-master-v2` are superseded and refused. |
| Universe families | **owner-approved 2026-12-15 (Q-M10A-5), PROVISIONAL — to be confirmed at M10B start:** `strict` is the **primary** family, its effective development period stated **from 2019-07** (2019-07-01 .. 2025-11-30; the dei cover tags begin in mid-2019, and the strict universe-v3 is refused before 2019-07-01); `static-reference` is a **labelled secondary** family (a named relaxation, section 10). Not option (d) (no 8-A12B documents). Every output carries the family and its label (primary / secondary). **Every `static-reference` month before 2019-07-01 is labelled "survivorship-biased: descriptive only, never a gate input"** (owner-approved 2026-12-16, Q-M10A2-3: issuers delisted before mid-2019 have no tagged cover, so no segment in either family); the v3 evidence report and the engine outputs carry the label, and the stage gate refuses those months (section 6). |
| Prices | `bars-v3-segment` only (`bars-window-v2`: one series per security segment and symbol run, from 90 calendar days before the first link to the segment end, vendor `asof` inside the segment, raw, SIP). `bars-v1-unscoped` and `bars-v2-asof` rows are refused by the engines. Adjusted returns are derived on read, point-in-time (`corporate-actions-v2`). |
| Delisting returns | `delisting-return-v1`: the last trade plus documented consideration; otherwise missing with a reason, never zero. Missing means the event is excluded with that reason. |
| Corporate actions | `action-subject-v1` (M10A2 review F3): an action applies only to the security it names as its subject, inside that symbol's bars window; the acquirer of a merger is never valued at its target's consideration. Engine outputs without it are refused by the gate. |
| Benchmark | SPY (`benchmark:SPY`) |

## 2. Event types and subtypes

`event-types-m10-v1` (E5): one event per (filing, type). An 8-K/A never creates an event; it links to
its original. The event clock is the SEC acceptance time.

| Type | 8-K items | Main target |
|---|---|---|
| `earnings` | 2.02 | volatility |
| `management` | 5.02 | direction and volatility |
| `mna` | 1.01, 2.01 | direction and volatility |
| `bankruptcy-restructuring` | 1.03, 2.05 | direction and volatility |
| `restatement` | 4.02 | direction and volatility |

**Issuers with several member classes on the event session** (for example two listed common classes; Q-M10A2-2,
owner-approved 2026-12-16): the **planned M10B rule** is option (c): one event, on the member class with the highest
median dollar volume over the 60 sessions ending T−1 (point in time; the same bars as the universe liquidity rule).
It is **not implemented yet**: until M10B implements and tests it (before the hash is recorded), such events are
excluded as `multi-class-ambiguous` and counted.

Subtypes (E6), `subtype-rules-v1`, only for 5.02 and 1.01/2.01, from the filing's primary
document. Only the extracted fields and the matched rule ids are stored. A subtype that is not
matched is `unclassified`. All subtype analyses are **exploratory** (section 4).

Overlaps and confounds (`event-overlap-v1`): events of the same security whose entries are at most
2 sessions apart form a cluster, and only the first one is measured. The confound flags are
`confound:earnings-within-1-session`, `confound:multi-type-filing` and
`confound:other-material-items:<codes>` (9.01 is never counted). Flagged events stay in the primary
analysis. An exploratory analysis excludes them.

## 3. Timing, entry and horizons

* Decision time = SEC acceptance + 2 minutes (E8). Trading happens only in the regular session,
  09:30–16:00 US/Eastern (`exchange-calendar-v1`: DST, holidays, early closes, the 2018-12-05 and
  2025-01-09 closures).
* Entry variants (E7):
  * **B**: the next regular-session open after the decision (daily bars). B is **primary**.
  * **A**: 5 minutes after the decision.
  * **C**: after the first 30 minutes of the session.
  A and C use minute bars. They are fetched only for the types that pass the gate, and they are
  secondary.
* Horizons: 1, 3, 5 and 10 sessions. The entry session is session 1, and the exit is at the close of
  session h.
* `holdout-horizon-v1`: a development event whose horizon would end in the holdout is **excluded**
  for that horizon. It is never truncated, and it never reads a holdout price.

## 4. Hypothesis families

**Primary, direction (20 hypotheses):** `direction:<type>:h<h>:B` for the 5 types × horizons
{1, 3, 5, 10}, with entry B. The target is the market-adjusted abnormal return vs SPY, net of costs
(section 5).

**Primary, volatility (20 hypotheses):** `volatility:<type>:h<h>:B` for the 5 types × {1, 3, 5, 10}.
The target is |AR| over the horizon, predicted out of sample (walk-forward, `vol-walk-forward-v1`)
against the naive baseline `naive-abs-move-v1`. The baseline is the point-in-time mean absolute
market-adjusted h-session move of the same security on [−250, −30]. If the security has fewer than
10 windows, the baseline is the type cross-section: earlier events whose exit precedes the entry,
at least 30.

Holm runs separately over each primary family. The family always has its full size: a hypothesis
without a result enters with p = 1.

**Secondary (reported, never gate-eligible):**
* entry variants A and C;
* the market-model abnormal return (beta on [−250, −30], at least 120 valid sessions);
* BHAR and CAR;
* the post/pre realized-volatility ratio;
* the long/short backtest of the primary hypotheses (a whole `--long-short` run); a **short-sign** primary
  direction hypothesis is instead evaluated on the long/short paper variant inside the primary family
  (section 5, Q-M10A-11);
* the `static-reference` family (the labelled secondary family; owner-approved 2026-12-15, Q-M10A-5, provisional);
  its months before 2019-07-01 are "survivorship-biased: descriptive only, never a gate input" (owner-approved 2026-12-16, Q-M10A2-3).

**Exploratory (reported, never gate-eligible):**
* subtypes;
* excluding confounded events;
* per-year and per-exchange splits.

## 5. Statistics

* Per hypothesis: CAAR with a standard error clustered by event date (entry session), a Student t
  with G − 1 degrees of freedom (G = the number of clusters), a 95% CI, the median, the share
  positive, per-year means, Cohen's d with a 95% CI, and BHAR.
* **Net return (`event-net-cost-v1`):** net_i = d × AR_i − c_i.
  * c_i is the round-trip cost of a reference position of USD 2,500 (at least one share) at the entry
    price. It uses `ibkr-tiered-v1` at the first tier plus 0.1% slippage per side, as a fraction of
    the entry value.
  * The trade direction d is the sign of the gross development CAAR of that hypothesis (+1 when the
    CAAR is zero).
  * **The p-value of the net mean is two-sided.** This pays for choosing d from the data.
  * **owner-approved 2026-12-15 (Q-M10A-11):** d is the development-data sign, tested two-sided and counted as a variant
    (E10). A hypothesis whose development sign is short (d = −1) is evaluated on the **long/short
    (paper)** backtest variant (`short-sign-paper-v1`) and is marked **not tradeable with real money
    until a margin account exists**.
* **Same sign in years:** the share of calendar years whose mean net return has the sign of the
  overall net mean. Every year with at least one event counts.
* **2× slippage:** the net test repeated with 0.2% slippage per side.
* **Placebo (`random-entry-placebo-v1`; owner-approved 2026-12-15, Q-M10A-10):** 1,000 draws. Each draw has the same number of entries per
  calendar month, drawn from the same universe, with the same directions, horizons, sizing and
  rules, and is run through the same backtest. The placebo p-value is the share of draws whose net
  return is at least the strategy's.
* **Deflated Sharpe (E10):** used for every strategy-level result. The number of trials is the total
  number of non-sample variants registered under this hash **and every earlier hash** (section 11;
  owner-approved 2026-12-15, Q-M10A-16: the conservative count). Every backtest states its basis (`all-prereg-hashes`).

## 6. The Stage B gate (E11), `stage-gate-e11-v2`

(M10A2: supersedes `stage-gate-e11-v1`, whose verdicts keep their meaning; v2 adds Q-M10A-9, Q-M10A-11 and
Q-M10A-16.)

**Inputs** (owner-approved 2026-12-16, Q-M10A2-3): every event-study and backtest input states its universe family
and its period, else it is refused; all inputs share one family. A `static-reference` input is refused: its months
before 2019-07-01 are "survivorship-biased: descriptive only, never a gate input", and the secondary family is never gate-eligible (section 4).
In code: `stage_gate.check_inputs`, run by `scripts/research_stage_gate.py` before any criterion.

A **direction** hypothesis passes only if **all** of these hold, on the development period:

1. at least **300** events with a net return;
2. a net mean **> 0**, with a **Holm-adjusted p < 0.05** (Holm over the 20 direction hypotheses);
3. the backtest **beats the random-entry placebo**: placebo p ≤ 0.05;
4. the same net sign in **≥ 60%** of calendar years;
5. it **survives 2× slippage**: the 2× net mean is > 0 with a Holm-adjusted p < 0.05 (Holm over the
   family's 2× p-values), **and** the backtest's net return under 2× slippage is > 0;
6. its backtest's deflated Sharpe counts the trials across **every** pre-registration hash
   (`trial-count`; Q-M10A-16, owner-approved 2026-12-15);
7. if its development sign is short: the backtest is the long/short **paper** variant; the hypothesis
   is then flagged **not tradeable with real money until a margin account exists** (Q-M10A-11, owner-approved 2026-12-15).

A **volatility** hypothesis passes if it has at least **300** events (Q-M10A-9, owner-approved 2026-12-15) **and** the
walk-forward MAE improvement over the naive baseline is > 0 with a Holm-adjusted p < 0.05 (Holm over the
20 volatility hypotheses). This means its Holm-adjusted 95% confidence interval lies above zero.

**An event type passes** if at least one of its primary hypotheses passes. A type that passes only through
short-sign hypotheses is reported as passing **on paper only**.

Costs: IBKR Tiered (`ibkr-tiered-v1`, read 2026-12-13) plus 0.1% slippage per side.

## 7. The kill rule (E12)

**If no event type passes, M11 does not run. The owner gets the report, and the next direction is
decided together.** This rule is written here before any development run. `scripts/research_stage_gate.py`
prints it when nothing passes.

## 8. The backtest (`backtest-v2`)

The backtest is paper only and never connects to a broker.

* **Capital rules, `capital-rules-draft-v1`** (defaults owner-approved 2026-12-15, Q-M10A-12):
  * USD 10,000 starting capital;
  * at most 4 concurrent positions;
  * at most 25% of equity per position;
  * 1% of equity at risk per trade, sized by volatility to the wide stop;
  * loss limits:
    * −2% on the day blocks new entries the next session;
    * −5% in the week blocks the rest of the week;
    * −15% in the month blocks the rest of the month;
    * −30% from the start is a full stop: every position is closed at the next open, and there are
      no new entries.
* **Costs:** `ibkr-tiered-v1` plus `slippage-v1` (0.1% per side), with a 2× stress. The exchange fee
  (USD 0.0030 a share, NOT VERIFIED) stays a conservative upper bound until checked (Q-M10A-1), and the
  FINRA TAF stays at its published rate (Q-M10A-2); both owner-approved 2026-12-15, so `ibkr-tiered-v1` is unchanged.
* **Liquidity:**
  * the prior close is at least $5;
  * the median 60-session dollar volume is at least $5M;
  * a position is at most 1% of that median.
* **Exits (`exit-rules-v3`; M10A2 G1-6 and its independent review replaced `exit-rules-v1` and `exit-rules-v2`,
  whose backtests the gate refuses):**
  * the horizon;
  * the wide volatility stop: 3 × the 20-session daily sd × √h × the entry price;
  * a contrary new event;
  * leaving before the next 2.02.
  There is no take-profit and no trailing stop.
  * A position whose security stops trading: a documented consideration is applied (`delisting-return-v1`);
    without one, the position is closed at its last close and counted as a missing exit, and the metrics carry
    the −100% sensitivity of those long positions and an adverse sensitivity of every missing exit (a long worth
    nothing, a short bought back at twice its last close). With a closure date on or before the planned exit
    session, on that date (`backtest-missing-exit-v1`); otherwise (no closure date — a coverage gap or an
    unconfirmed closure — or one dated after the planned exit) with no later bar, on its planned exit session
    (`backtest-bars-ended-v1`), or on the last session of the run when the run ends first.
* **Variants:** long-only is primary (a cash account). Long/short is paper and secondary, except that a
  short-sign primary direction hypothesis is evaluated on it (section 5; not tradeable with real money until
  a margin account exists). Accounting is in USD only; the owner's EUR→USD conversion is out of scope.
* **Benchmarks:** zero; SPY buy-and-hold; the random-entry placebo.
* **Output:** one row per fill, with every input, for later paper reconciliation.

## 9. The holdout and the unseal procedure

* The holdout is 2025-12-01 .. 2026-11-30. Every reader path that returns prices, returns or outcomes
  for these dates refuses, unless `rs_unseal_log` holds the one row for the exact hash of this file.
* The hash is `prereg-hash-v1`: the SHA-256 of this file's committed text with CRLF written as LF, so it
  is the same on every checkout. It is recorded once, when M10B starts, with
  `python scripts/research_engines.py record-prereg --store <store> --confirm-m10b-start`, from the
  committed file only (no other file can be named) and refused while the file has uncommitted changes.
* The procedure is the owner's act, in a later mission, after the Stage B development verdict:
  `python scripts/research_unseal_holdout.py --store <store> --prereg-sha256 <hash> --i-understand-this-is-one-time`.
* The tool refuses if:
  * no hash is recorded;
  * the hash is not the latest recorded hash;
  * the file does not match the hash, or has uncommitted changes;
  * the holdout was already unsealed for that hash.
* It prints the consequences and appends one row. **The holdout is read once per hash.**
* Only the hypotheses that passed the development gate are evaluated on the holdout, with the same
  code and the same parameters, and with the trade direction d chosen on the development period
  (section 5): the holdout event study is run with `--direction-from <the development event study of
  the same hash and mode>` and never re-chooses d from holdout data; the holdout backtest refuses an
  event study without it.

## 10. Named relaxations

1. **`static-reference`**, the labelled secondary family (section 1, Q-M10A-5): the final rows of a
   `security-master-v3` build (segments, symbol and exchange histories), labelled REFERENCE DATA, NOT
   POINT-IN-TIME; its bar windows start at 2016-01-01 − 90 days where the first link date is unknown.
   Prices and filings are still read point-in-time.
2. **Historical 8-K 2.02 dates stand in for scheduled earnings dates.** This is used for the backtest's
   pre-earnings exit and for the earnings confound flag. Scheduled dates are usually announced weeks
   earlier, so the relaxation is bounded.
3. **News starts 2026-04-29** with this vendor (O-M09-14). That is after the development period, so
   Stage B uses no news. The event clock is SEC acceptance.
4. Short borrow costs are not modelled (long/short is paper only; Q-M10A-13, owner-approved 2026-12-15: borrow is modelled
   before any short is used with real money). One IBKR schedule applies to all dates. The exchange fee is
   an assumption (USD 0.0030 per share, NOT VERIFIED).
5. Listing facts read from the quarter indexes (a filing date, no acceptance time) are knowable at the end
   of the filing day, US/Eastern (`sec-filed-date-eod-v1`; Q-M10A-8, owner-approved 2026-12-15).

## 11. Variant counting (E10)

* Every summary and every backtest is **registered before it is computed** in `rs_variant_registry`.
  The key is the engine, family, hypothesis, spec, run kind and this file's hash. A key is counted
  once.
* Every registered variant counts:
  * secondary and exploratory variants;
  * re-runs with a different spec;
  * variants registered under earlier hashes, which are reported beside the current count.
* The deflated Sharpe ratio uses the total registered under the current hash **and every earlier
  hash** as the number of trials (sample variants excluded), so recording a new hash never restarts
  the count. (M10A B3 review: changed in this draft from "the current hash only"; Q-M10A-16,
  owner-approved 2026-12-15.)
* A changed pre-registration is a new version with a new hash. The registry keeps the variants of
  every version.

## 12. Owner decisions recorded in this draft (M10A2, 2026-12-15)

| # | Decision | Where |
|---|---|---|
| Q-M10A-5 | strict primary from 2019-07; static-reference labelled secondary; not option (d) — **provisional, to be confirmed at M10B start** | §1, §4, §10 |
| Q-M10A-9 | the 300-event minimum also applies to volatility hypotheses | §6 |
| Q-M10A-11 | development-data sign, two-sided, counted as a variant; short-sign types on the long/short paper variant, not tradeable with real money until a margin account exists | §5, §6, §8 |
| Q-M10A-16 | deflated-Sharpe trials counted across every pre-registration hash | §5, §6, §11 |
| Q-M10A-1, -2 | exchange fee kept as a conservative upper bound; FINRA TAF at the published rate (no cost-model change) | §8 |
| Q-M10A-4 | listing-forms L2 (submissions) kept | §1 (security master inputs) |
| Q-M10A-8 | `sec-filed-date-eod-v1` kept | §10 |
| Q-M10A-10 | the placebo rule | §5 |
| Q-M10A-12 | 4 positions, 25% per position | §8 |
| Q-M10A-13 | long/short secondary and paper; borrow modelled before any real short | §8, §10 |

All the rows above are owner-approved 2026-12-15.

**Owner decisions at M10A2 gate G1 (owner-approved 2026-12-16, "da la toate"):**

| # | Decision | Where |
|---|---|---|
| Q-M10A2-1 | the class-aware rule stays (option a): each listed common class is its own `security-master-v3` segment with its own interval. **Q-M10A-7** ("one security per class title sharing the issuer's listing interval", accepted 2026-12-15) **is superseded by Q-M10A2-1** | §1 |
| Q-M10A2-2 | the `multi-class-ambiguous` exclusion stays implemented; option (c), one event on the member class with the highest 60-session median dollar volume on T−1 (point in time), is the planned M10B rule, not implemented now | §2 |
| Q-M10A2-3 | accepted: issuers delisted before mid-2019 have no segment; every secondary-family month before 2019-07-01 is labelled "survivorship-biased: descriptive only, never a gate input"; the stage gate refuses those months as gate inputs | §1, §4, §6 |
| Q-M10A2-4 | `closure_unconfirmed_sealed` (a closure signal whose window ends in the sealed period leaves the segment listed, flagged) confirmed | §1 |
| Q-M10A2-5 | a Form 25 alone closes nothing; option (b) is decided after the full L1+L2 counts | §1 |
