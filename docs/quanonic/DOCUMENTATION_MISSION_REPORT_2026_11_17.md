# Documentation mission report — 2026-11-17

> Final report of the "Complete documentation & knowledge architecture" mission. It records what
> was built, how it was validated against the implementation, what was found, and how the repository
> was preserved. **Final status: COMPLETE WITH DOCUMENTED GAPS** (§G).

## A. Documentation architecture

```
CLAUDE.md                                      project instructions for Claude Code (new)
README.md                                      one-line link to the suite added (CRLF preserved)
docs/quanonic/
  README.md                                    entry point, reading order, map, rules, evidence tags
  PRODUCT_AND_SYSTEM_OVERVIEW.md               what Quanonic is / is not; research vs signals vs execution
  SYSTEM_ARCHITECTURE.md                       packages, computed import graph, interfaces, ownership, fail-closed, versions, decisions
  DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md       lifecycle, every stage, HEAD-vs-local, all 27 workflows, publication
  SUBSYSTEM_REFERENCE.md                       28 packages + legacy modules, with production-connection status
  DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md      stores, conventions, identities, retention, immutability, 227 table declarations
  DATA_PROVENANCE_AND_SOURCE_CATALOG.md        providers, timestamps, credibility, prices/corporate actions, calendars
  QUANTITATIVE_RESEARCH_ARCHITECTURE.md        the research method end to end; performance monitoring
  POINT_IN_TIME_METHODOLOGY.md                 every temporal contract; exact exclusion constants; legacy defects L1–L6
  MODELING_AND_EVALUATION.md                   families, walk-forward-v1, eval-contract-v1, gate, promotion, fixture caveat
  SIGNALS_OUTCOMES_AND_ATTRIBUTION.md          signal lifecycle/thresholds, outcome v1 vs v2, attribution, memory
  EXPERIMENTS_AND_AUTONOMOUS_RESEARCH.md       experiment lab, autoresearch governance, challengers, pre-registration
  SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md   protected artifacts, D20 lock, boundaries, secrets, approvals, audit
  PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md   portfolio, risk, backtest, paper, execution, IBKR, kill switches
  DEVELOPER_SETUP_AND_ENVIRONMENT.md           environment, layout, venv, conventions, commands
  CONFIGURATION_AND_INTEGRATIONS.md            every variable by name with consumer and risk class
  TESTING_AND_QUALITY_ASSURANCE.md             framework, counts, categories, protected-data tests, current status
  OPERATIONS_AND_RUNBOOKS.md                   11 classified runbooks
  DEPLOYMENT_AND_RELEASE_GOVERNANCE.md         Actions architecture, publication protocol, B-1/B-2/B-3/B-6, rollback
  PROJECT_STATUS_AND_ROADMAP.md                maturity classification, open debt, dependency-ordered roadmap
  ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md 16 made decisions, 13 open owner decisions + other open items
  GLOSSARY.md                                  45 terms with code sources
  TRACEABILITY_MATRIX.md                       subsystem → source → files → tests → docs → reports → limitations
  LEGACY_DOCUMENTATION_MAP.md                  150 legacy files: category, status, git state, supersession, contradictions
  DOCUMENTATION_MISSION_REPORT_2026_11_17.md   this report
```

Each topic has one canonical page; others link to it. Legacy reports were not edited.

## B. Coverage report

| Area | Coverage | Where |
|---|---|---|
| `src/` packages | **28 of 28** + the 45 legacy top-level modules | [SUBSYSTEM_REFERENCE.md](SUBSYSTEM_REFERENCE.md), [TRACEABILITY_MATRIX.md](TRACEABILITY_MATRIX.md) |
| Scripts | all 73 inventoried; every scheduled one mapped to stage, arguments and tables | [DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md](DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md) |
| Workflows | **27 of 27** files named (validation: none unmentioned, none unknown) | Data flow §4 |
| Schema | 227 `CREATE TABLE` declarations in 44 source files, generated from code | [DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md](DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md) |
| Methodology identifiers | 25 versioned identifiers cited; **all 25 found verbatim in source** | Architecture §8, PIT page |
| Tests | 6,639 tests in 228 modules counted by a static discovery replica; per-package counts; 219 protected-data exclusions summarised | [TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md) |
| Environment variables | every name read in code or listed in `.env.example`/workflows | [CONFIGURATION_AND_INTEGRATIONS.md](CONFIGURATION_AND_INTEGRATIONS.md) |
| Legacy docs | 150 files | [LEGACY_DOCUMENTATION_MAP.md](LEGACY_DOCUMENTATION_MAP.md) |

## C. Accuracy report

**Verified directly in current source/configuration (examples of what was checked, not taken from
handovers):** package inventory and docstrings (422 modules); import graph (computed); all table
declarations and primary keys; workflow triggers, crons, concurrency groups, permissions, scripts,
secrets and variables (parsed); committed-vs-local workflow differences (`git show HEAD:`); CLI flags
of the key scripts; walk-forward and evaluation constants; validator thresholds; outcome horizons;
exclusion-reason constants; real-money refusal mechanism; environment-variable consumers; feature
catalogue; observation and canonical identity formulas; venv portability facts.

**Historical (REPORTED, not re-checked):** test results (6,639 OK, skipped=1 on the source laptop);
fixture model-quality numbers; production measurements quoted in docstrings (e.g. 2026-09-05 model
selection incident); TD-20 recovery figures; Polygon free-tier limits; IBKR billing behaviour;
capture maturity; CI/Actions behaviour; branch scheduling on GitHub.

**Unverified areas (NOT VERIFIED):** runtime behaviour of any stage on this laptop (nothing was run);
GitHub repository settings (default branch, Pages, rulesets); licence terms for redistributing
provider data; correctness of the not-audited subsystems (portfolio, risk engine, backtest, paper,
trading loop, IBKR adapter, attribution, memory, experiments, autoresearch, challengers, entity
resolution, event extraction) — documented from code and docstrings only.

**Contradictions and discrepancies discovered:**

| # | Finding | Evidence |
|---|---|---|
| 1 | "27 workflows" = 26 committed + 1 untracked (`bootstrap_db_publication.yml`) | `git ls-tree HEAD` |
| 2 | Committed workflows still publish with `gh release upload … --clobber`; the content-addressed protocol exists only locally | `git show HEAD:.github/workflows/pipeline.yml` |
| 3 | `archive_articles.yml` shares the display name of `daily.yml`; `monthly_backfill.yml` is byte-identical to `migrate_phase1.yml` | `cmp` |
| 4 | `ModelFamily.DECISION_STUMP` is declared but has no fitter (`fit()` raises) | `src/modeling/algorithms.py` |
| 5 | The foundation layer is not strictly at the bottom: `data_access` imports `backtest`, `events`, `execution`, `paper`; `domain` imports `events`; `experiments` ↔ `autoresearch` import each other | computed import graph |
| 6 | Schema rule "additive only" has one exception: the `model_evaluations` rebuild | `src/data_access/model_schema.py` |
| 7 | Only 9 `REFERENCES` clauses exist; relationships are mostly unenforced | grep |
| 8 | `src/news/*` ingestion is not wired into production although `news_articles` is canonical | 2026-11-12 report; workflows |
| 9 | CI (`tests.yml`) reads the git-tracked protected ledger in 61 tests | test audit |
| 10 | Root `README.md` (Romanian) documents only up to Phase 17 | README headings |
| 11 | A project-memory note calls capture "a live scheduled task", while the task is Disabled (source) / not registered (this laptop) | memory note vs handover |
| 12 | The label "TD-35" covers both a disclosure (news collected after the cutoff) and the Stage 2 publication programme | register |
| 13 | `test_email.yml` declares no `permissions` block (inherits repository default) | workflow parse |
| 14 | T6B, T7 and run #19 artifacts were not transferred to this laptop; paths are hard-coded to the source profile | filesystem, source |
| 15 | `.git/index` bytes changed during this mission (see §F) | sha256 vs migration manifest |

## D. Owner decision register

All OPEN; none decided by this mission (details in
[ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md](ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md)):

| ID | Decision | Technical implication |
|---|---|---|
| B-PIT | Adopt the point-in-time pipeline (`QUANT_PIT_PATH`) | steps 6b/8b/11b run; measured performance will fall (legacy leakage removed) |
| B-LABEL | Production label (d1 vs d5; regular-hours exclusion) | coverage vs horizon; new definition = new version |
| B-OUT | Outcome `v2` adoption / re-measurement / aggregates | downstream attribution, memory and dashboards change |
| B-REBASE | Re-base split-affected instruments | rewrite of price history with revisions; affected series frozen until then |
| B-BASELINE | Authorize a non-protected real-data source | first real evidence about predictive value |
| B-TD35 | B-1 branch protection, B-2 runner verification, B-3 adoption, B-6 retention | publication protocol cannot be adopted safely without them |
| B-GUARD | Paper-account guard options (a)/(b)/(c) | capture provenance vs session loss |
| B-MDATA | Market-data plan | cost; intraday research maturity |
| B-CAPTURE | Capture reactivation on this laptop | local writes; single-machine rule |
| B-COMMIT | Commit strategy for 190 entries + this documentation | durability; CI exposure; line endings (`core.autocrlf=true`) |
| B-BRANCH | Fate of `backup-before-redact` | risk of publishing pre-redaction history |
| B-TEST | Safe local test strategy (remediated sandbox) | ability to re-establish test evidence here |
| others | TD-36 backfill; TD-35 Stages 3–4; Stage 0 questions Q1–Q6; TD-33 calendar | see decision record |

## E. Documentation validation (static only)

| Check | Result |
|---|---|
| 1 Expected canonical documents exist | 24 of 24 (+ this report) |
| 2 Index links every document | yes |
| 3 Internal Markdown links and anchors | **0 broken** after fixes (2 found and fixed: one anchor slug, one link to this report written last) |
| 4 Source paths referenced exist | **all backticked paths checked (700+), 0 missing** (1 ellipsis placeholder in a table header fixed) |
| 5 Workflow names match the repository | 27/27; none unknown |
| 6 Methodology identifiers consistent | 25/25 present verbatim in source |
| 7 Historical vs current not confused | every `QUANT_PIT_PATH` mention qualified; walk-forward "default" lines qualified as local (one sentence corrected) |
| 8 Test counts and status | 6,639 always attributed to the source laptop (REPORTED); 6,420 appears once, explicitly as a plan |
| 9 Protected-data boundaries consistent | the protected paths and T6B/T7/V4/run #19 appear in the governance page, the index, the testing page and `CLAUDE.md` |
| 10 Secrets / personal identifiers | no names, emails, account ids, tokens or keys; **one reviewed hit**: the existing evidence file under `docs/evidence/` carries an IBKR support-ticket number in its filename (not an account identifier); it appears only in the legacy inventory, which must name the real file |
| 11 Unsupported predictive claims | 18 lines flagged by the scan; all are negations ("no edge demonstrated") or false positives ("Alpha Vantage") |
| 12 Nothing falsely described as deployed | deployed = committed and scheduled; local work consistently labelled not deployed |
| 13 Every subsystem has a traceability entry | 28/28 |
| 14 Open owner decisions not presented as completed | 13/13 marked OPEN |
| 15 `CLAUDE.md` points to valid documentation | yes (links validated) |

Corrections made during validation and review: replaced a hand-drawn dependency diagram with the
computed import graph; corrected the foreign-key statement (9 `REFERENCES`); corrected the
adaptive-test module count (12 + 2); corrected `measurement_origin` values; made exclusion-reason
constants exact; added the exact `EMBARGO_DAYS`; qualified the walk-forward default; fixed a
PowerShell-incompatible archive command; fixed an anchor and a placeholder path.

## F. Repository preservation

* **Baseline captured before writing** (2026-11-17): branch `fix-historical-retention`, HEAD
  `f224abc5689ae8b99680c19d16064ca80726d767`, 190 porcelain entries (61 modified, 129 untracked
  entries = 133 files), 0 staged, 0 stashes, 6 branches incl. local-only `backup-before-redact`,
  SHA-256 of all 194 changed files, `git for-each-ref` snapshot.
* **After the mission:** all **194 pre-existing changed files byte-identical**; HEAD, branches and
  refs identical; 0 staged; 0 stashes; no pre-existing porcelain entry changed or removed.
* **New entries:** ` M README.md` (one inserted line, CRLF preserved), `?? CLAUDE.md`,
  `?? docs/quanonic/` (25 files). No source, test, workflow, schema, configuration or database file
  was changed; no protected database or ledger was opened; nothing was committed or pushed; no
  workflow, network service, broker or test run was used.
* **Observation:** `.git/index` bytes differ from the migration manifest (mtime 18:55 during the
  mission). Its entries are identical to the HEAD tree (same digest), 0 staged, same size — a
  stat-cache refresh, not a content change. All of this mission's git commands used
  `--no-optional-locks`; the likely cause is an automatic `git status` outside this mission's
  commands (e.g. the desktop app's change view). Cause NOT VERIFIED.
* Working files of the mission (inventories, validators) live in the session scratchpad outside the
  repository.

## G. Final status

**COMPLETE WITH DOCUMENTED GAPS.** Every requested document exists and validates statically;
every major subsystem is documented and traced. Documented gaps:

1. Not-audited subsystems are described from code and docstrings, not from behavioural review.
2. No runtime verification on this laptop (tests and scripts were deliberately not run).
3. GitHub-side state (settings, rulesets, run history) is not observable from the working tree.
4. Legacy-document statuses were assigned by documented rules plus review, not by re-reading all 150 files in full.
5. Provider licensing and redistribution terms are not established.
