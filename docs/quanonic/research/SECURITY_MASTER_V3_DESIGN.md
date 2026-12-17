# Security master v3 — class-aware listing evidence (M10A2)

**Status:** implemented and tested offline in M10A2 Part A (synthetic fixtures and hand-written public-form cover
snippets only; **NOT VERIFIED** on live data until the M10A2 Part B sample). It replaces `security-master-v2`
(`SECURITY_MASTER_V2_DESIGN.md`, kept as the record of v2). Research outputs stay local; nothing here is
published or read by the production pipeline.

## 1. Why v3

The M10A Part B sample (Q-M10A-15, findings F-B1..F-B4) showed that the v2 listing evidence could not tell a
company's common stock from its notes, preferred shares and rights:

* Form 25 / 25-NSE, 15-12B, 8-A12B and CERT\* forms carry no class, and most of them concern notes or preferred
  lines: the v2 master cut JPM into several segments, gave PG a gap and closed XOM on an 8-K item 3.01 about notes;
* the positional R1 cover parser (`dei-cover-v1`) misaligned multi-class covers (XOM had no class title; PG paired
  the note symbol `PG20` with the common title);
* footnote marks (`*`) and a replacement character became ticker links; META's par-value wording made two classes;
* a reused ticker (Sprint `S` / SentinelOne `S`) joined two issuers' bars (F-B2), and bar validation was not enforced.

v3 reads **per-class cover facts aligned by XBRL context**, keys classes from their own titles, builds **one
segment per listed common class**, closes a segment only on positive evidence inside a **coverage** window, and
scopes bars to the segment. The v2 tables and rows stay in the store, unchanged and labelled superseded; the v3
engines refuse them.

| Rule | Version id | Module |
|---|---|---|
| Per-class cover parser | `dei-cover-v2` | `cover_v2.py` |
| Symbol validity | `symbol-validity-v1` | `symbols.py` |
| Class key and kind | `class-key-v3` (replaced `class-key-v2` after the M10A2 independent review, F2) | `class_key.py` |
| Segments, closures | `security-master-v3` with `rule-b-chronological-v1` (review F1); every build records its rule set, and a build made under other rules is superseded and refused | `security_master_v3.py` |
| Coverage | `cessation-coverage-v1` | `coverage.py` |
| Store tables, readers | `research-store-v3`, `evidence-seal-v1` | `schema_v3.py`, `reader_v3.py` |
| Bar windows | `bars-window-v2` (scope `bars-v3-segment`) | `bars_v3.py` |
| Bar validation | `bar-validation-v2` | `bars_v3.py`, `universe_v3.py` |
| Universe | `universe-v3` | `universe_v3.py` |
| Subtype targets | `subtype-scope-v3` | `backfill_v3.py` |
| Seal date parsing | `seal-date-ny-max-v1` (same seal id, strictly stronger) | `holdout.py` |

## 2. `dei-cover-v2` — per-class cover facts

Sources, in order: the filing's XBRL instance (`<primary>_htm.xml`), then the inline-XBRL primary document. A
document with a DTD or entity declaration is refused before parsing (fail closed; no new dependency). Facts read per
class: `dei:Security12bTitle`, `dei:Security12gTitle` (non-exchange evidence), `dei:TradingSymbol`,
`dei:SecurityExchangeName`, `dei:NoTradingSymbolFlag`.

Alignment is by **context**, never by position: one group per class-of-stock member (`context-member`), one for a
context without dimensions (`context-default`). A fact whose class cannot be resolved is attached only when the cover
has exactly one class (`single-class`); otherwise it is `unaligned` (evidence only, never a member). A group with two
different values of one concept is unaligned. A `LegalEntityAxis` line is `other-entity` (a co-registrant).

Every parsed filing gets one `filing` row with its **cover state**: `classes` (at least one aligned 12(b) class);
`no-12b` (the 2019 cover-tagging concepts present, no 12(b) title: nothing exchange-listed); `unaligned-only`; `none`
(no cover tags, missing or refused). Only `classes` and `no-12b` can show that a class is absent. Rows carry CIK,
accession, form, filing date, acceptance, `knowable_at` (the acceptance when L2 gave it, never earlier), the raw
title / symbol / exchange, the alignment, the source and the parser version. Exchange display names are mapped to the
codes of `listing-forms-v1` (for example `The Nasdaq Stock Market LLC` → `NASDAQ`); unknown names stay `OTHER`.

Targets (`cover-selection-v2`): the `cover-selection-v1` targets (every 10-K from 2019-06-15 and the first 10-Q after
each listing event of the CIK) plus, for **every** CIK, its first 10-K or 10-Q from 2019-06-15. v1 added that first
cover only for a CIK without listing events, so a CIK whose listing forms all came after its covers and that filed no
10-K after 2019-06-15 (acquired in late 2019 or early 2020) had no cover at all (found by the synthetic run, §12).
The documents are named after the filing's primary document, which only L2 (submissions) gives; L2 fetches the CIKs
with a listing form since 1996, so `sec-cover-v2` first fetches the submissions of target CIKs without an L2 row
(`submissions-for-covers`: the L2 function and arguments, the same rows, table and checkpoint scope; one request per
CIK).

## 3. Symbols and segments

**`symbol-validity-v1`.** 1–5 ASCII letters with at most one 1–2 letter class suffix after `.` or `-`
(canonical `BRK.B`). Rejected with a reason and kept as evidence: `empty`, `placeholder` (`*`, `N/A`, dashes),
`non-ascii` (U+FFFD), `non-printable`, `contains-space`, `too-long`, `unclassifiable` (note symbols such as `PG20`).

**`security-master-v3`.** A security is a **segment** of one listed **common** class: `sm3:<cik10>:<class_key>:s<n>`,
half-open `[listed_from, listed_to)`. Preferred, depositary, notes, warrants, rights, units and other kinds never get
segments (they are counted as evidence).

* **Open** (`cover-listing`): the first cover in the evidence that lists the class with an aligned 12(b) title. A
  cover **lists** a class only when its line shows a valid symbol or a known exchange (not `OTHER`): a line with
  `NoTradingSymbolFlag` and no symbol, or with `*` / `*` or `N/A` after a delisting (the JCP pattern), shows a
  registered class that is not exchange-traded (`no-trading-symbol`, `no-valid-symbol-or-exchange`). The first segment has
  `listed_from = None` (listed before the evidence); a re-listing starts at its cover's filing date
  (`relisting-cover-upper-bound`). Knowable at the opening cover.
* **Renames** (a new valid symbol on a later cover of the same CIK and class key) and exchange changes are runs of the
  segment's symbol and exchange histories (`rs_listing_attributes_v3`); they never close it. Links are keyed by
  (CIK, class key, segment): a symbol reused by another issuer is another segment and another bar series.
* **Close**, only by:
  * (a) `absent-from-cover`: a later **complete** cover (state `classes` or `no-12b`, no unaligned 12(b) row),
    inside coverage (§5), that no longer lists the class. Dated by a Form 25 / 25-NSE filed between the last listing
    cover and this one (`form25-plus-10`), else by this cover's filing date (`absence-cover-upper-bound`);
  * (b) `item-201-301-no-cover`: an 8-K with item 2.01 or 3.01 after the last listing cover, no later cover listing
    the class within 120 days, and that window covered. Dated by a Form 25 within [−30, +120] days of the 8-K
    (`form25-plus-10`), else the 8-K filing date (`item-8k-filed-date`); knowable at the end of the 120-day window
    (New York end of day). **`rule-b-chronological-v1`** (M10A2 independent review F1): "the last listing cover" is
    the last one known when the window ends. Rule (b) is decided in filing order, before each later cover; a cover
    filed after the window ended no longer erases the closure (the earlier rule looked only at signals after the last
    listing cover of the whole evidence: a look-ahead toward survivors). That later cover opens a new segment
    (`relisting-cover-upper-bound`). Consequence: an issuer whose next cover comes more than 120 days after an 8-K
    2.01 or 3.01 (with no periodic filing in between) is closed until that cover; counted on the sample.
* Forms 25, 25-NSE, 15-\*, CERT\* and 8-A12B are **evidence only**: they date a closure, never cause one. Form 25 + 10
  days is the dating rule (`listing-effective-v1`, consistent on the M10A sample).
* **Seal.** A development build reads only evidence knowable by 2025-11-30 (§6). A segment with a closure signal whose
  120-day window ends after that cutoff gets a `closure_unconfirmed_sealed` version, knowable at the cutoff. It stays
  listed (flagged in the universe inputs); it is never closed by reading sealed evidence. This is the conservative
  rule: at worst a security that really ceased trading stays a candidate, and the bar rules (no prior bar, liquidity,
  `bar-validation-v2`) remove it from the universe.
* **Families.** `strict` (primary, stated from 2019-07; Q-M10A-5, owner-approved 2026-12-15, provisional): versioned
  rows, each knowable when its evidence was. `static-reference` (secondary, labelled): the final row of every segment,
  read regardless of the cutoff (a named relaxation). CIKs with no tagged cover (delisted before mid-2019) get no
  segment in either family (owner question Q-M10A2-3).

## 4. `class-key-v3`

Key and kind come from **one** fact's own title (point in time: nothing later is read). The title is normalized
(NFKC, case, quotes and dashes), par-value and nominal-value wording is removed (also a bare `$.01 par`), a dash suffix
naming an exchange is removed (`- NYSE`), the head phrase is cut at the first `,` `;` `(` or linking word (keeping a
following `class X` / `series X`), generic share words become `common` (also `shares of beneficial interest` and
`class X shares`), a leading `shares of` and a dangling `of` are dropped, and every `class X` / `series X` designator
moves to the front. So `Class A Common Stock`, `Common Stock, Class A` and `Shares of Class A Common Stock` share the
key `class-a-common`. `class-key-v2` (M10A2 Part A) gave such wordings different keys, which closed a segment by
rule (a) and opened another when an issuer's covers changed wording (independent review F2; Q-M10A2-6).
Kinds, first match wins: `unit`, `warrant_or_right`, `preferred_or_depositary`, `notes_or_debt`, `other` (fund-like),
`common`, `other`; a missing title is `untitled`. Only `common` can be a member. Keys: `common`, `class-a-common`,
`class-c-common`; other kinds are prefixed (`preferred-…`, `notes-…`). META's two par wordings give one key.

## 5. `cessation-coverage-v1`

A closure is allowed only inside a covered window of the CIK: the window starts on or after 2019-06-15; every SEC
full-index quarter it touches ended `done` in the L1 listing step; and every 10-K / 10-Q of the CIK filed in it has a
fetched, informative cover. Otherwise the segment records `coverage_gap:<reason>` (`before-cover-tagging`,
`index-quarter-missing`, `periodic-cover-not-fetched`, `periodic-cover-uninformative`) and stays open: **a gap never
closes a segment**. Known consequence: `cover-selection-v1` does not fetch every 10-Q, so rule (b) cannot confirm a
closure when the issuer files an unfetched 10-Q inside the 120 days; rule (a) then closes the segment at the next
complete 10-K cover (dated by the Form 25 when one exists). The WP9 evidence tables count these gaps by reason.

## 6. Store, readers and seals (`research-store-v3`)

Seven additive, append-only tables (`rs_sec_cover_facts_v2`, `rs_security_master_v3`, `rs_listing_attributes_v3`,
`rs_bars_daily_v3`, `rs_bar_validation_v2`, `rs_universe_v3_members`, `rs_universe_v3_counts`), one writer each
(`src/research_store/writer.py`, declared in `table_owners.py`). No v1 or v2 table changes: the raw facts of the
steps allowed on `main` (8-K tables, `rs_sec_filing_index`, `rs_listing_events`, `rs_corporate_actions_v2`) are read,
never rewritten (prompt §4.3).

`ResearchStoreReaderV3.as_of_v3(T)` filters every query by `knowable_at <= T`. **`evidence-seal-v1`:** the SEC
evidence of the master (covers v2, filing index, listing events, 8-K items) is returned only while the cutoff is
inside development (≤ 2025-11-30T23:59:59Z) unless an unseal for the exact pre-registration hash is verified.
**`seal-date-ny-max-v1`** hardens the holdout seal's date parsing: a datetime with an offset or time zone takes the
later of its written date and its New York date; epoch numbers, compact `20251130` and SEC acceptance stamps are
refused; a range whose start seals after its end is refused (review F5). Prices keep `guard_range` / `guard_rows`.

**Development-only reads (review F4).** Without a verified unseal, the view's other evidence reads (`filing_index`,
`listing_events`, `item_filings`, `filing_documents`) and the master reads return only rows knowable by
2025-11-30T23:59:59Z whatever the view's cutoff (an engine reads at the run time); `bar_series_v3` counts
development sessions only; the `static-reference` reads refuse a build whose evidence reaches past development.

## 7. `bars-window-v2`

One request series per (segment, symbol run), raw, SIP, with the vendor `asof` = the run's last day:

* the first run starts **90 calendar days before the first link** (the run's `valid_from`; else, strict, the filing
  date of the opening cover; static-reference, 2016-01-01);
* a later run (rename) starts the day after the last cover that still showed the previous symbol, so the uncertain
  rename date is covered by both series;
* a run ends the day before its `valid_to`; the last ends the day before `listed_to`, or at the evidence date;
* `asof` = the filing date of a cover that showed the run's symbol for this segment (`last_seen` of the build's row):
  the vendor's symbol map identified the segment's entity that day. A later day can map nothing (a rename such as
  FB→META, a delisting not yet closed by the evidence, an acquisition behind the seal) or another issuer (symbol
  reuse); found by the synthetic run (§12). `asof` never moves the window;
* bars outside the window are **not stored** (counted as `outside_window`); a bar is never attached to another segment.
  The merger-consideration price lookup (`close_by_symbol_v3`) reads a symbol's bar only inside a series window.

## 8. `bar-validation-v2`

Checks walk each security's series session by session and keep the **first failing session**; the security fails
from that session on (sticky). A check at session s uses bars up to s and corporate actions effective by s, and
membership on T reads failures at or before T−1, so the outcome is point in time.

| Check | Fails when |
|---|---|
| `non-positive-price` | an open, high, low or close ≤ 0 |
| `zero-volume-run` | 5 sessions in a row with zero volume |
| `low-session-coverage` | fewer than 30 bars in the 60 sessions ending s (walked to the end of the requested window) |
| `unexplained-discontinuity` | a split-like close ratio (a drop near 1/1.5, 1/2 … 1/100, or a rise near 2 … 100, ±3%) with no split action effective in the 3 sessions up to s |
| `boundary-discontinuity` | the same across a symbol-run boundary (symbol-reuse signature) |
| `cross-series-mismatch` | two runs differ by more than 1% on an overlap session |
| `symbol-echo`, `outside-window` | the vendor returned other symbols or out-of-window bars (fails from the first bar) |

Non-failing findings: `large-move` (≥ 1.8× not split-like: crashes are kept) and `explained-split`. Known limit (fail
closed, counted): a genuine move whose ratio happens to be split-like with no split action fails. The vendor-anomaly
checks fail a series from its first bar: an exclusion based on the response, not on prices after the date.

## 9. `universe-v3` and the families

A segment is a member on session T when, as of the T−1 close (+ bar lag): a segment covers T−1
(`closure_unconfirmed_sealed` counts, flagged); its kind is `common`; its exchange on T−1 is NYSE, NASDAQ or AMEX (or
`MULTI`, several of them); it has a valid symbol on T−1; `bar-validation-v2` has no failure up to T−1 and the series
has bars; its T−1 raw close is ≥ $5, it has ≥ 50 bars in the 60 sessions, and the median dollar volume is ≥ $5M.
Members and per-reason counts are stored per session with the family and its label (`primary` / `secondary`). The
strict family is refused before 2019-07-01. Superseded rows (`security-master-v2`, `universe-v2`, `bars-v2-asof`,
`bar-validation-v1`) are refused.

The engines attach an 8-K to the universe member of its CIK; a CIK with **several member classes** on the session is
excluded as `multi-class-ambiguous` (fail closed; owner question Q-M10A2-4 and the Q-M10A-7 conflict, §11).

## 10. Option (b) counts and evidence tables

* `option-b-counts-v1` (WP8): read-only counts of Form 25 / 25-NSE / 8-A12B filings per year (development evidence),
  those on issuers with a common segment, closed segments without a corroborating Form 25, and the SEC request and
  6.5-hour session estimate of fetching those documents (1 request with a known primary document, 2 otherwise, at
  ≤ 8/s). Option (b) itself is **not implemented** (Q-M10A-15).
* `research-evidence-v3` (WP9): members per month by family, the first non-empty month, segments per issuer,
  closures (a)/(b) and their dating, `coverage_gap` and `closure_unconfirmed_sealed` counts, bar-validation failures
  by reason, universe reasons. Counts only.

## 11a. Synthetic end-to-end run (Part A close)

`tests/research_store/m10a2_synthetic_world.py` builds one synthetic store per logic with the same raw facts (twelve
invented issuers, one per §8.3 pattern) and runs the M10A logic (`dei-cover-v1` → `security-master-v2` →
`bars-v2-asof` → `universe-v2`) and the M10A2 logic (`dei-cover-v2` → `security-master-v3` → `bars-window-v2` →
`bar-validation-v2` → `universe-v3`). `test_m10a2_synthetic_e2e.py` asserts every §8.3 expectation on the M10A2 side
and the M10A failures on the other. The before/after tables are in the M10A2 mission folder
(`evidence/A_SYNTHETIC_BEFORE_AFTER.md`). The run found four defects in the first M10A2 version, fixed before any v3
output existed in any store (so the ids are unchanged): a cover line with `*` / `*` kept a delisted class listed;
`cover-selection-v1` gave a CIK whose listing forms all came later no cover; issuers without an L2 row got no cover;
and a series asked the vendor as of a day its symbol no longer mapped (renames, unclosed delistings).

## 11. Compatibility and open points

* Backfill steps allowed on `main` (§4.3) keep their schema, keys and meaning; v3 only reads them.
* Version mapping (old → new), all with old outputs kept and refused by the new engines: `dei-cover-v1` →
  `dei-cover-v2` (targets `cover-selection-v1` → `cover-selection-v2`); `class-key-v1` → `class-key-v2`; `security-master-v2` → `security-master-v3`; `bars-v2-asof` →
  `bars-v3-segment` (`bars-window-v2`); `bar-validation-v1` → `bar-validation-v2`; `universe-v2` → `universe-v3`;
  `subtype-scope-v2` → `subtype-scope-v3`; `stage-gate-e11-v1` → `stage-gate-e11-v2`.
* **Conflict with Q-M10A-7** (accepted: "one security per class title sharing the issuer's listing interval"): v3
  gives each listed common class its **own** segment and interval. The class-aware rule is implemented; the conflict is
  raised at gate G1 (M10A2 `OWNER_QUESTIONS.md`).
