# Event study v2 — specification (M10A A5/A6)

Status: **implemented and tested on synthetic data only**; never run on real data in M10A.
Code: `src/research_store/event_clock.py`, `events_m10.py`, `subtypes.py`, `returns_v2.py`,
`stats_v2.py`, `event_study_v2.py`. Tests: `tests/research_store/test_m10a_event_study.py`,
`test_m10a_bars_returns.py`. Version labels are stored with every output.

## 1. Events (`event-types-m10-v1`, E5)

| Type | 8-K items | Hypotheses |
|---|---|---|
| earnings | 2.02 | volatility |
| management | 5.02 | direction, volatility |
| mna | 1.01, 2.01 | direction, volatility |
| bankruptcy-restructuring | 1.03, 2.05 | direction, volatility |
| restatement | 4.02 | direction, volatility |

* One event per (filing, type); an 8-K/A attaches to its original (M09 `same-cik-same-period-v1`),
  never a new event; an unlinked amendment is counted and dropped.
* The security: the one universe-v2 member among the filing's CIKs on the event's first
  reaction session (`no-universe-member`, `co-registrant-ambiguous` otherwise).
* Subtypes (E6, `subtype-rules-v1`) only for 5.02 and 1.01/2.01; fields and rule ids only;
  `unclassified` when nothing matches. Subtype results are **exploratory**.

## 2. Clock (`exchange-calendar-v1`, `decision-time-v1`, `entry-variants-v1`)

Regular session 09:30–16:00 America/New_York (13:00 on early closes), NYSE holidays from
`src/marketdata/calendar.py` plus the unscheduled closures 2018-12-05 and 2025-01-09.
Decision D = SEC acceptance + 2 minutes. No trading outside the regular session.

| Variant | Entry | Bars |
|---|---|---|
| A | D + 5 min if D is inside a session and D + 5 min is before the close; otherwise the next session's open + 5 min | minute |
| B | the first regular open strictly after D | daily (open) |
| C | the session's open + 30 min, for the first session where that is at or after D | minute |

Entry price: B = the daily open (volume > 0); A/C = the open of the first minute bar of the entry
session starting at or after the entry time with volume > 0 (never a later session). Missing →
excluded (`no-entry-bar`, `no-minute-entry-bar`). SPY enters by the same rule.
Horizon h ∈ {1, 3, 5, 10}: the entry session is session 1; the exit is the h-th close.

## 3. Worked examples (each is a test)

| Case | Acceptance (UTC) | ET | A entry | B entry | C entry |
|---|---|---|---|---|---|
| pre-market | 2020-03-02 12:00 | 07:00 EST | 03-02 09:35 | 03-02 09:30 | 03-02 10:00 |
| intraday | 2020-03-02 15:00 | 10:00 EST (D 10:02) | 03-02 10:07 | 03-03 09:30 | 03-03 10:00 |
| late intraday | 2020-03-02 20:56 | 15:56 EST (D 15:58) | 03-03 09:35 (16:03 is after the close) | 03-03 09:30 | 03-03 10:00 |
| after close (summer time) | 2020-07-01 20:30 | 16:30 EDT | 07-02 09:35 | 07-02 09:30 | 07-02 10:00 |
| holiday (Good Friday) | 2021-04-02 15:00 | 11:00 EDT | 04-05 09:35 | 04-05 09:30 | 04-05 10:00 |
| early close | 2019-07-03 16:56 | 12:56 EDT (D 12:58) | 07-05 09:35 (13:03 is after the 13:00 close) | 07-05 09:30 | 07-05 10:00 |
| DST week | 2020-03-06 22:00 | Fri 17:00 EST | — | Mon 03-09 09:30 EDT = 13:30Z | — |

## 4. Returns (`return-convention-v1`, `delisting-return-v1`)

Raw `bars-v2-asof` bars and corporate actions v2, read through the sealed as-of reader;
adjustments are applied on read. Actions effective on the entry session are already in the
entry price; later ones apply at their session's open (splits scale shares, cash dividends add
cash, spin-offs are valued at the new symbol's ex-date close or the return is missing). When
the security stops trading inside the window, the terminal value is the documented merger
consideration or redemption; otherwise the return is **missing with a reason, never zero**.
M09 `bars-v1-unscoped` bars are refused (`ScopeError`).

## 5. Abnormal returns and volatility

* **Primary**: market-adjusted AR = R_i − R_SPY (same entry, same exit). BHAR = Π(1+r_i) − Π(1+r_m)
  (equal to AR here, both are buy-and-hold); CAR = Σ daily (r_i − r_m) along the path.
* **Robustness**: market model, α and β by OLS on daily returns of sessions [−250, −30] before
  the entry, ≥ 120 paired days, read at the decision time (PIT); AR_mm = R_i − (α·h + β·R_SPY).
* **Volatility**: |AR| and the realized-volatility ratio (sd of the h daily returns / sd of the
  60 daily returns before entry; h ≥ 3). Naive baseline `naive-abs-move-v1`: the mean
  |market-adjusted h-session move| over non-overlapping windows in [−250, −30] (≥ 10 windows, PIT).
* **Walk-forward** (`vol-walk-forward-v1`): for events of year Y, k = median(|AR| / naive) over
  events of earlier years (≥ 30); prediction k × naive. MAE improvement = |e_naive| − |e_model|
  per event; mean, SE clustered by event date, 95% CI.

## 6. Overlap (`event-overlap-v1`)

Clustering: a later event of the same security whose entry is within 2 sessions of a kept
event is clustered into it (excluded, counted). Contrary-event rule (`contrary-event-v1`): a
later event of another type inside the horizon flags a confound (no sign is assumed). Flags:
`confound:earnings-within-1-session`, `confound:multi-type-filing`.

## 7. Statistics (`stats_v2`, standard library)

Per (type, horizon) and family: CAAR (mean AR), SE clustered by event date (CR1), t and p from
Student's t with G−1 df, 95% CI, median, share positive, per-year means and the share of
years with the overall sign, Cohen's d with a 95% CI, BHAR and CAR means, the market-model mean
and p, the number of confounded events, and exclusions by reason. Volatility: the walk-forward
MAE improvement with CI and p. Holm (over the family) and the deflated Sharpe are applied by
the stage gate (`scripts/research_stage_gate.py`). Every summary is registered in
`rs_variant_registry` **before** it is computed (E10); the engine refuses without a registry.

## 8. Holdout seal (E9)

Development 2016-01-01..2025-11-30; holdout 2025-12-01..2026-11-30 (sealed); nothing after.
A development event whose horizon crosses into the holdout is **excluded** for that horizon
(`holdout-horizon-v1`), never truncated. Holdout prices are refused by the reader unless the
store holds the one unseal for the exact pre-registration hash. Tested with planted holdout rows.

## 9. Run kinds

`sample` (Part B: the sample store only, development dates, every output labelled
`SAMPLE: NOT EVIDENCE`), `development` and `holdout` (M10B: need the recorded pre-registration
hash equal to the committed file; holdout also needs the unseal). See `src/research_store/prereg.py`.
