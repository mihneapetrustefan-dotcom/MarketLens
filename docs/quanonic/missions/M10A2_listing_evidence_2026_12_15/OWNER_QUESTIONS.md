# M10A2 — Owner questions

Choices this mission's prompt does not settle. Each has options, costs and a recommendation; nothing is decided on the
owner's behalf. "Blocks" names the first step that needs the answer.

## Decisions taken during the mission

| # | Question | Decision |
|---|---|---|
| Q-M10A2-A0 | A0.2 found the working tree differing from §5.2: (1) the 5 known protected untracked files are not git-ignored; (2) the M10A post-push records were not uncommitted but in a local commit `9eecbb0` (never pushed), so the stash route had nothing to carry | **OWNER DECISION (2026-12-15): option (a)** — the protected files are known exclusions (never opened or staged); on the new branch the two record files were written with their `9eecbb0` content (`git show`, no cherry-pick) plus post-merge rows and committed as `M10A: post-merge mission records` (`b614ff1`) |
| Q-M10A2-1 | Q-M10A-7 against the class-aware rules | **OWNER DECISION (2026-12-16, G1 addendum item 1): option (a)**, the class-aware rule stays; Q-M10A-7 is recorded as superseded by Q-M10A2-1 in the pre-registration DRAFT |
| Q-M10A2-2 | Events of multi-class issuers | **OWNER DECISION (2026-12-16, item 2)**: the `multi-class-ambiguous` exclusion stays implemented; option (c) (one event on the member class with the highest 60-session median dollar volume on T−1, point in time) is recorded in the pre-registration DRAFT as the planned M10B rule; (c) is not implemented now; no hash |
| Q-M10A2-3 | Pre-2019 delistings have no segments | **OWNER DECISION (2026-12-16, item 3): accepted**; in addition every secondary-family (static-reference) month before 2019-07-01 carries the label "survivorship-biased: descriptive only, never a gate input" in the v3 evidence report and the pre-registration DRAFT, and the stage-gate evaluator refuses those months as gate inputs (tested) |
| Q-M10A2-4 | `closure_unconfirmed_sealed` conservative rule | **OWNER DECISION (2026-12-16, item 4): confirmed** |
| Q-M10A2-5 | A Form 25 alone closes nothing | **OWNER DECISION (2026-12-16, item 5): confirmed**; option (b) is decided after the full L1+L2 counts |
| G1-6 … G1-10 | New Part B checks and records (closure mix and the backtest treatment of a position whose bars end inside an open segment; the `bars-v2-asof` daily-series confirmation in the review; the local exclude file; coverage-gap frequency and the every-10-Q option cost; no backfill, post-merge order) | **OWNER DECISION (2026-12-16)**: verbatim in `MISSION_PROMPT_G1_ADDENDUM.md` |

## Open questions (as raised at G1; all decided above on 2026-12-16)

| # | Question | Blocks | Recommendation |
|---|---|---|---|
| **Q-M10A2-1** | **Conflict (prompt §3 special check): the accepted Q-M10A-7 rule "one security per class title sharing the issuer's listing interval" against the class-aware rules of §6, where each listed common class is its own segment with its own interval** | the M10B pre-registration (universe definition); nothing in Part B | **keep the class-aware rule (implemented)**: Q-M10A-7 was a fallback for covers whose classes could not be told apart; `dei-cover-v2` tells them apart, and a shared interval would keep a class listed after it alone was delisted |
| Q-M10A2-2 | How an 8-K attaches to an issuer with several member classes on the session (GOOGL/GOOG, BRK.A/BRK.B) | the M10B pre-registration | until decided: exclude as `multi-class-ambiguous` (implemented, fail closed, counted). For M10B: (c) one event on the class with the highest median dollar volume on T−1 (point in time); see below |
| Q-M10A2-3 | Issuers delisted before mid-2019 have no tagged cover, so neither family has segments for them | the secondary family's 2016–2019 months (survivorship) | accept for M10B: the primary (strict) family starts 2019-07 and is unaffected; the secondary family is labelled with this limit; revisit with option (b) counts (WP8) |
| Q-M10A2-4 | `closure_unconfirmed_sealed`: a closure signal whose 120-day window ends after 2025-11-30 leaves the segment listed (flagged), never closed from sealed evidence | nothing | confirm the conservative rule (implemented); the bar rules drop a security that stopped trading |
| Q-M10A2-5 | A Form 25 / 25-NSE alone (no 8-K 2.01/3.01) never closes a segment (`form25-unconfirmed`): most Form 25s concern notes or preferred lines; the next complete 10-K cover closes the class by rule (a), dated by that Form 25 | nothing | confirm (implemented); decide option (b) after the full L1+L2 counts (Q-M10A-15) |

### Q-M10A2-1 — Q-M10A-7 against the class-aware rules

**Context.** M10A accepted Q-M10A-7 (owner, 2026-12-15, "da la toate"): multi-class issuers get one security per class
title, all sharing the issuer's listing interval (`multi-class-shared-interval`). That rule existed because `dei-cover-v1`
could not tell the classes apart. M10A2 §6 requires class-aware segments: each listed common class opens and closes
on its own evidence (WP4), with its own symbol and exchange history.
**Conflict point.** A class delisted while another class of the same issuer stays listed (a class collapse, a
conversion) keeps its own interval under §6, but would share the issuer's interval under Q-M10A-7.
**Implemented.** The class-aware rule (§6). Nothing was chosen silently: raised here and at gate G1.
**Options.** (a) class-aware intervals (implemented); (b) a shared interval per issuer for multi-class issuers.
**Recommendation.** (a).

### Q-M10A2-2 — events of multi-class issuers

**Options.** (a) exclude (`multi-class-ambiguous`, implemented; GOOGL/GOOG and BRK.A/BRK.B events never enter);
(b) one event per member class (the same filing counted twice, correlated); (c) one event on the most liquid member
class on T−1 (median dollar volume of the 60 sessions; point in time). **Recommendation:** (c) for M10B, written in
the pre-registration before its hash; (a) stays until the owner decides.

## Open questions raised in Part B (2026-12-16)

| Id | Question | Affects | Until decided |
|---|---|---|---|
| Q-M10A2-6 | `class-key-v2` leaves a dangling "of" when the amount precedes the par wording ("Common Stock of 50 cents par value" → `common-of`) | a false class split if one issuer's covers switch between that wording and another (one segment closes by rule (a) and a new one opens) | nothing changes: on the live sample it is 1 CIK (JCP), 3 of 1,419 class rows, one consistent key, no split, no membership effect; recorded in the technical debt register |

### Q-M10A2-6 — the dangling "of" in `class-key-v2`

**Evidence (VERIFIED on the live sample).** JCP's covers title the class "Common Stock of 50 cents par value"; the
par-wording pattern removes "50 cents par value" and keeps "of", so the key is `common-of` (kind `common`, one segment).
No other key in the sample's 1,419 class rows has a dangling "of" (the other "-of-" keys are wording such as
"guarantee of"). **Why not fixed in M10A2.** The fix changes `class-key-v2` output for such titles, and segment ids
carry the class key: version discipline needs `class-key-v3` and a new master version (segments re-keyed, the
`security-master-v3` builds superseded and refused), which this mission's scope does not decide alone.
**Options.** (a) fix before the first full v3 master build on `main` (new class-key and master versions; the sample
outputs are superseded); (b) keep and measure the full-market rate of such keys with the first full build, fixing
only if a split appears; (c) keep. **Recommendation.** (a) if the full build is still ahead (it is: no backfill in
this mission, G1-10), otherwise (b).

**Update (2026-12-16, §8.5 independent review).** The reviewer confirmed a wider defect of the same kind (F2: word
order, `shares of`, `of beneficial interest`, exchange dash suffixes, bare `par` and `class X shares` also split or
mis-kind one class). Under the prompt's §8.5 instruction (fix every confirmed defect), it is fixed by option (a):
`class-key-v3` with superseded `class-key-v2` builds refused (`CHANGE_MANIFEST.md`); the sample builds were remade
(JCP re-keyed `common-of` -> `common`; no count changes). **No owner decision is needed**; listed for awareness. The
same applies to review F1 (`rule-b-chronological-v1`), whose known consequence is recorded in the technical debt
register.
