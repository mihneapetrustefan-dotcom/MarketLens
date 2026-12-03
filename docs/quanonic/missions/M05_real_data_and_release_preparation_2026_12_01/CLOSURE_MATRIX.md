# M05 — Closure matrix

Evidence tags: VERIFIED (checked on the real copy or statically), TESTED (hermetic test in a disposable copy),
OWNER DECISION. Status words: implemented locally / committed only locally / **not deployed**.

| Item | Status | What | Evidence | Tag | Remaining |
|---|---|---|---|---|---|
| **QB-010 remainder** (O-M04-6) | CLOSED | every `uses:` (56 references, 3 actions) pinned to a 40-hex commit SHA with its tag as a comment; tags resolved with `git ls-remote` (lightweight tags; exact releases v4.4.0, v5.6.0, v4.6.2) | `tests/safety/test_m05_action_pinning.py` (5 tests); `STATIC_CHECKS.md` N1, N2, B1 | TESTED, VERIFIED | nothing deferred; re-resolve on the release day if wanted (owner) |
| **QB-095 remainder** (O-M04-10) | CLOSED | `TradingLoop._model_governance` and `promote_model.py` select by (label name, label version) = `SELECTION_LABEL_NAME/VERSION` (`d5.abnormal_return` / `v1`); no match with other models present, or an empty pin → fail closed with a message; no fallback | `tests/safety/test_m05_model_selection_pin.py` (14 tests); trading 242 + modeling 262 tests green; `STATIC_CHECKS.md` N3 | TESTED | — |
| **QB-253 cause** (O-M04-2) | CLOSED (cause) | 18 redundant drafts = 10 proposal batches × one template proposing the same comparison per recurring error type; none run | `REAL_DATA_DIAGNOSTICS.md` §5 | VERIFIED (real copy) | remedy: O-M05-4 |
| **P4** real-data diagnostics | DONE | asset downloaded and verified; four read-only reports with the protected study excluded in SQL (prerequisite code change + 13 tests); pristine copy byte-identical after each | `REAL_DATA_DIAGNOSTICS.md`; `tests/safety/test_m05_protected_content.py` | VERIFIED, TESTED | O-M05-1, -2, -3, -9 |
| **P5** shadow rehearsal | DONE (with limits) | stages 1, 2, 3, 10–13 rehearsed (and 7–9 in error, I-2) on two copies; 92 tables compared; history guarantees held; no unexplained difference | `SHADOW_COMPARISON.md` | VERIFIED | stages 4, 5, 6, 14–16 and the gated ones not rehearsed; O-M05-5…8 |
| **P6** release and rollback plan | DONE (plan only) | `docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` | — | — | every step is the owner's |
| **P7** action pinning | DONE | = QB-010 remainder | as above | TESTED | — |
| **P8** model-selection pin | DONE | = QB-095 remainder | as above | TESTED | — |
| §7 prerequisite: report exclusions | DONE | `src/safety/protected_content.py`; `data_health_report.py` (counted D20 rows), `version_comparison_report.py` and `audit_duplicate_comparisons.py` (gaps) fixed; `uim.duplicate_count(extra_where=)` and `load_outcomes(exclude_sql=)` additive, defaults unchanged; review F2/F3 gaps fixed, re-run numbers identical | 13 tests; targeted 940 tests (+ the post-review run `m05review`) | TESTED | — |
