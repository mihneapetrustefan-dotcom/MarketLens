# M10A2 — Gate G1 addendum (verbatim)

Pasted by the owner on 2026-12-16 after Gate G1. It becomes part of the M10A2 prompt (`MISSION_PROMPT.md`), which
stays unchanged. Reproduced verbatim below.

---

G1 review complete. Architect decisions (owner-approved 2026-12-16, "da la toate"). This addendum becomes part of the M10A2 prompt.

1. Q-M10A2-1: keep the class-aware rule (option a). Record Q-M10A-7 as superseded by Q-M10A2-1 in the prereg DRAFT.
2. Q-M10A2-2: keep the `multi-class-ambiguous` exclusion implemented now. In the prereg DRAFT, record option (c) as the planned M10B rule (one event on the member class with the highest 60-session median dollar volume on T-1, point in time). Do not implement (c) now. No hash.
3. Q-M10A2-3: accept. Additionally, label every secondary-family (static-reference) month before 2019-07-01 as "survivorship-biased: descriptive only, never a gate input". The label must appear in the v3 evidence report and the prereg DRAFT, and the stage-gate evaluator must refuse those months as gate inputs (test it).
4. Q-M10A2-4: confirmed.
5. Q-M10A2-5: confirmed. Option (b) is decided after the full L1+L2 counts.
6. G1-6 (new Part B check): on the sample, for every delisted or acquired name, report the closure mix: rule (a), rule (b), `coverage_gap`, `closure_unconfirmed_sealed`. Then verify, with evidence from backtest-v2 on the sample, what happens to a position whose bars end while its segment is still open (coverage gap). It must receive delisting-return-v1 treatment, or a documented conservative loss rule. If it does not, that is a defect: fix it in Part B with tests, following version discipline (new id if persisted outputs exist), and show the before/after on the sample.
7. G1-7: the independent review must explicitly confirm, with code references and a test, that no daily `bars-v2-asof` series can reach any engine path after the `returns_v2.require_v2_scope` widening. Only the minute pairs may use v2 scope.
8. G1-8: add the 5 protected untracked files to `.git/info/exclude`. This file is local, never committed and never pushed. Take the paths only from `git status --porcelain`; never open the files. Then confirm that `git status --porcelain` no longer lists them. Record this in CHECKPOINT.md (without content).
9. G1-9: do not fetch every 10-Q. Report the coverage-gap frequency on the sample, plus the estimated request cost and battery sessions for fetching every 10-Q from 2019-06-15, as an owner option for later.
10. G1-10: no backfill of any kind in this mission. In 00_MISSION_REPORT.md, state the post-merge order for the owner: finish the allowed steps on `main`, then the v3 steps per RUNBOOK_RESEARCH_BACKFILL_V3.md. Warn that the SEC rate limit is shared, so no two SEC-calling processes may run at the same time.

Everything else stays as written: budget caps §8.2, sample §8.3, outputs §8.4, sync/review/scan/pre-push summary §8.5, stop for `APPROVE M10A2 PUSH`. O-M10A2-1 stays untouched.

APPROVE M10A2 PART B
