# Technical debt register — Phase 17

Prioritised. Every item was observed in the repository, not inferred
from a document. Severity reflects **risk to correctness or capital**,
not effort.

Status key: `OPEN` · `FIXED` (in this phase) · `ACCEPTED` (understood,
deliberately not fixed).

---

## CRITICAL

### TD-01 — Risk decisions could not reach execution · **FIXED**

**Component:** `src/execution/orchestrator.py`, `scripts/run_*.py`

The only producers of `risk_approved=True` were two CLI flags named
`--assume-risk-approved`. `RiskDecision` objects from the Phase 11
engine reached the database and the dashboard and stopped there. The
validator correctly refused to trade without a verdict, so the only way
to obtain an order was for a human to assert one.

**Risk:** the path that can reach a broker took risk approval on trust,
while the paper path — which cannot reach a broker — consulted the real
engine. The asymmetry ran the wrong way.

**Action taken:** added `src/execution/intake.py`. `risk_approved` is
now a fact about a `RiskDecision` object. No override parameter exists,
and a test asserts that absence. 20 tests, including one that drives a
real IBKR paper order from an approved decision end to end.

**Phase 25 addendum — the fix had no caller for eight phases.** The
module was correct and nothing in `src/` or `scripts/` called
`from_decision`; both CLIs mentioned it in a help string and went on
building their requests by hand. The debt was recorded as FIXED and the
production path was unchanged, because a joint nobody walks is a joint
nobody notices. `src/trading/loop.py` is its first caller. The lesson
is narrower than "test more": a repair to a *connection* is not
demonstrated by tests of the connector, only by something crossing it.

---

## HIGH

### TD-02 — Two competing article schemas · **MIGRATED**

**Component:** `articles` (48,392 rows) → `news_articles` (48,392 rows)

The canonical schema was the better one — provider, canonical URL,
dedup levels, processing state — and it was empty. The Phase 2 domain
model had been written *expecting* this migration:
`NormalizedArticle` carries `sentiment_label`, `sentiment_score` and
`impact_score` with a comment saying they exist so migrated articles
keep what the legacy engines already produced. The design anticipated
it; nobody ran it.

**Done:** `scripts/migrate_news_to_canonical.py`. All 48,392 rows
backfilled and verified:

| Check | Result |
|---|---|
| legacy rows with a title | 48,392 |
| canonical rows | 48,392 |
| legacy rows not migrated | **0** |
| `duplicate_of` pointing nowhere | **0** |
| sentiment carried across | 48,392 |
| Phase 5 entity links still resolvable | **26,400 / 26,400** |
| `articles` table modified | **no** — SHA-256 identical before and after |

Wired into `daily.yml` after the pipeline and before archiving, with
`continue-on-error`: the script is idempotent, so a missed day
self-heals, whereas a red daily pipeline stops collecting news and
loses data permanently.

**What was deliberately not done.** `articles` was not dropped, not
altered, not read-only-ified. It holds the only copy of the legacy rows
and seven modules still read it. Retiring it is a separate decision
taken after those readers are repointed — see TD-02b.

**Consequence worth knowing:** the two tables now diverge in retention
by design. `archive_old_articles.py` prunes `articles` to 60 days;
nothing prunes `news_articles`. Canonical accumulates the full history,
which is what spec §50 asks for and what makes Phase 5 entity links
survive archiving — previously they dangled.

### TD-02b — Readers on the legacy table · **PARTIALLY FIXED (Phase 18)**

`dashboard.py`, `impact_engine.py`, `news_database.py`,
`archive_old_articles.py`, `backfill_article_entities.py`,
`compute_features.py`, `populate_events.py` all read `articles`.

Until they are repointed, `articles` remains the write path and
`news_articles` is a synchronised projection of it. That is strictly
better than two independent definitions, one of them empty — but it is
not yet one source of truth.

**Recommended:** repoint readers one at a time, dashboard last (it is
the only user-visible one). Then make ingestion write canonical
natively and demote `articles`.

**Why ingestion was not repointed now:** `run_daily.py` puts only
`src/` on `sys.path`, not the repository root, so no flat Phase 1–9
module can import `src.domain.*`. Making the only scheduled production
job depend on the package layer is a larger change than a backfill
warrants, and it belongs with the reader migration above.

### TD-03 — Two trade-idea tables presented as one thing · **RESOLVED (Phase 18)**

**Component:** `recommendations` (22,725 rows) vs `signals` (5 rows)

`signals` carries instrument_id, model linkage, horizon, confidence,
probability, lifecycle, suppression. `recommendations` carries a ticker
string and a confidence score. The dashboard reads both.

**Risk:** the same conceptual object with two schemas and two
lifecycles. A user reading the dashboard cannot tell which is
authoritative.

**Recommended:** declare `signals` canonical. Keep `recommendations`
for its history. Label them distinctly in the UI.

### TD-04 — Two order lifecycles · **STILL ACCEPTED, RE-SCOPED (Phase 25)**

**Component:** `src/paper/executor.py` vs `src/execution/orchestrator.py`

Phase 13's paper path does not pass through the Phase 14 orchestrator,
validator or safety layer. It is not a bypass — `PaperExecutor` cannot
reach a broker and `PaperAccount.is_paper` cannot be `False` — but it
is a second implementation of order lifecycle, fills and position
accounting.

**Risk:** a rule fixed in one path will not appear in the other.
Already visible: risk wiring existed only in the paper path until TD-01
was fixed, and idempotency handling differs between them.

**Accepted because:** merging them is a large change to two working,
well-tested subsystems, and the spec (§1, §59) prefers incremental
refactoring over rewriting working systems. Revisit when paper trading
actually produces orders.

**Phase 25 revisit — paper trading now produces orders, and this debt
did NOT grow.** The obvious way to satisfy Phase 25 would have been to
extend `PaperExecutor` with a broker; that is exactly the "parallel
paper-only shortcut" §2 forbids, and it would have made the second
lifecycle the one that trades. `src/trading/loop.py` goes the other
way: it drives the Phase 14 orchestrator, so the broker-backed path has
**no** order lifecycle of its own.

What remains is Phase 13's SIMULATED path, and its role is now clear
rather than ambiguous:

| Path | Fills come from | Reaches a broker |
|---|---|---|
| Phase 12 backtest | historical bars | no |
| Phase 13 paper session | cached bars | no |
| **Phase 25 trading loop** | **IBKR paper executions** | **yes** |

Three consumers of the same risk engine, at three different fidelities.
The remaining duplication is between the first two, which are both
simulations and neither of which can trade. **Recommended:** when
Phase 13's session is next touched, port it onto the Phase 25 loop with
a simulating gateway rather than a second executor. Not urgent, and not
worth a rewrite on its own.

### TD-05 — The Phase 4–12 pipeline is manual · **FIXED**

**Component:** 19 of 23 GitHub Actions workflows

Canonical news ingestion, entity backfill, event population, fusion,
price caching, feature computation, model training, signal generation,
research observations, event studies, backtests — **none is
scheduled**. They run when a human clicks.

**Risk:** this is the direct cause of 5 signals, 5 predictions, 2
models and a mostly-empty schema. The architecture is sound and
unexercised. (Superseded: as of 2026-09-05 production holds 408 signals,
549 predictions and 4 models, with 5 empty tables. See
PHASE_17_5_REAUDIT.md §2.)

**Done:** `.github/workflows/pipeline.yml` runs all eleven stages in
dependency order, on two cadences:

- **Sunday 02:00 UTC** — the full chain including the price cache
  (~2h30m)
- **Wednesday 02:00 UTC** — refresh without the price cache (~3 min),
  because predictions expire after 7 days and a weekly-only cadence
  would leave signals at the limit right before every run

02:00 UTC is deliberate: the daily pipeline runs at 13:00, 16:30 and
21:15, and even the long variant finishes around 04:40. `daily.yml`
records a measured incident where a 2h38m research job caused the daily
pipeline to be *skipped entirely for nearly 20 hours*.

One download and one upload for the whole chain, rather than eleven of
each — every download/upload pair is a chance for a concurrent run to
overwrite another's result.

Every stage is `continue-on-error` with an `if: always()` upload: the
scripts are idempotent and additive, so partial progress is safe and
the next run resumes. A run summary reports each stage's outcome so a
partial run does not read as a clean one.

Rehearsed locally against a copy of production before shipping: all
nine writing stages plus the dashboard, 176 seconds end to end.

---

## MEDIUM

### TD-06 — Scripts reimplement library modules · **HALF WITHDRAWN (Phase 18)**

| Script | Reimplements | Lines duplicated |
|---|---|---|
| `scripts/build_research_observations.py` | `src/research/builder.py` | ~355 vs 398 |
| `scripts/backfill_article_entities.py` | `src/data_access/entity_repository.py` | own SQL |

Both library modules are reached only by their tests. This is a
domain-boundary violation (spec §41) as much as duplication (§39):
business logic lives in scripts rather than services.

**Recommended:** make the scripts thin CLIs over the library modules.
Delete neither until the script is proven to produce identical output.

### TD-07 — `src/fusion/clustering.py` is not used by the fusion engine · **REVIEWED, DOCUMENTED (Phase 18)**

261 lines, imported only by its test. `fusion/engine.py` imports
`blocking`, `scoring` and `corroboration` but not `clustering`.

**Recommended:** determine whether the engine *should* cluster. If yes,
wire it. If no, remove with a note. Do not delete on the strength of
static analysis alone (spec §58).

### TD-08 — Legacy Phase 2 collectors superseded · **DEPRECATED IN PLACE (Phase 18)**

`src/api_collector.py` and `src/web_scraper.py` are reached only by
their tests. `run_daily.py` uses RSS, Finnhub and AlphaVantage
collectors instead.

**Recommended:** `DEPRECATE` — mark in the module docstring, keep the
tests, remove after one more phase without a consumer.

### TD-09 — Six genuinely unused feature tables · **OPEN**

`event_instruments`, `event_sectors`, `fusion_contradictions`,
`event_corrections`, `ingestion_checkpoints`, `allocation_changes`,
`allocation_proposals`.

Each represents a designed capability with no producer.
`fusion_contradictions` is notable: the fusion engine models
corroboration but never records a contradiction, which is the more
interesting signal.

**Recommended:** individually decide `wire` or `drop`. Schema-only, so
no data is at risk either way.

### TD-10 — Two import conventions · **ACCEPTED**

Flat (`from news_database import NewsDatabase`) for Phases 1–9,
package (`from src.domain.models import …`) for Phases 10–16. Tests
must run with `PYTHONPATH=src`, and running with `PYTHONPATH=.`
produces 13 import errors that look like failures.

**Accepted because:** normalising means touching 55 modules and 494
commits of history for a cosmetic gain. The cost is one line of
documentation, now present in `README` and CI.

---

## LOW

### TD-15 — `archive_old_articles.py` ignores its db argument when writing · **FIXED (Phase 18)**

The script accepts a database path but writes archives to a hardcoded
`REPO_ROOT/data/archives/` (line 49). Running it against a copy of the
database — the obvious way to test it safely — silently modifies the
real archive files.

Found the hard way during the TD-02 migration: a test run against a
throwaway copy appended to the live `articles_2026-07.jsonl.gz`. No
data was lost (the change was reverted from git), but "run it on a
copy first" is the standard safety habit and this script defeats it.

**Done.** Both: `archive_dir_for(db_path)` puts archives beside the
database, and `--archive-dir` overrides it. Production is unaffected —
`data/marketlens.db` still resolves to `data/archives`.

Proven rather than asserted: the script was run against a copy in a
scratch directory, deleting 24,531 rows and writing 1.95 MB of
archives there, after which all 31 real archive files were confirmed
byte-identical by checksum and `git status data/` was clean.

### TD-11 — Stale git worktree · **FIXED (Phase 18)**

`.claude/worktrees/blissful-shaw-4e73ab` pinned at `c3256a3` (Phase
13), abandoned branch. Excluded from `git status` but **not** from
`grep` — it produced a false positive in this audit's own MT5 search.

**Done.** Verified safe first: `c3256a3` is an ancestor of `main`, the branch held no unique commits, and its three uncommitted modifications were the same `.close()` fixes already on main as `ad88df3`. Backed up, then `git worktree remove --force` and the branch deleted.

### TD-12 — `requirements.txt` is unpinned · **FIXED**

Three packages, no version constraints: `feedparser`, `pandas`,
`yfinance`. CI installed `pandas 3.0.5` during this phase.

**Risk:** low today, real later — a pandas major version can change
`.iloc` and NaN semantics under a research pipeline whose whole value
is reproducibility.

**Done** (commit `f1c0868`): pinned to exactly what an unpinned install
resolved to on 2026-09-04 — `feedparser==6.0.14`, `pandas==3.0.5`,
`yfinance==1.7.0` — so pinning changed nothing that ran that day. The
file carries the rule for moving one: its own commit, full suite, and a
message saying what changed and why.

### TD-13 — CI runs Python 3.11, development is 3.12 · **FIXED (Phase 18)**

All 24 workflows moved to 3.12. Evidence: the full suite — 2,982
tests — passes on 3.12 locally against the pinned dependency
versions, and GitHub Actions ran the same suite on 3.12 for commit
`8851ed2` and reported success. One surface is unverified here: `yfinance` is imported
lazily inside `backtest_engine.fetch_prices` and is not installed
in the development environment, so its 3.12 support rests on package
metadata. It is reached only by `run_backtest.yml`, which is manual
and has never produced a row.

### TD-14 — 13 tests need `pandas`/`feedparser` and say so unclearly · **FIXED (prior)**

Fixed earlier this session by installing the declared dependencies and
closing a leaked SQLite handle in three test seed helpers.

---

## Not debt — recorded so it is not "fixed" later by mistake

- **`events` vs `canonical_events`.** Not a duplicate. Event *report*
  (what one article claimed) versus canonical event (what happened,
  corroborated) is the intended Phase 6 model.
- **MT5 mentions in three documents.** All are negative statements
  recording the decision — *"there is no MT5 adapter"*. Removing them
  would delete the record of the decision.
- **`--assume-risk-approved`.** An operator override for hand-typed
  smoke tests, now explicitly labelled as one. Removing it would break
  legitimate manual verification.
- **The broker abstraction with one broker.** It keeps conids and IBKR
  status strings out of strategy and risk code, and makes a
  deterministic test double possible. It earns its place without a
  second venue.


---

## Phase 18 additions and corrections (2026-09-05)

### TD-16 — Inference had no model quality gate · **FIXED**

**Component:** `src/modeling/inference.py`

`load_model()` selected `ORDER BY trained_at DESC LIMIT 1`. Newest won;
`beats_all_baselines`, `r_squared` and effective sample were not
consulted. All four production models failed their own baselines with
negative r-squared, and the newest — directional accuracy 0.413 — made
422 of 549 predictions, which became signals, ten of them active on a
public page.

**The gate already existed.** `ModelEvaluation.is_deployable` was
written in Phase 9, unit-tested, and called by nothing. `ModelStatus`
already had ACTIVE, and ACTIVE appeared nowhere outside a test listing
the enum.

**Action taken:** `src/modeling/selection.py` wires the existing
criterion up; `src/modeling/promotion.py` and
`scripts/promote_model.py` are the only path to ACTIVE and require a
named approver, a stated reason, and a passing model. No threshold is
defined anywhere in the new code and no argument can lower one. 50
tests, including a check that no workflow and no other script can
promote.

**Verified end to end:** a full local pipeline rehearsal trained a new
model, it stayed `evaluated`, and inference refused it by name.

### TD-17 — Phase 17 miscounts, corrected

Three findings did not survive re-reading the code:

- **`impact_engine.py` is not a reader of `articles`.** It scores dicts
  handed to it and queries nothing. TD-02b was seven readers; it is six.
- **`src/research/builder.py` does not duplicate
  `build_research_observations.py`.** The library assembles cohorts and
  datasets at READ time (`CohortEngine`, `DatasetBuilder`,
  `ResearchRegistry`); the script creates observations at WRITE time,
  and its own docstring points at `DatasetBuilder` for the other half.
  Half of TD-06 is withdrawn. The
  `backfill_article_entities` / `entity_repository` half stands.
- **`fusion_contradictions` has a producer.** It holds a row in
  production, matching one canonical event marked `contradicted`.
  Already corrected in Phase 17.5; repeated here because the register
  still listed it under TD-09.

### TD-18 — Event confidence spends 10% of its weight on a dimension it cannot know · **OPEN**

`events.confidence_json` decomposes into five weighted components.
Measured across all 1,517 production events:

| Component | Weight | Distinct values | Span |
|---|---:|---:|---:|
| extraction_certainty | 0.35 | 16 | 0.317 |
| entity_resolution_confidence | 0.25 | **1** | 0 |
| source_quality | 0.20 | **1** | 0 |
| temporal_certainty | 0.10 | **1** | 0 |
| corroboration | 0.10 | **1** | 0 |

Four of five are constant, which is why the total spans only
0.45–0.56. `corroboration` is the structural one: the extractor works
per article, and corroboration is established later by the fusion
engine, so at extraction time it can only ever be 0.0. Ten per cent of
the weight is allocated to something the calculation cannot observe.

**Recommended:** either drop corroboration from the extraction-time
score and let `canonical_events.quality_confidence` carry it, or
recompute the event score after fusion. Not decided here — it changes
every event confidence in the database.

---

## 2026-11-02 additions (architecture completeness audit)

Source: `docs/MARKETLENS_ARCHITECTURE_COMPLETENESS_AUDIT_2026_11_02.md`
— read-only audit of `origin/main` @ `1582d8a8654bd4923479319d3444e13172c3b734`.

Nothing above this line was changed. TD-01 … TD-18 keep their original
statuses, their original wording and their original verdicts, including
the "Not debt" section, which this audit re-read and did not contradict.

**Re-verified today, unchanged:** TD-07 — `src/fusion/clustering.py`
still has no importer anywhere in `src/` or `scripts/`. TD-04, TD-09,
TD-10 and TD-18 remain as recorded.

**Audit headline, for context:** of 40 components assessed across the
intended flow, **0 are NOT IMPLEMENTED**. 21 are implemented and
verified, 10 are implemented but have never run against the production
database, 5 are partial, 3 are blocked by a dependency, 1 is not
currently required. All ten stated safety constraints were verified
intact against code, not documentation. The architecture is not missing
pieces; it is waiting on data.

---

### TD-19 — The `db-latest` concurrency split now protects a job it was not reasoned about · **OPEN · HIGH**

**Component:** `.github/workflows/daily.yml` (group
`marketlens-daily-pipeline`) vs `pipeline.yml` and 18 others (group
`marketlens-data-write`)

Both groups end by uploading the same release asset with
`gh release upload db-latest data/marketlens.db --clobber`, and
`--clobber` deletes the asset before re-uploading. `daily.yml` documents
the split and accepts the residual risk in these terms: *"research runs
are triggered manually, occasionally"*.

That is no longer true. `pipeline.yml` runs on `0 2 * * 0` and
`0 2 * * 3`, and it drifts badly — the 2026-11-01 Sunday run started at
09:27 UTC, **7 h 27 m late**. `daily.yml` fires at 13:00 / 16:30 / 21:15
UTC. Stage 4 (`cache_price_candles.py`) took 18 minutes on 2026-11-01,
but `daily.yml`'s own comment cites 2–3 hours as its normal cost. A
7-hour drift plus a 3-hour stage 4 reaches the 13:00 cron. On
2026-11-01 the measured margin was about 3 h 13 m.

**This is the exact reasoning error already recorded in
`archive_articles.yml`'s header** about the 2026-09-11 collision:
*"daily.yml's own comment accepts a collision risk, but scopes it to
'manual, occasional research runs'. That reasoning missed this file,
which was neither manual nor occasional."* The sentence now applies to
`pipeline.yml`.

**Risk:** silent last-writer-wins loss of the single source of truth.
Recovery depends on a hand-taken backup (see TD-21).

**Not decided here.** The original split exists for a measured reason —
sharing a group caused the daily pipeline to be *dropped from the
queue* for nearly 20 hours during a 2 h 38 m price capture, which is
worse. Either one group with that cost accepted, or a serialised
`db-latest` publisher, or a refusal to start the research pipeline
inside a daily-cron window. The operator's call.

**Also open, smaller:** four workflows have no `concurrency` block at
all — `tests.yml`, `verify_phases.yml` (harmless, no DB write) and
`test_email.yml`, `migrate_db_to_release.yml` (can write).

---

### TD-20 — The canonical event id is content-addressed over a mutable set · **OPEN · HIGH · architectural**

**Component:** `scripts/fuse_events.py:112` `canonical_id_for`

Documented in code at `src/events/retention.py:64` under "UNRESOLVED
ARCHITECTURAL RISK: THE CANONICAL ID IS MUTABLE", and stated plainly in
`fuse_events.py`'s own docstring: *"if a later run attaches an
additional report to a group, the group's id changes."*

Three durable keys derive from it: `canonical_events.canonical_event_id`,
`research_observations.event_id` (`build_research_observations.py:117`)
and `event_studies.event_id` (`build_event_studies.py:90`). A legitimate
re-fusion therefore orphans observations and studies silently —
demonstrated during the 2026-11-01 repair with a concrete fixture
(`ce-62206c9179fc05ae` → `ce-5b69ed7de93c62f2`, LEFT JOIN → `None`).

**Do not confuse this with the event fingerprint.**
`src/events/fingerprint.py` — wording-independent, stored and indexed as
`idx_events_fingerprint`, wired at `populate_events.py:88` — is a
different and sound mechanism. The mutable id is the fusion-cluster key.

**Recommended:** design a stable identity plus a migration for the two
dependent keys. **Design only.** The standing constraint against
re-deriving historical events before identity is stable is correct and
this audit does not propose lifting it.

---

### TD-21 — Backup and recovery is one mutable release asset · **OPEN · MEDIUM**

**Component:** the `db-latest` GitHub release asset, referenced by 12+
workflows

What exists: 35 git-tracked monthly article archives (24 MB);
`archive_old_articles.py --keep-days 60`; `reduce_database_size.py
--keep-days 14`; `migrate_db_to_release.yml` as a manual publish path;
two hand-taken verification backups recorded in
`docs/DB_LATEST_BACKUP_REPORT_2026_10_31.md`.

What does not exist: any automated versioned or off-release backup, any
retention policy over past database states, and any restore drill.
Every writer `--clobber`s the one asset. Recovery from a bad write
currently depends on someone having taken a backup by hand recently.

Interacts directly with TD-19: the collision TD-19 describes is only
recoverable if a backup exists.

---

### TD-22 — Monitoring reports; nothing alerts, and the integrity audits run nowhere · **OPEN · MEDIUM**

**Component:** `src/execution/monitoring.py`; `scripts/audit_*.py`

`monitoring.py` defines `Alert`, `AlertSeverity`, `Capability`,
`CapabilityState`, `SystemHealth`, `ExecutionMetrics`,
`ExecutionMonitor`, `EnvironmentComparison` — a complete model that
belongs to the execution stack, which has never run in production
(Phase 14 tables absent).

For the half of the system that *is* running, monitoring is the
dashboard plus the ungated "Report what actually ran" step in
`pipeline.yml`. There is no alert delivery to a human on failure.

Worse, the five audit scripts that would catch data-integrity
regressions — `audit_research_integrity.py` (500 lines),
`audit_trading_readiness.py` (412), `audit_intraday_data.py` (297),
`audit_historical_corpus.py` (250), `check_d20_readiness.py` (151) — are
referenced by **no workflow**. Only `audit_live_safety.py` is wired.
A regression they would detect is currently detected only if a human
remembers to look.

**Recommended:** schedule one or more read-only, and route a failure
somewhere a person sees it.

---

### TD-23 — The dashboard publishes non-strict JSON, and swallows a NaN volatility · **OPEN · LOW**

**Component:** `src/dashboard.py:2650`

`json.dumps(data, ensure_ascii=False, default=str)` leaves `allow_nan`
at its default, so the published `docs/index.html` contains **2 bare
`NaN` literals** — one traced to
`risk_data['PARA'].annualized_volatility_pct`.

Harmless in a browser: the payload is inlined as JavaScript, where `NaN`
is a valid literal, not parsed as JSON. But the published artefact is
not valid JSON, so any strict consumer fails on it — and a NaN
volatility is reaching the dashboard instead of being reported as
unavailable the way the others are (`BRK.B`, `COIN`, `UNI`, `MATIC`,
`APT`: `"error": "Not enough price history to compute volatility"`).

**Recommended:** `allow_nan=False` plus the same explicit
"not enough history" path the other uncomputable tickers already take.

---

### Not new debt — recorded so it is not "fixed" later by mistake

Found by the 2026-11-02 audit and deliberately **not** filed as debt:

- **Ten subsystems have never run in production.** Portfolio, risk,
  order intake, execution, IBKR, fill/position/P&L, reconciliation,
  backtest, challengers and operations report `available: false`
  because their tables do not exist yet. They are implemented and
  tested (portfolio 273 tests, execution 330 + 96, backtest 300, paper
  314, trading 242, challengers 90). They are **blocked by the absence
  of an actionable signal**, not by missing code: all 538 production
  signals are non-actionable (486 suppressed, `by_direction: []`).
  Nothing should be built here until a model qualifies.
- **The experiment engine proposes and never runs** — 51 drafts, 0
  runs. Stage 14/16 is named "drafts only, nothing is run". By design.
- **The research lab refuses its own questions** — 20 of 36 refused.
  That is the feature, not a gap.
- **The adaptive layer is unwired** — 36 files, 12,906 LOC, 1,124
  tests, zero workflows. Deliberate: it is operator-driven.
- **`archive_articles.yml`'s schedule is disabled** — a stale duplicate
  of `daily.yml`. Do not re-enable.
- **`run_paper_session.yml` and `run_trading_loop.yml` have their
  `schedule:` blocks commented out.** Both headers state why: starting
  a self-advancing paper account must remain an explicit decision, not
  the side effect of a merge. Requires the operator's approval.
- **The point-in-time barrier covers three call sites**
  (`features/engine.py`, `impact/engine.py`,
  `cache_price_candles.py`). Those are the two places where look-ahead
  would be fatal. No leak was found; widening it is not debt.
- **Entity coverage is 68.5%** (42,947 / 62,659 articles). A data
  coverage figure, not an implementation gap — stage 1/16 runs every
  pipeline.
- **0 active models, 0 promotions ever.** The gate
  (`MIN_EFFECTIVE_SAMPLE = 30`, `is_deployable` three-valued,
  `src/domain/model_models.py:375,394`) is intact and unmet. Do not
  weaken it; the latest evaluation returns `None` — *cannot be judged* —
  because `beats_all_baselines` is NULL, not because the floor is high.

---

## 2026-11-02 addition (Actions logs access diagnostic)

Source: `docs/GITHUB_ACTIONS_LOGS_ACCESS_REPORT_2026_11_02.md`.
Appended only. TD-01 … TD-23 keep their original wording and statuses.

---

### TD-24 — No API credential exists, so Actions logs cannot be read · **OPEN · HIGH · blocks verification**

**Component:** the environment, not the repository — `gh` is not
installed and no token is configured anywhere

**Diagnosed 2026-11-02.** Four earlier investigations recorded "403 on
Actions logs" and attributed it to a missing `actions:read` scope. That
attribution was wrong in a way worth recording, because it sent the
fix in the wrong direction.

**What is actually true:**

- `gh` is **not installed** — absent from PATH, from `winget list`, and
  from a recursive search of `%LOCALAPPDATA%`, `%ProgramFiles%`,
  `%ProgramFiles(x86)%` and `%USERPROFILE%`. `gh auth status` cannot be
  run at all.
- No `GH_TOKEN`, `GITHUB_TOKEN`, `GH_ENTERPRISE_TOKEN` or
  `GITHUB_ENTERPRISE_TOKEN`. No `~/.config/gh/hosts.yml`, no
  `~/.git-credentials`, no `~/.netrc`.
- The **only** GitHub credential is a Git Credential Manager 2.9.1
  entry in Windows Credential Manager
  (`LegacyGeneric:target=git:https://github.com`, set up by the
  system-wide `credential.helper=manager`). It is a git-transport
  helper. It answers `git fetch` and `git push` over HTTPS and cannot
  be presented as an API bearer token.
- Every API call made from this environment is therefore **anonymous**,
  proven by `X-RateLimit-Limit: 60` (authenticated is 5,000),
  `permissions: None` on the repo response, and the absence of any
  `X-OAuth-Scopes` header.

**The REST error is misleading.** All five log endpoints return:

    HTTP 403
    {"message": "Must have admin rights to Repository.", ...}

…which reads as a *role* problem. The web UI, visited anonymously on
the public run page, gives the real answer: **"Sign in to view logs."**
Everything else on that page renders for an anonymous visitor — run
number, trigger, SHA, status, duration, all 28 step names, both
annotations. Only the log bodies are withheld.

**`actions:read` is not a classic OAuth scope.** `gh auth refresh -s
actions:read` would be rejected. `actions:read` is a **fine-grained
PAT repository permission** ("Actions — Read-only"). The classic-scope
equivalents are `repo` or `public_repo`, both of which also grant
**write**. Recording this so the next person does not re-run the same
failed refresh.

**What it blocks, concretely:**

- `pipeline.yml` has **17** `continue-on-error` directives, so each
  stage's displayed conclusion is rewritten and proves nothing. The
  only honest aggregate is the "Report what actually ran" step, whose
  per-stage `outcome` table goes to `$GITHUB_STEP_SUMMARY` — present in
  the logs and the signed-in UI, and in **no** REST endpoint, **no**
  annotation and **no** artifact (`artifacts.total_count: 0`; no
  workflow calls `upload-artifact`).
- The 2026-11-04 run is the first production execution of the
  2026-11-01 retention repair. Its retention summary
  (`keep_archived_source`, `keep_out_of_scan_scope`, `keep_unresolved`,
  `keep_terminal_history`, archive statistics, UNRESOLVED rows) is
  printed to stdout only. Without log access that run cannot be
  verified in the one respect that matters.
- **Six consecutive `pipeline.yml` failures remain unattributed** —
  runs #11–#16, 2026-10-11 through 2026-10-28 (ids 38123444094,
  38525204988, 39105383900, 39557991225, 40171605885, 40652302363).
  All 18 `pipeline.yml` runs are inside GitHub's default 90-day log
  retention (oldest failure 21 days old), so **one token makes all six
  diagnosable retroactively**. If retention has been shortened from the
  default — unreadable without `Administration: Read`, deliberately not
  requested — that window is smaller than assumed.

**Fix, least privilege, awaiting the account owner:** a fine-grained
PAT owned by `mihneapetrustefan-dotcom`, scoped to *only* the
`MarketLens` repository, with **`Actions: Read-only`** plus the
mandatory `Metadata: Read-only`, 30-day expiry, every other permission
at "No access". Additive — the GCM entry that `git push` depends on is
left untouched. Steps are in §3 of the report. The token value must
never enter a conversation, a report, a repository file or a commit.

**Rejected as too broad:** classic PAT with `public_repo` (write to all
public repos) or `repo` (read/write all repos); `gh auth login`, whose
OAuth app requests `repo`, `read:org`, `gist` and commonly `workflow`
— code write *and* workflow-file write; reusing or extracting the GCM
credential.

**Zero-permission fallback, if the token is declined:** the owner signs
in to GitHub and reads
`.../actions/runs/<run_id>/job/<job_id>` → expand "Report what
actually ran". Same content, nothing granted to any tool, but manual
and dependent on someone being present to look.

**Side effect worth knowing:** the anonymous ceiling is 60
requests/hour. Heavier read-only investigation starts returning 403 for
*rate limiting* rather than permissions, which is easy to misdiagnose
as this same bug. A token raises the ceiling to 5,000.

---

### TD-24 — verification note, 2026-11-02 (appended; the entry above is unchanged)

Source: `docs/GITHUB_ACTIONS_LOGS_ACCESS_VERIFICATION_2026_11_02.md`

**TD-24 remains OPEN, but the cause has moved.** It is no longer a
missing credential. The credential now exists and appears correct; the
blocker is process environment inheritance.

**What changed since the diagnostic earlier the same day:**

- A fine-grained PAT was created by the account owner, scoped to the
  `MarketLens` repository with `Actions: Read-only` (plus the mandatory
  `Metadata: Read-only`), and stored as the Windows **User**
  environment variable `GH_LOGS_TOKEN`.
- Presence and length were the only things read: **93 characters**,
  consistent with GitHub's `github_pat_` fine-grained format. The value
  was never printed, copied or written anywhere. The earlier diagnostic
  found this variable absent in all three scopes; it is now present in
  User scope.

**Why verification still could not run:**

Windows gives each new process a *copy* of its parent's environment
block, taken when the parent started. The Claude desktop app launched
before `GH_LOGS_TOKEN` existed, so neither the Bash nor the PowerShell
tool process inherited it — both report ABSENT — even though
`HKCU:\Environment` holds it. Setting a User-scope variable broadcasts
`WM_SETTINGCHANGE`, which newly launched top-level applications pick
up; already-running ones do not re-read it.

**Fix: restart the Claude desktop app.** Nothing about the token, its
permissions or its storage needs to change.

**One attempt to avoid the restart was refused, and not worked around.**
Reading the persisted value out of User scope to use it directly as a
bearer token was denied by the session's safety classifier
(`[Auto-Mode Bypass]`) before any request was sent. That is the class
of action the guard exists to catch, and the task's own stop condition
pointed the same way, so the denial was treated as final. No
circumvention was attempted.

**Still unverified, therefore:** account identity under the token,
authenticated repository access, the `X-RateLimit-Limit: 5000` proof
that the token is accepted, and every log read — including the open
question of whether `Actions: Read-only` alone satisfies the log
endpoints, given that they answer anonymous callers with
`"Must have admin rights to Repository."`

**Still blocked, with the clock running:** the six consecutive
`pipeline.yml` failures, runs #11–#16 (2026-10-11 → 2026-10-28; ids
38123444094, 38525204988, 39105383900, 39557991225, 40171605885,
40652302363). All 18 `pipeline.yml` runs remain inside GitHub's default
90-day log retention, the oldest failure now 22 days old. The window is
open but finite.

No workflow was dispatched, no authenticated request was made, and the
Git Credential Manager entry was neither read nor modified.

---

### TD-24 — environment inheritance resolved, 2026-11-02 (appended; both entries above unchanged)

Source: `docs/GH_LOGS_TOKEN_ENV_CHECK_2026_11_02.md`

**The inheritance blocker is cleared.** After a restart of the Claude
desktop app, `GH_LOGS_TOKEN` is visible to both tool processes:

| Process environment | Result | Length |
|---|---|---|
| Bash tool | **PRESENT** | **93** |
| PowerShell tool | **PRESENT** | **93** |

Identical length in both shells — one value, inherited cleanly, no
truncation or quoting difference. 93 characters is the expected length
for GitHub's `github_pat_` fine-grained token format, inferred from
length alone; the value was not examined, printed, copied or persisted.

This confirms the mechanism diagnosed in the note above: Windows gives
each child process a *copy* of its parent's environment block taken at
parent start, so a User-scope variable created after the desktop app
launched could not reach any shell the app spawned. Restarting the app
was the whole fix. Nothing about the token, its permissions or its
storage was changed.

**Only `Process` scope was consulted this time** — this check was
instructed not to retrieve the token from the registry, so no
`User`/`Machine` scope read and no `HKCU:\Environment` access occurred.
Windows Credential Manager was not inspected. The Git Credential
Manager entry remains untouched.

**TD-24 stays OPEN.** Presence is not validity. No GitHub API request
was made in this check, so nothing is yet known about whether the token
is accepted, which identity it carries, or whether
`Actions: Read-only` satisfies the Actions **log** endpoints — the
endpoints that answer anonymous callers with the misleading
`"Must have admin rights to Repository."` The seven-step verification
sequence in `docs/GITHUB_ACTIONS_LOGS_ACCESS_VERIFICATION_2026_11_02.md`
§4 is unblocked and awaits a go-ahead.

**Still unattributed, clock still running:** `pipeline.yml` runs
#11–#16 (2026-10-11 → 2026-10-28; ids 38123444094, 38525204988,
39105383900, 39557991225, 40171605885, 40652302363). All 18
`pipeline.yml` runs remain inside GitHub's default 90-day log
retention, the oldest failure 22 days old.

---

## 2026-11-02 additions (authenticated Actions log verification)

Source: `docs/GITHUB_ACTIONS_AUTHENTICATED_LOG_VERIFICATION_2026_11_02.md`
Appended only. TD-01 … TD-24 keep their original wording; TD-24's
status line is superseded by the resolution note below rather than
rewritten.

---

### TD-24 — RESOLVED 2026-11-02 · Actions logs are readable

Authenticated read-only access works end to end. A fine-grained PAT
scoped to this repository with `Actions: Read-only` (plus the mandatory
`Metadata: Read-only`) is **sufficient**:

| Check | Result |
|---|---|
| `GET /rate_limit` | 200, `x-ratelimit-limit: 5000` (vs 60 anonymous) |
| `GET /user` | 200, `login: mihneapetrustefan-dotcom`, id 312817363 |
| `GET /repos/.../MarketLens` | 200, `permissions` object populated |
| `GET /actions/workflows/pipeline.yml/runs` | 200, 18 runs, `x-accepted-github-permissions: actions=read` |
| Run-scoped logs | 302 → signed blob → 200 (ZIP) |
| Job-scoped logs | 302 → signed blob → 200 (text) |
| Logs retrieved | **8 of 8 attempted**; no 401, no 403, no 404 |

**The open question is closed.** GitHub's
`x-accepted-github-permissions: actions=read` names the exact permission
granted. The `"Must have admin rights to Repository."` body that these
endpoints return to anonymous callers is a misleading generic, not the
real requirement. **No broader permission is needed and none was
requested.**

Operational notes for whoever next needs this: the log endpoints answer
302 with a signed URL, and the follow-up fetch must carry **no**
`Authorization` header or the blob host rejects two auth mechanisms.
Run-scoped logs come back as a ZIP; job-scoped as plain text. Access
lapses when the token expires (created with a short expiry).

---

### TD-25 — `SPY` minute data returns HTTP 403 from Polygon on every full pipeline run · **OPEN · MEDIUM**

**Component:** `src/impact/polygon_connector.py`, invoked by
`scripts/cache_price_candles.py` (pipeline stage 4/16)

Found only once logs became readable. Present in every **full** (Sunday)
run inspected — #11 (2026-10-11), #13 (10-18), #15 (10-25) and #18
(11-01):

    ERROR:marketlens.impact.polygon_connector:
    Polygon minute fetch failed for 'SPY': HTTP Error 403: Forbidden

`continue-on-error: true` on stage 4 absorbs it, the stage reports
`success`, and nothing downstream says a word. It has therefore been
failing silently for at least three weeks.

**Why it matters more than a single ticker:** `SPY` is the benchmark for
abnormal-return labels. A benchmark whose minute bars cannot be fetched
degrades exactly the intraday windows the research record depends on —
and the dashboard shows the intraday windows carrying the smallest
effects (`intraday_5m` … `intraday_60m` around 0.0014–0.0016 against
`d10` at 0.018).

**Most likely an entitlement/plan limitation rather than a bug** — 403
is authorization, not a missing symbol — but that was not verified, and
no request was made to Polygon as part of this read-only work.

**Recommended:** confirm whether the Polygon plan covers `SPY` minute
aggregates; if not, decide explicitly whether the benchmark changes or
the intraday windows are marked unavailable rather than computed from
degraded inputs. Do not let stage 4 keep reporting success on it.

---

### Historical pipeline failures #11–#16 — CAUSE IDENTIFIED from logs (2026-11-02)

Recorded here because three earlier investigations left these
unattributed for want of log access. **Not new debt — already fixed by
PR #2** — but the record should say what actually happened.

Each of the six runs was examined independently, from its own log, with
no assumption of a shared cause. All six show **exactly one** failing
stage (8, "Train models"), `Etape esuate: 1`, and the identical crash:

    File ".../scripts/train_models.py", line 242, in persist
        int(evaluation.beats_all_baselines), evaluation.abstention_rate,
    TypeError: int() argument must be a string, a bytes-like object
               or a real number, not 'NoneType'

Causal chain, visible in every log: `insufficient data to fit` → every
prediction abstained (`Rata de abtinere: 1.0`) → `Toate metricile: {}` →
no baseline comparison possible → `Bate TOATE baseline-urile: None` →
`int(None)` raised.

| Run | Date | Usable rows | Train/test rows | Train clusters | Test clusters | Reported effective sample |
|---|---|---|---|---|---|---|
| #11 | 10-11 | 1,082 | 757 / 192 | 261 | 103 | **103** |
| #12 | 10-14 | 1,095 | 757 / 194 | 261 | 105 | **105** |
| #13 | 10-18 | 1,125 | 783 / 189 | 262 | 100 | **100** |
| #14 | 10-21 | 1,131 | 783 / 195 | 262 | 100 | **100** |
| #15 | 10-25 | 1,139 | 797 / 191 | 267 | 93 | **93** |
| #16 | 10-28 | 1,139 | 797 / 191 | 267 | 93 | **93** |

`skipped` on stage 4 in #12/#14/#16 is expected, not a failure: those
are Wednesday refresh runs (`0 2 * * 3`), the workflow says so, and the
summary step counts only `failure`.

**Two earlier findings are now corroborated from production:**

1. **PR #2 ended a 17-day, six-run outage of stage 8.** Line 242 is
   exactly what PR #2 changed to the three-state write
   `None if … is None else int(…)` alongside making the column
   nullable. Run #18, the first scheduled run after that merge,
   completed stage 8 and persisted `beats_all_baselines = NULL`.
   Previously an inference; now read from the failing logs.
2. **The cluster-count mislabelling in
   `MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md` is confirmed.**
   `Marime efectiva esantion` equals the **test** cluster count in all
   six runs while train clusters are 261–267, and the diagnostic note
   pairs **train rows** with **test clusters**
   (`"797 rows from only 93 clusters"`). Six production runs agree with
   the audit's local reproduction.

**Still unexplained:** *why* the fit had insufficient data. The logs
report the symptom, never which feature column emptied the set under
listwise deletion. That is the feature-coverage question the
2026-11-04 run is meant to answer.

---

### TD-19 … TD-23, and the retention repair — status unchanged

Run #18 (2026-11-01 09:27:37Z) started **8 h 45 m before** the retention
repair merged (18:12:28Z), so it ran the old code and emits none of the
new counters. Searched and confirmed absent from its log:
`keep_archived_source`, `keep_out_of_scan_scope`, `keep_unresolved`,
`keep_terminal_history`, all five `delete_*` verdicts, `ArticleArchive`,
`files_read`, `records_kept`, `duplicate_records`, `malformed_lines` —
**0 hits each**. No retention-repair verification can be claimed from
#18, and none is.

**What #18 did reveal — the over-deletion, now quantified per run:**

    stage 2  SCRIS: 153 rapoarte de eveniment, 6 randuri invechite curatate
             (159 existing rows, 153 regenerated, 6 deleted)
    stage 3  SCRIS: 129 evenimente canonice, 5 randuri invechite curatate

That single run destroyed **6 event reports and 5 canonical events** by
blanket sweep. The deletion rate is now measurable per run rather than
estimated.

**Also settled:** the CI test count. Run 41335408214 on `main`
(`c3116dd`) reports `Ran 5650 tests in 186.837s` / `OK (skipped=154)`
and 0 `##[error]`. That is 5,542 + 108 exactly, reconciling the open
arithmetic in `MARKETLENS_ARCHITECTURE_COMPLETENESS_AUDIT_2026_11_02.md`
§4.6, whose static count of 5,616 was the approximation.

---

## 2026-11-04 — production verification of the PR #3 retention repair

Source: `docs/POST_RETENTION_REPAIR_PRODUCTION_VERIFICATION_2026_11_04.md`
Appended only. No existing entry deleted, rewritten or duplicated; the
items below are updated **by reference**, keeping their original text.

**Run verified:** `pipeline.yml` #19, id `41799034857`, `event=schedule`,
attempt 1, SHA `9c94289efe9d68f934dc195c6acebc1de88b56b4`,
2026-11-04T08:22:45Z → 08:25:12Z (2 m 27 s), conclusion `success`,
6 h 22 m 45 s after the `0 2 * * 3` nominal time.

**Verdict: PASS on the repair's own objectives.** The repaired code was
deployed (`f224abc` is an ancestor; five blobs byte-identical),
executed, and changed production behaviour measurably.

---

### The retention repair — VERIFIED IN PRODUCTION

Counters, as printed (the code emits the Romanian `VERDICT_LABELS`, and
`counts()` is a `Counter`, so zero buckets are omitted entirely):

    Retentie randuri derivate (events):
          10  PASTRAT: articolul sursa e arhivat
      arhiva: 35/35 fisiere, 55,525 articole, 19,672 duplicate ignorate
    SCRIS: 154 rapoarte de eveniment, 10 pastrate

| Counter | Value |
|---|---|
| `keep_archived_source` | **10** |
| `keep_out_of_scan_scope` | 0 |
| `keep_unresolved` | 0 |
| `keep_terminal_history` | 0 |
| all five `delete_*` | **0** |
| `files_read` / `files_seen` | **35 / 35** |
| `records_kept` | **55,525** |
| `duplicate_records` | **19,672** |
| `malformed_lines` | **0** |
| `records_without_id` | 0 |
| `files_unreadable` | 0 |
| `UNRESOLVED` rows | **0 existed** (`NEREZOLVAT`: 0 occurrences) |

Behavioural change, measured against the last pre-repair run:

| | #18 (11-01, old code) | #19 (11-04, repaired) |
|---|---|---|
| stage 2 | `153 rapoarte, **6 randuri invechite curatate**` | `154 rapoarte, **10 pastrate**` |
| stage 3 | `129 evenimente, **5 randuri invechite curatate**` | `137 evenimente` (no deletion clause) |
| rows destroyed | **11** | **0** |
| archive consulted | no | **yes, 35/35 files** |

Zero deletions, zero dangling references (`orphan_attributions 0`,
`orphan_evidence 0`), zero compute exceptions, zero tracebacks, zero
`##[error]`. Pre-override stage outcomes: 15 success + 1 skipped
(stage 4, expected on a Wednesday refresh run), `Etape esuate: 0`.

---

### Feature coverage — 3 of 7 recovered, 4 unchanged

Baseline 2026-11-02 (1,295 observations) → run #19 (1,303):

| Feature | Nov 2 | Nov 4 | Change |
|---|---|---|---|
| `sentiment.mean_7d` | 10.3% | **100.0%** | +89.7 pp |
| `news.source_diversity_7d` | 10.3% | **100.0%** | +89.7 pp |
| `sentiment.dispersion_7d` | 8.6% | **97.5%** | +88.9 pp |
| `event.days_since_last` | 10.3% | 10.8% | +0.5 pp |
| `event.novelty_365d` | 9.6% | 10.1% | +0.5 pp |
| `event.independent_source_count` | 9.6% | 10.1% | +0.5 pp |
| `event.confidence` | 9.6% | 10.1% | +0.5 pp |

The split is exactly what the design predicted. The three recovered
features are **article-derived**: PR #3's `load_archived_articles` feeds
back 38,757 archived-but-still-linked articles, and coverage reaches
~100% in one run. The four unrecovered are **event-derived**, and
depend on records destroyed by earlier sweeps — the repair prevents
further loss but restores nothing. Seventeen of 24 features now sit
above 96%; three of those seventeen were at ~10% before this run.

---

### TD-26 — `_clean_rows` empties the fit set and never says which column · **OPEN · HIGH · now the binding constraint**

**Component:** `src/modeling/algorithms.py` (`_clean_rows`), surfaced by
`scripts/train_models.py`

Stage 8 of run #19 no longer crashes — it persisted
`beats_all_baselines = None` cleanly, the PR #2 nullable fix working for
a second consecutive run. But the fit still fails:

    Clustere (instrumente) : 274 antrenare / 79 testare
    Predictii generate: 173 (173 abtineri)
    Rata de abtinere: 1.0
    NOTA MODEL: insufficient data to fit — model will abstain on every prediction

`_clean_rows` is complete-case deletion over the **union** of all numeric
feature columns, so one column at 10.1% can empty the fit set however
well the other 22 do. Recovering three features to ~100% did not help,
because four `event.*` remain at ~10% and two `peer.*` at 0.0%.

**That explanation is consistent with every number in the log but is not
proven: the log never names the offending column.** With the retention
repair now verified and three features restored, this is what blocks the
research chain — ahead of TD-20 in practical terms, though TD-20 is what
would let the four sparse features recover.

**Recommended:** instrument `_clean_rows` to report rows removed per
column, run it read-only against production, and only then choose
between restoring event history (blocked on TD-20), narrowing the
fitting feature set (a modelling decision, not a gate change), or
imputation (explicitly forbidden by the current design). **Do not
weaken the qualification gate** — it was not touched and is not the
problem: `Marime efectiva esantion: 79`, `esantion mic: False`.

**Seventh consecutive confirmation of the cluster mislabelling:**
`Marime efectiva esantion` = the **test** cluster count (79) while train
clusters are 274, and the note pairs train rows with test clusters
(`"835 rows from only 79 clusters"`). Matches all six failed runs and
#18. `MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md` stands.

---

### Updates by reference to existing entries — no duplicates created

- **TD-19** (`db-latest` concurrency split) — **unrealised today, not
  fixed.** The daily pipeline ran 01:23:48→01:28:13Z and the research
  pipeline 08:22:45→08:25:12Z: a 6 h 54 m gap. That was drift, not
  design. Research-run starts have now ranged over 6 h 22 m – 7 h 27 m
  late against daily crons at 13:00/16:30/21:15 UTC. Entry stands as
  written.
- **TD-20** (mutable canonical id) — **untouched, and now visibly
  load-bearing.** It is what blocks re-deriving the destroyed events
  that keep the four `event.*` features at ~10%. Design work unstarted.
  Entry stands as written.
- **TD-25** (Polygon `SPY` 403) — **not exercised.** Stage 4 was skipped
  on this Wednesday refresh run, so the error did not occur. Untested,
  not resolved; the next **Sunday** run (`0 2 * * 0`, 2026-11-08) will
  exercise it. Entry stands as written.
- **TD-24** (Actions log access) — remains RESOLVED. This verification
  was only possible because of it: run #19's per-stage pre-override
  outcomes, retention counters and archive statistics exist **only** in
  the logs, in no REST endpoint, annotation or artifact.
- **Retention repair items** — the open question *"does the repair work
  in production?"* is now **answered: yes**, for what it was built to
  do. What remains open is TD-26, not the repair.

**Also recorded:** `peer.dispersion_5d` and `peer.relative_return_5d`
sit at **0.0% / 1,303**, skipped for want of defined peer
relationships. Pre-existing and unrelated to this repair, but a second
contributor to the union-of-columns problem in TD-26.

---

## 2026-11-04 (second entry today) — `_clean_rows` attrition diagnostic

Source: `docs/CLEAN_ROWS_FEATURE_ATTRITION_DIAGNOSTIC_2026_11_04.md`
Appended only. No existing entry deleted or rewritten. TD-26 is
**corrected and upgraded by reference** below rather than edited in
place, and one genuinely new item (TD-27) is opened after checking that
neither TD-20 nor TD-22 already covers it.

**Dataset:** `db-latest` release asset `marketlens.db`, SHA-256
`f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d`,
asset `updated_at` 2026-11-04T08:25:05Z — inside run #19's window
(`41799034857`, 08:22:45 → 08:25:12Z), commit
`9c94289efe9d68f934dc195c6acebc1de88b56b4`. Opened `mode=ro`. The DB
reproduces all nine persisted production figures exactly.

---

### TD-26 — CAUSE PROVEN 2026-11-04, and one claim in it was WRONG

The entry at line 1083 stands as written except for the two points
corrected here. It asked which column empties the fit set. Answer:

| | |
|---|---|
| Complete-case TRAIN rows | **0 of 835** (`fit_ridge` needs ≥ 2) |
| Complete-case TEST rows | 86 of 173 |
| Columns responsible | **5**, all `event.*`, each fatal alone |
| Coverage of those 5 in TRAIN | **0.00 %** — empty, not sparse |
| Coverage of those 5 in TEST | 58.96 % – 60.69 % |
| Other 20 columns in TRAIN | **100.00 %** |

The five: `event.confidence`, `event.days_since_last`,
`event.independent_source_count`, `event.novelty_365d`,
`event.quality_confidence`. Each kills all 835 rows **alone**; none has
sole blame; dropping any **one** restores **zero** rows. They overlap
perfectly, so all five must leave the union before one row survives.
Dropping all five would leave 825 of 835 — measured as a counterfactual
only, nothing changed.

**CORRECTION 1 — the `peer.*` claim in TD-26 was wrong.** TD-26 recorded
`peer.dispersion_5d` and `peer.relative_return_5d` as *"a second
contributor to the union-of-columns problem"*. They are not. Both carry
a row for all 1,303 observations with `value_json = 'null'` in **every
one**, so they are never numeric anywhere, never enter `numeric_names`,
and are **not columns in the design matrix at all**. They cost **zero**
rows. The intuition inverts: **partial availability destroys the fit
set; total unavailability is harmless.** TD-26 flagged that explanation
as unproven at the time; it has now been tested and failed.

**CORRECTION 2 — it is not sparsity, it is a chronological disjunction.**
Train window 2026-07-06 → 2026-08-15 (boundary
2026-08-15T07:07:32Z). Every numeric `event.*` value in the database
sits on an observation dated 2026-09-03 → 2026-10-21. The intersection
of "training window" and "has an event feature" is **empty by
construction**. More data does not fix this by itself.

**Why the features are null — the real cause:**
`research_features.calculation` says `'carried from the fused canonical
event (Phase 5)'`. No event, no value. And the events are gone:

| | |
|---|---|
| `research_observations` | **1,303** |
| `canonical_events` | **137** |
| `event_id` resolves | 137 (2026-09-03 → 2026-11-03) |
| `event_id` **dangling** | **1,166 (89.5 %)** (2026-07-06 → 2026-10-26) |
| **dangling within TRAIN** | **835 of 835 — 100.0 %** |
| dangling within TEST | 68 of 173 (39.3 %) |

The feature is numeric **iff** its event survives: of 1,303
`event.confidence` rows, 132 numeric/event present, 1,166 null/event
gone, 5 null/event present, and **0** numeric/event gone.

**So TD-26 is a symptom and TD-20 is the disease.** `_clean_rows` is
behaving exactly as written and documented — a correct listwise filter
whose only fault is reporting nothing about what it dropped. Downgrade
TD-26 from "the binding constraint" to **the visible face of TD-20**;
**TD-20 is the binding constraint.**

**Also corrected:** `MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md`
estimated 833 of 835 rows discarded. True figure: **835 of 835**. At 2
surviving rows `fit_ridge` clears its guard; at 0 it cannot.

**Also settled:** the 2026-10-07 evaluation fit successfully (746 train
rows, abstention 0.0294) with the **same 26 columns**, all five fatal
ones included. The column set never changed; the values moved out of the
train window. Consistent with everything above but **not provable** —
the Oct 7 release asset was overwritten by each later run.

---

### TD-20 — now the binding constraint, with the damage quantified

Entry at line 492 stands as written. What is new is the measured cost:
**1,166 of 1,303 research observations (89.5 %) are orphaned from their
canonical event**, and **100 % of the training split is**. All 137
surviving events postdate 2026-09-03, so the training window contains no
surviving event whatsoever. This is what keeps the four `event.*`
features near 10 % and what zeroes the fit set.

Re-deriving events before ids are stable would re-orphan the record
under new ids, so the sequencing in TD-20 is not merely tidy — it is
load-bearing. The decision is a design choice and remains unstarted:
(a) stabilise ids, re-derive, re-link; (b) fit on event-independent
features only (825 of 835 train rows are already complete without the
five); (c) treat the record as beginning 2026-09-03. Not a gate change
and not imputation in any case.

---

### TD-27 — nothing checks whether `research_observations.event_id` still resolves · **OPEN · HIGH · cheap**

**Component:** `scripts/audit_research_integrity.py`; `pipeline.yml`
stage 7 orphan counters

89.5 % of the research record points at a canonical event that does not
exist, and **no stage, audit or counter says a word.** Verified: stage 7
reports `orphan_attributions 0` and `orphan_evidence 0` — both genuinely
zero — but those cover the attribution and evidence tables only.
`audit_research_integrity.py` (500 lines) has exactly one orphan check,
`phase_25_9d.cache_hits_without_a_source`, and **no reference to
`canonical_event` or `event_id` anywhere**.

**Not a duplicate.** TD-20 is the *cause* (mutable identity); TD-22 is
audits that *exist but never run*; this is a check that **does not exist
at all**, in a script that would run it. Distinct, and the cheapest of
the three to close.

**Why it is HIGH despite being small:** this is why three weeks and six
failed runs never found the cause. The signal was one `LEFT JOIN` away
the whole time.

**Scope correction to today's earlier report.**
`POST_RETENTION_REPAIR_PRODUCTION_VERIFICATION_2026_11_04.md` said *"zero
dangling references (`orphan_attributions 0`, `orphan_evidence 0`)"*.
The counters were reported accurately, but the phrase implied a breadth
they do not have: the `research_observations.event_id →
canonical_events.canonical_event_id` join was never covered, and 1,166
references dangle there. Recorded here rather than by editing that
report.

---

### The cluster mislabelling — located to the exact line, 8th confirmation

Previously known as a symptom; now pinned to four lines:

- `scripts/train_models.py:336-337` computes both counts correctly —
  **274 train** clusters, **79 test**.
- `scripts/train_models.py:384` passes only `cluster_count=test_clusters`
  for both the model record and the evaluation.
- `src/modeling/engine.py:259` stores it as `train_cluster_count`.
- `src/modeling/engine.py:267-269` builds the note from `len(X)` (835
  **train** rows) and `cluster_count` (79 **test** clusters).

| Field | Persisted | Truth |
|---|---|---|
| `trained_models.train_cluster_count` | **79** | **274** |
| `training_notes_json` | `"835 rows from only 79 clusters"` | 835/274 and 173/79 |
| `model_evaluations.cluster_count` / `effective_sample_size` | 79 | **correct** (describes the test set) |
| `train_clusters = 274` | **never persisted** | computed, printed, discarded |

`effective_sample_size = 79` is right for what it measures and
`small_sample = 0` is a correct verdict (79 ≥ `MIN_EFFECTIVE_SAMPLE`
= 30). The distortion is confined to `train_cluster_count` and the
note's wording — which is precisely what made the diagnostic misleading:
it blamed clustering for a failure caused by orphaned events.
`MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md` stands.

**The qualification gate is not implicated and was not touched.** The
model is unqualified because `beats_all_baselines` is `None`, which
follows from having no coefficients. Nothing here argues for changing
the gate.

---

### Not new debt — recorded so it is not re-investigated

- **Missingness has three mechanisms, all working as designed.** Row
  exists with `value_json = 'null'` (engine ran, could not compute — a
  MissingPolicy outcome): `event.confidence` / `.independent_source_count`
  / `.novelty_365d` 1,171 each, `event.days_since_last` 1,162, `peer.*`
  1,303 each. No row at all (never written):
  `event.quality_confidence` for 1,130 of 1,264, `liquidity.baseline_*`
  for 28. Excluded by type (string, deliberately not integer-encoded):
  `entity.ticker`, `entity.exchange_id`, `entity.asset_class`,
  `event.category`, `event.event_type`.
- **No feature definition is missing from the registry.** All five fatal
  columns are defined, computed and written; four are written as an
  explicit null, which is a data fact, not a definition gap.
- **The upstream filters are correct:** 39 `quality_level = 'invalid'`,
  70 without a resolved `d5.abnormal_return` label, 186 embargoed by the
  6-day window. 1,303 → 1,264 → 1,194 design rows.
- **The local `data/marketlens.db` is from 2026-09-11** and is not the
  production dataset. Anyone diagnosing production must use the
  `db-latest` asset. (Related: TD-21, backup is one mutable asset — the
  reason the Oct 7 state is unrecoverable.)

**Evidence only. No fix implemented, and none is recommended before
TD-20 is decided.**

---

## 2026-11-04 (third entry today) — canonical event identity design + recovery feasibility

Source: `docs/CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md`
Appended only. No existing entry deleted or rewritten. TD-20 is
**expanded by reference** below; TD-21 and TD-27 are **escalated by
reference**; one genuinely new item (TD-28) is opened after checking
that no existing entry covers it. Design and feasibility only —
**nothing implemented.**

---

### TD-20 — design investigated; recommendation ready for approval

Entry at line 492 stands as written. The defect is now located to **one
line in a three-link hash cascade**, and the two links either side are
already stable:

```
article_id + event_type        → report_id      evt-sha1   STABLE
sorted(report_ids)             → canonical_id   ce-sha1   ← UNSTABLE
canonical_id + instrument_id   → observation_id obs-sha1   inherits
```

**Three findings that change the options materially:**

1. **The occurrence anchor already exists and is already persisted.**
   `canonical_events.fingerprint` = `event_type | sorted(primary+secondary
   entity ids) | 3-day time bucket` (`src/events/fingerprint.py:50`).
   Non-null on 100 % of rows; unique on 137 of 137 in production. No new
   identity primitive need be invented.
2. **A supersession pattern already exists at report level and works.**
   `events.supersedes_event_id` + `version` + `status`, with
   `TERMINAL_STATUSES` honoured by retention. `canonical_events` has no
   equivalent. The recommendation extends a proven mechanism.
3. **`event_corrections` exists with 0 rows** — never used; the natural
   home for merge/split audit records.

**Recommended: Design D — fingerprint-anchored immutable identity +
unknown-time guard + explicit alias/lineage table.** Chosen over the
cheaper options on evidence, not preference:

- Anchoring on the fingerprint alone would have **merged 4 of 1,056**
  distinct canonical events (**0.38 %**). All four are `earnings` rows
  with an **empty `event_time`**: `_time_bucket(None)` returns the
  literal `"unknown"`, collapsing every unknown-time event of that type
  and entity set into one bucket. Guarded to 0 % by refusing
  fingerprint-anchored identity when `event_time` is unknown and leaving
  the identity **explicitly unresolved** instead.
- An alias table alone leaves ids churning on every membership change.
- Anchoring on the earliest report id breaks exactly when that report is
  archived — the trigger that caused this incident.

**Membership becomes evidence, not identity.** That is the conceptual
correction underneath everything else: a report set is what we know
*about* an occurrence, not *which* occurrence it is.

**Single chokepoint:** `src/fusion/engine.py:98` is the only mint site,
and `fuse_events.persist()`'s `id_map` is the only remap.

---

### TD-20 — the complete causal chain of the loss, now established

```
archive_old_articles.py moves an article out of `articles`
  → populate_events.py no longer scans it (reads `articles`, not the archive)
  → its report is absent from the rebuild
  → pre-PR#3 retention deletes the report as "stale"
  → fuse_events re-fuses the group without it
  → canonical_id changes (membership-keyed hash)
  → research_observations / event_studies / signals .event_id dangle
  → the five event.* features go null
  → _clean_rows deletes every training row
```

**PR #3 fixed the retention link only.** `load_articles_with_entities`
(`scripts/populate_events.py:122`) still reads `FROM articles`; the
archive is consulted for the retention decision, **never as a scan
source**. Measured consequence: that query returns **3,630** articles,
and **none** of the 1,512 lost reports is among them. **Re-running the
pipeline today regenerates zero of them.** Tier-2 recovery needs an
archive-aware scan path — a code change, not a data problem.

---

### Historical recovery — FEASIBLE, 97.9 % with proven identity

Identity is content-addressed, so recovery is **verifiable**: regroup a
candidate membership, recompute the hash, compare. A match proves the
membership complete; one missing report changes it.

**Controls, all passing before anything lost was touched:**
production 137/137 re-derive from `fusion_decisions`; `corpus_v2`
1,056/1,056 and the Sep-11 DB 581/581 re-derive from
`canonical_event_reports`; `observation_id` 1,303/1,303.

| Tier | Events | Obs | Share | Evidence |
|---|---|---|---|---|
| **1 recoverable from preserved structured records** | 1,035 | **1,035** | **88.8 %** | in a snapshot, membership complete, **id re-derives exactly** |
| **2 reconstructable, needs new derivation** | 107 | **107** | **9.2 %** | membership from `fusion_decisions`; reports re-derivable from articles |
| **3 partially recoverable** | 20 | 20 | 1.7 % | membership incomplete, **hash does not re-derive** |
| **4 irrecoverable identity** | 4 | 4 | 0.3 % | no membership record anywhere |

**Where the lost records survived — two places nobody had checked:**

- **`fusion_decisions` is NOT in `delete_canonical_events`'s cascade**
  (which covers `canonical_events`, `canonical_event_participants`,
  `canonical_event_reports`, `fusion_contradictions`, `fusion_timeline`,
  `fusion_review_cases`). It therefore still holds
  `report_id → canonical_event_id` for **1,153 of the 1,166** dangling
  ids. **This survived by accident, not by design.** It must become a
  documented do-not-prune invariant.
- **`data/marketlens_corpus_v2.db` (local, 2026-10-04)**: 1,056 canonical
  events, 1,541 reports, 1,541 membership rows, 48,392 articles — of
  which **1,023 are in the dangling set**. **`data/marketlens.db`
  (local, 2026-09-11)**: 581 canonical events, **all 581** dangling.
  Union: **1,035** with complete hash-verified records.

**All 1,512 lost report ids are locatable.** `report_id_for` is
invertible; inverted against every known article id × 51 event types:
entity-linked articles **1,512/1,512 (100 %)**, `news_articles`
**100 %**, archive JSONL 1,478 (97.8 %), production `articles` **0**.

**Not claimed:** that all 1,166 are recoverable because the articles
survive. Articles survive for **100 %** of needed reports, yet only
88.8 % are tier 1, because recovery needs the **grouping**, not the
sources. For the 24 observations in tiers 3–4 the articles exist and the
identity still cannot be proven; **they must stay explicitly
unresolved**, not re-fused on a guess.

**Recovery would rewrite nothing.** `observation_id =
obs-sha1(event_id|instrument_id)`, verified 1,303/1,303, so restoring the
canonical ids restores observation identity **identically** — no
observation, label or timestamp write is needed at all.

---

### TD-21 — ESCALATED to **HIGH** by reference (was MEDIUM)

Entry at line 520 stands as written. Two reasons to raise it:

1. **The 88.8 % tier-1 recovery option rests on two local, gitignored,
   unbacked files.** One disk failure ends it. This is no longer a
   hypothetical backup concern; it is the project's only route to its own
   history.
2. It is why the 2026-10-07 state — the last run that fit successfully —
   **cannot be examined at all.** One mutable release asset, overwritten
   every run, no history.

**Recommended first action of the whole programme:** copy both snapshots
and export `fusion_decisions`, with SHA-256 recorded. Purely additive,
needs no architectural decision.

---

### TD-27 — ESCALATED by reference: a third orphaned consumer found

Entry added earlier today stands as written. New measurement: **`signals`
is also orphaned — 421 of 545 rows reference a canonical event that no
longer exists.** Previously unreported; the register's dangling-reference
count should be read as **three** durable consumers, not two:

| Consumer | Rows | Dangling |
|---|---|---|
| `research_observations.event_id` | 1,303 | **1,166** |
| `event_studies.event_id` | 1,303 | **1,166** |
| **`signals.event_id`** | 545 | **421** |

Structural cause, now quantified: **zero `FOREIGN KEY` declarations** in
the fusion and research schemas (4 exist repository-wide, all in
`src/data_access/schema.py`), and no `UNIQUE` constraints. Every
cross-table event reference is implicit, so nothing in the system *can*
detect a dangling one.

---

### TD-28 — the recovery procedure exists and is unused · **OPEN · MEDIUM · documentation**

**Component:** `scripts/recover_historical_corpus.py`

Found during this investigation: the project already established the
correct procedure for exactly this class of work, and it is not
referenced by any current plan or by TD-20.

> *"RECOVERED HISTORY CREATES A NEW DATASET VERSION. IT DOES NOT REWRITE
> THE PAST EXPERIMENT."* — old DB opened `mode=ro`, new corpus built in
> **its own file**, manifest hashes measured from the untouched original.

That pattern is what makes the staged recovery plan safe: **stages 5–7
cannot damage production because production is never opened writable.**

**Not a duplicate.** TD-06 (scripts reimplement library modules) was
half-withdrawn and is about layering; TD-22 is about audits that never
run. This is a *procedure precedent* that new work should follow rather
than reinvent, and the gap is that nothing points to it.

**Recommended:** reference it from TD-20 and from any approved recovery
task. No code change.

---

### Decisions awaiting approval — nothing started

**Architectural:** adopt Design D; accept the 0.38 % wrong-merge class as
guarded rather than eliminated; membership becomes evidence not identity;
retention stops pruning canonical rows by absence; declare
`fusion_decisions` a lineage store.

**Scope:** tier 1 only (1,035 / 88.8 %) or tiers 1+2 (1,142 / 97.9 %);
whether to import from `corpus_v2` (hash-verified, provenance
unconfirmed); confirm the 24 stay unresolved; confirm recovery targets a
new database file.

**Eight separate implementation tasks (T1–T8), none started.** T1
(preserve the snapshots) is the only one recommended before the
architecture is decided.

**Safeguards held in the design:** historical identities never silently
change; merges/splits auditable; a missing event is never replaced with a
guessed one; unresolved identities stay explicitly unresolved;
observations, labels and timestamps never silently rewritten; no gate
weakened; no imputation; nothing deleted during recovery.

**Nothing was implemented, no event re-derived, no identifier altered, no
database written. Three databases and 35 archive files were opened
read-only.**

---

## 2026-11-04 (fourth entry today) — TD-20 Stage 0: evidence preserved

Source: `docs/TD20_STAGE0_EVIDENCE_PRESERVATION_REPORT_2026_11_04.md`
Appended only. No existing entry deleted or rewritten. TD-21 is
**reduced, not closed**, by reference below. No new debt item is opened:
Stage 0 created no debt, and the residual risk belongs to TD-21, which
already exists. **T1 of eight tasks is done; T2–T8 remain unstarted.**

---

### TD-20 — Stage 0 (T1) COMPLETE 2026-11-04 · evidence is no longer a single point of failure

The recommendation at the end of the design investigation was to preserve
the evidence before anything else, because the 88.8 % tier-1 recovery
route rested on two local, gitignored, unbacked files. Done, additively:

| Preserved | Size | SHA-256 (verified on both sides) |
|---|---|---|
| corpus_v2 snapshot (2026-10-04) | 205,807,616 | `95179ed1a0dd081070affb671bf17969a712b72686afae531b61dcca79dc4228` |
| local snapshot (2026-09-11) | 195,997,696 | `0b14ab83987fef582b8ed1983e4fb81ac5cb11f50384491a64b4110d203c9f5a` |
| run #19 production DB | 311,365,632 | `f514c2b0426faf9cb898914d74c4e7ab468b7829fca8454499def5d56a71755d` |
| `fusion_decisions` JSONL (1,676 rows) | 544,688 | `86c74d01f67fa11ed2a26f034c7cb4f568b0cfbcc6faf12a47abddfee3c2c806` |
| `fusion_decisions` CSV | 303,471 | `f99a90bc6ebde6c5cfaa59c337999692dd220c0b7c89049d4e807b0af2fc515a` |

All in `C:\Users\GeorgetaS\Documents\MarketLensBackups\`, under new
date-stamped names. Byte equality confirmed three ways (size, SHA-256,
`cmp`) — **3 of 3 IDENTICAL**. The three pre-existing backups were not
touched. **Originals retain their content hash *and* their nanosecond
mtime**, so the reads did not modify them.

**The copies are usable evidence, not just matching bytes.** Each opened
read-only: `quick_check = ok`, with `canonical_events` = 1,056 / 581 /
137 and `fusion_decisions` = 1,541 / 846 / 1,676 — matching the design
report exactly.

**Run #19's database was genuinely at risk.** The newest pre-existing
backup was `marketlens-db-latest-after-sunday-2026-11-01.db`, the Nov 1
state, which predates the retention repair's first production run.
Run #19's database existed only as a session-scratchpad copy in a temp
directory subject to routine cleanup. Its hash was asserted against the
expected asset hash **before** the export was allowed to run, so the
export cannot have come from any other database.

**The `fusion_decisions` export carries the lineage independently.**
Re-derived from the 544 KB export file alone, with no database access:
1,290 canonical groups, **1,153 of the 1,166 dangling ids** present,
**1,033 hash-proven**, control **137/137**. Identical to the figures the
design report measured against the database. If every copy of the
production database were lost, that one small file would still carry the
recoverable identity.

Content notes for whoever uses it: 9 columns, `ORDER BY decision_id`
(so re-export is reproducible), 1,676 distinct `decision_id` and
`report_id` (1:1, as `decision_id_for(report_id)` implies), 1,290
distinct `canonical_event_id`, and **zero NULLs in any column** — so the
CSV is fully faithful too, though the JSONL is designated authoritative
because it preserves SQL NULL structurally.

---

### TD-21 — REDUCED, NOT CLOSED (escalated to HIGH earlier today)

Entry at line 520 stands as written, and the HIGH escalation stands.

**What is fixed:** the evidence is no longer one accidental file away
from loss. It now survives accidental deletion, in-place overwrite by a
pipeline run, and session-temp cleanup. Three database generations plus
the lineage export are retained under distinct names.

**What is NOT fixed:** source and destination are the **same physical
volume** (`C:`, 124 G, 93 % used, 9.0 G free). Per the task's own
constraint, **copying to the same drive is not an independent
disaster-recovery backup.** It gives no protection against drive or
controller failure, filesystem corruption, ransomware, or loss of the
machine — which is precisely TD-21's subject.

**To actually close TD-21:** move at least the two snapshots (402 MB)
and the export (544 KB) to a **different physical device or off-machine
location**. Out of scope for Stage 0 and not performed.

**Also noted, no action taken (deletion is forbidden here):** the backup
directory now holds six database files totalling ~1.6 GB on a volume at
93 %. Whether to retain all three older `db-latest` generations is a
decision for the user.

---

### Carried forward unchanged

- **`corpus_v2` provenance is still unconfirmed.** It is a prior phase's
  recovery artefact (`scripts/recover_historical_corpus.py`), not a
  direct pipeline output. Its 1,056/1,056 internal hash control is
  strong; that it descends from the same production lineage is **not
  proven**. Preservation does not resolve this — it must be confirmed
  against `docs/PHASE_25_9I_F7_ARCHITECTURE.md` before any import
  (design report §9.2, decision 7).
- **The `fusion_decisions` do-not-prune invariant is still undocumented
  in code.** The export protects today's rows; it does not stop a future
  change from adding the table to `delete_canonical_events`'s cascade.
  That belongs to T4.
- **TD-26, TD-27, TD-28 unchanged.** Stage 0 touched no code, so the
  three dangling-reference consumers (`research_observations` 1,166,
  `event_studies` 1,166, `signals` 421), the absent integrity check and
  the zero `FOREIGN KEY` declarations are all exactly as recorded.

---

### Programme status — T1 of T8 done

| Task | Status |
|---|---|
| **T1 preserve snapshots + `fusion_decisions`** | **DONE 2026-11-04 (same-volume caveat)** |
| T2 alias/lineage schema | not started — needs approval |
| T3 referential-integrity audit checks | not started — needs approval |
| T4 stable identity in `fuse_events` + retention | not started — **needs the §9.1 architecture decision** |
| T5 archive-aware scan path | not started — tier 2 only |
| T6 historical reconstruction into a new file | not started |
| T7 rebuild studies and features in that file | not started |
| T8 independent verification | not started |

**Nothing beyond Stage 0 was begun. No schema change, no identity
implementation, no historical recovery.** The next decision is the
architecture question in
`CANONICAL_EVENT_IDENTITY_STABILITY_DESIGN_2026_11_04.md` §9.1 — adopt
Design D, or not.

**Stage 0 was additive only:** no original modified or moved, no file
deleted or overwritten, no database written (all opened `mode=ro`, no
`-wal`/`-shm` side-cars), no code/schema/workflow/test changed, no
pipeline run, no event re-derived, no identifier altered.

---

## 2026-11-04 (fifth entry today) — corpus_v2 provenance verified

Source: `docs/CORPUS_V2_PROVENANCE_VERIFICATION_2026_11_04.md`
Appended only. No existing entry deleted or rewritten. TD-20 is updated
**by reference**; one claim carried in the design report and in the
Stage 0 note is **corrected** below. No new debt item is opened — the
investigation resolved an open question rather than finding new debt,
and the one residual gap is unclosable rather than actionable.

---

### TD-20 — corpus_v2 provenance: **PARTIALLY VERIFIED, sufficient for Tier 1**

The open question *"is corpus_v2's lineage trustworthy?"* — raised as a
limitation in both the design report and the Stage 0 note — is now
answered on evidence, and the answer splits honestly:

| Link | Verdict |
|---|---|
| corpus_v2 internal consistency | **PROVEN** |
| corpus_v2 ← Sep-11 `data/marketlens.db` | **PROVEN** |
| Sep-11 ← production | **PARTIAL CORROBORATION** |
| *which* production run made the Sep-11 file | **UNVERIFIABLE** |

**The lineage chain is explicitly recorded, not inferred.** corpus_v2
carries `recovery_runs` (1 row: `rec-a8472b411f4b4073`, pipeline
`f7.recovery.v1`, commit `3dbfde7db4d560d20ca0b39be3c5dab401390d75`,
2026-10-01T17:30:22Z → 17:33:22Z, status `complete`, errors `[]`),
`corpus_versions` (2), `research_snapshots` (2), `recovery_provenance`
(3,653) and `cross_version_event_map` (1,054).
`recovery_runs.source_snapshot_id = research_snapshot_v1` →
`canonical_corpus_v1` → `storage_location = data\marketlens.db`.

**All four recorded manifest hashes recompute exactly**, using the
project's own `corpus_manifest` / `snapshot_manifest` / `manifest_hash`:

| Test | Hash | Verdict |
|---|---|---|
| `canonical_corpus_v1` vs the Sep-11 file | `99777b5971b088a9012fd22e8da0f7228ddeac09b30d93bc8349c31b00a2ca9d` | **MATCH** |
| `research_snapshot_v1` vs the Sep-11 file | `1d0010564b85abeaceb93d56a5b14ba72e71eac874f30c69661ff7ada116c2f7` | **MATCH** |
| `canonical_corpus_v2` vs corpus_v2 | `4247f543904204c9d60f86b9ab6858e3bd3bd9fcc635e5950c5b60e148cb2ddb` | **MATCH** |
| `research_snapshot_v2` vs corpus_v2 | `4ccab384d37a9eb249ce2bd61b44692c77a0df3dc7121dc79c3ed6940e66b0bc` | **MATCH** |

These are **content manifests over records** (event id, fingerprint,
`first_reported_at`, `event_type`; observation id, instrument, cluster,
cutoff, quality), **not file digests** — the Sep-11 file's own SHA-256 is
`0b14ab83…`, unrelated. So this is not a file-hash coincidence argument.

**Also resolved: the Oct-4 mtime vs the Oct-1 freeze.** The frozen
manifest still recomputes, and every recorded count equals the actual
count today (articles 48,392; canonical_events 1,056; event reports
1,541; observations 1,056; features 34,397; labels 16,116). Content is
provably unchanged; what touched the file on Oct 4 is unknown.

**Timing discipline holds:** 0 of 3,653 `recovery_provenance` rows have
`information_time >= recovered_at`. No look-ahead.

**The irreducible gap:** no production run record binds the Sep-11 file
to a named pipeline run, and `canonical_corpus_v1`'s identity is recorded
*inside corpus_v2*, by the recovery run itself. Test 1 proves the record
matches the file; it cannot prove the record was made in good faith.
**This cannot be closed with available evidence** — it is a limitation to
state, not a task to schedule.

**Why Tier 1 is nonetheless safe:** the acceptance test does not depend
on file provenance. An id is imported only if production already
references it **and** the snapshot membership hashes to it under
`canonical_id_for`. Measured: **1,035 of 1,035 Tier-1 ids re-derive.** A
content-addressed id that re-derives from its membership is its own
proof, and an unrelated database could not contain SHA-1-derived ids that
production's observation table already references.

---

### CORRECTION — the snapshots outrank production's own `fusion_decisions`

The design report treated production `fusion_decisions` as the lineage
reference and the snapshots as corroboration. **That ordering is wrong.**

| | |
|---|---|
| Shared ids (snapshots ∩ production `fusion_decisions`) | 1,026 |
| Disagreeing on membership | **100** |
| Snapshot membership re-derives the id | **100 of 100** |
| Production membership re-derives the id | **0 of 100** |

In every case production holds **fewer** reports and **never any extra**.
Cause: `fusion_decisions` is keyed `decision_id_for(report_id)` and
written `INSERT OR REPLACE`, so a deleted or regrouped report overwrote
its row. **Production's lineage is degraded; the snapshots are intact.**
These are the same cases the design report classified as "membership
unproven" — the snapshots resolve them.

**Consequence for any approved T6:** snapshot membership must take
precedence where the two disagree. A plan preferring production would
import degraded memberships.

---

### The 12 Sep-11-only Tier-1 ids — explained, and partially corroborated

The design report asked whether these were independently corroborated.

| Check | Result |
|---|---|
| Mapped by `cross_version_event_map` to a corpus_v2 id | **12 of 12**, all `relation='same'` |
| Mapped target exists in corpus_v2 | **12 of 12** |
| Membership re-derives the Sep-11 id | **12 of 12** |
| Production `research_observations` row exists | **12 of 12** |
| Production `event_studies` row exists | **12 of 12** |
| **Membership independently corroborated by production** | **2 of 12** |

The same occurrences **are** in corpus_v2, under different ids, because
re-fusion with un-floored entity resolution regrouped them. Their
**identity** is corroborated by two independent production tables; their
**membership** is independently corroborated for only **2 of 12**. The
other **10 rest on a single source** — partial corroboration, not proof.
Import as a flagged subset or defer (costing 10 of 1,035).

**Tier-1 source split:** 454 from corpus_v2 only, 12 from Sep-11 only,
**569 in both with identical membership *and* identical fingerprint**.
**Both snapshots are required**; neither alone reaches 1,035. And the
**33** snapshot ids production references nowhere must be **excluded**.

---

### TD-20 — Design D STRENGTHENED, not weakened

1. **The alias primitive already exists and works.**
   `cross_version_event_map` (579 `same`, 474 `new`, 1 `changed`) is the
   old→new mapping Design D specifies, and it already handled a real id
   transition — the 12 renames. All **581 of 581** v1 ids are accounted
   for (579 `same` + 2 in the `changed` entry).
2. **The fingerprint anchor is empirically validated under the hardest
   available stress test.** It matched **579 of 581** occurrences across
   a full re-fusion *with different entity resolution* — exactly the
   change that breaks membership-keyed ids — with **569/569** fingerprint
   agreement on shared ids.
3. **The collision class was detected and NOT merged, by existing code.**
   The single `relation='changed'` entry **is** the collision:
   fingerprint `evt-217cb3b7f22021166e6b`, ids `ce-11ff40cb67dfee4d` and
   `ce-1c80ea982958cfa7`, both `earnings` with **`event_time` NULL**,
   present in both corpora. `compare_corpora` refused to force a 1:1
   correspondence. **The project already implements the behaviour Design
   D's unknown-time guard formalises, and it behaved correctly on real
   data.**

**Collision rate re-measured across three corpora** (1,774 canonical
events, up from one sample of 1,056): Sep-11 1 collision / 2 events
(0.34 %), corpus_v2 2 / 4 (0.38 %), production 0 / 0. **Every colliding
event in every corpus is `earnings` with `event_time` NULL** — three
independent corpora, one mechanism, zero exceptions. The guard closes
100 % of observed collisions. Still an estimate from observed corpora,
**not a bound**.

**New sub-decision for §9.1:** reuse `cross_version_event_map` instead of
creating `canonical_event_aliases` (design report §7.2), or state why a
new table is needed. It already carries `relation`, old/new id sets,
`fingerprint` and `note`. A decision, not a change — nothing was
modified.

---

### Limitation recorded: manifests protect identity, not values

`corpus_manifest` covers event ids, fingerprints, `first_reported_at` and
`event_type`; `snapshot_manifest` covers observation identity,
instrument, cluster, cutoff and quality — **never a label value**, by
design, so a manifest is computable without reading an outcome. The
consequence: **feature and label *values* in corpus_v2 are not
hash-protected** and were not verified. Identity is provable; values are
not. Relevant to any approved T7, which rebuilds features anyway.

Also unverified: corpus_v2's 48,392 articles were not traced to
production ingestion records, and the 33 unreferenced ids were not
individually examined.

---

### Programme status — unchanged except for one decision now answerable

T1 remains the only completed task. **Decision 7 of the design report
§9.2 ("import from corpus_v2?") is now decidable: yes for Tier 1, under
four conditions** — import only ids production references; accept only
hash-re-deriving memberships; prefer snapshot membership over production
`fusion_decisions`; flag or defer the 10 weakly-corroborated ids.

**Design D itself (§9.1) and T2–T8 still await approval. No recovery was
started.** Three databases opened read-only; no recovery, fusion,
population, feature or training script executed; no database written, no
id altered, no observation re-linked, no source or backup modified, no
code/schema/test changed, no workflow dispatched. Matching hashes were
**not** treated as proof of production lineage, and no missing provenance
was invented.

---

## 2026-11-04 (sixth entry today) — TD-20 T2 implemented: canonical identity lineage schema

Source: `docs/TD20_T2_CANONICAL_EVENT_LINEAGE_SCHEMA_IMPLEMENTATION_2026_11_04.md`
Appended only. No existing entry deleted or rewritten. TD-20 is updated
**by reference**; TD-27 gains a status note **by reference**. No new debt
item is opened — T2 closed a design gap rather than finding new debt, and
the two residual items below belong to TD-20 and TD-27, which exist.

**Authorization:** owner approved **Design D**, Tier-1 recovery as the
direction, and **T2 only**. No production migration or deployment was
authorized, and none was performed.

---

### TD-20 — T2 COMPLETE 2026-11-04 · the lineage structures exist, and nothing reads them

Three new tables in `src/data_access/canonical_identity_schema.py`
(`SCHEMA_VERSION = "25.9I-TD20.T2"`), wired into
`initialize_fusion_schema` with 11 added lines:

| Table | Grain |
|---|---|
| `canonical_event_identity` | one row per canonical id ever issued — basis, fingerprint, resolution state, status, supersedes, version |
| `canonical_event_transitions` | one row per transition — type, state, **required** reason, evidence, actor, revert fields |
| `canonical_event_aliases` | **one row per (old → new) edge**, grouped by transition |

Transition types: `merge`, `split`, `supersession`, `identity_correction`,
`rename`. States: `proposed`, `applied`, `reverted`.

**Merge and split are edges, not a 1:1 alias column.** A merge is N rows
sharing one successor; a split is N rows sharing one predecessor. No JSON
arrays, both directions indexed, so T4's resolver gets index seeks rather
than a scan.

**The unknown-time guard is enforced in SQL, not left to callers.** A
`fingerprint`-anchored identity with `event_time_known = 0` is
**unrepresentable**. That closes the measured collision class — 0.34–0.38 %
across three corpora (1,774 events), every colliding event an `earnings`
row with NULL `event_time`. A missing event can no longer be replaced with
a guessed one by accident. An unresolved identity must additionally carry a
stated reason; "unresolved" is a position, not an empty field.

---

### TWO INSPECTION FINDINGS THAT CHANGED THE APPROVED DESIGN

**1. Lifecycle metadata CANNOT live on `canonical_events`.** The design
said to mirror the `events` inline pattern (`supersedes_event_id`,
`version`, `status`). Following it literally would have built a **silent
data-loss bug**, measured:

```
before re-fusion: ('ce-1','earnings','fp-1','superseded','ce-0')
after  re-fusion: ('ce-1','earnings','fp-1','active',    None)
```

`fuse_events.persist()` uses `INSERT OR REPLACE` naming 17 columns, and
`REPLACE` is `DELETE`+`INSERT`, so **any unnamed column reverts to its
default on every fusion run**. Lifecycle written today would be gone after
the next Wednesday refresh, with no error and no log line. Hence a side
table keyed by `canonical_event_id`. Kept as a regression test, because
the next person will have the same obvious idea.

**2. SQLite prohibits expressions in `PRIMARY KEY`.** The duplicate-edge
guard needs `COALESCE(new_canonical_event_id,'')` — without it, SQLite
treats each NULL in a composite key as distinct and `(t, old, NULL)` can
repeat. Solved with a unique expression index `ux_cea_edge`. The NULL hole
is explicitly tested.

---

### DECISION — `cross_version_event_map` is NOT reused

Recorded because the provenance report raised reuse as an open
sub-decision, and the answer is **no**.

It was considered seriously: the fields look right, it is populated
(1,054 rows), and it already handled a real id transition correctly.
Rejected on four grounds:

1. **Wrong grain** — its row is "two corpus versions being compared";
   `old_corpus_version`/`new_corpus_version` are `NOT NULL`. A runtime
   merge has no corpus-version pair.
2. **Not index-resolvable** — id sets are JSON arrays; resolving "what did
   this become?" means a full scan plus JSON parsing.
3. **Not auditable as required** — no reason, evidence, actor or revert
   state.
4. **Decisive: repurposing it would damage the F.7 lineage record**, which
   `CORPUS_V2_PROVENANCE_VERIFICATION_2026_11_04.md` shows is load-bearing
   evidence for Tier 1 — it is what explains all 12 Sep-11-only ids.

`event_corrections` was also rejected: keyed on `events.event_id` (a
**report**), grain is one field's old/new value. An identity transition is
neither report-level nor field-level.

**No duplicate mechanism introduced.** `cross_version_event_map` stays the
historical corpus-comparison record; the new tables are the operational
ledger. The grains do not overlap.

---

### TD-27 — partially addressed by reference, not closed

The entry stands as written. T2 **declares a `FOREIGN KEY`** from
`canonical_event_aliases.transition_id` to
`canonical_event_transitions.transition_id` — the first such declaration in
the fusion/research schemas, which had **zero**.

**It does not close TD-27.** Two reasons, both tested and documented:

- Enforcement requires `PRAGMA foreign_keys = ON`, which is **not enabled
  anywhere** in the project. Turning it on globally would change behaviour
  for every other table and belongs to TD-27, not T2.
- That pragma is a **no-op inside a transaction**, so a caller who sets it
  mid-transaction will wrongly believe it took effect. Verified: the orphan
  insert was accepted mid-transaction and rejected on a clean connection.

The three dangling-reference consumers are untouched and unchanged:
`research_observations` 1,166, `event_studies` 1,166, `signals` 421.

---

### Verification

| Check | Result |
|---|---|
| New targeted tests | **51, OK** (0.086 s) |
| Full suite, exactly as CI runs it (`PYTHONPATH=src python -m unittest discover -s tests -t .`) | **Ran 5,701 — OK** |
| Arithmetic | 5,650 CI baseline **+ 51** = 5,701 |
| `check_registry_collisions.py` | **exit 0**, 389 companies, no blocking collisions |
| Existing canonical rows after migration | **full-row equality**, not row counts |
| `PRAGMA table_info(canonical_events)` | **unchanged** — no `ALTER TABLE` |
| All three tables after migration | **empty** — no auto-alias, no auto-merge |
| Rollback | 6 tests: drops exactly the 3 tables, idempotent, re-appliable |
| `data/marketlens_corpus_v2.db` | `95179ed1…` **unchanged** |
| `data/marketlens.db` | `0b14ab83…` **unchanged** |
| db side-cars | none — no database opened writable |

Two **pre-existing** local-environment notes, neither a code failure:
`tests/data_access/test_schema.py:19` does a bare
`from recommendation_log import …` needing `src/` on `sys.path` (passes
under CI's invocation, and in the full run above); and
`check_registry_collisions.py` raised `UnicodeEncodeError` on `ă` under the
Windows **cp1252 console**, exiting 0 with `PYTHONIOENCODING=utf-8`.

**Files:** `canonical_identity_schema.py` (new, 340 lines),
`test_canonical_identity_schema.py` (new, 663 lines, 51 tests),
`fusion_schema.py` (**+11 lines**, 0 deletions). **Not committed** —
committing was not requested; the changes sit in the working tree on
`fix-historical-retention` at `f224abc`.

---

### Deliberately absent, so T3/T4 do not assume otherwise

- **No writer API.** No `record_transition()` helper; the CHECK constraints
  are currently the only validation. T4 should add one so they become a
  backstop.
- **No resolver.** Indexes are in place; resolution semantics — chained
  transitions, and what to return for a `reverted` transition — are a T4
  decision.
- **No backfill of `canonical_event_identity` for the 137 live ids**, by
  design: that would be an identity assertion, which T2 was not authorized
  to make. Each would land as `identity_basis='report_set'`.
- **No consumer resolves aliases.** The only production code change is 11
  lines creating empty tables.

**Out of scope and confirmed not done:** `canonical_id_for` unchanged;
fingerprint formula unchanged; no production id remapped; no alias or
lineage row inserted; no event re-derived; no observation re-linked;
`research_observations`/`event_studies`/`signals` untouched; feature
computation and `_clean_rows` untouched; qualification gates and thresholds
untouched; no pipeline run; no workflow dispatched; no production database
or backup modified; **T3, T4 and all later stages not started.**

**Programme status: T1 and T2 done. T3–T8 await explicit owner approval.**
The evidence conditions from the provenance report still bind T6 — import
only ids production references, accept only hash-re-deriving memberships,
prefer snapshot membership over production `fusion_decisions`, flag the 10
weakly-corroborated ids.

---

## 2026-11-04 (seventh entry today) — TD-20 T3: canonical reference integrity is now measurable

Source: `docs/TD20_T3_CANONICAL_EVENT_REFERENTIAL_INTEGRITY_AUDIT_2026_11_04.md`
Appended only. No existing entry deleted or rewritten. **TD-27 is now
largely addressed** and updated by reference; TD-20 and TD-22 gain
status notes by reference. No new debt item is opened.

**Authorization:** owner approved **T3 only**. T4, stable identity
generation, alias creation, recovery and production migration were not
authorized and were not performed.

---

### TD-27 — SUBSTANTIALLY ADDRESSED 2026-11-04 · the join finally exists

The entry stands as written. Its substance — *"nothing checks whether
`research_observations.event_id` still resolves"* — is now false, which
is the point.

`scripts/audit_research_integrity.py` gained three read-only anti-join
checks, one per durable consumer:

```sql
SELECT COUNT(*) FROM <table> r
LEFT JOIN canonical_events c ON c.canonical_event_id = r.event_id
WHERE r.event_id IS NOT NULL AND c.canonical_event_id IS NULL
```

Each reports total rows, matched rows, NULL references **separately**,
dangling rows, dangling distinct ids, both percentages, and a
deterministic lowest-ids-first sample.

**Measured against the preserved run #19 snapshot, reproducing the
2026-11-04 baseline exactly:**

| Relationship | Rows | Matched | Dangling | % of non-null |
|---|---:|---:|---:|---:|
| `research_observations.event_id` | 1,303 | 137 | **1,166** | 89.49 % |
| `event_studies.event_id` | 1,303 | 137 | **1,166** | 89.49 % |
| `signals.event_id` | 545 | 124 | **421** | 77.25 % |

All seven figures match, by an independent implementation inside the
audit rather than the ad-hoc scratch queries that produced the baseline.

**Why it is "substantially" and not fully addressed:** the checks
detect dangling references; they do not prevent them. No `FOREIGN KEY`
is enforced, `PRAGMA foreign_keys` is still not enabled anywhere (left
untouched on purpose — that remains the TD-27 decision), and **nothing
runs the audit automatically** (see TD-22 below). Detection without
prevention or scheduling is a large improvement, not a closure.

**NULL is not an orphan.** `signals.event_id` is nullable while the
other two columns are `NOT NULL`. A NULL means "no event was claimed",
which is a different fact from "an event was claimed and is gone".
Percentages are taken of **non-NULL** references so NULLs cannot dilute
them. One negative control exists solely for this.

---

### TD-20 — T3 complete; the classification T4 will need is in place

Four states are distinguished per dangling id, and deliberately not
collapsed:

| State | Production today |
|---|---|
| `with_recorded_lineage_transition` (from T2's `canonical_event_aliases`) | **0** — T2's tables are empty by design |
| `with_explicitly_unresolved_identity` (from `canonical_event_identity`) | **0** — not backfilled, by design |
| `recovery_candidates_in_snapshots` (opt-in `--snapshot`) | **1,035** obs/studies, 397 signals |
| `no_evidence_found` | **131** / 131 / 24 |

**Two independent corroborations of earlier work, by a different
method.** `recovery_candidates_in_snapshots` = **1,035** is the Tier-1
figure from the design report, reached here by set intersection against
two snapshots inside the audit rather than by per-event hash
re-derivation in a scratch script. And `no_evidence_found` = **131** =
the design report's 107 + 20 + 4 Tier-2/3/4 ids exactly.

**A snapshot match is a CANDIDATE, never a recovery.** It does not
reduce `dangling_rows`; the field is named
`recovery_candidates_in_snapshots`; and with no snapshot supplied the
count is `None` printing `NOT ASSESSED`, never 0 — *"we did not look"*
and *"we looked and found none"* must not print the same way. An
unreadable snapshot is reported as unreadable rather than treated as
empty, because an unreadable snapshot is not evidence that an id is
unrecoverable.

**Limitation worth carrying to T4:** `no_evidence_found` is **narrower
than "irrecoverable"**. It does not consult `fusion_decisions`, where
the provenance report found membership for 1,153 of the 1,166 ids, so
the 131 observations in that bucket **include the 107 Tier-2 ids that
are reconstructable**. The audit reports what it checked; it does not
pronounce on recoverability.

---

### The design question T3 had to answer: a clean verdict that hides 2,753 orphans

Two requirements pulled against each other — preserve existing audit
behaviour, and do not let a clean result depend on silently ignoring
known historical orphans.

Promoting 2,753 known orphans to `findings` by default would turn the
command permanently red and change the exit code every existing caller
relies on, **before T6 can possibly fix them**. Resolution:

1. Dangling references are **not findings by default** — exit-code
   contract unchanged.
2. They are **always reported**, in text and JSON.
3. **The summary line names them**, so `CLEAN` cannot be misread:

```
RESEARCH INTEGRITY: CLEAN  [+2753 DANGLING canonical reference(s) across 3
relationship(s) -- reported, not gated; pass --fail-on-dangling-references to gate]
```

4. **`--fail-on-dangling-references`** promotes them on demand — which
   is what T8 will want once recovery has brought the count down to the
   explicitly unresolved remainder. **Leaving it off forever would let a
   *new* orphan hide among the historical ones**, so turning it on is a
   T8 obligation, not an option.

---

### TD-22 — unchanged, and now the limiting factor on T3's value

The entry stands as written. T3 wrote the checks; **nothing runs them.**
No workflow invokes any audit script, so these counts only appear when
someone runs the command by hand. Wiring the audit into CI is a separate
decision and was not part of T3.

Also recorded: on the run #19 snapshot the audit reports **one
pre-existing finding**, `experiments.duplicate_comparisons: 18`, from
the existing `experiments` subsystem check. **Not from T3**, and not
investigated here.

---

### Verification

| Check | Result |
|---|---|
| New targeted tests | **42, OK** (11.97 s) |
| Negative controls | **17 / 17 passed** (10 before T3) |
| New + existing audit tests together | **81, OK** (42 new + 39 existing) |
| Full suite, as CI runs it — **run 1** | **Ran 5,743 in 1197.184 s — OK (skipped=1)**, exit 0 |
| Full suite, as CI runs it — **run 2** | **Ran 5,743 in 1215.707 s — OK (skipped=1)**, exit 0 |
| Arithmetic | 5,701 after T2 **+ 42** = 5,743 |
| Failures / errors | **0 / 0** in both runs |
| Baseline reproduction | **7 of 7 figures exact** |

**The suite's runtime tripled, and it is NOT T3.** 1197 s and 1216 s
against 474 s after T2 — two consistent runs, so not variance, so it
needed settling. `negative_controls()` measures 2.9 s and the new test
module 12 s standalone, which cannot account for +725 s. The decisive
test was re-timing modules **T3 does not touch**, against runtimes
recorded earlier in the same session:

| Module set | Earlier | Now | Factor | Touched by T3? |
|---|---:|---:|---:|---|
| T2 schema tests (51) | 0.086 s | **0.276 s** | **3.2×** | **No** |
| Six script/data-access modules (123) | 36.669 s | **142.465 s** | **3.9×** | **No** |
| Full suite | 474 s | ~1206 s | 2.5× | — |

**Untouched code slowed by more than the suite average**, which rules
T3 out: a change in the audit module cannot slow `test_fuse_events` or
the T2 schema tests, neither of which imports it. Probable cause is
this session's own file activity — a 311 MB download plus 713 MB of
database copies written during T1, on a volume at **93 %**, with
on-access antivirus scanning. **Probable, not verified**; antivirus
activity and disk queue depth were not inspected. **Read CI timing from
CI, not from these numbers.**

Four independent read-only proofs are in the tests: the audited file is
byte-identical afterwards, seeded rows are unchanged, the three lineage
tables still hold zero rows, and a supplied snapshot is byte-identical
too.

**Existing behaviour preserved.** The existing audit test module's four
assertions all still hold — every negative control passes,
`len(outcomes) >= 10` (now 17), `audit()` returns `phase_25_9d`, and the
audited file is unmodified. No existing check, control, helper or output
line was removed; the 5 deleted lines are a function signature, a return
dict and three `main()` lines, each replaced by a superset.

**Files:** `scripts/audit_research_integrity.py` **+491 / −5**;
`tests/research/test_canonical_reference_integrity.py` **new, 598 lines,
42 tests**.

**T2 preserved and verified before and after:**
`canonical_identity_schema.py` 340 lines, its test file 663 lines, the
`fusion_schema.py` wiring intact (+11), HEAD still
`f224abc5689ae8b99680c19d16064ca80726d767` on
`fix-historical-retention`. Nothing reset, stashed, overwritten or
discarded; **nothing committed or pushed.**

---

### Out of scope and confirmed not done

T4 stable identity generation; `canonical_id_for` unchanged; fingerprint
formula unchanged; no alias or transition record created; no
`canonical_event_identity` backfill; no alias resolved; no event
re-derived; no observation, study or signal re-linked; no historical
recovery; no production or backup database modified; no pipeline run; no
workflow dispatched; feature computation, `_clean_rows`, model gates and
thresholds untouched; **`PRAGMA foreign_keys = ON` not enabled globally
— still a TD-27 decision.**

**Programme status: T1, T2, T3 done. T4–T8 await explicit owner
approval.** T3 leaves T4 three things it needs: a measured baseline to
verify against, a classification that tells a recorded rename from a
genuine absence, and a gate flag to switch on when the numbers should be
zero.

---

## 2026-11-04 (eighth entry today) — TD-20 T4: stable identity implemented, switch left to the owner

Source: `docs/TD20_T4_STABLE_CANONICAL_IDENTITY_RETENTION_IMPLEMENTATION_2026_11_04.md`
Appended only. No existing entry deleted or rewritten. TD-20 is updated
by reference with an accurate split between **implemented code** and
**pending decision**; TD-22 and TD-27 unchanged and noted as such. No
new debt item is opened — T4 implemented approved design rather than
discovering new debt, and the two residual items below belong to TD-20.

**Authorization:** owner approved **Design D**, Tier-1 recovery as the
direction, and **T4 only**. No production migration or deployment was
authorized, and none was performed.

---

### TD-20 — T4 COMPLETE in code; the production switch is NOT taken

**Implemented and tested:**

| Piece | Where |
|---|---|
| Fingerprint-anchored identity | `src/events/identity.py` (new, 556 lines) |
| The unknown-time guard | same, plus T2's schema `CHECK` as defence in depth |
| Idempotent registration, no silent overwrite | `register_identity` → `IdentityConflict` |
| Merge / split / supersession / rename / identity_correction | `record_transition`, shapes enforced |
| Retention protection for identity evidence | `src/events/retention.py` |
| Pipeline wiring | `scripts/fuse_events.py`, **legacy scheme still the default** |

**The property that fixes the defect**, demonstrated directly:

```
["r1"]            fingerprint evt-abc  ->  ce-0b0bee4c406b734c
["r1","r2"]       fingerprint evt-abc  ->  ce-0b0bee4c406b734c
["r1","r2","r3"]  fingerprint evt-abc  ->  ce-0b0bee4c406b734c
```

The legacy scheme gives three different ids for those three inputs.
That contrast is asserted by test, so the fix is measured against the
defect rather than asserted.

**NOT TAKEN, and this is the T4 stop point the brief calls for.**
Switching `fuse_events` to the fingerprint scheme would write new ids
for all 137 live canonical events on the next run. Those 137 are the
**only** ids the 1,303 observations currently resolve against, so
remapping them would take dangling references from **1,166 to 1,303**,
as a data migration against the operational database, during an
unattended scheduled run. The alias table makes that recoverable, not
free, and re-linking is T6.

So the switch is **implemented and gated**:
`--identity-scheme {report_set,fingerprint}`, default **`report_set`**.
Production behaviour is unchanged. What *is* new by default is identity
**registration** for ids a run writes anyway — additive, idempotent, no
id changed. **Owner decision required: when and under what supervision
to run with `fingerprint`.** Recommendation: not during a scheduled
run, and not before T6 can re-link, because the dangling count rises in
between.

**No backfill of the 137 live ids was performed** — that is an identity
assertion about existing data, and it belongs to T6 with T3's evidence
in hand.

---

### TWO FINDINGS THAT CHANGED WHAT WAS BUILT

**1. A retention protection I designed could not work, and I removed
it.** I first added archive-awareness to `plan_canonical_retention`,
mirroring PR #3. It cannot resolve anything: once a report has left
`events`, `delete_event_reports` has also removed its
`article_event_links` and `event_evidence` rows, and `report_id_for` is
a **one-way hash**, so the source article is unrecoverable from the
database. It is also unnecessary — since PR #3 a report whose article
is archived is *kept*, so it never leaves `events` for archival reasons
and that branch is not the path archived articles take. Shipping it
would have been a mechanism that looks like a safeguard and resolves
nothing. Removed, with the reasoning left in the code.

**2. `json.dumps(default=str)` made evidence validation dead code.** My
first `record_transition` accepted any evidence, because `default=str`
stringifies anything — so `<object object at 0x000001D4>` would have
landed in the evidence column, indistinguishable later from a fact. A
test caught it. Evidence is now serialised strictly, datetimes the only
coercion, unknown types refusing the transition.

---

### Retention: the identity-evidence invariant is now stated, not lucky

**`delete_canonical_events`** previously listed six tables inline;
identity evidence survived because it was *not named* — the same
accident that preserved `fusion_decisions`, which later turned out to
hold the lineage for 1,153 of 1,166 orphaned ids. Now:

- `CANONICAL_CASCADE_TABLES` — what a delete may touch.
- `IDENTITY_EVIDENCE_TABLES` — the three T2 tables **plus
  `fusion_decisions`**.
- An **import-time assertion** that the two never intersect, so adding
  an identity table to the cascade fails loudly instead of silently
  destroying the record of what an existing
  `research_observations.event_id` refers to.

**`plan_canonical_retention`** gained exactly one verdict,
`KEEP_IDENTITY_EVIDENCE`. The function used to open by asserting
canonical events are a *derived view* keyed on report membership, so
pruning a re-grouped row is correct. **That premise is what Design D
overturns**, and the measured cost of keeping it was 1,166 orphaned
observations. A row whose identity is registered is history, not a
stale view.

**Provenance keeps precedence:** the identity check runs *after* the
no-provenance check, so a registered identity cannot immortalise a row
with no report links — the same ordering the terminal-status check
already follows. Tested.

**Inert until registration runs.** `protected_ids` reads zero on a
database that has never run T4, and
`test_an_empty_identity_table_changes_nothing` asserts the decisions
and delete list are identical with and without it. So wiring it into
`fuse_events` cannot change production behaviour today.

**PR #3's report-level archive protection is untouched and still
asserted by test.** Nothing about the archive gates identity
registration: an archived-source event can be given an identity like
any other.

---

### Verification

| Check | Result |
|---|---|
| New T4 tests | **62, OK** (10.9 s) |
| Existing at-risk suites + T2 + T3 | **228, OK** (127.6 s) |
| Full suite, as CI runs it | **Ran 5,805 in 1242.987 s — OK (skipped=1)**, exit 0 |
| Arithmetic | 5,650 → 5,701 (T2) → 5,743 (T3) → **5,805 (T4, +62)** |
| Failures / errors | **0 / 0** |

Timing is not comparable to CI: the T3 report established this machine
is currently **3.2–3.9× slower** than when the 474 s baseline was
taken, measured on modules neither T3 nor T4 touches. Nothing in T4
scales with the suite — identity derivation is two SHA-1 hashes, and
`ids_with_lineage` is two indexed scans of tables that are empty today.

**Files:** `src/events/identity.py` (**new, 556 lines**),
`tests/events/test_canonical_identity_t4.py` (**new, 773 lines, 62
tests**), `src/events/retention.py` (**+128**),
`scripts/fuse_events.py` (**+80**).

**T2 and T3 preserved, verified before and after:**
`canonical_identity_schema.py` 340, its tests 663,
`audit_research_integrity.py` 981, its tests 598 — all unchanged by T4.
HEAD still `f224abc5689ae8b99680c19d16064ca80726d767` on
`fix-historical-retention`. Nothing reset, stashed, committed, pushed or
discarded.

**Operational data untouched**, hashes re-verified after the work:
`data/marketlens.db` `0b14ab83…`, `data/marketlens_corpus_v2.db`
`95179ed1…`, and all three preserved T1 artefacts including the
`fusion_decisions` export `86c74d01…`. No `-wal`/`-shm` side-cars, so
nothing was opened writable. Every test used `:memory:` or `tempfile`.

---

### Known limitations carried forward

1. **The scheme switch is not taken** — owner decision; the dangling
   count rises between the switch and T6's re-link.
2. **No resolver is wired into any consumer.** `successors_of` /
   `predecessors_of` are read-only audit helpers. Semantics for chained
   and reverted transitions are a T5+ design question.
3. **The 137 live ids are not registered** — a T6 identity assertion.
4. **Fingerprint stability is not absolute**: it depends on entity
   resolution and the 3-day bucket, so a genuine `event_time` crossing
   a bucket boundary changes the id. The alias table makes that
   recorded rather than silent — a mitigation, not a cure.
5. **The 0.38 % collision figure is a sample, not a bound** (1,774
   canonical events). The guard closes every observed case.
6. **`AliasConflict` covers one-to-one kinds only**; a pathological
   sequence of splits could still make forward resolution ambiguous.
7. **Alias chains are not compacted** — A → B → C resolves in two hops.
8. **`fusion_decisions` is protected by name**, not by a mechanism that
   stops other modules deleting it.
9. **TD-27 unchanged** — `PRAGMA foreign_keys` still not enabled
   anywhere; still a separate decision.
10. **TD-22 unchanged** — nothing runs the audit automatically, so T3's
    counts and T4's protections only report when invoked by hand.

---

### Out of scope and confirmed not done

T5/T6/T7/T8 not started; no historical event reconstructed; no
historical dangling reference repaired; no observation, study, signal,
feature or model rebuilt or re-linked; no alias created for a historical
reference (only on evidence observed in-run); no model, risk or
data-quality gate weakened; no paper or live trading enabled; no
GitHub Actions dispatched or rerun; no production pipeline or scheduled
job run; nothing deployed; nothing committed, pushed, reset, stashed or
discarded; no report, backup or evidence deleted or overwritten.

**Programme status: T1, T2, T3, T4 done in code. T5–T8 await explicit
owner approval, and T4 leaves exactly one decision on the table — when
and under what supervision to run with
`--identity-scheme fingerprint`.**

---

## 2026-11-09 — TD-20 T5: archive-aware event source scanning

Source: `docs/TD20_T5_ARCHIVE_AWARE_EVENT_SCANNING_IMPLEMENTATION_2026_11_09.md`
Appended only. No existing entry deleted or rewritten. TD-20 updated by
reference; TD-22 and TD-27 unchanged and noted as such. No new debt item
is opened — T5 implemented approved design and the residual items below
belong to TD-20.

**Authorization:** owner approved **T5 only**. T6 was not authorized and
was not begun. No historical event was reconstructed.

---

### TD-20 — T5 COMPLETE · the scan half of the failure chain is closed

PR #3 fixed the **retention** half: a report whose source article is
archived is kept. It never fixed the **scan** half, so an archived
article's report could not be *regenerated* — measured consequence:
`load_articles_with_entities` reads `FROM articles`, which returns
**3,630** rows on the production snapshot, and **none** of the 1,512
report ids the 107 Tier-2 candidates need is among them.

**Implemented:** `load_articles_from_sources` in
`scripts/populate_events.py` (+353), plus one additive accessor
`ArticleArchive.records()` (+22), plus
`tests/scripts/test_archive_aware_scanning.py` (new, 599 lines, **41
tests**).

**Opt-in, default off.** `--include-archived` (plus `--archive-dir` and
`--allow-incomplete-archive`). With the flag absent, `archive` stays
`None` and the pre-T5 code path runs byte-for-byte, so **the scheduled
production run is unchanged**. Three tests assert the defaults,
including one that drives `main()`'s parser — a regression there would
alter an unattended run. No workflow, schedule or deployment config was
touched.

---

### THE FINDING THAT MADE T5 POSSIBLE WITHOUT INVENTING DATA

The brief warned not to assume archived JSON carries entity links. **It
does not** — and the authoritative source survives archiving anyway.

`archive_old_articles.py` writes `record = dict(row)` over the
**`articles`** row and then runs exactly one deletion,
`DELETE FROM articles`. **`article_entities` is never touched.**
Measured on the preserved run #19 snapshot:

| | |
|---|---|
| `articles` (live) | **12,534** |
| distinct ids in `article_entities` | **43,130** |
| entity id sets whose article is already archived | **39,500** |

So entity links for archived articles come from the live
`article_entities` table, filtered `entity_type='company'` exactly as
the pre-T5 loader does. Nothing is read from archive JSON (it is not
there) and nothing is inferred from article text. An archived article
with **no** company entity rows is **classified** in
`missing_entity_links` and **excluded** — never guessed at.

---

### Archive format, established from code rather than filenames

| Property | Value |
|---|---|
| Location | `<dir of db>/archives/`, via the existing `archive_dir_for(db_path)` |
| Filename | `articles_YYYY-MM.jsonl.gz` |
| Container / layout | gzip, UTF-8, **JSONL** — one JSON object per line |
| Record | **`dict(row)` — the whole `articles` row** |
| Key | **`article_id`** (the table's PK and the writer's own id column) |
| Write mode | **append** |
| Entity links | **absent** |

**Append mode makes intra-file duplicates normal, not exceptional.** The
writer's own comment records an incident where a missing `id_column`
meant the delete never ran, producing *"7 copii ale aceluiasi articol;
18.986 de linii in arhiva iunie 2026 pentru doar 3.105 articole
reale."* The duplicate policy is built for that reality.

---

### Duplicate and conflict policy — stated, not incidental

Comparison is on the **extraction projection** `(title, summary, source,
published_at)`, i.e. what the extractor reads; `published_at` is
compared **through `parse_ts`** because the live row holds a datetime
and the archive the raw string, and comparing those directly would
report a conflict on formatting alone.

| Case | Resolution | Counter |
|---|---|---|
| Identical twice inside the archive | first wins (sorted file order) | `archive_duplicates_identical` |
| **Divergent** inside the archive | first wins + conflict logged | `archive_duplicates_conflicting` |
| Identical in active and archive | one input, `_source=active+archive` | `cross_source_identical` |
| **Divergent** across sources | **active table wins** + conflict logged | `cross_source_conflicting` |

**Active-wins is a precedence rule, not file order** — the live table is
the authoritative row and the archive a snapshot of what it was. It is
also conservative: a conflict cannot change what a scan would otherwise
have produced. Every divergence appends an entry with the id, the kind
and the resolution, so the losing record stays traceable and nothing is
dropped without a count.

Provenance is per record: `active`, `archive`, `active+archive`.
Determinism comes from sorted filenames (chronological, since names
carry `YYYY-MM`) plus a stated merge order — active first, then
archived-only sorted by `article_id`.

---

### Completeness semantics — fail closed on data loss, not on absence

| Condition | Treatment |
|---|---|
| Malformed JSON line, non-object line, missing/invalid id | **counted**, record skipped, scan stays `complete` |
| Duplicate (identical or divergent) | counted, first kept |
| No usable title **and** no usable summary | `missing_required_fields`, excluded |
| No company entity rows | `missing_entity_links`, excluded |
| **Unreadable / truncated gzip file** | **`complete=False` and the scan RAISES by default** |
| **Missing or empty archive directory** | `archive_available=False`, zero rows, **does not fail** |

**Failing closed on an unreadable file is deliberate:** an unknown
number of records was lost, and this read path exists to feed a faithful
reconstruction — a silently partial scan would let T6 re-derive from
inputs it believes are whole. `--allow-incomplete-archive` overrides,
and `report.summary()` then carries `SCANARE INCOMPLETA`. A damaged scan
never reports complete success; that is asserted directly.

---

### Controlled fixture — all five required cases demonstrated

On a disposable tree (two archive files, nothing written outside it, no
canonical event created):

| Case | Outcome |
|---|---|
| Active only | returned, `_source=active` |
| **Archived only** | **made available to extraction**, `_source=archive` |
| Identical in both | **counted once**, `_source=active+archive` |
| Conflicting duplicate | **reported**; resolved to the LIVE row |
| Archived, no entity links | **classified and excluded** |
| Two archive files + divergent in-archive duplicate | deterministic, June wins, conflict reported |

Archive files **byte-identical** before and after, no new files, and two
successive scans returned the same ids in the same order.

---

### Verification

| Check | Result |
|---|---|
| New focused tests | **41, OK** (26.5 s) |
| Existing populate / archive / T2–T4 suites | **290, OK** (78.3 s) |
| Full suite, as CI runs it | **Ran 5,846 in 784.321 s — OK (skipped=1)**, exit 0 |
| Arithmetic | 5,650 → 5,701 (T2) → 5,743 (T3) → 5,805 (T4) → **5,846 (T5, +41)** |
| Failures / errors | **0 / 0** |

The ten archive failure modes the brief listed are each tested: missing
directory, empty directory, multiple files, valid records, malformed
JSON, truncated/invalid gzip, missing/invalid ids, missing required
fields, duplicates, conflicts.

**Read-only proof, four ways:** fixture archive files hashed before and
after and asserted byte-identical; no new file created in the archive
directory; `articles` and `article_entities` row counts unchanged by a
scan; and zero `events` rows created by scanning.

**The real production archive was never opened by T5** — 35 files, none
modified, directory mtime still 2026-11-01. No test depends on it and
no absolute developer path appears in the implementation or the tests.

---

### TIMING CORRECTION WORTH RECORDING

The T3/T4 runs took 1197 s, 1216 s and 1243 s; this one took **784 s**
with 41 *more* tests and none removed — a ~36 % drop with no change that
could explain it. This **corroborates** the T3 report's conclusion that
the slowdown was **environmental**, not caused by any of these stages,
and is consistent with the cause named there (on-access scanning of the
713 MB written during T1) having settled. CI timing should still be read
from CI.

---

### Limitations carried forward

1. **The scan has never run against the real archive** — synthetic
   fixtures only, by instruction. The production archive is 35 files /
   55,525 records, where `missing_entity_links` and conflict counts are
   **unknown** until T6 runs it deliberately.
2. **Reading an archived article proves nothing about historical
   identity.** T5 supplies inputs; whether a re-derived report
   reconstructs the right canonical event is T6's question, answered
   with T3's evidence and T4's hash verification.
3. **The 107 Tier-2 candidates were not reconstructed**, and their
   archived articles were not even enumerated against the real archive.
4. **`missing_entity_links` is reported, not solved.** If a candidate's
   entity rows were deleted, T5 cannot recover them, and inferring them
   from text is forbidden.
5. **`--limit` / `--since` apply to the ACTIVE query only.** So
   `--include-archived --limit 10` returns 10 active rows **plus every
   usable archived article**. Recorded rather than left to be
   discovered: a deliberate T6 run must not rely on `--limit` to bound
   the archived population.
6. **Active-wins is a policy choice** suited to a live authoritative
   table; preferring the archived version in some future case would be
   a new decision, not a code gap.
7. **Memory**: one dict per distinct archived article. Fine at 55,525;
   a far larger archive would want streaming extraction.
8. **The writer's duplicate incident is mitigated, not cured** — T5
   counts and reports divergent copies; de-duplicating the files would
   mean writing to them.
9. **TD-22 unchanged** — nothing runs the audit automatically.
10. **TD-27 unchanged** — `PRAGMA foreign_keys` still not enabled.

---

### Out of scope and confirmed not done

No historical canonical event generated or persisted; `populate_events.py`
not run against production; `fuse_events.py` not run; the 107 Tier-2
events not reconstructed; no canonical identity backfilled; no alias or
transition created for a historical reference; no canonical id remapped;
no observation, event study or signal re-linked; no feature, label,
dataset or model rebuilt; **`--identity-scheme fingerprint` not
activated — still `report_set`**; no model, risk or trading gate
weakened; no paper or live trading; no GitHub Actions dispatched, rerun
or rescheduled; nothing deployed; nothing committed, pushed, reset,
stashed or discarded; no report, backup or evidence deleted or
overwritten.

**Files:** `scripts/populate_events.py` **+353**,
`src/data_access/article_archive.py` **+22** (one additive accessor),
`tests/scripts/test_archive_aware_scanning.py` **new, 599 lines, 41
tests**. Nothing else touched.

**T2/T3/T4 preserved, verified before and after:**
`canonical_identity_schema.py` 340, its tests 663,
`audit_research_integrity.py` 981, its tests 598, `identity.py` 556, its
tests 773 — all unchanged by T5. HEAD still
`f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`.

**Operational data unchanged:** `data/marketlens.db` `0b14ab83…`,
`data/marketlens_corpus_v2.db` `95179ed1…`, and the original
`data/archives/` untouched.

---

### Programme status

| Task | Status |
|---|---|
| T1 preserve evidence | **done** (same-volume caveat stands — TD-21) |
| T2 lineage schema | **done** |
| T3 referential-integrity audit | **done** |
| T4 stable identity + retention protection | **done in code**; the production scheme switch remains an **owner decision** |
| **T5 archive-aware scanning** | **done** |
| T6 historical reconstruction | **PENDING — not authorized** |
| T7 rebuild studies and features | **PENDING — not authorized** |
| T8 independent verification | **PENDING — not authorized** |

**Two decisions now sit with the owner:** when and under what
supervision to run with `--identity-scheme fingerprint` (T4), and
whether to authorize T6. The evidence conditions from the provenance
report still bind T6 — import only ids production references, accept
only hash-re-deriving memberships, prefer snapshot membership over
production `fusion_decisions`, and flag the 10 weakly-corroborated ids.

---

## 2026-11-09 — TD-20 T6A: historical recovery assessment and dry run

Source: `docs/TD20_T6A_HISTORICAL_RECOVERY_ASSESSMENT_2026_11_09.md`
Manifest: `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json`
Appended only. No existing entry deleted or rewritten. TD-20 updated by
reference; TD-21, TD-22 and TD-27 unchanged. No new debt item opened.

**Authorization:** owner approved **T6A only** — read-only assessment
and dry run. **No reconstructed database was created and nothing was
imported.** T6B requires separate explicit approval.

---

### TD-20 — T6A COMPLETE · 1,129 of 1,166 are recoverable with proven ids

Every baseline figure was **recalculated independently** from the
preserved evidence and reproduces exactly.

| Classification | Count |
|---|---:|
| **`ELIGIBLE_T1`** | **1,025** |
| **`ELIGIBLE_T2`** | **104** |
| `DEFERRED_WEAK_CORROBORATION` | 10 |
| `UNRESOLVED_PARTIAL_MEMBERSHIP` | 20 |
| `UNRESOLVED_NO_IDENTITY_EVIDENCE` | 4 |
| `BLOCKED_MISSING_SOURCE` | 3 |
| **TOTAL** | **1,166 — reconciles exactly** |

**Eligible: 1,129 canonical events**, 1,670 membership rows, 1,511
distinct report ids, referenced by 1,129 observations, 1,129 event
studies and 415 signals. **1,129 / 1,129 re-derive their exact
historical id** under the legacy `canonical_id_for` formula.

**Source hashes verified before AND after**, all four matching
(corpus_v2 `95179ed1…`, Sep-11 `0b14ab83…`, run19 `f514c2b0…`,
fusion_decisions export `86c74d01…`). The brief's filenames differed
from the preserved files; resolved through the T1 report rather than
guessed. Preserved files were read **in place** — no database copy was
made, given 11 GB free on a 92 %-full volume. **No `-wal`/`-shm`
sidecar anywhere**, so nothing was opened writable.

---

### THE REAL ARCHIVE IS CLEAN — T5's synthetic fixtures now have real backing

First scan of the production corpus through the T5 path, read-only:

| Metric | Value |
|---|---:|
| Archive files read | **35 / 35**, **scan complete** |
| Unique archived article ids | **54,497** |
| Duplicate records (identical) | **19,672** |
| Duplicate records (**divergent**) | **0** |
| Cross-source conflicts | **0** |
| Malformed JSON lines | **0** |
| Records without an id | **0** |
| **Archived articles without entity links** | **16,027** |
| Usable extraction inputs | **42,100** (3,630 active + 38,470 archived) |

**Two independent corroborations:** the 19,672 identical duplicates
match run #19's `duplicate_records` counter exactly, and
54,497 − 38,470 = 16,027 reconciles the entity gap precisely.

**Zero divergent duplicates is substantive.** The writer's 7-copy
incident produced **byte-identical** copies, not conflicting versions,
so T5's conflict machinery finds nothing to resolve on real data. Zero
cross-source conflicts also shows archiving's delete now works — no
article sits in both the active table and the archive.

`--allow-incomplete-archive` was **not** used and was not needed.

---

### TIER 2 IS DEMONSTRATED, NOT ASSUMED

172 required report ids → **169 located** in real archived articles →
**169 reproduced by the actual extraction path**
(`extract_from_article`, in memory, nothing written) → **104
ELIGIBLE_T2**, 3 `BLOCKED_MISSING_SOURCE`.

All 168 source articles had usable entity links — **none** fell into the
16,027 without them. The inversion searched 67,031 known article ids ×
51 event types, because `report_id_for` is one-way.

The three blocked candidates each need exactly one report no known
article can produce. **Survival of source articles was not equated with
proof of identity**, and **no fingerprint id was substituted** — every
verdict rests on the legacy formula reproducing the exact historical id.

---

### CORRECTION TO MY OWN WORKING

My first Tier-2 pass reported **104 `BLOCKED_EXTRACTION_NOT_REPRODUCED`**.
That was **wrong, and an artefact of my script**: I guarded the extractor
call with `hasattr(extractor, "extract")`, `EventExtractor` has no such
method, so the check silently became a no-op returning zero
reproductions. The real API is `extract_from_article(article,
entity_ids=…, source_tier=…)` behind an `is_potentially_relevant`
pre-filter. Re-run against the real path, 169 of 172 reports reproduce
and those 104 candidates are eligible. **The discarded figure appears
nowhere in the manifest.** The defect was in my throwaway script, not in
the repository, so no test was added.

---

### Confirmations of the established rules

- **Snapshot over production, recomputed:** of 1,026 ids shared with the
  `fusion_decisions` export, **100 disagree**; snapshot membership
  re-derives the id in **100/100**, production in **0/100**. Each is
  flagged in the manifest with its resolution and both memberships.
- **The 10 weakly corroborated Sep-11-only ids are excluded** from the
  eligible set, each with a recorded reason. Only **2** of the 12 are
  independently corroborated. No corroboration was invented.
- **The 33 unreferenced snapshot ids are excluded** and listed.
- **All 20 Tier-3 and 4 Tier-4 cases remain unresolved.** The 4 Tier-4
  entries carry `null` memberships — absent, not fabricated.
- **Observation identity verified on all 1,303 rows**:
  `obs-sha1(event_id|instrument_id)` matches **1,303/1,303**, so
  restoring a proven original id restores the original `observation_id`
  with **no write to `research_observations`**.
- **Provenance limitations unchanged and not upgraded:** corpus_v2
  internal consistency PROVEN; corpus_v2 ← Sep-11 PROVEN; Sep-11 →
  production **PARTIAL CORROBORATION**; the exact production run
  **UNVERIFIABLE**. Feature and label *values* in corpus_v2 remain
  **not** hash-protected.
- **T4 identity default unchanged** — `report_set`; the fingerprint
  scheme was not used or activated.

---

### T6B plan prepared, NOT executed

| | |
|---|---|
| Proposed output | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_recovered_v3_2026-11-XX.db` — outside every original database, archive and backup path |
| Disk, minimal (recommended) | **≈ 3 MB; budget 25 MB** (1,129 × 2,600 B measured, + memberships, identity rows, overhead) |
| Disk, full-corpus alternative | ≈ 350 MB |
| Free now | 11 GB |
| Expected counts | `canonical_events` **1,129**, `canonical_event_reports` **1,670**, `canonical_event_identity` **1,129**, `events` **1,511**, quarantined **0**, observations/studies/signals written **0** |
| Ids | **copied, never recomputed from a new scheme**; re-verified by the legacy formula at insert; a mismatch is **quarantined, not written** |
| Aliases/transitions | **none** — a recovered id *is* the original id, so there is no transition to record |
| Production safety | production and both snapshots `mode=ro`; the only writable handle is the new file |
| Rollback | delete the output file; nothing else was opened writable |
| If reconnected later | dangling references would fall 1,166 → **37** (a separate, later decision) |

---

### Programme status

| Task | Status |
|---|---|
| T1 preserve evidence | **done** (same-volume caveat — TD-21) |
| T2 lineage schema | **done** |
| T3 referential-integrity audit | **done** |
| T4 stable identity + retention protection | **done in code**; production switch an **owner decision** |
| T5 archive-aware scanning | **done**, now validated against the real corpus |
| **T6A assessment + dry run** | **done** |
| T6B create the reconstructed database | **PENDING — requires explicit owner approval** |
| T7 rebuild studies and features | **PENDING** |
| T8 independent verification | **PENDING** |

**Remaining blockers:** 3 candidates on unlocatable source reports; 10
deferred for weak corroboration; 24 genuinely unresolved (20 + 4). The
Sep-11 → production provenance gap is **unclosable** with available
evidence and is a stated limitation, not a task.

**Nothing was imported, no database was created, no source database or
archive was modified, no workflow was run, and nothing was committed.**

---

## 2026-11-09 — TD-20 T6B: the isolated historical recovery database EXISTS

Source: `docs/TD20_T6B_ISOLATED_HISTORICAL_RECOVERY_DATABASE_2026_11_09.md`
Manifest (preserved, unmodified): `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json`
Appended only. No existing entry deleted or rewritten. TD-20 updated by
reference; TD-21, TD-22 and TD-27 unchanged. No new debt item opened.

**Authorization:** owner approved **T6B only** — creation of one new,
isolated reconstructed database holding the 1,129 eligible canonical
events. **T7 and T8 have not started.**

---

### TD-20 — T6B COMPLETE · 1,129 historical canonical events recovered with their ORIGINAL ids

| | |
|---|---|
| **File** | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_recovered_v3_2026-11-09.db` |
| **Size** | **7,503,872 bytes (7.16 MB)** |
| **SHA-256** | **`4d921ebbb9cbca75f0d01806fd35420b5373300b5efde37bb6356dfc072573d6`** |
| At the atomic rename, before the run was marked complete | `14bdba87bf0f72c8afb3f6c7fddfd4a5ab777cba204b57a52bee22e5ef17a09d` |
| Recovery run | `rec-6960bf0c10144da3`, status **`complete`**, 49.4 s |
| Commit | `f224abc5689ae8b99680c19d16064ca80726d767` |

Every acceptance check passed **on the first pass**, and every count was
measured **three times** — on the build handle, on the reopened
read-only temporary file, and on the finalized file from a separate
process. All three agree.

| Table / check | Expected | Actual |
|---|---:|---:|
| `canonical_events` | 1,129 | **1,129** |
| `canonical_event_reports` | 1,670 | **1,670** |
| `canonical_event_identity` (all `report_set`) | 1,129 | **1,129** |
| `events` report records | 1,511 | **1,511** |
| Legacy id re-derivations from stored membership | 1,129 | **1,129** |
| Aliases / transitions | 0 / 0 | **0 / 0** |
| **Quarantined candidates** | 0 | **0** |
| Observations / studies / signals / features / labels | 0 | **0 — the tables do not exist in the file** |
| `PRAGMA integrity_check` | ok | **ok** |

**18,144 rows across 26 tables.** Tier-1 1,025 (donors: corpus_v2
1,023, Sep-11 2 — exactly the two independently corroborated
Sep-11-only ids). Tier-2 104. 37 excluded candidates and the 33
unreferenced snapshot ids asserted **absent**.

**Sources untouched:** all four preserved hashes and all **35 archive
file digests** verified before AND after — **0 changed**, **0
`-wal`/`-shm` sidecars** anywhere. The manifest hash was checked
*first*; a mismatch would have stopped before any database was created.
No copy of a large preserved database was made.

---

### TIER 2 IS NOW CORROBORATED, NOT JUST REPRODUCED

168 required reports → **168/168 located** (inversion over 67,031
article ids × 51 types, 18.7 s) → **168/168 reproduced** by the real
`extract_from_article` behind `is_potentially_relevant` → **104/104**
re-derive the exact historical id.

**The new evidence:** 159 of those 168 reports also survive in a
preserved snapshot, and the re-derived extraction output is
**identical to the preserved copy on all seven identity fields**
(`event_type`, `category`, `subtype`, `title`, `event_time`,
`publication_time`, `fingerprint`) — **159 / 159, 0 differing**. T6A
proved the reports *could* be reproduced; T6B shows the reproduction
*agrees with preserved history*. The other 9 exist in no snapshot and
rest on extraction alone.

`--allow-incomplete-archive` was **not** used; the scan was genuinely
complete (35/35, 0 malformed, 0 without id, 16,027 without entity
links, 42,100 usable).

---

### THE TWO PRESERVED SNAPSHOTS ARE NOT BYTE-IDENTICAL — newly measured

This changes what may be claimed about payload values, so it is on the
record:

- Of the **846** reports present in both snapshots, **846 differ** —
  always and only in `detection_time`, `confidence_json`,
  `confidence_score`, `created_at`.
- Of the **569** Tier-1 canonical rows present in both, **569 differ** —
  in `quality_confidence`, sometimes `attributes_json`.

corpus_v2 was chosen as donor, and those fields are stored classified
**"preserved from the chosen snapshot, NOT independently verified"**.
Identity fields agree throughout; T6A's 569/569 identical fingerprints
and memberships still hold. **The provenance conclusions were not
upgraded:** corpus_v2 internal consistency PROVEN, corpus_v2 ← Sep-11
PROVEN, Sep-11 → production **PARTIAL CORROBORATION**, the exact
production run **UNVERIFIABLE**.

---

### 159 REPORTS BELONG TO TWO RECOVERED CANONICAL EVENTS — the instability, recovered as history

**The clearest single picture of TD-20 yet obtained**, straight from the
data:

```
report evt-693157f617a58256
  ce-8c3c69d97103e113  (Sep-11)     membership [evt-693157f617a58256]
  ce-eb56cb2da1fedf26  (corpus_v2)  membership [evt-693157f617a58256,
                                                evt-910343b033dfb3f6]
```

In September the report **was** its own canonical event; by October it
had been grouped with a second report, which changed the id. Both ids
are hash-verified and **both are referenced by production research
data**, so dropping either would delete a proven historical identity.
**Both were imported** — 159 reports with two owners, 192 candidates
involved (98 T1 + 94 T2), none with three owners. Each affected
candidate records its counterpart.

**This is not a membership conflict and was not treated as one.** It is
why `canonical_id_for(report_ids)` cannot be a stable identity, measured
on real recovered history. Consumers of this file must expect a report
under two canonical ids.

---

### Confirmations of the established rules

- **Original ids copied, never minted.** Every id was re-derived through
  `identity.assign_identity(scheme=SCHEME_REPORT_SET)` and required to
  equal the stored historical id before `register_identity` wrote it —
  no ad hoc SQL, so the T2 CHECK constraints and the immutability guard
  both applied. 1,129 `created`, 0 conflicts.
- **No alias, no transition** — a recovered id *is* the original id.
  The 137 live identities were **not** backfilled.
- **`--identity-scheme fingerprint` not activated.** Production default
  remains `report_set`.
- **Snapshot over production**, per T6A's 100/0: **99** eligible
  candidates carry a recorded disagreement with both memberships and the
  resolution string stored. (The 100th of T6A's 100 belongs to an
  excluded deferred candidate — the figures reconcile.)
- **Snapshot membership independently re-measured** against the
  snapshots' own `canonical_event_reports`: corpus_v2 **1,023/1,023**
  agree, Sep-11 **571/571** agree, **0 disagreements** with the manifest.
- **Observation identity: 1,129/1,129** production observations
  referencing a recovered id match `obs-sha1(event_id|instrument_id)` —
  read-only, **0 observation ids rewritten, 0 rows written**.
- **48 preserved `fusion_decisions` rows point outside the recovered
  set** (23 distinct targets: 43 unresolved-partial, 4 blocked, 1
  deferred; **0** live in production). Preserved verbatim rather than
  rewritten — rewriting production evidence to make a report look clean
  is the falsification this programme exists to prevent. All 48 of those
  reports are themselves recovered.

---

### TWO DISCLOSURES ABOUT MY OWN EXECUTION

1. **The final hash changed after the rename.** The brief requires a
   SHA-256 at finalization *and* that the run be marked `complete` only
   after all validations succeed. Both cannot hold of the same bytes.
   The run row was written `running` first and updated to `complete`
   inside the finalized file, so **both hashes are published** and the
   authoritative one is `4d921ebb…`. Size identical at both points;
   only the single `recovery_runs` row changed.
2. **The 7.16 MB file exceeds T6A's ≈3 MB estimate.** The estimate
   covered canonical rows; the artifact also holds all 1,511 full report
   rows with participants, evidence and links, the preserved
   `fusion_decisions` rows, and 5,280 provenance rows — all required by
   the approved import list. Well inside the 25 MB reserve; the 350 MB
   full-corpus option was not taken.

---

### Three additive tables, created only in the new file

`recovery_candidate_provenance` (1,129), `recovery_record_provenance`
(1,511), `recovery_quarantine` (0). They exist because the brief
requires recording per record whether each payload field is **directly
preserved**, **re-derived through the verified extraction path**, or
**unavailable / not independently verified** — which needs somewhere to
store it. Plus `recovery_runs` (1) and `recovery_provenance` (2,640) from
the project's existing `initialize_recovery_schema`.

**Tier-2 canonical payload is re-derived, and says so.** A Tier-2
canonical row exists in no snapshot — that is what makes it Tier-2. Its
payload came from a **fresh `FusionEngine`** given exactly that
candidate's re-derived reports in the production
`publication_time DESC, event_id` order, accepted only if it produced
**exactly one** canonical event with the matching membership and the
exact historical id. `lifecycle_state`, `corroboration_state`,
`quality_confidence`, `has_contradictions`, `attributes_json` are stored
classified **re-derived, not independently verified**. Fusion grouping
is order-sensitive and the original run saw the whole corpus — recorded,
not glossed.

---

### Out of scope and confirmed not done

`data/marketlens.db` not replaced or modified; `db-latest` not replaced;
nothing uploaded to GitHub; no database path or application
configuration changed; no observation, event study or signal re-linked;
no feature, label, dataset, model or prediction rebuilt;
`populate_events.py` / `fuse_events.py` / the recovery pipeline **not
run** (only `load_articles_from_sources`, `extract_from_article` and
`FusionEngine` in memory, plus the schema initializers against the new
file); no production pipeline job; no GitHub Actions dispatched, rerun or
rescheduled; nothing deployed; no model, risk or trading gate weakened;
no paper or live trading; nothing committed, pushed, reset, stashed or
discarded; no report, manifest, backup or archive deleted or
overwritten; T2–T6A work unaltered.

**The only writable handle in the entire run was the new file.**
**Rollback is one step: delete it.**

**Files:** `docs/TD20_T6B_ISOLATED_HISTORICAL_RECOVERY_DATABASE_2026_11_09.md`
**new**; this register append. **No repository code was changed by T6B.**
HEAD still `f224abc5689ae8b99680c19d16064ca80726d767` on
`fix-historical-retention`, T2–T5 uncommitted and preserved.

---

### Programme status

| Task | Status |
|---|---|
| T1 preserve evidence | **done** (same-volume caveat — TD-21) |
| T2 lineage schema | **done** |
| T3 referential-integrity audit | **done** |
| T4 stable identity + retention protection | **done in code**; production switch an **owner decision** |
| T5 archive-aware scanning | **done**, validated against the real corpus |
| T6A assessment + dry run | **done** |
| **T6B isolated recovery database** | **done — the file exists and verifies** |
| T7 rebuild studies and features | **PENDING — not authorized** |
| T8 independent verification | **PENDING — not authorized** |

**Remaining blockers:** 37 candidates unrecovered (10 deferred, 20
incomplete membership, 4 no identity evidence, 3 unlocatable source) —
**none promoted to close the gap**. The Sep-11 → production provenance
gap is **unclosable** with available evidence. 16,027 archived articles
still have no entity links.

**The recovered database is connected to nothing.** It restores no
feature, trains no model and changes no production reference. Were
production ever re-pointed at it — a separate, later decision — dangling
references would fall 1,166 → **37**.

---

## 2026-11-09 — TD-20 T7: the research layer is rebuilt, and the model is fittable again

Source: `docs/TD20_T7_RESEARCH_REBUILD_2026_11_09.md`
Tests: `tests/research/test_t7_research_rebuild.py` (new, 42 tests)
Appended only. No existing entry deleted or rewritten. TD-20 and TD-26
updated by reference; TD-21, TD-22 and TD-27 unchanged. No new debt item
opened.

**Authorization:** owner approved **T7 only** — rebuilding the research
layer on an isolated derivative of the T6B recovered database.
**T8 has not started.**

---

### TD-26 — THE ORIGINAL DEFECT IS MEASURABLY CLOSED

The diagnostic that started this programme measured
**`_clean_rows(TRAIN)` = 0** complete-case rows: the model could not be
fitted at all, because 835 of 835 training observations were orphaned
from `canonical_events` and five `event.*` features were **0.00 %**
covered.

On the recovered research derivative:

| | Before (run #19) | After (T7) |
|---|---:|---:|
| Complete-case observations (all 22 available features present) | **0** | **1,079 / 1,129** |
| The five `event.*` features | **0.00 %** | **100.0 %** |
| `news.*` / `sentiment.mean_7d` | 8.6–10.3 % | **100.0 %** |
| Observations on a resolvable canonical event | 137 live only | **1,129** |

The chain archived article → recovered canonical event → event study →
observation → feature is closed end to end. The news and sentiment
features are at 99–100 % **because the T5 archive path was used**: every
one of the 1,479 source articles behind the 1,511 recovered reports has
been archived out of the live table, so without it they would have been
near-zero again.

---

### TD-20 — T7 COMPLETE · 60 build checks, 0 failed

| | |
|---|---|
| **File** | `C:\Users\GeorgetaS\Documents\MarketLensRecovery\marketlens_research_v3_2026-11-09.db` |
| **Size** | **92,160,000 bytes (87.89 MB)** |
| **SHA-256** | **`00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45`** |
| At the atomic rename, before the run row was marked complete | `219721b2389aff818bbccf5f2686544da3d3bec93d352ab07a86689152b931ab` |
| Run | `t7-5df4f67b606ed8bd`, status **`complete`**, 184.5 s |
| Commit | `f224abc5689ae8b99680c19d16064ca80726d767` |

| Output | Count |
|---|---:|
| **Event studies** | **1,129** — 1,095 usable, 34 unusable |
| **Research observations** | **1,129** — 1,095 high, 34 invalid |
| **Research features** | **37,125** (10,029 phase-6 + 27,096 phase-8) |
| **Research labels** | **20,714** over 9 windows, on 1,080 observations |
| Quarantine inherited from T6B | **0** |

Every count was measured **three times** — on the build handle, on the
reopened read-only temporary file, and on the finalized artifact. All
three agree.

---

### T6B IS IMMUTABLE, AND THAT IS PROVEN PER TABLE

Not just "the file is unchanged" — **all 25 T6B tables match on row
count AND full-content hash** inside the derivative:

- T6B database byte-identical (`4d921ebb…`), verified **five times**:
  before the copy, after the copy, after the input import, before the
  rename, after finalization.
- **1,670 / 1,670** membership edges, set-equal in both directions.
- **159 / 159** reports with two canonical owners still have two.
- **48 / 48** out-of-set `fusion_decisions` pointers unchanged.
- **1,129** identity rows, all `report_set`, active; **0** aliases,
  **0** transitions.
- run #19 snapshot, T6A manifest and all 35 archive files byte-identical.
- **0** `-wal`/`-shm` sidecars anywhere.

**Zero network calls.** No provider, broker, IBKR, Polygon or Yahoo
request exists in this stage; prices come only from the preserved
`price_candle_cache`.

---

### INSTRUMENT RESOLUTION REPRODUCES PRODUCTION EXACTLY

All 1,129 recovered events resolve to exactly one primary instrument →
**1,129 `(event, instrument)` pairs**, which are **identical to the
1,129 pairs production's own observations used — 0 extra, 0 missing**.
Every observation id reproduces
`obs-sha1(event_id|instrument_id)[:16]`, and **1,129 / 1,129 agree with
their run #19 counterpart** on `(event_id, instrument_id)`.
`research_observations` in run #19 was **never opened writable**.

---

### THE COVERAGE GAP IS NAMED, NOT FILLED

**34 studies are `unusable` / `insufficient_history`** across **8
instruments** — 7 with **no cached candles at all** and one with only 60
daily bars:

| Instrument | Exchange | Events | Daily bars |
|---|---|---:|---:|
| `us_and_intl-para` | US_AND_INTL | 11 | 60 |
| `us_and_intl-bmwyy` | US_AND_INTL | 7 | **0** |
| `crypto-coin` | CRYPTO | 7 | **0** |
| `crypto-matic` | CRYPTO | 4 | **0** |
| `bvb-sng` / `bvb-tlv` / `bvb-digi` / `bvb-brd` | BVB | 2/1/1/1 | **0** |

By exchange: US_AND_INTL 1,069 studies (18 unusable), CRYPTO 55 (11),
BVB 5 (5). The cache has no history for the Bucharest listings, the two
crypto pairs or the BMW ADR.

Their observations are **kept and marked `invalid`** with
`insufficient_price_data`, carry **zero** labels, and **no return value
was invented** — verified by test. Closing this needs market-data
acquisition, not code.

**A further 15 high-quality observations have no outcome**, measured
precisely: all three **pre-event** windows carry a filled return and
**all four post-event intraday windows are null**, with the five
trading-day windows not produced. Pre-event windows end at the event, so
they are correctly **never** labels — information, not outcome. A real
outcome gap, not a dropped row.

**Both peer features remain unavailable** — 2,258 rows (1,129 × 2) with
`value_json='null'`, attempted and recorded, **not omitted**.
`entity_relationships` exists in no verified source and no sector proxy
was substituted.

---

### POINT-IN-TIME HOLDS — 12 ANTI-JOINS, ALL ZERO

Features dated after their cutoff **0**; labels measured at or before
their cutoff **0**; labels not strictly after their own cutoff **0**;
label names reachable as features **0**; `outcome` namespace used as a
feature namespace **0**; observations flagged `LEAKAGE_DETECTED` **0**;
features with no `as_of` and not contemporaneous **0**; null cutoffs
**0**; plus four dangling-reference anti-joins at **0**.

Leakage prevention is by **reuse, not reimplementation**: the cutoff is
`research_observations.information_cutoff`, itself Phase 6's
`market_visibility_latest`, and filtering happens inside
`FeatureContext` via Phase 6's `PointInTimeView`. T7 added no second
implementation of "what was knowable when".

Cutoffs 2026-07-06 → 2026-09-01; labels measured to 2026-10-01. The
derivative does physically hold candles to 2026-10-31 and articles to
2026-11-04 — the same arrangement production has. It is the cutoff
filter, not their absence, that enforces point-in-time, which is why
these checks are empirical.

---

### TWO DISCLOSURES ABOUT MY OWN EXECUTION

1. **Attempt 1 correctly refused to finalize, on a check of mine that
   was wrong.** My "outcome-shaped feature names" test matched the
   substring `relative_volume` inside the **trailing-window** feature
   `liquidity.relative_volume_20d` (`volume[t]/mean(volume[t-20..t-1])`).
   **Not a leak:** on all 1,129 rows each, `as_of == cutoff` exactly,
   **0** rows dated after the cutoff, and **zero** exact name collisions
   with labels (the labels are `{window}.relative_volume`, a different
   qualified name in a different namespace). The check was made
   **stricter**, not deleted: the outcome-resembling set must now equal a
   declared two-name whitelist, so a genuinely new outcome-shaped feature
   would fail the build. Attempt 1's temporary file is **retained as
   failure evidence** and was not reused or overwritten, so the
   destination directory holds three files; the report gives the command
   to remove it once reviewed.
2. **One stated deviation.** `compute_features.main()` resolves the
   archive as `<dirname(--db)>/archives`. The derivative lives outside
   the repository and the original archive must not be copied or moved,
   so running the CLI would have silently produced near-null news and
   sentiment features. The module's **own** functions were called
   directly with `ArticleArchive(<repo>/data/archives)` instead. Every
   SQL query, calculation, write and the cutoff filtering are the
   project's own code; the archive **directory** is the only
   substitution, and **no repository file was modified**.

---

### Inputs, and a caveat stronger than "derived from market data"

The three builders read every input from the database they write to, so
the derivative had to be self-contained. Copied read-only from the
hash-verified run #19 snapshot: `sectors` 16, `exchanges` 3 (needed
because `instruments` declares a FOREIGN KEY to it — omitting it would
have made `foreign_key_check` meaningless rather than clean),
`companies` 389, `securities` 389, `instruments` 389,
**`price_candle_cache` 162,341**, `articles` 12,534,
`article_entities` 48,921. Plus the archive: **35/35 files**, 38,470
archived articles still linked to a company.

Daily candles span **2025-10-29 → 2026-10-31**, fully covering the event
window (2026-07-06 → 2026-09-01) and the d20 outcome horizon.

**The market prices are preserved but not independently
re-verifiable** from within this project — they were fetched from a
provider historically. Every study, label and price-derived feature
inherits that caveat, recorded in the new `t7_input_provenance` table.
Three additive tables created only in the derivative:
`t7_input_provenance` (9), `t7_derivation_provenance` (7), `t7_run` (1).
**T6B's own field-level provenance is carried over byte-identical.**

**No provenance claim was upgraded:** corpus_v2 internal consistency
PROVEN, corpus_v2 ← Sep-11 PROVEN, Sep-11 → production **PARTIAL
CORROBORATION**, the exact production run **UNVERIFIABLE**; the two
snapshots still disagree on confidence and processing fields; Tier-2
canonical payloads are still re-derived; 9 reports still rest on
extraction alone. **No historical feature or label value from corpus_v2
was used** — everything was recomputed.

---

### Tests

| Suite | Command | Result |
|---|---|---|
| New focused | `python -m unittest tests.research.test_t7_research_rebuild` | **42 tests, OK, 11.5 s** |
| Existing research / study / feature modules | 8 modules | **202 tests, OK, 62.8 s** |
| Full suite, as CI runs it | `PYTHONPATH=src python -m unittest discover -s tests -t .` | ****Ran 5,888 in 824.992 s — OK (skipped=1)**, exit 0** |

All 19 test points the brief required are covered and mapped
individually in the report. The functional tests use **purely synthetic**
fixtures; the artifact checks are guarded by `skipUnless`, so the module
passes on a machine with neither recovery file. **No synthetic row was
written into any recovered artifact.** No existing test was modified and
no unrelated system refactored.

---

### Out of scope and confirmed not done

T6B not modified; no production database modified; `db-latest` not
updated; nothing uploaded; no configuration repointed; production
observations, studies and signals not re-linked; production signals not
rebuilt; no recommendation generated; no model trained, promoted or
evaluated; no challenger or autonomous research; no paper or live
trading; no IBKR or broker connection; **no external market-data request
of any kind**; no production pipeline run; no GitHub Actions dispatched,
rerun or rescheduled; T4 identity default unchanged (`report_set`); no
new historical canonical identity created; the 37 excluded candidates
**not** repaired; nothing committed, pushed, reset, stashed or
discarded; T2–T6A work unaltered; no report, manifest, backup or archive
deleted or overwritten.

**The only writable database in the entire run was the temporary
derivative. Rollback is one step: delete the T7 database.**

**Files:** `docs/TD20_T7_RESEARCH_REBUILD_2026_11_09.md` **new**;
`tests/research/test_t7_research_rebuild.py` **new, 42 tests**; this
register append. **No production code was changed by T7.** HEAD still
`f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`,
T2–T5 uncommitted and preserved.

---

### Programme status

| Task | Status |
|---|---|
| T1 preserve evidence | **done** (same-volume caveat — TD-21) |
| T2 lineage schema | **done** |
| T3 referential-integrity audit | **done** |
| T4 stable identity + retention protection | **done in code**; production switch an **owner decision** |
| T5 archive-aware scanning | **done**, validated against the real corpus |
| T6A assessment + dry run | **done** |
| T6B isolated recovery database | **done — 1,129 events, original ids** |
| **T7 research rebuild** | **done — 1,129 observations, 1,079 complete-case** |
| T8 independent verification | **PENDING — not authorized** |

**Remaining blockers:** 37 candidates unrecovered; 34 observations
without a usable study and 15 more without outcomes, for want of
historical prices on 8 instruments; `d20` labels thinnest at 1,542 rows
because the cache ends 2026-10-31; both peer features unavailable
pending `entity_relationships`; market prices preserved but not
independently re-verifiable. Event clustering is still by instrument
only — same-company events cluster, same-day macro events across
companies do not.

**The research derivative is connected to nothing.** It is referenced by
no application configuration and no scheduled workflow. **T8 has not
started**, and nothing here certifies the result on its behalf: the 60
build checks and 244 tests are T7's own validation, performed by the
process that produced the artifact — which is exactly why an independent
stage exists.

---

## 2026-11-09 — TD-20 T8: independent verification — T7 is PARTIALLY VERIFIED

Source: `docs/TD20_T8_INDEPENDENT_VERIFICATION_2026_11_09.md`
Utility: `scripts/audit_t7_research_database.py` (new, read-only, 1,968 lines)
Tests: `tests/research/test_t8_independent_verification.py` (new, 62 tests)
Appended only. No existing entry deleted or rewritten. TD-21, TD-22, TD-27 and
the residual TD-20 limits remain **OPEN**. No new debt item opened.

**Authorization:** owner approved **T8 only** — independent, strictly
read-only verification. An audit, not a rebuild. **Nothing was fixed.**

---

### VERDICT: PARTIALLY VERIFIED — the strongest the evidence permits

**224 independent checks across 18 sections. 0 FAIL.** T7's own checks were
neither imported nor relied on.

**1,551 numeric values reperformed with arithmetic written for the audit —
455 study returns, 420 feature values, 676 labels. 0 disagreements. Maximum
absolute difference 0.0.** Exact to the last stored decimal place.

| Section | Verdict | Why not PASS |
|---|---|---|
| `study_reperformance` | **BLOCKED** | 3 sampled strata (all BVB, all `unusable`) store **zero** return rows — verified empty, so there is no number to check |
| `feature_reperformance` | **UNVERIFIABLE** | arithmetic confirmed; provider prices cannot be re-obtained from this project |
| `label_reperformance` | **UNVERIFIABLE** | same |
| `reproducibility` | **UNVERIFIABLE** | the three builders are repository code; the orchestration that sequenced them was never committed |

Across the 28 acceptance criteria: **25 PASS, 1 BLOCKED, 2 UNVERIFIABLE, 0 FAIL.**

---

### WHAT WAS INDEPENDENTLY ESTABLISHED

- **All 25 T6B tables identical** by row count **and** deterministic content
  hash — not merely the file hash.
- **Sets, not counts:** the 1,129 canonical ids, 1,670 membership edges, the
  **159 two-owner report map**, and 48 out-of-set pointers are all
  set-identical to T6B. A count can be preserved while owners are swapped; a
  map cannot.
- **Population exactly the approved one:** T7's id set **equals** the T6A
  manifest eligible set; all **37** excluded and **33** unreferenced ids absent.
- **Observation identity three ways:** 1,129/1,129 reproduce the formula,
  1,129/1,129 agree with their run #19 counterpart, and **1,303/1,303** of run
  #19's own observations satisfy it on independent recomputation.
- **18 whole-population point-in-time checks, all zero** — including the one
  that matters most: **32,000 candles and 12,534 articles dated after the last
  cutoff are physically present and unreachable.** The cutoff is doing the
  work, not their absence.
- **No missing value became a zero:** zero-valued returns on an instrument with
  no bars = **0**.
- **The archive really was read:** all 1,479 source articles are archived and
  **0 remain live**, yet article features are populated for all 1,129
  observations. That combination is only possible if the archive was read.
- **The audit can fail:** 10 tamper tests corrupt a synthetic derivative — a
  dropped edge, a rewritten payload, a collapsed shared report, a new alias, a
  rewritten pointer, a quarantine row, a changed identity basis — and require
  detection. All caught, with row-level localization, plus an untouched control.

---

### A NEW FINDING: `technical.rsi_14` IS NOT WILDER'S RSI

Established by reperformance, not by reading code: all 39 sampled rows match an
**unsmoothed arithmetic-mean** RSI exactly. The docstring in
`src/features/library.py` calls it "Wilder's definition", but Wilder smooths
exponentially and would give a different number — **the name and the arithmetic
disagree.**

**Pre-existing; T7 did not cause it.** The values are deterministic and
internally consistent, so nothing downstream here is wrong. It matters only when
comparing this feature against an external RSI series. Recommended as a
docstring correction or an explicit rename — **deliberately not done: T8
verifies, it does not fix.**

---

### FOUR DEFECTS IN MY OWN AUDIT, DISCLOSED

An audit that hides its own corrections is not an audit.

1. **A broken set expression** made `provenance` report FAIL although every
   classification was valid. Replaced with a plain subset test; the
   preserved/re-derived check now reads **both** provenance tables, which is
   where the distinction actually lives.
2. **A filename glob matched the audit utility itself**, so "a maintained T7
   orchestration script" reported PASS citing `audit_t7_research_database.py`.
   Excluded; the check now correctly reports **UNVERIFIABLE**.
3. **A test caught my own fixture**, not the code: the control test failed
   because the audit requires **all 25** T6B tables and my fixture had 7. The
   audit was right.
4. **An honesty gap:** the study reperformance first reported only the strata it
   *covered*. It now also reports strata **sampled but holding nothing to
   reperform**, verifies they store zero rows, and the section verdict is
   **BLOCKED** rather than a quiet UNVERIFIABLE.

---

### DEBT UNCHANGED — nothing resolved because T7 succeeded

- **TD-21 OPEN** — T6B, T7 and the T1 backups share one volume at ~92 % use;
  isolation is by directory, not device.
- **TD-22 OPEN** — this audit was run by hand; nothing schedules or alerts on
  it. Now the cheapest remaining win: the utility is committed, deterministic,
  and exits non-zero on failure.
- **TD-27 OPEN, and newly quantified** — only **4 of 44** tables declare a
  foreign key, so `PRAGMA foreign_key_check` returning zero is near-vacuous.
  Every referential claim in the audit is an explicit anti-join instead.
- **TD-20 residual OPEN** — 37 unrecovered candidates; 34 + 15 observations
  without studies or outcomes; `d20` thin at 1,542; peers unavailable.
- **TD-26 CLOSED on the evidence, for the artifact** — independently confirmed:
  1,079 complete-case observations and the five `event.*` features at 100 %.
  **This is the recovered derivative, not production.**

---

### Out of scope and confirmed not done

No INSERT/UPDATE/DELETE against T7 or T6B; no write to production or a preserved
snapshot; no archive modification; no migration or schema initialization; no
audit table; no rebuild or repair; no new observation, study, feature or label;
no production pipeline; no workflow dispatch; no configuration change; no model
training, evaluation or promotion; no signal or recommendation; **no IBKR,
broker, trading or external market-data request — zero network calls**; no
upload; **no deletion of the retained attempt-1 failure evidence**; no change to
T4's identity scheme; nothing committed, pushed, reset, stashed or discarded;
T2–T7 work unaltered.

**Every input byte-identical after the audit** — T7, T6B, run #19, the manifest,
the attempt-1 file and **all 35 archive files** — with **0** sidecars created.
Every connection `file:...?mode=ro`, enforced by SQLite and demonstrated by test.

**Independently confirmed: the final artifact is the SECOND attempt.** The
retained `.building.db` carries run `t7-47b9df580cf0fb78` with status
**`running`**; the final artifact carries `t7-5df4f67b606ed8bd`, **`complete`**.

**Files:** `docs/TD20_T8_INDEPENDENT_VERIFICATION_2026_11_09.md` **new**;
`scripts/audit_t7_research_database.py` **new**;
`tests/research/test_t8_independent_verification.py` **new, 62 tests**; this
append. **No production application code was changed.** HEAD still
`f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`.

**Tests:** 62 new OK (52.2 s); 254 with the relevant existing modules OK
(118.7 s); **full suite Ran 5,950 in 607.535 s — OK (skipped=1)**, exit 0,
0 failures, 0 errors. Arithmetic: 5,888 after T7 + **62 (T8)** = **5,950**.

---

### Programme status

| Task | Status |
|---|---|
| T1–T6A | **done** |
| T6B isolated recovery database | **done** — 1,129 events, original ids |
| T7 research rebuild | **done** — 1,129 observations, 1,079 complete-case |
| **T8 independent verification** | **done — T7 PARTIALLY VERIFIED, 0 of 224 checks failed** |

**Why not FULLY verified, both reasons structural:** market prices are preserved
but cannot be independently re-obtained, so every return, label and
price-derived feature rests on inputs that are *preserved* rather than
*independently verified* — no rebuild changes that; and three sampled strata
store nothing to reperform. Plus one reproducibility limit: the build's
orchestration was never committed, so the result is verifiable but not
re-executable from the repository alone.

**T8 is an audit, not approval to deploy or trade.** Connecting recovered data
to production, training or promoting a model, and any trading activity remain
separate owner decisions. **The audit stops here.**

---

## 2026-11-10 — TD-20 T9: the T7 orchestration is preserved as tested repository code

Source: `docs/TD20_T9_REPRODUCIBLE_T7_ORCHESTRATION_2026_11_10.md`
Utility: `scripts/rebuild_t7_research_database.py` (new, 1,128 lines)
Tests: `tests/research/test_t7_rebuild_orchestration.py` (new, 43 tests)
Appended only. No existing entry deleted or rewritten. TD-21, TD-22, TD-27
and every unresolved TD-20 provenance and coverage limit remain **OPEN**.
TD-26 unchanged. No new debt item opened.

**Authorization:** owner approved **T9 only** — preserve the T7 procedure as
maintainable code and verify it is reproducible, **without rebuilding or
modifying any database**. `--execute` was **never invoked**.

---

### THE T8 REPRODUCIBILITY GAP IS CLOSED AS CODE

T8 recorded `reproducibility` as **UNVERIFIABLE**: the three builders were
repository code, but the orchestration that sequenced them lived in a session
scratchpad. T8's audit confirmed "a maintained T7 orchestration script in the
repository: **none found**".

It now exists, with the full 19-step chain printed by the utility itself so the
documentation cannot drift from the code: verify T6B / run #19 / manifest / all
35 archive digests / T6B baselines / disk → refuse an existing or protected
destination → byte-copy T6B to a unique temporary derivative → import the 8
reference tables read-only → `build_event_studies.py --apply` →
`build_research_observations.py --apply` → phase-8 features through
`compute_features`' own functions with the archive supplied explicitly → record
provenance → reconcile → validate → close → reopen read-only and revalidate →
hash → atomic rename.

| | |
|---|---|
| **Planning mode** | **works** — 46 checks, **0 FAIL, 0 BLOCKED**, exit 0 |
| **Databases created or modified** | **none** — the recovery directory still holds exactly 3 files |
| **Builders invoked against a real database** | **none** |
| **T7 logical fingerprint** | **`f7129a9475398cc038632993d4e38876b801e3a5169c9a75ea51e110f2d51eb8`** |
| Utility sha256 | `d85eb6d58196d642f02b74a3142153cdbe5000b5e4a906e453640ccc66b63e63` |

**What this is, precisely:** a procedural improvement, **not new evidence about
the artifact**. **T7 remains PARTIALLY VERIFIED** and T9 does not upgrade it.

---

### PLANNING MODE IS THE DEFAULT — A SAFETY PROPERTY, NOT A CONVENIENCE

Without `--execute` the utility opens nothing writable, creates no file and
calls no builder — proven by a test that injects mock builders and asserts they
are **never called**. A real build additionally requires a unique `--out`, and
**every** precondition must pass first; `execute_rebuild()` re-runs preflight
and raises if it is not clean, so the gate cannot be bypassed by calling the
function directly.

A failed builder, a failed reconciliation, a failed read-only revalidation or a
surviving `-wal` sidecar each stop **before** the rename, keeping the partial
file as evidence. An existing artifact can never be overwritten.

**I did not invoke `--execute` even to demonstrate its refusals.** An attempt to
show the refusal path against the real T7 path was blocked by the environment,
and the authorization forbids it outright. Every refusal is demonstrated on
synthetic fixtures instead — which is where it belongs: a refusal test that
needs a real artifact to be at risk is a badly designed test.

---

### THE SEQUENCE WAS DERIVED FROM EVIDENCE, NOT FROM THE PROSE

The import list came from T7's own `t7_input_provenance`, the output list from
`t7_derivation_provenance`, and the counts were read from the T7 artifact and
the run #19 snapshot side by side. All 8 tables reconcile three ways
(T7-recorded = in-T7 = in-run-19): `sectors` 16, `exchanges` 3, `companies` 389,
`securities` 389, `instruments` 389, `price_candle_cache` **162,341**,
`articles` 12,534, `article_entities` 48,921 — with the candle split **1d
72,896 / 1m 89,445** confirmed in both.

**One correction to the prose:** `exchanges` is in the utility's import list
although T7's own report table omitted it, because `instruments` declares a
`FOREIGN KEY` to it and the T7 artifact does contain it. Omitting it would leave
`PRAGMA foreign_key_check` reporting a clean result about a reference that does
not exist. **The artifact was treated as authoritative over the report.**

**Row counts are checked, never trusted** — each expected count is a preflight
assertion against the live source, so a source that no longer reproduces it
fails rather than being quietly accepted. The 38,470 archived-article figure is
**reported, not asserted**, because it is produced at build time and pinning it
would couple the utility to an archive that may legitimately grow.

---

### THE ARCHIVE SUBSTITUTION IS PRESERVED AND TESTED

`compute_features.main()` resolves its archive as `<dirname(--db)>/archives`.
The derivative lives outside the repository and **every one of the 1,479 source
articles is archived out of the live table**, so the CLI would find no archive
and return near-empty news and sentiment features **while reporting success**.

The utility therefore calls the module's own functions with
`ArticleArchive(<repo>/data/archives)` supplied explicitly, configurable via
`--archive-dir` so no developer path is hardcoded, and raises on an unreadable
archive file. A test asserts the directory is passed. **Only the archive
directory is substituted** — every query, calculation, the registry and the
cutoff filtering inside `FeatureContext` are the module's own code, and a test
asserts the utility contains **no** local return, volatility, RSI or window
arithmetic.

---

### LOGICAL VS BYTE REPRODUCIBILITY — FIVE LAYERS, KEPT DISTINCT

Byte-identical output is **not** promised and cannot be: run ids and build-time
timestamps are minted during the build. Equivalence is defined on a logical
fingerprint over 13 tables — column names plus every row's repr, **sorted**, so
physical row order cannot matter — folded into one SHA-256.

| Layer | Stable across reruns? |
|---|---|
| 1. Source-artifact SHA-256 | **yes** — a change invalidates the comparison outright |
| 2. Final SQLite file SHA-256 | **no** |
| 3. Per-table content hashes | **yes**, for the 13 fingerprinted tables |
| 4. Logical research-output fingerprint | **yes** — this is the equivalence test |
| 5. Run-specific metadata | **no** — reported separately, never compared |

Volatile columns are excluded **by name** in a declared `VOLATILE_COLUMNS` map
(`event_studies.computed_at`, `research_observations.observation_created_at`,
`t7_run.*`, `t7_derivation_provenance.t7_run_id`,
`recovery_provenance.recovery_run_id/recovered_at`) and listed inside every
fingerprint result, so the exclusion is auditable rather than implicit.
**Nothing is excluded because it happened to differ** — tests assert that
changing an excluded column does *not* move the fingerprint and that changing a
stable field, adding a stable row, or renaming a column *does*.

---

### TWO DEFECTS IN MY OWN CODE, FOUND BY THE TESTS

1. **Module constants captured as default arguments.**
   `preflight(..., import_tables=IMPORT_TABLES)` bound the value once at import,
   making the configuration unpatchable and therefore untestable — a defect that
   would have hidden the second one. Defaults are now `None` and resolved inside
   the function body.
2. **`reconcile()` indexed rows by name** while `execute_rebuild` handed it a
   plain `sqlite3.connect()`, whose rows are tuples. **This would have crashed a
   real rebuild** at the reconciliation step — after all the work, before
   finalization. `reconcile()` now sets its own row factory.

**The second is the clearest argument for T9 existing at all:** the scratchpad
orchestration was never exercised by a test, and a latent crash in its
reconciliation step would have surfaced only during the next real rebuild.

---

### Limitations carried forward unchanged

**T7 remains PARTIALLY VERIFIED.** Market prices preserved but not
independently re-obtainable. Three event-study strata have no returns to
reperform. 34 studies unusable; 15 high-quality observations without outcomes;
49 observations without labels; `d20` 1,542; both peer features unavailable; 37
candidates unrecovered; Sep-11 → production **PARTIAL CORROBORATION**;
`technical.rsi_14` still documented as Wilder's but implemented unsmoothed
(**not changed — a separate bounded task**). **TD-21, TD-22, TD-27 remain
OPEN.** T8's audit result is **not** upgraded.

**New to T9, and the honest limit of this stage:**

- **The execution path has never been run end to end.** It is covered by tests
  with **mocked** builders. Mocked coverage proves the sequencing, the gates and
  the failure handling; it does **not** prove that a real rebuild reproduces T7.
  Only an authorized `--execute` run followed by a fingerprint comparison would.
- The expected counts are pinned to this recovery by design; a different T6B
  would need the reference block updated and the utility would refuse until it
  was.
- **Disk headroom is thin** (~9.8 GB free at ~92 % use) and a rebuild needs the
  temporary and final files to coexist (~184 MB). TD-21 is the standing risk.

---

### Out of scope and confirmed not done

`--execute` never invoked in any form; no recovery or research database created;
no builder run with `--apply` against a real database; no feature persisted; no
writable handle on any existing database; T6B, T7, the attempt-1 evidence, run
#19, the manifest and all 35 archive files **byte-identical before and after**;
**0** sidecars anywhere; no configuration repointed; no model trained, evaluated
or promoted; no signal or recommendation; no IBKR, broker or trading; **no
external market-data request — the utility has no network code path**; no
pipeline run; no Actions dispatched; `src/features/library.py` **not** modified;
TD-21/22/27 **not** touched; nothing committed, pushed, reset, stashed or
discarded; T2–T8 work unaltered.

The real T7 artifact still carries T7's own run id **`t7-5df4f67b606ed8bd`**
with status `complete` — a T9 execution would have minted a different one, and a
test asserts it.

**Files:** `scripts/rebuild_t7_research_database.py` **new**;
`tests/research/test_t7_rebuild_orchestration.py` **new, 43 tests**;
`docs/TD20_T9_REPRODUCIBLE_T7_ORCHESTRATION_2026_11_10.md` **new**; this append.
**No production application code was changed.** HEAD still
`f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`.

**Tests:** 43 new OK (55.4 s); 203 with the relevant existing modules OK
(213.6 s); **full suite Ran 5,993 in 1328.163 s — OK (skipped=1)**, exit 0,
0 failures, 0 errors. Arithmetic: 5,950 after T8 + **43 (T9)** = **5,993**. Planning mode exit 0 both with and without a
destination.

---

### Programme status

| Task | Status |
|---|---|
| T1–T6A | **done** |
| T6B isolated recovery database | **done** |
| T7 research rebuild | **done** — PARTIALLY VERIFIED |
| T8 independent verification | **done** — 224 checks, 0 FAIL |
| **T9 orchestration preserved and tested** | **done — planning mode proven; execution path mocked only** |
| T10 and any later phase | **NOT STARTED** |

**The remaining uncertainty, stated plainly:** whether a real `--execute` run
reproduces T7's logical fingerprint is **unknown and untested**. The procedure,
the gates and the comparison method now exist; running them is a separate owner
decision.

**T9's success means the procedure has been preserved and safely tested. It does
not mean a new historical rebuild was run, or that T7 has become fully
verified.**

---

## 2026-11-10 (second entry today) — QUANT & MODELS: first predictive baseline

**Result: NO DEMONSTRATED PREDICTIVE ADVANTAGE.** An L2 logistic regression on
point-in-time event, news and sentiment features does not beat a constant
benchmark on **identical** out-of-sample rows:

- **All OOS** (n = 243): AUC 0.519, Brier 0.2684 vs 0.2563, Brier skill −0.047.
- **Final holdout** (n = 155): AUC 0.523, 95 % day-clustered CI 0.408–0.617,
  Brier skill −0.028.

The experiment is low-powered (21 trading days; minimum detectable AUC ≈ 0.57),
so a modest effect is **not ruled out**, only **not demonstrated**. Full report:
`docs/QUANT_MODELS_FIRST_BASELINE_2026_11_10.md`. Result digest
`26fd11fa456e74272764a3a90a5feb1d64c9f1deb09e9cf3b93190e4ae1f1de3`, reproduced
byte-identically. T7 SHA-256 `00998e90…4b45` identical before and after every
run.

**The more important output is what inspection found before any fit.** Two
point-in-time defects cut the usable set from 1,129 observations to **421**.
Four items are opened below. The first two are HIGH, because they invalidate
**every** model result that used the affected columns. That includes in-sample
results that looked good, and it may include production.

---

### TD-29 — daily candles are "known" from their date stamp, but priced at the close · **OPEN · HIGH**

`price_candle_cache` stamps a daily candle at the session **date**:
- 04:00/05:00 UTC for US listings;
- 00:00 UTC for crypto.

Its price is the session **close**, 16 h or 24 h later.
`FeatureContext.known_candles()` admits a candle once `timestamp <= cutoff`, so
for any event published before or during a session, **that session's future
close enters the feature**.

**Proven on a stored value.** `obs-8adbf7ace6e8b879` is NVDA, cutoff
2026-09-01T12:50:57Z, pre-market. Its `market.return_1d` is −0.015128, which is
close(1 Sep) / close(31 Aug) − 1. That close printed ~7 h after the cutoff, and
its session lies inside the d1 label window.

**Extent in T7.** 880 of 1,096 observations with a known candle are contaminated
(836 US, 44 crypto); 216 are clean. The affected features are:
- all 12 `market.*` / `volatility.*` / `liquidity.*` / `technical.*` phase-8
  features;
- the phase-6 `volatility.pre_volatility` and `liquidity.baseline_*`, which read
  the same merged "known" view.

The same stamping almost certainly applies to the production
`price_candle_cache`. **Not verified there**, because production was not opened.

**Fix (owner decision):** a candle's availability time must be its **close**,
not its stamp. Then recompute into a **new** artifact. Not done here, because
that is new derived data. Until then, treat any result using these features as
**unverified**. `technical.rsi_14`'s separate Wilder/unsmoothed issue is
unchanged and still its own task.

### TD-30 — the `anchor-v1` d1 label holds two definitions in one column · **OPEN · HIGH**

The v1 base is "latest merged candle at or before the event". With TD-29's
stamping, when the event-day daily candle is that latest candle, the label
starts at a close **after** the prediction time. Reconstructed for all 1,079 d1
labels, with **0 mismatches** against the stored `price_before`:

| d1 base | Rows | Label measures |
|---|---:|---|
| Event-day daily close, realized after the cutoff | 624 | event-day close → d1 close (omits the event-day reaction) |
| Last realized price at the event (or its minute bar) | 443 | last pre-event price → d1 close (intended) |
| Stale (a newer price had been realized) | 12 | includes an already-known move |

`anchor-v2` (`src/impact/anchoring.py`, Phase 25.9B) exists. It fixes the
mixed-resolution base, but T7 stores v1. The baseline used only the 443, and
then only those whose SPY leg was realized and aligned within 5 min (421).

**Fix (owner decision):** one label definition per experiment, either v2 or v1
restricted to pre-event bases, enforced by the loader. The other d-windows share
the same base and are presumed affected; that is not separately measured.

### TD-31 — two event features are constant in T7 · **OPEN · MEDIUM**

- `event.days_since_last` = 0.0 for **all 1,129** rows. The definition counts
  the event itself as its own most recent prior event.
- `event.independent_source_count` = 0 for **all 1,129** rows, although 266
  events have more than one report. This is a default written as if it were an
  observation, which is exactly what rule 6 forbids.

Both are zero-variance and were excluded. Neither is fixed here.

### TD-32 — fused canonical-event attributes have no point-in-time value · **OPEN · MEDIUM**

`canonical_events` stores only the final fused state. 228 of 1,129 observations'
events absorbed reports published after the cutoff (`last_updated_at > cutoff`
for the same 228). So `event.confidence` / `event.quality_confidence`, carried
from the fused event, are unverifiable as of the cutoff. They were excluded.
`event_type` is safe: it equals the earliest report's type in 1,210 / 1,210
checks. A point-in-time snapshot needs `canonical_event_transitions`, which has
0 rows in T7.

---

### What the baseline is

- **Target:** `d1.abnormal_return > 0`. Binary, one horizon, one definition.
- **Features:** 7 numeric (`event.count_7d/30d`, `event.novelty_365d`,
  `news.article_count_7d`, `news.source_diversity_7d`, `sentiment.mean_7d`,
  `sentiment.dispersion_7d`) plus one-hot `event.event_type`, vocabulary learned
  per training fold.
- **Preprocessing:** log1p on counts (fixed). Complete-case only, nothing
  imputed; 1 row dropped.
- **Benchmark:** training-fold majority class, with its base rate as the
  probability.
- **Model:** existing `algorithms.fit_logistic`, l2 0.1, hyperparameters fixed in
  advance, no tuning.
- **Folds:** weekly expanding walk-forward, with per-row label-resolution purge,
  1-day embargo, and a shared-report/article relation purge.
  - dev1 (18 training rows) and dev2 (74) **skipped** as insufficient history,
    not weakened.
  - dev3: 145 training rows / 88 test.
  - **Final holdout** from 2026-08-17: 214 / 155, fitted once.
  - Fold boundaries were chosen from row **counts** only. An independent
    `verify_fold`: 0 problems.

**Protected D20 test:** the holdout overlaps the registered window (08-15 →
08-27) in time only. No d5/d20 label and no `market.return_60d` value was read;
the loader filters by name in SQL. `ledger.jsonl` is unchanged; state is still
REGISTERED.

### Files

- `src/modeling/first_baseline.py` **new**
- `scripts/run_first_baseline.py` **new**
- `tests/modeling/test_first_baseline.py` **new, 51 tests**
- `docs/QUANT_MODELS_FIRST_BASELINE_2026_11_10.md` **new**
- `docs/QUANT_MODELS_FIRST_BASELINE_2026_11_10_results.json` **new**, SHA-256
  `0ebcd2715972f6d8f1bb581f7376e7e52b9ee4f4f249ee89f97e0b70957a216c`
- this append

**No existing source file was modified.** HEAD still
`f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`.

### Tests

51 new: OK (19.9 s).
Full suite: **Ran 6,044 tests in 741.710 s — OK (skipped=1)**, exit 0, 0 failures, 0 errors. Arithmetic: 5,993 after T9 + **51** = **6,044**.

### Not done

- No production database opened.
- No network, IBKR, broker or market data.
- No workflow or pipeline run.
- No signal, order intent, allocation or position.
- No model promoted or deployed.
- No feature or label recomputed or persisted.
- No identity scheme switched.
- Nothing committed, pushed, reset, stashed or discarded.
- No further phase started.
- **TD-21, TD-22, TD-27 unchanged and OPEN. T7 remains PARTIALLY VERIFIED.**

---

## 2026-11-10 (third entry today) — TD-29 / TD-30 remediated in a new isolated artifact

**New artifact:**
`…\MarketLensRecovery\marketlens_research_pit_v4_2026-11-10.db`
- 132,993,024 B
- SHA-256 `d5e485a62b4692edcfab2c66bcc0d66f1956de570020b6e9dc55206c8958f99a`
- logical fingerprint `c4bfcf946779f9937b9fd12c54228efacb414df7b16c0179f1116a04050e49f0`, reproduced
  by a second full build from T7
- **independent verifier PASS, 38 checks, 0 FAIL**

Full report: `docs/QUANT_MODELS_TD29_TD30_REMEDIATION_2026_11_10.md`.

T7 `00998e90…4b45`, T6B, the attempt-1 file and run #19 are **byte-identical** before and after.
The protected ledger is unchanged.

### TD-29 — REMEDIATED IN THE ISOLATED ARTIFACT · **production code paths still OPEN · HIGH**

Rule `pit-availability-v1` (`src/marketdata/candle_availability.py`) is set **per field**, from
semantics established on the cache itself:

| Field | Becomes knowable at | Evidence |
|---|---|---|
| US day-bar close | 16:00 ET (13:00 on early-close days) + 15 min | 83 of 85 discriminating days have the daily close inside the 16:00 ET bar |
| US day-bar volume | 20:00 ET + 15 min | volume includes extended hours: 1.037× all-minute vs 1.216× regular-session |
| crypto day bar | stamp + 24 h | **not tape-verifiable**; safe whichever end of the window the stamp marks |
| minute bar | stamp + 1 min | — |

- DST via `zoneinfo`; holidays and early closes via `USEquityCalendar`.
- All 162,341 candles resolved; 0 unresolved.
- All 15 candle-derived features were recomputed through the **existing** definitions with
  corrected inputs. 852–941 values changed per feature, and 892 of 1,129 observations were
  affected.
- NVDA `obs-8adbf7ace6e8b879`: `market.return_1d` goes from −0.015128 to **0.014847**.
- The verifier re-performed every feature value and found 0 mismatches. 0 post-cutoff inputs,
  0 over-exclusions.

**Still open:** `compute_features.load_candles`/`FeatureContext`, `build_event_studies`/
`EventStudyEngine` (`view.known()`, `_compute_gap`, `compute_market_regime`) and
`window_bounds` still admit candles by stamp in **production**. Production was not touched;
switching those callers is a separate owner decision.

### TD-30 — RESOLVED FOR d1 IN THE ISOLATED ARTIFACT · **OPEN for other windows and production · HIGH**

Neither existing definition passed the selection gate:
- **`anchor-v2`:** stale start for 53 of 86 after-close events. d1 spans 3 sessions for 706
  pre-open events but 2 for 115 weekend events.
- **Restricted `anchor-v1`:** 623 pre-open events have an unrealized start; minute and daily
  starts are mixed; same varying horizon.

Adopted the minimum correction of v2, **`pit-session-v1`** (`src/impact/session_labels.py`):
- **base** = the last official close published before the cutoff;
- **R0** = the first session not yet closed, and it must not yet have opened;
- **outcome** = the close of R1;
- SPY over the same two sessions;
- every eligible label spans exactly 2 sessions.

895 eligible (453 > 0 / 442 ≤ 0). 234 excluded with named reasons:

| Reason | Rows |
|---|---:|
| intraday or margin | 144 |
| crypto | 55 |
| no base bar | 26 |
| BVB | 5 |
| no outcome bar | 4 |

**One label version** in the artifact. All 20,714 legacy v1 labels were removed from the copy
unread; they remain in T7.

**Still open:**
- d3–d20 and the intraday windows have no remediated definition;
- the legacy `event_study_*` tables are copied and marked not point-in-time;
- production still produces `anchor-v1` labels.

### TD-33 — the independent verifier's NYSE calendar is an explicit table ending 2026-12-31 · **OPEN · LOW · maintenance**

By design, `td29_td30_verifier.py` does not reuse the rules calendar. Any candle or label
dated 2027 or later raises `OutsideTable` and the verification fails. Extend the table, by
hand from the exchange's published calendar, before verifying data beyond 2026. A test
already proves the table agrees with `USEquityCalendar` from February 2025 to December 2026.

### Protected D20 test

`market.return_60d` is **withheld** (explicit null, status `withheld_protected_d20`) for the
269 observations inside the registered window. It was never computed there, and T7's values of
it were never read. Legacy d5/d20 labels were deleted from the copy by name. The ledger is
unchanged and the test is still **REGISTERED**.

### Files

**Created:**
- `src/marketdata/candle_availability.py`
- `src/impact/session_labels.py`
- `src/research/td29_td30_remediation.py`
- `src/research/td29_td30_verifier.py`
- `scripts/build_td29_td30_research_database.py`
- `scripts/verify_td29_td30_research_database.py`
- `tests/marketdata/test_candle_availability.py` (24)
- `tests/impact/test_session_labels.py` (20)
- `tests/research/test_td29_td30_remediation.py` (33)
- `docs/QUANT_MODELS_TD29_TD30_REMEDIATION_2026_11_10.md`
- `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json`
- this append

**No existing source file modified.** HEAD still `f224abc5689ae8b99680c19d16064ca80726d767`
on `fix-historical-retention`.

### Tests

77 focused: OK.
Full suite: **Ran 6,121 tests in 687.8 s — OK (skipped=1)**, exit 0, 0 failures, 0 errors. Arithmetic: 6,044 + **77** = **6,121**.

### Not done

- No production database opened.
- No network, IBKR, broker, market data, workflow or pipeline.
- No model trained, tuned or promoted.
- No signal, order, allocation or position.
- No identity change; the fingerprint scheme was not activated.
- Nothing committed, pushed, reset, stashed or discarded.
- No further phase started.
- **T7 and the new artifact remain PARTIALLY VERIFIED** for every price and every copied value.
- TD-21, TD-22, TD-27, TD-31, TD-32 unchanged and OPEN.

---

## 2026-11-10 (fourth entry today) — QUANT & MODELS: corrected V4 baseline

**Result: NO PREDICTIVE ADVANTAGE.** The first baseline's methodology (reused unchanged) was
run on V4 (`d5e485a6…f99a`, logical fingerprint `c4bfcf94…49f0`, independent verifier PASS
38/38) with the `pit-session-v1` d1 target:
- 884 eligible observations across 271 instruments; 449 positive / 435 non-positive.
- Three development folds and the final holdout, 580 out-of-sample rows.
- All out-of-sample: AUC 0.472 [0.412, 0.532]; Brier 0.2620 vs 0.2518 for the constant
  benchmark; **Brier skill −0.040 [−0.074, −0.009]**, an interval entirely below zero.
- Final holdout (n = 156): AUC 0.527 [0.376, 0.655]; skill −0.013 [−0.077, +0.037].

Two runs gave **byte-identical** output (result digest `37cb4dec…96c0`). Report:
`docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md`.

The manifest (`docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json`) includes:
- the 14 recomputed candle features;
- 2 event counts;
- `event_type`;
- 4 news/sentiment features.

It excludes `market.return_60d` (protected; never selected), `event.novelty_365d` (below),
the known-defect features and the identifiers.

### TD-34 — `FeatureEngine` cache key omits context metadata, so `event.novelty_365d` is wrong for co-timed events · **OPEN · MEDIUM**

`src/features/engine.py` `_cache_key` = (feature_id, version, instrument_id, cutoff).
`event.novelty_365d` depends on `context.metadata['event_type']`, which the key omits. When
one instrument has several events at the same cutoff (T7: 47 groups, 97 observations), the
first-computed type's novelty is served to the siblings.

Re-performed in V4: **22 of 1,129 values wrong**, all 22 exactly such siblings. The same
stale value is in T7, which has the identical column. The same key omission would affect any
other feature that reads `metadata`. `event.confidence` and `independent_source_count` read
it too, but are already excluded (TD-31/32).

**Fix (owner decision):** add the metadata the definition depends on to the key, or disable
the cache across observations. Then recompute into a new artifact. Not done here.

### TD-35 — 78 % of the news behind the news/sentiment features was collected after the cutoff · **OPEN · MEDIUM · disclosure**

Of 32,697 article-observation pairs inside the 7-day windows, **25,563 have archive
`collected_at` > the information cutoff**. The values are correct by publication time
(re-performed 1,129 / 1,129 each from the hash-verified archive), so they are point-in-time
valid as *public* information. But MarketLens itself did not hold most of those articles
then, so a live system would have computed different, thinner values.

The canonical events, and therefore the observations, come from the same backfilled corpus.
Any claim of live realizability must be evaluated on `collected_at`, which exists only for
archived articles. `events.ingestion_time` is null everywhere.

### Existing items

- **Unchanged:** TD-21, TD-22, TD-27, TD-29 (production paths), TD-30 (other windows and
  production), TD-31, TD-32, TD-33.
- **Still PARTIALLY VERIFIED:** T7 and V4.
- **Protected D20 test:** untouched, still REGISTERED. The holdout overlaps its window in
  time only; neither its predictor nor its target was read.

### Files

**Created:**
- `src/modeling/v4_baseline.py`
- `src/modeling/v4_feature_audit.py`
- `scripts/run_v4_baseline.py`
- `tests/modeling/test_v4_baseline.py` (32)
- `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md`
- `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json`
- `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json`
- this append

**No existing source file modified.** HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on
`fix-historical-retention`.

### Tests

32 focused: OK.
Full suite: **Ran 6,153 tests in 2,102.7 s — OK (skipped=1)**, exit 0, 0 failures, 0 errors. Arithmetic: 6,121 + **32** = **6,153**.

### Not done

- No production, broker, network or market-data access.
- No protected-ledger change.
- No model promoted.
- No signal or order.
- No rebrand.
- No branch created.
- Nothing committed, pushed, reset, stashed or discarded.
- No further task started.

---

## 2026-11-10 (fifth entry today) — TD-35 addendum: platform-availability audit (read-only)

Full report: `docs/QUANT_MODELS_TD35_PLATFORM_AVAILABILITY_AUDIT_2026_11_10.md`. V4
`d5e485a6…f99a`, T7, T6B and the three preserved snapshots are byte-identical before and after.
No code, database, model or protected-D20 artifact was changed.

### TD-35 — CONFIRMED AND WIDENED: no V4 observation is platform-realistic at its cutoff · **OPEN · HIGH** (raised from MEDIUM)

Every `information_cutoff` is the **public** publication time of the event's first report
(`build_research_observations.py:144` → `pointintime/view.py:329`, "publication time only").
It is never the platform's collection or processing time.

Findings for the 884 V4-baseline-eligible observations:

- **News and sentiment windows.** Only 2,892 of 22,131 article–observation pairs (**13.1 %**)
  were collected by the cutoff; 21.8 % across all 1,129 observations, reproducing the
  V4-baseline 25,563 / 32,697 exactly.
  - **738 / 884** windows held no platform-collected article.
  - Strict coverage: diversity 146, mean 146, dispersion 137.
  - Original values reproduced from cutoff-available inputs: 0 (count), 2, 8, 3.
  - No timestamp is missing. `stored_at` is always 0.2 s – 22 min after `collected_at`, so it
    gives identical results.
- **Own event.**
  - Source article collected after the cutoff: **869**. Median lag 385 h; 10 collected within
    1 h.
  - Unknown: **15**. Their source-article ids are absent from both the archive and the live
    table.
  - Processed (Sep-11 extraction or fusion decision) at or before the cutoff: **0 / 884**
    (0 / 1,129 overall).
- **Event features.**
  - `event.event_type` is platform-available for 0 observations.
  - On a "processed by cutoff" basis, `event.count_7d` is 0 for 881 and `event.count_30d` for
    877; the original value is reproduced for 0.
- **Platform start.**
  - Earliest `collected_at`: **2026-08-04T11:58Z**. The repository's first commit is
    2026-08-04T11:05Z.
  - First extraction and fusion: one batch, **2026-08-28T11:33Z** (Sep-11 snapshot).
  - **513 / 884** cutoffs predate any platform collection.
- **Fusion used post-cutoff inputs.** For 1,111 of 1,129 observations, the event's own report
  came from an article collected after the cutoff. All fusion decisions postdate all cutoffs.

**Consequence.** T7 and V4 are **retrospective reconstructions of public information**. TD-29
and TD-30 and the V4 audits establish *public* point-in-time correctness only. The two
baselines tested public information, not a platform-realizable signal. Any live-realizability
claim needs collection- and processing-time cutoffs, which this corpus can support only from
2026-08-04 onward, and for events only from 2026-08-28.

**Unknowns:**
- collection time for the 15 eligible (18 total) unlocated source articles;
- whether any activity before the earliest surviving records existed and was deleted (bounded
  by the first commit; inference, not proof);
- pipeline latency between collection and extraction (no record).

### TD-36 — `events.ingestion_time` is never populated · **OPEN · MEDIUM · new**

`src/events/extractor.py:338` sets `ingestion_time=article.get("ingested_at")`. The legacy
`articles` rows that `populate_events.py` scans carry `collected_at` and `stored_at`, never
`ingested_at`. Only the canonical `news_articles` model has `ingested_at`. The result:
`ingestion_time` is NULL for 1,511 / 1,511 V4 reports and for every report in the Sep-11,
corpus-v2 and run #19 snapshots. The platform's collection time is lost at extraction, which is
why no event carries platform-availability evidence.

**Fix (owner decision):** map `collected_at` (or `stored_at`) into `ingestion_time`, and decide
whether observation cutoffs should use it. Not done; this was an audit.

**Files:** `docs/QUANT_MODELS_TD35_PLATFORM_AVAILABILITY_AUDIT_2026_11_10.md` (new); this
append. HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`. No tests
were run, because no code changed.

---

## 2026-11-10 (sixth entry today) — TD-36 progress: collection-time propagation repaired in code

Full report: `docs/QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md`.

### TD-36 — REPAIRED FOR NEW EXTRACTION · historical NULLs remain · **OPEN for data (backfill not authorized) · MEDIUM**

**Semantics verified.** `StructuredEvent.ingestion_time` means "when we first held the article"
(`event_models.py:210`). That is the same clock as legacy `articles.collected_at` (collector
`datetime.now(UTC)`, `models.py:48`) and canonical `news_articles.ingested_at`.

`stored_at` (persistence) and `published_at` (the outlet's time) are different clocks and are
never substituted.

**Root cause, two parts:**
1. `extractor.py:338` read only `ingested_at`.
2. `populate_events.py` hard-coded `"ingested_at": None` in both loaders and never selected
   `collected_at`.

**Fix:**
- `src/events/extractor.py` — new `platform_collection_time(article)`:
  - takes the first present field of `ingested_at` / `collected_at`;
  - normalises an aware datetime or ISO string to UTC;
  - returns None when the value is missing, invalid or naive;
  - an unreadable canonical value is not masked by `collected_at`.
- `scripts/populate_events.py` — selects `a.collected_at` for live rows and passes the archived
  record's `collected_at`. Four hunks; the pre-existing uncommitted T5 changes are preserved.

**Unchanged:** schema, fingerprint, report ids, classification, fusion, canonical identity,
`market_visibility_time` and `information_cutoff`.

**Tests:**
- `tests/events/test_collection_timestamp_td36.py`: 22, OK. These run the real
  `populate_events` and `fuse_events` CLIs on disposable SQLite files and assert the persisted
  strings: UTC, +03:00 → UTC, NULL for missing / invalid / naive, `stored_at` not used, the
  archived path, canonical persistence, and fusion and identity identical apart from
  `ingestion_time`.
- The same file against the pre-fix code: 22 run, **12 fail**. The tests detect the defect.
- Existing suites: events 165, scripts 307, fusion 47, pointintime 34, impact 137 — all OK.
- Full suite: **Ran 6,175 tests in 890.8 s — OK (skipped=1)**, exit 0, 0 failures, 0 errors
  (6,153 + 22).

**Not repaired:**
- Every historical `events.ingestion_time` is still NULL: 1,511 / 1,511 in V4, and T7, T6B, the
  snapshots and production.
- The 18 TD-35 reports with no locatable source article will stay unknown even after any rebuild.

**Deployment note (owner decision):** `EventRepository.save` is `INSERT OR REPLACE`, and
`pipeline.yml:153` runs `populate_events.py --apply`. Merging this change would make the next
production run write collection times into every report it re-extracts.

**Still open:** TD-35 (cutoffs remain publication time) and TD-34.

**Source hashes unchanged.** No database or archive was opened for writing:

| Artifact | SHA-256 prefix |
|---|---|
| V4 | `d5e485a6` |
| T7 | `00998e90` |
| T6B | `4d921ebb` |
| attempt-1 | `d237b2fa` |
| Sep-11 snapshot | `0b14ab83` |
| corpus-v2 snapshot | `95179ed1` |
| run #19 snapshot | `f514c2b0` |

**Files:**
- **Modified:** `src/events/extractor.py`, `scripts/populate_events.py`.
- **Created:** `tests/events/test_collection_timestamp_td36.py`,
  `docs/QUANONIC_TD36_COLLECTION_TIMESTAMP_REPAIR_2026_11_10.md`, and this append.
- HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`. Nothing
  committed.

---

## 2026-11-10 (seventh entry today) — TD-35 addendum: platform-availability architecture DESIGN (no implementation)

Design: `docs/QUANONIC_TD35_PLATFORM_AVAILABILITY_ARCHITECTURE_DESIGN_2026_11_10.md`.

**Status: design only.** No code, schema, data, artifact or workflow was changed, and no
implementation has begun. TD-35 stays **OPEN · HIGH**.

**Recommendation (Option B′).** Incremental, append-only side tables beside the unchanged
current-state tables:
- a `pipeline_runs` stage ledger, whose commit time is the processing and usability evidence;
- `report_availability`, recording each report's first commit;
- `canonical_event_versions`, an immutable snapshot appended on a content-hash change, with
  `available_at` = the fusion run's commit;
- TD-20 `canonical_event_transitions` / `canonical_event_aliases` reused unchanged for identity
  lineage.

The design also specifies:
- an availability contract under which `avail` = the producing run's commit, never before any
  input; feature `avail` = max(inputs) + a declared latency; missing evidence is unavailable;
  publication time is never a fallback;
- an observation contract with an explicit `decision_time` and basis (`public` / `platform`),
  carried in experiment digests;
- a gate refusing labels not validated at the decision basis. Moving `pit-session-v1` from the
  public cutoff to platform time is look-ahead-prone, because the median gap is 385 h.

**Confirmed findings from inspection** (recorded here, no new ids assigned):
1. Each scheduled run re-extracts and re-fuses everything with `INSERT OR REPLACE`. That
   **overwrites** `events.detection_time` / `created_at` and `fusion_decisions.decided_at`, so
   historical values reflect the *last* run, not the first processing.
2. `fusion_timeline` persistence is lossy:
   - the key is hash(id|type|report_id), with `INSERT OR REPLACE`;
   - report-less `state_change` entries collapse into one row;
   - `occurred_at` is overwritten every run;
   - `FusionEngine.state_as_of` covers only membership, corroboration and lifecycle.

   This mechanism cannot serve as the event history, which is why the design proposes a new,
   scoped table instead.
3. `fuse_events.load_reports` orders by `publication_time DESC`, so fusion processes newest
   first.
4. `migrate_news_to_canonical.py:169` sets `ingested_at = collected_at or stored_at`, blending
   the persistence clock into the collection clock with the basis unrecorded. That affects run
   #19's 63,165 `news_articles.ingested_at` values.

**Proposed workstream identifiers.** These are for owner approval, **not** confirmed debt:
- **TD-37:** availability ledger and contract.
- **TD-38:** canonical-event versioning with T2 lineage.
- **TD-39:** platform-replay V5 research artifact and label-at-decision validation.

**Owner decisions D1–D9** are listed in the design §12: decision clock, latency and skew
tolerances, T4 identity scheme, historical commit bound, `fusion_timeline` fate, report
versioning, canonical `stored_at`, Phase-1 writer changes, and V5 replay approval.

**Files:** the design report (new) and this append.
- HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`.
- The TD-36 working-tree changes were verified present and untouched.
- Databases were opened read-only for counts.
- No tests were run, because no code changed.

---

## 2026-11-10 (eighth entry today) — TD-35 addendum: revised implementation roadmap (planning only)

Roadmap: `docs/QUANONIC_TD35_REVISED_IMPLEMENTATION_ROADMAP_2026_11_10.md`.

**Status: planning only.** No code, schema, data, workflow or artifact was changed. TD-35 stays
**OPEN · HIGH**.

**Architecture.** Option B′ is retained, with three mandatory corrections:

- **A. Commit-confirmed availability.** The protocol:
  - T0 records the run start;
  - T1 is the stage's existing single output transaction, tagged with `run_id` and a staged
    digest;
  - T2 confirms in a separate transaction *after* the commit;
  - a crash leaves the run unavailable until reconciliation, which uses the reconciliation time;
  - retries get a new `run_id`, and first-availability uses `ON CONFLICT DO NOTHING`.

  Production adds a durability gate. The DB lives in release `db-latest` and is re-uploaded with
  `--clobber`, so a run is `durable` only once a later run downloads it with the confirmation
  present.
- **B. Immutable report versions.** `report_versions(report_id, content_hash)` is required
  alongside `report_availability`, plus `report_retirements`. Deterministic report ids combined
  with `INSERT OR REPLACE` currently overwrite content changes in place. The content hash
  excludes clocks.
- **C. Actual decision time.** It is `predictions.predicted_at` (`src/modeling/engine.py:300`)
  from the **scheduled** `predict.py` (pipeline cron Sunday and Wednesday 02:00 UTC), and is
  distinct from event availability. A platform basis requires a separately validated outcome
  interval; `pit-session-v1` is not reused.

**Stages:**

| Stage | Scope |
|---|---|
| 0 | Decisions and architecture freeze |
| 1 | Stop timestamp erasure (no schema) — **recommended first** |
| 2 | Run ledger |
| 3 | Report availability and versions |
| 4 | Canonical versions plus TD-20 lineage |
| 5 | Fail-closed temporal read APIs |
| 6 | Decision-basis gate |
| 7 | Isolated V5 `simulated_replay` |
| 8 | Flagged, observe-first production adoption |

Each stage needs separate owner approval.

**Decisions:** D1–D9 reviewed with recommended defaults and the last safe stage for each. A new
**D10** asks whether availability is run-local or durable; the recommendation is durable for
history and research. None is approved.

**Newly confirmed facts:**
1. The production DB is a GitHub release asset. A failed upload drops a run's outputs, while
   in-run stages and the dashboard push may already reflect them.
2. The canonical `ingested_at` meaning is inconsistent in the code: `news_models.py:129` says
   "first stored", `normalizer.py:181` uses fetch time, and the migration uses
   `collected_at or stored_at`.

**Proposed workstream identifiers.** These are for owner approval, not confirmed debt: TD-37
(ledger and contract), TD-38 (canonical versioning), TD-39 (V5 replay and decision gate).

**Files:** the roadmap (new) and this append. HEAD
`f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`; the repository was
inspected read-only.

---

## 2026-11-10 (ninth entry today) — TD-35 Stage 0: owner decisions recorded, architecture frozen

Record: `docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md`. **Stage 1 is NOT authorized.**

**Owner-approved:**

| ID | Decision |
|---|---|
| D1 | Scheduled decision clock: the actual `predictions.predicted_at` |
| D2 | Evidence-based timing only. The 5-minute skew tolerance flags and never makes data eligible. Missing or inconsistent evidence fails closed |
| D3 | Retain `report_set`; record `identity_basis`; TD-20 lineage |
| D4 | Bounded reconstruction is never verified history; sensitivity-only, never pooled |
| D5 | Freeze `fusion_timeline` as a diagnostic; stop writes at Stage 4; never delete |
| D6 | Immutable report versions required; hash recipe finalized and versioned before Stage 3 |
| D7 | No canonical `stored_at` for now |
| D8 | Preserve first-seen evidence for unchanged content — a requirement, not an authorization |
| D9 | V5 replay approved in principle after Stages 2–6, separately; all `simulated_replay` |
| D10 | Durable availability for official history and platform research; run-local only within a job; never backdate |

**Frozen:** constraints A (commit-confirmed availability), B (immutable report versions) and C
(actual decision time), plus precision requirements 1–8.

**Discrepancies with the roadmap, resolved in favour of the approved decisions:**
1. The skew default no longer lets anything pass below ε.
2. Replay latency requires surviving evidence.
3. Stage 1 preservation applies to *unchanged content*, which needs a content-equality test.
4. Stage 1 must not touch `fusion_timeline`.
5. The canonical `ingested_at` meaning stays an open question (Q3) rather than being frozen.

**Open questions Q1–Q6**, for the Stage 1 and 3 approvals:
- Q1: hash-recipe timing and Stage-1 interim semantics.
- Q2: fusion-decision equality.
- Q3: canonical `ingested_at` = collection — the code is inconsistent at `news_models.py:129`,
  `normalizer.py:181` and `migrate_news_to_canonical.py:169`.
- Q4: sentiment recomputation is unevidenced historically.
- Q5: durability lags by one run.
- Q6: historical features are unavailable on the strict basis.

**Verified read-only:**
- `predicted_at` is set at evaluation (`src/modeling/engine.py:300`).
- Predictions append per run (uuid ids, `inference.py:417`).
- The `fuse_events` default identity scheme is `report_set` (`fuse_events.py:353–354`).

TD-37, TD-38 and TD-39 remain proposed identifiers only. No code, schema, data, workflow, model,
broker or protected-D20 change. HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on
`fix-historical-retention`.

---

## 2026-11-10 (tenth entry today) — TD-35 Stage 1: timestamp erasure stopped in local code (not deployed)

Report: `docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md`. TD-35 stays **OPEN ·
HIGH**: Stage 1 is one of eight stages, and nothing is deployed.

**Implemented (local code only):**
- `src/events/content_hash.py` (new) holds two versioned recipes:
  - **`report-content-v1`** (Q1): a SHA-256 over the report's claim fields. Clocks and identity
    fields are excluded; strings are NFC; datetimes UTC with microseconds (naive refused);
    floats rounded to 6 dp; unordered lists sorted. Identity (`report_id` / fingerprint) is kept
    separate from content.
  - **`fusion-decision-eq-v1`** (Q2): mapped `canonical_event_id`, state, method,
    `candidate_count`, score at 6 dp, and the exact reason.
- `scripts/populate_events.py`: an unchanged report keeps its first-seen `created_at` and
  `detection_time`; changed content gets fresh clocks (interim semantics until Stage 3).
- `scripts/fuse_events.py`: an unchanged decision keeps its first `decided_at`.
- **The `fusion_timeline` write loop is untouched (D5), and the identity scheme stays
  `report_set` (D3).**
- Q3: `scripts/migrate_news_to_canonical.py:169` now uses the TD-36 collection helper. There is no
  `stored_at` fallback; missing, invalid or naive values become NULL; `published_at` is never
  used. The docstring at `src/domain/news_models.py:129` now states the collection meaning.
- No schema change. `event_repository.py` is unchanged.

**Tests:**
- `tests/events/test_td35_stage1_timestamp_preservation.py`: **28, OK**.
- The same file against the pre-Stage-1 writers: **10 fail** (9 failures, 1 error).
- Suites events 193, scripts 307, fusion 47, news 107, data_access 141, adaptive 1,124 — all OK.
- **Full suite: Ran 6,203 tests in 906.5 s — OK (skipped=1)**, exit 0, 0 failures, 0 errors
  (6,175 + 28).

**Newly confirmed findings (no new TD ids):**
1. `populate_events` writes reports in **per-report transactions**:
   `EventRepository.save` commits at `event_repository.py:202`, `link_article` at `:210`. This is
   not the single output transaction the roadmap assumed for Stage 2's T1, and must be resolved
   before Stage 2.
2. The old migration **crashed** on a non-UTC `collected_at` (`_require_utc`), and treated naive
   values as UTC. Both are fixed by Q3.
3. `corpus_funnel.processing_times` would, once deployed, report first-processing spread rather
   than the last rebuild instant. It is a diagnostic, and no test depends on it.

**Limitations:**
- Changed content loses the earlier first-seen until Stage 3.
- No historical repair.
- Deployment needs separate approval.

**Database access:** none. Only disposable test fixtures were used, and no protected-D20 data was
touched.

**State:** HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`.
Uncommitted paths went from 85 to 90; the earlier TD-20 / TD-36 changes are preserved. Nothing
committed. **Stage 2 not begun.** TD-37, TD-38 and TD-39 remain proposed only.

---

## 2026-11-10 (eleventh entry today) — TD-35: Stage 2 transaction and availability design review (no implementation)

Review: `docs/QUANONIC_TD35_TRANSACTION_AVAILABILITY_DESIGN_REVIEW_2026_11_10.md`. **Design only.
Stage 2 not begun; nothing modified.**

**Confirmed current behaviour:**
- `populate_events` builds every report in memory (`scripts/populate_events.py:558–591`).
- It then commits the retention deletions once (`:669`) and **commits twice per report**:
  `EventRepository.save` at `src/data_access/event_repository.py:202` and `link_article` at
  `:210`. That is about 2N + 1 commits; no row carries a run id.
- `fuse_events` consumes whatever was committed (`continue-on-error`, `pipeline.yml:147–158`).
- The DB is uploaded `if: always()` (`pipeline.yml:310–334`).
- By contrast, `fuse_events` already writes in one transaction (`fuse_events.py:354`).

**Proposal (requires owner approval): Option A.**
- One stage-level T1 for `populate_events`: retention deletions, all saves, all links and a
  run-staging digest row.
- Implemented through an opt-in deferred-commit mode of `EventRepository`; the default path is
  unchanged.
- T0 and T2 are separate transactions.
- Durable means a later run's download verification, never backdated.
- Option B (per-report confirmation) is rejected: it needs a manifest and a schema now, partial
  output stays visible to the next stage, and its resumability isn't needed.

**Confirmed findings, recorded under TD-35.** Identifiers are left for owner assignment; TD-37 to
TD-39 remain reserved proposals.
1. **Non-atomic `populate_events` output.** A partial run leaves mixed-run, unattributable report
   state. `fuse_events` consumes it and the workflow publishes it. A single report can even be
   split (row saved, link not).
2. **Stale child rows on re-save.** `save` never deletes child rows that are no longer produced
   (`event_repository.py:186–201`). In an in-memory demonstration, participants
   {nvidia, company-y} re-saved as {nvidia} stayed {company-y, nvidia}. The current state is
   wrong, and Stage 1 first-seen preservation is defeated for such reports, which hash as
   "changed" forever.
3. **`article_event_links.created_at` is overwritten every run.** `INSERT OR REPLACE` with
   `created_at = now` (`event_repository.py:204–210`). A first-seen erasure that Stage 1 did not
   cover.
4. **Durability is revocable.** `daily.yml` (group `marketlens-daily-pipeline`, `:29–50`) and
   `pipeline.yml` and the others (group `marketlens-data-write`) can overlap. The last
   `--clobber` upload can erase another job's confirmed or durable run, **including its
   run-ledger row**. This is a documented accepted risk that is newly material under D10.

**Open owner questions:**
- Q1: how to make durability monotonic — an optimistic upload guard (recommended), a single
  shared concurrency group, or an external ledger.
- Q2: whether to gate `fuse_events` on populate's T2.
- Q3: whether to fold the child-row reconciliation and link first-seen into the Stage 2
  implementation.

**State.** HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`;
uncommitted paths 90 → 91 (this review). No code, schema, database, workflow or production
change. One read-only demonstration on a disposable in-memory SQLite database.

---

## 2026-11-10 (twelfth entry today) — TD-35 Stage 2: final implementation plan (planning only)

Plan: `docs/QUANONIC_TD35_STAGE2_FINAL_IMPLEMENTATION_PLAN_2026_11_10.md`. **Nothing
implemented. Stage 2 not begun.** No new debt is recorded and no new identifiers are created; the
four findings of the eleventh entry stand, unremediated.

**Proposed scope A (Stage 2 core), for approval as one bounded task:**
- `populate_events` gets T0 (a separately committed `pipeline_runs` start).
- T1 is one transaction: retention deletions, reports with stale child rows reconciled, links
  inserted with `ON CONFLICT DO NOTHING` (preserving `created_at`), and a
  `pipeline_run_staging` manifest plus digest. The digest is `populate-output-digest-v1`, built on
  `report-content-v1`.
- T2 is a separate confirmation that re-verifies the digest.
- Reconciliation never backdates: `reconciled_confirmed` at the reconciliation time, or
  `orphaned`, `failed` or `superseded_unconfirmed`.
- Durable means a later job's in-database verification, recorded as revocable.
- Implemented through an opt-in `commit=False` mode of `EventRepository.save` / `link_article`;
  the default path stays byte-identical.
- Additive schema only. Tests inject failures at every point of T1. A benchmark at N = 1,500 and
  15,000 synthetic reports gates adoption.

**Facts verified for the plan:**
- 20 workflows write `db-latest`: 18 in group `marketlens-data-write`, `daily.yml` in
  `marketlens-daily-pipeline`, and `migrate_db_to_release.yml` with no group.
- `--clobber` is delete-then-upload (`pipeline.yml:314–315`, `daily.yml:135`). No conditional
  asset publication is evidenced.
- `populate_events` is the only production writer of the report tables. No production caller of
  `add_evidence`, `supersede` or `save_correction` exists.
- `pipeline.yml:343–345` swallows push failures (`git push || true`).

**Owner decisions requested:**
1. Approve scope A.
2. **Q1 → scope B, a separate task:** content-addressed immutable database assets plus a
   compare-and-swap pointer in an append-only, hash-chained ledger on a dedicated git branch
   (non-fast-forward rejection); readers verify SHA-256; asset retention K to be decided. A
   single concurrency group is rejected, because pending-run cancellation was measured as a
   20-hour daily skip (`daily.yml:31–40`). Check-before-upload is rejected as time-of-check /
   time-of-use.
3. **Q2 → scope C, small and separate:** `fuse_events` refuses input not attributable to a
   confirmed populate run, records `consumed_run_id`, and has a `legacy_unattributed` bootstrap
   exception only while no populate run is recorded. No workflow change.
4. The benchmark thresholds.

Stage 3 (report versions) and Stage 4 (canonical versions, `fusion_timeline`) remain out of
scope.

**State.** HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`;
uncommitted paths 91 → 92. No code, schema, database, workflow or configuration change; no
database opened.

## 2026-11-10 (thirteenth entry today; completed 2026-11-11) — TD-35 Stage 2 core (scope A): commit-confirmed availability implemented in local code (not deployed)

Report: `docs/QUANONIC_TD35_STAGE2_CORE_IMPLEMENTATION_2026_11_10.md`. No new TD identifier
(TD-37/38/39 not created).

**Implemented (uncommitted):**
- New additive schema `pipeline_runs` and `pipeline_run_staging`
  (`src/data_access/pipeline_runs_schema.py`, `td35-stage2-v1`), with CHECK constraints tying
  `confirmed_at` and `durable_at` to state.
- New `src/pipeline/run_ledger.py`: T0 `start_run` (committed before any output); manifest
  `populate-manifest-v1` and digest `populate-output-digest-v1` over `report-content-v1`; T2
  `confirm_run`; `reconcile_runs` (failed / superseded_unconfirmed / reconciled_confirmed at the
  reconciliation time / orphaned); opt-in `verify_prior_durability` (durable / revoked /
  orphaned).
- `EventRepository.save` and `link_article` gain `commit: bool = True`. With `commit=False` they
  remove stale child rows and keep the original link `created_at`. The default path is unchanged
  and pinned by tests.
- `populate_events --apply` makes retention deletion, every report save, every link and the
  staging row ONE transaction with ONE commit. `confirmed_at` is never written in T1.
- The verification steps (T2, reconciliation, durability) each run in their own explicit
  transaction. Autocommit read-back was measured 9× slower at 1,500 reports and was replaced.

**Evidence:**
- 35 focused tests in `tests/scripts/test_td35_stage2_run_ledger.py` — OK. Failure injection at
  six T1 points leaves all six report tables unchanged.
- The same injections against the pre-Stage-2 code left partial state at 4 of 5 points.
- Full suite: **6,238 tests OK (skipped=1)**, previously 6,203; +35 = the new suite.
- Benchmark (disposable synthetic fixtures; i5-8265U, NVMe, Python 3.12.10, SQLite 3.49.1):

  | | Limit | 15,000 reports |
  |---|---|---|
  | T1 | ≤ 60 s | ≤ 28.90 s |
  | Total stage time | not worse than old | new 34.9–55.1 s vs old 309.7–580.8 s |
  | Re-run peak journal | ≤ 2× affected tables | 1.098× |

  Peak memory rose from 64.5–69.7 MB to 93.0 MB.

**Not satisfied, stopped for an owner decision:** durability (D10) is NOT active.
`populate_events` cannot establish that its file is the freshly downloaded published `db-latest`.
The check runs only behind `--assert-published-download`, which no workflow passes, so production
marks nothing durable. Even when activated, durability stays revocable until scope B: a
cross-group lost update can delete a run's rows together with its own ledger record.

**Out of scope, confirmed untouched:**
- Scope B: no asset, ledger-branch or workflow change; `.github` is clean.
- Scope C: `scripts/fuse_events.py` sha256 `975376273f46…` unchanged; no `consumed_*`, gate or
  `legacy_unattributed`.
- Stages 3–4: no `fusion_timeline` change, no V5.

Merging would create the two ledger tables in production on the next pipeline run; nothing is
merged.

**State.** HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`;
uncommitted paths 92 → 97. No production, D20, T6B, T7, V4, run #19, snapshot or recovery
database opened; no workflow run; no commit or push.

## 2026-11-11 — TD-35 Stage 2 scope C: fail-closed fusion input gate implemented in local code (not deployed)

Report: `docs/QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md`. No new TD identifier
(TD-37/38/39 not created).

**Fixed (uncommitted):**
- `fuse_events` no longer fuses unverified report data. Before this change it accepted any current
  report rows. Shown against the pre-change copy: a tampered report row, a failed latest populate
  run, and an unconfirmed run with changed output were each fused with exit 0.
- A gate in `src/pipeline/fusion_input_gate.py` now runs on every invocation, dry run and
  `--apply`, with no bypass flag, before any report is loaded. It:
  - reconciles populate runs (read-only preview in a dry run);
  - requires the latest recorded populate run to be the latest committed run (its
    `pipeline_run_staging` row), with rowid order cross-checked against `started_at` order so
    that ambiguity rejects;
  - requires a state of confirmed, reconciled_confirmed or durable;
  - validates the manifest;
  - re-verifies the staged `populate-output-digest-v1` against the current tables.
- Verification, report load and fusion output share one transaction. Rejection exits 3 and
  writes nothing canonical.
- A new additive table, `pipeline_run_consumption`, is written in the same transaction as the
  output. It records the consumed run id, its state, the staged digest, the consumption time, the
  bootstrap flag and a `fusion-input-v1` digest of the loaded reports.
- One-time `legacy_unattributed` bootstrap: allowed only while no populate_events run (and no
  staging row, and no earlier attributed consumption) exists. It is never available once any run
  is recorded.
- `persist()` and `fusion_timeline` are unchanged. Gated output equals the pre-gate path row for
  row.
- `run_ledger.preview_reconciliation` added; it is read-only, and the Core run states are
  unchanged.

**Evidence:**
- 36 focused tests in `tests/scripts/test_td35_scope_c_fusion_gate.py` — OK. Every rejection
  asserts that `load_reports`, `process_batch` and `persist` were never called, and that the
  canonical and fusion tables hash identically before and after.
- A real subprocess exits 3.
- Full suite: **6,274 OK (skipped=1)**, previously 6,238; +36 = the new suite.
- No workflow file changed. `pipeline.yml` step 3 (`continue-on-error`) records a rejection as
  `failure`, and the job then exits 1.

**Unresolved, not worked around:**
1. **Retained reports are not digest-verified.** Reports kept by retention (for example archived
   sources) are outside the consumed run's manifest. They are fused as before and counted in
   `unattributed_report_count`. Closing this needs a `populate-manifest-v2` covering retained
   rows, a Scope A change for an owner decision.
2. **Scope B publication protection is still absent.** A `db-latest` lost update could replace the
   database with one lacking its ledger and consumption rows, which looks like a never-run
   database and would re-open the bootstrap. Durability stays inactive and revocable.
3. **A failed populate run blocks fusion** until a later populate run succeeds. This is
   deliberate fail-closed behaviour.

**Untouched:** Scope B, Stages 3–4, `fusion_timeline` schema and writes, V5, broker and trading
code.

Merging would enforce the gate in production on the next fusion run; nothing is merged.

**State.** HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`;
uncommitted paths 97 → 100. Disposable SQLite fixtures only; no production, D20, T6B, T7, V4,
run #19, snapshot or recovery database opened; no workflow run; no commit or push.

## 2026-11-11 — TD-35 Stage 2: `populate-manifest-v2` closes the retained-report provenance gap (local code, not deployed)

Report: `docs/QUANONIC_TD35_STAGE2_MANIFEST_V2_IMPLEMENTATION_2026_11_11.md`. No new TD identifier is
created, and no proposed workstream ID is marked as confirmed debt.

**Gap (recorded as found in the scope C entry above):**
- `populate-manifest-v1` listed only the reports a run produced and deleted.
- `fuse_events` consumes every row of `events`, including reports retention keeps (archived source,
  out of scan scope, unresolved, terminal history).
- Those reports were fused with no digest covering them; scope C could only count them
  (`unattributed_report_count`).
- Shown against the pre-v2 copies (disposable databases): a tampered retained report, a forged retained
  fingerprint, and a report inserted after populate were each fused with exit 0.

**Resolved (uncommitted):**
- `populate_events` now stages `populate-manifest-v2` inside T1, after the writes and deletions. It
  records the complete `events` state in three categories:
  - **produced:** id, fingerprint and `report-content-v1` hash;
  - **retained:** id, fingerprint, hash and retention KEEP verdict;
  - **deleted:** id and retention DELETE verdict.
  This run's `creates` links correspond one to one with the produced reports.
- `populate-output-digest-v2` re-reads the WHOLE `events` table and binds the manifest
  (`manifest_sha256`).
- Inclusion rule: produced ∪ retained = every `event_id` in `events`. That is the row set
  `fuse_events.load_reports` selects, and a test pins the two to each other.
- T1 fails closed rather than omitting anything when it finds:
  - a row with no usable id;
  - an unreadable row;
  - a present row with no retention decision;
  - a vanished retained row;
  - a row still present despite a delete verdict.
- T1 is now opened explicitly. Previously a run that wrote and deleted nothing failed T1; that latent
  defect is shown against the old copy and is fixed.
- The fusion gate consumes only v2:
  - v1 rejects as `manifest_v1_incomplete`;
  - malformed, duplicate or conflicting entries reject as `corrupt_manifest`;
  - categories inconsistent with the lifecycle reject as `category_mismatch`;
  - a missing, extra, changed, unreadable or unattributed report rejects as `digest_mismatch`.
- A new post-load check (`check_loaded`), in the same transaction and before any fusion work, requires
  every loaded report to match the manifest; without `--limit` it requires the full set. It rejects as
  `unattributed_report` or `loaded_report_mismatch`, with exit 3.
- `record_consumption` refuses an unattributed report in an attributed consumption. Unattributed
  eligible reports can no longer pass.

**Compatibility:**
- v1 functions are unchanged. Existing v1 staging rows still verify with the v1 recipe for T2,
  reconciliation and durability, but they are never consumable.
- No ledger row or database is rewritten or backfilled.
- The `legacy_unattributed` bootstrap is unchanged: it is available only while no populate_events run
  has ever been recorded.
- Transition: a database whose latest populate run is v1 blocks fusion until the next populate run,
  which stages v2.

**Unchanged:**
- the T0 / T1 / T2 lifecycle and run states;
- `pipeline_runs`, `pipeline_run_staging` and `pipeline_run_consumption` schemas;
- `persist()`;
- `fusion_timeline`;
- fingerprint and identity schemes;
- workflows.

**Evidence:**
- `tests/scripts/test_td35_manifest_v2.py`: 43 new tests, OK. With the updated Stage 2 Core, Scope C
  and retention suites: 165 OK.
- Full suite: **6,317 OK (skipped=1)**, exit 0. Previously 6,274; the difference, +43, is the new suite.
- Five TD-35 tests were updated where v2 supersedes the v1 premise. For example, a report outside the
  manifest is now rejected instead of being counted as unattributed.
- One tracked fixture was corrected: `tests/scripts/test_event_retention.py` `insert_event` used
  `category='corporate_action'` and `extraction_tier='deterministic'`.
  - Neither value exists in `EventCategory` or `ExtractionTier`.
  - Such rows cannot be hydrated, and the committed `fuse_events` already exits 1 on them.
  - v2 refuses them in T1, which is the required behaviour.
  - No assertion was changed, and a new test pins the refusal.
- Every rejection test asserts exit 3, that nothing was loaded or persisted, and identical
  canonical/fusion table hashes.
- A twin-database test shows that gated fusion with retained reports equals the pre-gate path,
  including `fusion_timeline`.
- Cost at 3,000 synthetic articles (1,500 produced, 1,500 retained): populate +1.4–1.8 s, gate
  +0.9 s, memory +4 MB.

**Remaining limitations:**
1. The digest gives integrity, not authenticity. A writer who rewrites both the tables and the staging
   row consistently is not detected (unchanged from v1).
2. Verification cost now scales with the whole `events` table, not only the produced reports
   (measured; see the report).
3. Unverified production assumptions, to be checked read-only on a copy before adoption:
   - every production `events` row is hydratable and hashable (otherwise populate T1 fails closed);
   - nothing between populate and fusion writes `events`.
4. Scope B (lost update of `db-latest`) is still absent.

Merging would make populate stage v2 and the gate require it; nothing is merged.

**State.**
- HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`;
  uncommitted paths 100 → 103 (this report, the new test file, the corrected retention test).
- Disposable SQLite fixtures only. No production, D20, T6B, T7, V4, run #19, snapshot or recovery
  database was opened, no workflow was run or changed, and nothing was committed or pushed.

## 2026-11-11 — TD-35 Stage 2 scope B: immutable database publication with a git-ref compare-and-swap pointer (local code and workflows, not deployed)

Report: `docs/QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md`. No new TD identifier
is created, and no proposed workstream ID is marked as confirmed debt.

**Gap (recorded in the Stage 2 plan as Q1).**
- 20 workflows uploaded the single mutable asset `db-latest/marketlens.db` with `--clobber`, which is
  delete-then-upload.
- They span two concurrency groups, plus one workflow with none.
- A writer finishing second therefore silently replaced a newer database built by another writer. Under
  Stage 2 and Scope C, that also erases confirmed runs, manifest-v2 staging rows and fusion consumption
  records.

**Implemented (uncommitted):**
- **Assets.** Databases are published as immutable, content-addressed assets `marketlens-<sha256>.db` in
  the release `db-latest`.
  - They are never overwritten, deleted or uploaded with `--clobber`.
  - An existing asset of the same name is accepted only if its bytes hash to that digest.
  - Every upload is downloaded back and verified.
- **Pointer.** The pointer is the latest `publication` entry of an append-only, hash-chained JSONL
  ledger (`db-publication-ledger-v1`) at `ledger/db-publications.jsonl`, on the dedicated branch
  `db-publication-ledger`.
  - Lines are canonical JSON.
  - `entry_hash` is the SHA-256 of the entry without that field.
  - The whole chain is validated on every read: version, fields, hashes, links, order, the
    parent/pointer relationship, duplicates and conflicts, asset names, and no backdating.
- **Compare-and-swap.**
  - A publisher commits, with git plumbing, onto exactly the ledger commit it downloaded at, and pushes
    without force.
  - Git rejects a non-fast-forward push, so a stale writer fails with exit 4 and is NOT published.
  - There is no rebase and no retry with a new parent. Its uploaded asset stays unreferenced.
- **Readers** resolve the pointer, download exactly that asset and verify its SHA-256. They fail closed
  on a missing or corrupt ledger, a missing asset or a digest mismatch, with no fallback to the legacy
  asset.
- **Durability** (Stage 2 integration, no schema change).
  - `verify-durability` runs right after a verified download in `pipeline.yml` and `populate_events.yml`.
    It refuses if the file changed since download.
  - It re-verifies the latest populate run (v2 manifests only) with the unchanged
    `verify_prior_durability`.
  - It records `verified_run` in the Git ledger, in the same compare-and-swap commit as that job's
    publication, with `verified_at` equal to `durable_at` (now; never backdated).
  - A ledger-verified run missing from, or changed in, a later database is recorded as
    `durability_revoked` in the Git ledger, the surviving evidence.
  - Upload alone never makes a run durable.
- **Workflow migration.**
  - Shared module `src/pipeline/db_publication.py` and CLI `scripts/db_publication.py`.
  - All 23 operational database workflows are migrated (19 writers, 4 readers).
  - `verify_phases.yml` is narrowed to `contents: read`.
  - `pipeline.yml` commits its dashboard only after a successful publication, and its summary reports an
    unpublished database.
  - `migrate_db_to_release.yml` is retired to a refusing stub (it had no concurrency group).
  - New operator-only `bootstrap_db_publication.yml` for the one-time initialization.
  - Schedules and concurrency groups are unchanged; one shared group was not used, as the plan rejected
    it.

**Evidence:**
- `tests/scripts/test_td35_scope_b_publication.py`: 55 tests, OK. They cover:
  - ledger validation;
  - assets;
  - compare-and-swap with two writers on a local bare repository;
  - fail-closed readers;
  - durability;
  - static workflow inventory, permissions and schedule/concurrency invariance.
- Real-CLI demonstration: A published; stale B rejected twice (exit 4); pointer stayed at A; B's asset
  unreferenced; C, after a fresh resolve, published with parent A.
- Full suite: **6,372 OK (skipped=1)**, exit 0. Previously 6,317; +55 is the new suite.
- One Stage 2 boundary test (`test_no_workflow_uses_the_new_mechanisms`) was updated because Scope B now
  legitimately mentions the ledger. Its other two assertions are kept: no workflow passes
  `--assert-published-download`, and none hardcodes a digest.

**Not done (by instruction) and remaining production steps:**
1. Protect `db-publication-ledger` against force pushes and deletion. Without that, a consistent rewrite
   by someone with push rights is undetectable.
2. Choose a window, pause the database workflows, then merge.
3. Run `bootstrap_db_publication.yml` once, with the operator-verified SHA-256 of the current legacy
   asset. Merging before this makes every database workflow fail closed (`ledger_missing`).
4. Watch the first publications and verifications.
5. Asset retention: no deletion is implemented, and K is not chosen.
   - Every asset is kept, about 133–311 MB per publication.
   - GitHub allows up to 1,000 assets per release, which is reached in roughly 8–11 months at the current
     publication rate.
   - A future policy must keep the current pointer's asset and every asset referenced by a
     verified_run or durability_revoked entry.

**Unverified on GitHub:**
- `gh` behaviour on the runner;
- pushing a new branch with `GITHUB_TOKEN`.

These were reasoned from documentation and mocked locally.

**State.**
- HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`.
- uncommitted paths 103 → 131 (24 modified workflows, 1 new workflow, the new CLI, test file and report; the new module sits in the already-untracked src/pipeline/).
- Disposable local files, bare repositories and a mocked release only.
- Never done:
  - a remote write, branch creation or asset upload;
  - a workflow run;
  - opening a production, D20, T6B, T7, V4, run #19, snapshot or recovery database;
  - a commit or push.

## 2026-11-11 — TD-35 Stage 2: B-4 durability evidence and B-5 legacy bootstrap closure resolved in local code (not deployed)

Report: `docs/QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md`. The findings come from
`docs/QUANONIC_TD35_STAGE2_INTEGRATED_PRE_ADOPTION_REVIEW_2026_11_11.md`. No new TD identifier is
created.

**B-4 — RESOLVED (uncommitted).**
- **Was.** `verify_durability` committed `durable` (via `verify_prior_durability`) BEFORE the ledger event
  was admitted and saved. A failure in that window — event admission (for example clock skew), saving the
  state file, the follow-up SQL, or a kill — left a durable database without its `verified_run`. The
  `pipeline.yml` publish step, which runs `if: always()`, would publish it.
- **Was, too.** The same window could publish a `durability_revoked` database while the Git ledger still
  showed an active verification.
- **Now, three safeguards:**
  1. The Stage 2 rule runs in a transaction held by `verify_durability` and commits only after every
     event is admitted and saved; an earlier failure rolls back. It reuses the unchanged
     `run_ledger._verify_durability`, and `run_ledger.py` is not edited.
  2. Before any upload or push, `publish` refuses a database with a durable transition created during
     this job (`durable_at` ≥ download time) that lacks matching evidence (`durability_evidence_missing`).
     It also refuses a pending `verified_run` without its committed durable row
     (`durability_evidence_mismatch`).
  3. The `pipeline.yml` publish condition is now `always() && steps.verify_durability.outcome ==
     'success'`. Unrelated stage failures still publish, and the dashboard is still gated on publication.
- The ledger format, CAS, assets, readers and other workflows are unchanged.

**B-5 — RESOLVED (uncommitted).**
- **Was.** The `legacy_unattributed` fusion bootstrap was decided from database rows. A database restored
  without the Stage 2 tables looked "never run" and re-opened unattributed fusion.
- **Now.** The bootstrap is permanently retired in the adopted gate:
  - no `populate_events` run (tables missing, empty, wiped or restored) → `no_populate_run`;
  - `AdmittedInput` cannot be built in bootstrap form;
  - no flag, environment variable or workflow input restores it;
  - no new dependency of fusion on GitHub or the publication ledger.
- **Effect.** After adoption, the first fusion must follow a confirmed v2 populate run, as `pipeline.yml`
  already orders it. A standalone fusion without one is rejected.

**Evidence:**
- `tests/scripts/test_td35_b4_b5_remediation.py`: 23 tests, OK. They cover:
  - B-4: admission failure, state-save failure, SQLite failures inside the transaction and at commit,
    a kill after the commit (caught at publish), a durable database whose verification failed (CLI
    exit 3), pending evidence without its durable row, the pipeline guard (static), success, a CAS loss,
    a fresh retry;
  - B-5: no tables, empty tables, other stages only, v1, failed/orphaned/started runs, a restored
    database, repeated publication through the local CAS protocol, a valid v2 run, no canonical writes,
    no CLI or environment route.
- Against the PRE-fix `db_publication.py`, 5 of the 11 B-4 failure-injection tests fail; the defect is
  detected.
- Five Scope C `TestBootstrap` premises were updated, because the legacy bootstrap is retired.
- Focused (Stage 2 Core, Scope C, manifest-v2, Scope B, retention, B-4/B-5): 243 OK.
- Full suite: **6,395 OK (skipped=1)**, exit 0. Previously 6,372; +23 is the new suite.

**Still open (external, unchanged):**
- B-1: branch protection on `db-publication-ledger`.
- B-2: GitHub-runner verification.
- B-3: the strict adoption order.
- B-6: asset retention before the 1,000-asset limit.

Low findings L-1 to L-5 and L-7 remain as recorded; L-6 is resolved incidentally.

**State.**
- HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`; uncommitted paths 132 → 134 (the new test file and report).
- Only disposable files, local bare repositories and a mocked release were used.
- Never done:
  - a remote write;
  - a workflow run;
  - opening a production or protected database;
  - a commit or push.

**Correction to the entry above (same day):** four of the five Scope C `TestBootstrap` tests changed premise; `test_bootstrap_never_bypasses_a_started_or_orphaned_run` is unchanged.

## 2026-11-12 — Full project transformation: whole-system audit, ten defects fixed in local code (not deployed)

Report: `docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md`. No new TD identifier is created by
this entry; the findings below are recorded for the owner to number or merge into existing items.
Evidence labels: [CODE] read in source; [REPRO] reproduced against the previous code; [TEST] covered by
a passing test; [AUDIT] reported by a read-only audit and not independently verified.

**Resolved in local code (uncommitted):**

1. **Archived articles could be permanently lost** [CODE] [TEST].
   - `daily.yml` and `archive_articles.yml` published the shrunken database before pushing the archive
     files, and settled archive conflicts with `git merge -X ours`.
   - `scripts/archive_old_articles.py` appended in place without verification, deleted with one
     statement (one bind variable per id), and re-archived the same rows after any failure.
   - Now: verified, idempotent, atomic hand-off; chunked delete in one transaction; archives pushed
     before publication; a conflict fails the step.
2. **Look-ahead in the scheduled feature stage** [CODE] [REPRO] [TEST]. This is TD-29's defect, which had
   been corrected only in the offline research database. `scripts/compute_features.py` now applies
   `pit-availability-v1` (`src/marketdata/candle_availability.py`); the entity's event history excludes
   the event itself; every row records its input rules. Feature definitions are unchanged.
3. **Outcome measurement** [CODE] [REPRO] [TEST].
   - bars were loaded once per instrument from the newest subject's cutoff, so older subjects were
     measured from the wrong date;
   - an intraday outcome was final before its horizon had elapsed;
   - "no candle yet" was settled permanently;
   - one market-wide clock judged every instrument.
   All four are fixed in `src/outcomes/measurement.py` and `pipeline.py`. Stored `v1` rows are not
   rewritten; `suspect_reference_gaps()` counts the suspect ones read-only.
4. **Fusion ignored engine errors** [CODE] [TEST]. `scripts/fuse_events.py` now writes nothing and exits 1
   when any report failed in the engine.
5. **Stage 6 deleted stage 7's features** [CODE] [TEST]. `build_research_observations.py` deletes only its
   own rows; `pipeline.yml` trains only if the feature stage succeeded.
6. **Training labels overlapped the test period** [CODE] [TEST]. `scripts/train_models.py` purges training
   rows whose label end (`research_labels.measured_at`) is not before the first test cutoff.
   `EMBARGO_DAYS` is unchanged.
7. **Several active signals per strategy and instrument** [CODE] [TEST]. `src/signals/engine.py` records a
   late-arriving signal as superseded.
8. **Risk verdict in `scripts/run_execution.py`** [CODE] [TEST]. An approved decision with no approved
   change authorised any instrument. The identical hole had been fixed in `scripts/run_ibkr.py` and
   missed here. `run_ibkr.py` is not modified.
9. **TD-35 review finding L-1** [REPRO] [TEST]: explicit `ORDER BY` in `EventRepository._hydrate`. The old
   order was plan-dependent: `ANALYZE` alone reversed it.
10. **TD-35 review findings L-3 and L-4** [TEST]: push outcome is decided from the remote (accepted then
    overtaken; response lost; remote refusal reported as `push_refused`, not a lost race); durability
    uses the fusion gate's run-selection rule.

**Test premises changed (assertions kept):**
- `tests/outcomes/test_pipeline.py`: three cases used an empty price cache to mean "no coverage"; they now
  give the market a clock.
- `tests/scripts/test_compute_features.py`: the fixture's candles are now stamped as the price cache
  stamps them, for an instrument with a venue.

**Evidence:** 71 new tests in 9 files, all passing in their focused runs. Full suite: Ran 6466 tests in 2317.392s — OK (skipped=1), exit code 0 (wall time 39m5.816s) (previously 6,395).

**Newly discovered and NOT resolved:**

*Needs an owner decision:*
- Scheduled labels and event-study statistics (stages 5–6) still use the legacy anchor: the event day's
  close can be `price_before`, baselines include the event day, and a `dN` window covers N+1 sessions
  [AUDIT]. The corrected definition (`pit-session-v1`) exists and is used only by the research database.
  Adopting it changes what production labels mean.
- Outcome rows already stored under method `v1` may be mis-measured (item 3). Re-measure under a new
  method version, or accept.
- The feature fix removes candle features for instruments on venues with no verified close-time rule.

*Defects, by area* [AUDIT] unless marked:
- **Modelling:** baselines scored on different rows from the model; majority-class baseline used for
  regression; one 70/30 split in scheduled training while `src/modeling/splits.py` (walk-forward) is
  unused; a split after the first price fetch leaves a mixed-basis series (plausible).
- **Identity:** a canonical id change orphans or duplicates event studies and observations (partly
  TD-20).
- **Signals:** predictions from every historical model are averaged per row, not per model;
  `signal_id` and the identity hash use different version fields (latent); signals can be born stale;
  `--allow-small-sample` removes the caveat; save and supersede are separate commits.
- **Outcomes:** forecast error computed against every horizon; unordered contributions decide the
  attributed model; `--rescore` overwrites in place.
- **Fusion:** `fusion_contradictions` duplicates every run; review cases reset; `fusion_timeline` keeps
  one entry per triple and restamps them (left untouched: owner decision D5); resolved contradictions
  still force a contradicted state (plausible).
- **News:** the daily canonical sync resets duplicate links once the group winner is archived;
  cross-source coverage is stored as duplicates; `src/news/*` ingestion never runs in production.
- **Execution CLI:** kill switch is in-memory only; risk approval is not bound to side, quantity, age
  or single use; a fresh ledger per process; cancel is finalised on acknowledgement; `--dry-run` writes.
- **Pipeline:** the dashboard commit swallows a failed push; N+1 query loops in populate, fuse and
  event-study stages.

**Not audited:** portfolio, backtest, risk engine, IBKR adapter and its paper-account guard, trading
loop, paper sessions, market-data capture, attribution, memory, experiments, autonomous research,
challengers, promotion, the adaptive layer, entity resolution, event extraction.

**Architectural decisions recorded:**
- Archives are durable (pushed) before a database without their rows may become current.
- A stage replaces only rows it owns.
- A consumer of an upstream stage fails closed on that stage's reported errors.
- Feature inputs follow the same availability rule as the research database.
- No autonomous-research framework was built: its inputs were not yet reliable.

**External prerequisites (unchanged):** TD-35 B-1, B-2, B-3, B-6. The new "push archives before
publication" workflow step is unverified on GitHub.

**State.**
- HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`; uncommitted paths 135 -> 155 after this entry's report (10 newly modified tracked files, 9 new test files, the report).
- Disposable fixtures only. No commit, push, deployment, remote write, workflow run, broker connection
  or protected database access.

## 2026-11-13 — Quant engine point-in-time transformation (local, uncommitted, opt-in)

Report: `docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md`. No TD identifier is created, renumbered or removed. It supersedes, without deleting, the 2026-11-12 entry's unresolved items for labels, modelling baselines, walk-forward, outcome horizon and attribution, `--rescore`, signals averaging and the split-basis suspicion. Those findings stay as recorded there.

**Resolved in local code:**
- **Labels and event studies.** Legacy stages 5–6 use the event-day close as base and include the event session in baselines, and `dN` has two lengths [REPRO]. A versioned path has been added beside them:
  - `pit-study-v1` with `scripts/build_pit_labels.py`;
  - labels via the existing `pit-session-v1`, for d1, d3, d5 and d10 only;
  - immutable resolved labels;
  - new tables `pit_event_labels`, `pit_event_baselines` and `pit_label_revisions`.
  The legacy stages are unchanged.
- **Split basis (confirmed).** A detected vintage break was still merged into the series, and SPY was unchecked. Now bars on a new basis are kept in `price_candle_vintages` and the series is left unchanged. A read guard and audit are in `src/marketdata/price_basis.py`.
- **Outcomes.** Method `v2` (opt-in; `v1` stays the default and is untouched):
  - published-close reference;
  - exactly N sessions;
  - each forecast scored on its own horizon and target only;
  - benchmark leg over the same sessions;
  - deterministic model attribution;
  - probabilities never treated as returns.
  `--rescore` no longer overwrites a settled row; differences go to `outcome_measurement_revisions`. Twelve additive columns were added.
- **Training.** Walk-forward (`walk-forward-v1`) is the scheduled default:
  - exact label-resolution purge, embargo and shared-report/article purge;
  - training-fold-only preprocessing;
  - minimum sizes, one population per fold, every exclusion recorded;
  - persisted in the `walk_forward_*` tables.
  Also fixed:
  - baselines and model are scored on the same rows;
  - regression baselines are zero and the training mean, not the majority class;
  - `predict.py` no longer scores rows inside the model's training window;
  - training and scoring share one point-in-time feature policy.
- **Evaluation contract.** `eval-contract-v1` adds:
  - separate regression and classification metrics;
  - a seeded cluster bootstrap;
  - paired, Bonferroni-adjusted comparisons;
  - a cost-aware usefulness diagnostic.
- **Signals.** Fixed:
  - one current prediction per specification and horizon;
  - classifier direction read correctly;
  - `--allow-small-sample` keeps the caveat;
  - signals that are born expired are suppressed;
  - a different claim can no longer overwrite a stored signal id;
  - save and supersede happen in one transaction.
- **Performance.** The NYSE holiday table is cached per year: the label build is 3.0× faster (11.2 s → 3.7 s, 600 synthetic observations, best of 3).

**Evidence:** 173 new tests in 8 files. Full suite (`python -m unittest discover -s tests -t .`): Ran 6,639 tests in 1178.402s: OK (skipped=1), exit code 0 (wall time 19m59.724s) (previously 6,466).

**Not resolved / owner decisions:**
- enable `QUANT_PIT_PATH` (opt-in workflow steps 6b, 8b and 11b; not run on GitHub);
- choose the production label (`d1` excludes regular-hours and close-margin events by definition);
- re-base instruments with a recorded basis break;
- promote outcome `v2` for aggregates.
- **Predictive value is NOT established.** No real-data baseline was run: both local databases are protected or historical, and the D20 window cannot be read. `scripts/run_pit_baseline.py` is ready for an authorized source. Results so far come from synthetic fixtures only.
- Not inspected: portfolio, backtest, risk, execution. Still open from 2026-11-12: fusion contradictions duplication, canonical-id churn.

**External prerequisites (unchanged):** TD-35 B-1, B-2, B-3, B-6.

**State.** HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`; uncommitted paths 155 -> 190 (19 modified tracked files, 15 new files; the report and this entry are among them). Disposable fixtures only. There was no commit, push, workflow run, broker connection, or protected-database or ledger access.

---

## 2026-11-19 — Mission M02: safety perimeter (WP-1) implemented locally

**Scope.** WP-1 of `docs/quanonic/missions/M01_integrated_audit_2026_11_17/06_REMEDIATION_BLUEPRINT.md`:
the ten S0 items (QB-013, QB-137, QB-155, QB-156, QB-157, QB-159, QB-194, QB-202, QB-210, QB-216), the 29
other WP-1 items, QB-254, and the owner-requested automatic loss limit (G11). Full record:
`docs/quanonic/missions/M02_safety_perimeter_2026_11_18/` (closure matrix, change manifest, static checks,
owner decisions touched).

**What changed (implemented locally, uncommitted, not deployed).**
- `src/safety/protected_paths.py`: one protected-path guard; `--db` required everywhere; protected paths
  only with `--allow-protected-db`; dry runs `mode=ro`; `MARKETLENS_TEST_HERMETIC` and the owner-only
  `MARKETLENS_ALLOW_PROTECTED_TESTS` opt-in (20 protected-touching test modules gated).
- `src/execution/safety_factory.py`, `approval_binding.py`, `order_guards.py`, `loss_limit.py`,
  `adapters/ibkr/paper_verification.py`, `adapters/ibkr/pacing.py`; additive tables
  `risk_decision_consumption`, `broker_session_verifications`, `loss_limit_snapshots`, `loss_limit_events`
  (`src/data_access/execution_safety_schema.py`), created only on --apply paths.
- Workflows: explicit `--db ... --allow-protected-db`, inputs via `env:` and arrays, no `eval`;
  `tests.yml` hermetic with `permissions: contents: read`; `verify_phases.yml` without a test step.

**Partial or deferred (see the closure matrix).** QB-143 (volatility/drawdown not projected), QB-168 (mock
broker id unchanged; refusal implemented), QB-177 (snapshot unsubscribe not implemented), G11 (equity not
reconstructed from fill history), the IBKR paper-verification field mapping UNVERIFIED against live IBKR.

**Verification.** Static checks (AST/YAML) and the owner-authorised Option B restricted copy-run of the
M02 test modules only; command, counts and skips in the mission report. No full suite, no protected
module, no IBKR, gateway, network or real database was used.

**State.** HEAD `f224abc5689ae8b99680c19d16064ca80726d767` on `fix-historical-retention`, unchanged. No
commit, push, workflow run, broker connection, protected-database or ledger access.

## 2026-11-29 — Mission M03: append-only writers (WP-2), data and price-input correctness (WP-3), data-health report (local, not deployed)

**Scope.** Phase 0 regression baseline in disposable copies (M02 regressions fixed); WP-2 (RC-01) and WP-3 (RC-07,
RC-08, RC-10) of `docs/quanonic/missions/M01_integrated_audit_2026_11_17/06_REMEDIATION_BLUEPRINT.md`; the new
read-only `scripts/data_health_report.py`; an independent review. Full record:
`docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/` (mission report, regression report, closure
matrix, versioning decisions, change manifest, static checks, owner decisions, commit record).

**What changed (implemented locally; preserved only by the local Phase 4 commit described in `COMMIT_RECORD.md`;
not pushed, not deployed).** `src/data_access/connection.py` (`open_pipeline_db` over M02 `resolve_db`); deterministic, append-only
fusion writes (`fusion_contradiction_resolutions`, `canonical_event_corroboration`, view
`fusion_contradictions_dedup_v1`); revision logs (`research_feature_revisions`, `research_label_revisions`,
`pit_event_baseline_revisions`, `error_attribution_revisions`, `trading_experience_revisions`,
`governance_revisions`); execution fills that never delete; additive UNIQUE indexes behind
`scripts/migrate_unique_indexes.py --apply`; archive-before-prune for raw payloads; the static one-writer-per-table
map (`src/data_access/table_owners.py`); provenance capture (provider/publisher/channel, link first-seen,
`news_fetch_outcomes`, `price_fetch_outcomes`, `article_ingest_refusals`); failed fetches never recorded as
coverage; partial bars not stored; vintage checks on every overlapping fetch; the SPY benchmark fix; the TD-33
verifier calendar through 2028. New opt-in versions beside v1 (no default switched): `corroboration-v2`,
`denial-markers-v2`, `attribution-v2`, `memory-v2`, `cluster-v1`, `url-normalization-v2`, `taxonomy-v2`,
`resolver-context-v2`, `roles-title-position-v1`, `entity-links-v2`, `source-tiers-v2`, `valuation-v2`,
`research-sources-v1`, `feature-inputs-v2`.

**Partial or deferred.** WP-2: 14 CLOSED, 7 PARTIAL (QB-030 D6 versions OG-4; QB-045/QB-046 state across canonical
identity transitions; QB-120 scheduled run still v1; QB-189 remaining scripts; QB-193 migration not applied;
QB-196 risk tables). WP-3: 18 CLOSED, 5 PARTIAL (QB-026 provider citations; QB-033, QB-037, QB-038, QB-039). QB-254
verified. Owner questions O-M03-1 … O-M03-14 in `OWNER_DECISIONS_TOUCHED.md`.

**Verification.** Hermetic unittest runs of the 219 non-protected modules in disposable copies (no `.git`,
`data/`, `docs/`, `config/`, `deploy/`); final counts and the 29 environmental ids in `REGRESSION_REPORT.md`;
static AST/YAML checks (M02 A–I re-run plus M03 checks) all pass. No protected database, ledger, broker, network,
workflow run or deployment was used; no protected file was opened.

**State.** Base HEAD `f224abc5689ae8b99680c19d16064ca80726d767`; see `COMMIT_RECORD.md` for the local commit (or why
none was made).

---

## 2026-12-01 — Mission M04: models, signals, orchestration and CI (local commit, not deployed)

Mission directory: `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/` (report, closure matrix,
versioning decisions, regression report, static checks, owner decisions, change manifest, commit record). No TD
identifier is created, renumbered or removed. Everything below is implemented and TESTED in disposable copies,
committed locally on `quanonic-local-m01-m03` (never pushed) and **not deployed**.

**WP-4 (models, signals, outcomes).** `evaluation-contract-v2` is the default for NEW training/evaluation runs
(label-availability purge QB-077/088, PIT cutoff mismatch excluded QB-083, answered clusters QB-089, untrainable
families refused QB-091, linear family QB-093, per-row random baseline QB-094, deployed-vs-fold columns QB-101);
NULL = v1, nothing stored is rewritten. Label-version selection (QB-095), PIT model identity `pit-v1` (QB-096),
prediction status columns (QB-111), `signal-identity-v2` (QB-105), signal status log and status-as-of (QB-112),
fail-closed prediction selection (QB-113), attribution readers pinned to one outcome version (QB-121, identity key
change DEFERRED), as-of band as the new opt-in version `memory-v3` (QB-122), code version with dirty marker in every
lineage record and cache key (QB-126/127), challenger origin-window refusal (QB-129), overlap window counting (QB-130), missing bound
refused (QB-131, D20 mirroring DEFERRED), later-state and unclassified fields refused (QB-132), the
`model_evaluations` rebuild refuses inside a transaction (QB-190), the three metadata-reading features cache-keyed
on their context (QB-249; definitions unchanged; stage 7 corrects affected stored values with revisions; owner
question O-M04-9), RSI text (QB-255), read-only duplicate-comparison audit (QB-253; the real-database cause is the owner's run).

**WP-5 (orchestration, CI, documentation).** Stage gating and dependency skips named (QB-001), opt-in stages in the
verdict (QB-002), dashboard commit without `|| true` (QB-003), timeouts and Python before the first call (QB-010;
SHA pinning DEFERRED, needs network, OG-3), permissions (QB-011), requirements (QB-014), failure e-mails (QB-015),
archive only after a successful sync (QB-018), batched populate and fusion lookups (QB-036, QB-057 partial), fusion
fails closed on an unmapped id (QB-058), incremental event studies (QB-078 partial: observations still rebuilt),
monitoring report (QB-097), ledger identity names file and commit (QB-203), true insert counts (QB-240), strict
dashboard JSON (QB-248), archive bounds (QB-256); documentation corrections QB-187, 208, 209, 213, 243, 251, 252 in
`docs/quanonic/M04_DOCUMENTATION_CORRECTIONS.md` and the suite.

**Phase 3–4.** A1: the CI working copy is `$RUNNER_TEMP/marketlens-ci/marketlens_ci.db`; no workflow passes
`--allow-protected-db`. Report-only data-health step. QB-189 remainder adopted. P1 version-comparison report and
manual workflow; P2 append-only `signal_provenance` with `scripts/explain_signal.py --explain`.

**Unchanged (owner decisions):** scheduled attribution v1, Outcome v2 not promoted, no M03 opt-in promoted,
`QUANT_PIT_PATH` not enabled, no re-basing, `fusion_timeline`, canonical identities and recipes, raw pruning
unwired, unique indexes readiness-only, O-M03-2.

### By-reference note (QB-244) — the 2026-11-13 entry and the scheduled default

The 2026-11-13 entry is titled "(local, uncommitted, opt-in)". Read with that entry: only the point-in-time labels
(`pit-study-v1` / `pit-session-v1`, gated by `QUANT_PIT_PATH`) and outcome method `v2` are opt-in. Walk-forward
validation (`train_models.py` default), the price-basis vintage handling (`price_candle_vintages`) and the signal
fixes listed there become the scheduled default as soon as that work is merged and pushed. As of this entry none of
it is deployed.

### By-reference note (QB-245) — TD-29, TD-30, TD-31 after the 12–13 November and M04 work

The latest TD-29/TD-30/TD-31 statements predate the 2026-11-12 and 2026-11-13 local fixes. Read with them:
**TD-29** — the opt-in point-in-time path uses `pit-availability-v1`. M04's training purge (evaluation-contract-v2)
never treats a legacy label as known before its end session's published close, but for New-York-midnight US
stamps the existing +1 day allowance is already later, so that bound does not bind today. The scheduled legacy
studies (stages 5–6) still treat a day bar as known from its stamp: OPEN for the scheduled default. **TD-30** — `pit-session-v1`
defines dN as exactly N sessions (opt-in); the legacy labels are unchanged: OPEN for the scheduled default.
**TD-31** — the two context-reading event features are cache-keyed on their context by M04 (QB-249; definitions
unchanged); their constancy in T7 was not re-measured (T7 is protected): OPEN.

### By-reference note (QB-246) — TD-20's "owner decision" on `fingerprint`

The TD-20 T4 entry offers the owner a decision on when to run with `--identity-scheme fingerprint`. Decision D3
(do not change the canonical identity scheme, fingerprints or recipes) now rules that option out: the switch stays
implemented, gated and unused. Taking it would need a new owner decision superseding D3.

---

## 2026-12-01 — Mission M05: first contact with real data (read-only), shadow rehearsal, release preparation (local commit, not deployed)

Mission directory: `docs/quanonic/missions/M05_real_data_and_release_preparation_2026_12_01/`. No TD identifier is
created, renumbered or removed. Implemented and TESTED in disposable copies, committed locally on
`quanonic-local-m01-m03` (never pushed), **not deployed**.

**Real data (P4).** The published asset `db-latest/marketlens.db` (319,500,288 B, SHA-256
`483b63d79fc8d79f627925e22679f95ad665179772b5ae14768c3f0c14c83c6e`, downloaded 2026-12-01) was diagnosed read-only
by the four vetted reports, after the protected D20 study was excluded in their SQL (`src/safety/protected_content.py`;
`data-health-v2`, `version-comparison-v2`). Findings (counts in `REAL_DATA_DIAGNOSTICS.md`): 1,173 of 1,358 research
observations and event studies and 428 of 592 signals reference a canonical event absent from `canonical_events`
(F-R1, owner question O-M05-1); `events.ingestion_time` NULL on all 226 events (F-R2; filled by the TD-36 code once
deployed); the 5 monitored d5 models have no non-abstention prediction after training (F-R4); unique keys ready (0
duplicates); no opt-in version stored; memory-v3 would reclassify 964 of 25,067 outcomes. **QB-253 cause:** 18
redundant drafts = 10 stage-14 proposal batches in which one recurring-error template proposes the same comparison
once per error type; none was ever run.

**Shadow rehearsal (P5).** `f224abc` vs `50e0517` on two copies of the asset, network-free stages: no unexplained
difference. The M03 history guarantees held on real data (QB-123, QB-045, QB-191, TD-35 Stage 1 timestamps); the
deployed training stage abstains on every prediction where the new code fits a walk-forward model (QB-231…235);
QB-218 (`pit-availability-v1` in the scheduled feature stage) changes the value of 17,574 stored v1 features in place,
prior values kept (owner question O-M05-5); `fusion_timeline.occurred_at`, `memory_patterns` and
`outcome_aggregates` are rebuilt on every run by both codes (O-M05-6; `fusion_timeline` frozen by D5). Self-reported incident I-2: stages 7–9 compute or use `market.return_60d` and were rehearsed before that was
noticed; no value of the predictor was compared or written to the repository. Every scheduled model consumes
that predictor, so model-derived rows are reported as counts only (owner question O-M05-10). The independent
review found two gaps in M05's own exclusion rule (signals via contributions/provenance, per-model cohorts);
both were fixed and the re-run reports and comparison gave identical numbers.

**Closed here.** QB-010 remainder (every `uses:` pinned to a commit SHA resolved with `git ls-remote`; nothing
deferred; triggers/concurrency unchanged, static test); QB-095 remainder (O-M04-10: the trading loop and
`promote_model.py` select only `d5.abnormal_return` / `v1`, fail closed otherwise; no order path changed); P6
`docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` (a plan only).

**Owner decisions recorded as accepted (M05 brief §10):** O-M04-9 — QB-249 stays an in-place correction with
revisions kept; O-M04-11 — stage-11 measurement of earlier signals waits for a successful 5→6→7→9→10 chain. Also
applied: O-M04-1 (pandas Application Control errors stay environmental; not observed in M05), O-M04-2 (duplicate
audit run on the real copy), O-M04-3/4/5/7 unchanged.

---

## 2026-12-02 — Mission M06: release readiness (local commit; branch pushed only if its preconditions held; not merged, not deployed)

Mission directory: `docs/quanonic/missions/M06_release_readiness_2026_12_02/`. No TD identifier is created,
renumbered or removed. Implemented and TESTED in disposable copies; real-data work on a fresh copy of the published
asset (SHA-256 `483b63d79fc8d79f627925e22679f95ad665179772b5ae14768c3f0c14c83c6e`, unchanged since M05); every copy
deleted afterwards.

**Code (owner decisions O-M05-10c, -11b, -4a, -1b).** (A) `feature-policy-v2`: new models never use
`market.return_60d` (excluded in the SQL of both training dataset builders, as an explicit flag only
`train_models.py` sets, so the frozen research scripts keep their recipes); legacy models carrying it are refused by
`predict.py` and never deployable in the loop (in an experimental trading-loop session the unchanged eligibility gate
still admits their signals as EXPERIMENTAL: DEFERRED, O-M06-12; model identity unchanged, D3, O-M06-13). (B) `protected-content-exclusion-v2` (anchor-v2 labels,
experiments whose definition JSON names protected content, optional `exclude_derived`); the four M04/M05 reports use
it (`data-health-v3`, `version-comparison-v3`, `model-monitoring-v2`, `duplicate-comparisons-v2`). (C) Proposal-time
de-duplication by comparison fingerprint with an append-only `experiment_proposal_log`. (D)
`scripts/diagnose_missing_canonical_refs.py` (read-only).

**Real data (read-only).** D: of the 1,173 missing canonical ids referenced by observations and event studies, 1,153
are canonical-scheme ids a `fusion_decisions` row still names (by the code reading, ids pruned by fusion re-runs —
REPORTED, `fuse_events.py` `canonical_id_for`), 20 canonical-scheme ids have no trace; signals 418 + 10; no legacy id, no alias/identity entry.
Rule v2 changed no count of any report on the published database. H: with the archives committed on this branch the
new stage 2 still deletes the same 93 events (sources published 2026-09-03 → 2026-10-02; this branch's archives end
at `articles_2026-09`, whose blob differs from `main`'s) — CI's archives on `main` were not checked (owner question
O-M06-1). History preservation holds as in M05. I: both unique indexes created on a real copy, idempotent.

**Release preconditions.** Without the ledger every database workflow fails closed (`ledger_missing`): the bootstrap
(the project's own tooling) is rehearsed end to end on disposable repositories (32/32) and placed in the owner
checklist of `docs/quanonic/RELEASE_AND_ROLLBACK_PLAN.md` (pause → merge → protect the ledger branch → bootstrap →
verify → indexes → watched first run → re-enable). An independent review's findings were fixed or recorded
(`CHECKPOINT.md`). Open: O-M06-1…13 (`OWNER_DECISIONS_TOUCHED.md`). Nothing here is evidence of predictive or
trading value.

**Owner decision recorded as accepted (M06 brief §10):** O-M05-5 — QB-218's in-place correction is accepted, with
the revisions kept; O-M05-6 — the rebuilt snapshots are kept (no change).

## 2026-12-02 — Mission M07: pre-merge finalisation (`main` integrated, loop gap closed, model identity fp2; local commits, branch push only; not merged, not deployed)

**Integration of `main`.** One read-only `git fetch origin main` (`origin/main` = `cc5bbcf`). Since the merge base
`f224abc`, `main` made 100 commits (99 by its workflow bot, 1 owner PR merge) whose net effect is `docs/index.html`
and four `data/archives/` files (incl. the new `articles_2026-10`); no code, workflow, documentation or protected
path. Merged locally as commit `03ccc38` with 0 conflicts, `main`'s versions of its five paths, everything else this
branch's. Triggers, schedules and concurrency of the 26 shared workflows equal `main`'s (one retired workflow's
dispatch-input text differs: owner question O-M07-1). Regression on the merged tree: 230 modules, 6,261 tests, only
environmental failures. Observed production cadence (from the bot commits): `daily.yml` runs land about 5–15 h after
their crons and some leave no commit — the cause of the owner's "run times differ" observation (cause NOT VERIFIED).

**Real data.** The published asset changed since M06 (`3536544d…`, 2026-12-02 11:40:59 GMT): only the article tables
moved (canonical 67,967 → 68,139, legacy 10,730 → 10,694); missing references and model monitoring identical to
M06. **O-M06-1 answered (H2, merged code, `main`'s 36 archives): the first stage-2 run deletes 0 events** (95 kept:
source archived); without archives it deletes 95 (sources 2026-09-03 → 2026-10-02). History preservation holds both
ways. All database copies and archives deleted.

**Code (implemented locally, TESTED on synthetic data, not deployed).** 4A (O-M06-12): the trading-loop eligibility
gate refuses a signal whose model's stored feature list contains a protected predictor in every session type, before
the experimental test, with the counted code `model_protected_predictor`; no other gate condition and no order,
sizing or broker code changed. 4B (O-M06-13, **D3 superseded for model identities only**): models trained under
`feature-policy-v2` get the identity suffix `-fp2` (`ridge_abnormal_return:v1-fp2`, feature-set version `v1-fp2`);
stored models are never renamed; selection, promotion, monitoring and the version-comparison report (new additive
`model_identity` section) keep the two apart. Final regression: 232 modules, 6,295 tests, 2 skips, only
environmental failures; one class-(b) test update. An independent review's findings were fixed (incl. the refusal now covers every model contribution and fails closed)
or recorded.

**Owner decisions recorded:** O-M06-2 (bootstrap variant A), O-M06-3 (the ledger never republishes an old digest),
O-M06-4 (unique indexes later; release step 10 deferred by owner), O-M06-5 (dangling references kept), O-M06-6
(protected set = `market.return_60d`), O-M06-7 (merged drafts keep the first family), O-M06-8 (stage 9 exits 1 with
only legacy models), O-M06-10 (strict v2 JSON parsing), O-M06-11 (user-path occurrences acknowledged). New owner
questions O-M07-1…4 (`missions/M07_pre_merge_finalisation_2026_12_02/OWNER_DECISIONS_TOUCHED.md`). One search slip
recorded (I-1: one `grep -r` without the file exclusions; no excluded content printed). Nothing here is evidence of
predictive or trading value.

## 2026-12-03 — Mission M07b: CI parity for the open pull request (local commit, branch push only; not merged, not deployed)

The first pull-request run of `tests.yml` on GitHub (`main` ← `quanonic-local-m01-m03` at `0c120cd`) failed:
7,048 tests, `FAILED (failures=1, errors=5, skipped=203)`. **Cause (recorded as a process finding):** the local
regression of M01–M07 was not CI-identical — it used the development `.venv`, which had PyYAML although
`requirements.txt` never listed it (5 errors: `ModuleNotFoundError: No module named 'yaml'` in four `tests/scripts`
modules, a fifth importing one of them; 15 more tests silently skipped on CI for the same reason), and it excluded the
20 protected-touching modules, one of which ran `signal_horizon_status.py --scenario` without `--db` (exit 2 since
M02).

**Fixed (implemented locally, TESTED):** `requirements.txt` pins `PyYAML==6.0.3`; `signal_horizon_status.py` accepts a
missing `--db` only with `--scenario` (fixtures only; proven to open no database, statically and with
`sqlite3.connect` patched to fail), every other mode still exits 2 and a protected `--db` is still refused; new guard
`tests/safety/test_m07b_requirements_cover_imports.py` (fails on the old `requirements.txt`, proven). A CI-parity run
(fresh Python 3.12 venv from `requirements.txt`, data-free copy with a disposable git repository, the exact
`tests.yml` command) left no failure that would also fail on GitHub; the CI-parity run is now a required step before
any push to a pull request (`docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` §14). Open: whether to pin `numpy`
explicitly (today provided by `pandas`; owner question O-M07b-1). Nothing here is evidence of predictive or trading
value.

## 2026-12-05 — Mission M08 Part A: post-launch hardening (one local commit on `quanonic-m08-hardening`; not pushed, not merged, not deployed)

Branch `quanonic-m08-hardening` from `origin/main` `a7a5cc7`. Part A is engineering only and stops at owner gate G1
(the `pipeline.yml` run of 2026-12-06, reviewed by the owner and the architect). Records:
`docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/` (`PART_A_REPORT.md`, `CHANGE_MANIFEST.md`,
`OWNER_QUESTIONS.md` O-M08-1…11, `CHECKPOINT.md`).

**Owner decisions recorded (M08 brief):** D-M08-1…6 and D-M08-8…12 APPROVED; **D-M08-7 REJECTED** — no second alert
channel was built (a test checks it); D-M08-13: the community Code Review plugin is not used. **O-M07b-1: pin
`numpy` explicitly — APPROVED in the M08 brief; this supersedes the owner's 2026-12-03 answer "keep it transitive"**
(given in chat after M07b, never written into the repository). `requirements.txt` now pins `numpy==2.5.5`, the version
a fresh install and the GitHub runner resolved (the latter REPORTED from the owner's saved CI log; `gh` unavailable).

**Findings (new):**

1. **HIGH — protected D20 content on the public dashboard (O-M08-1).** The A9.3 audit (counts and locations only) of
   the published `docs/index.html` at `a7a5cc7` found 4 NEVER-class hits in three classes: protected experiment rows,
   a protected-window impact row, the protected predictor's coverage row. They were first published 2026-08-31 and
   2026-09-20 (git metadata). Cause: protection rule v2 was applied in the M04–M06 report scripts, never in the
   dashboard generator. A second pass (A9.4.1) found 14 more collectors reading rule-constrained tables without the
   rule (signals, outcomes, attribution, memory, research lab, challengers, execution, paper, trading loop and
   others). Rows merely *linked* to the protected study carry no marker, so their presence on the live page is NOT
   VERIFIED. Fixed in the generator (TESTED on synthetic data, not deployed); the live page and git history are owner
   decisions (no published file was edited, no history rewritten).
2. **MEDIUM — no "denylist harness" module exists (O-M08-10).** M05/M06 enforced it through the path guard, `mode=ro`
   and rule v2 per query. M08 composes these into `src/safety/denylist_reader.py` (plus an SQLite authorizer); whether
   it counts as the harness required by the brief for Part B is an owner decision. Until then Part B does not open
   `_m08_realdata`.
3. **MEDIUM — Security Guidance plugin (O-M08-2):** its commit/push/Stop reviewers could read protected files and send
   them to the API if a credential or gateway CLI appears; inactive today (VERIFIED from its log and code).
4. **MEDIUM — the two M04 report steps append their full Markdown to the public run summary (O-M08-6)**, including
   sample identifiers and a runner path; not changed (workflow scope of the brief).
5. **LOW — per-run counts exist only in step logs (O-M08-5); the publish step overwrites the parent pointer in its
   state file**, so the A8 summary shows them as `n/a` with the reason.
6. **LOW — page weight:** `docs/index.html` 800,412 bytes (gzip 134,071); the ≤350 KB target needs separate data
   files, which `pipeline.yml` / `rebuild_dashboard.yml` would not commit (they add only `docs/index.html`): O-M08-8.
   Compact JSON applied (−6.5 % of the data).
7. **LOW — pooled aggregates** (e.g. the overall 5-day outcome aggregate) follow rule v2 unchanged and may pool rows of
   protected-model signals (O-M08-9).
8. **LOW — the owner view and the §52 leakage guards (O-M08-11).** The first A10 full run failed the outcome,
   attribution and memory leakage guards: the new owner view named those tables in its row counts. The guards were
   not changed; the owner view no longer counts those tables. Allowing it past the guards is an owner decision.
9. **Pre-existing, unchanged:** actionlint `pipeline.yml:75:19 string should not be empty` (workflow edits outside
   §2.6 not allowed); `run_daily.py` parses `SMTP_PORT` with `int()` outside `_safe_stage`, so a malformed port
   secret stops the daily run before the stage loop (runbook note); blocker **B-1: `gh` is not installed** — the
   numpy version of the last green `tests.yml` run and the post-merge checks need it.

**Implemented locally (TESTED unless noted; nothing deployed):** A2 Pages build-risk guard; A3 `elig-v2` (trading-loop
gate version recorded per decision; `elig-v1` kept for provenance) and `version-comparison-v4` (O-M07-3/4); A4 numpy
pin and `DEPENDENCY_AUDIT.md`; A5 unique-index `--check` and guarded all-or-nothing `--apply`/`--rollback`
(`RUNBOOK_UNIQUE_INDEXES.md`; not run on real data); A6 every `uses:` moved to the Node-24 releases (56 lines; no
trigger, schedule, concurrency or permission change; proof only on GitHub after the merge, `POST_MERGE_WATCH.md`);
A7 TLS-correct, redacted e-mail alerts, `alert-selftest.yml` (manual) and `RUNBOOK_ALERTS_GMAIL.md`; A8 a public-safe
run health summary step in `daily.yml` and `pipeline.yml` (report-only, never fails the run); A9 the exposure
manifest, scanner, sanitiser (including JSON-encoded strings), rule-v2 predicate in every constrained collector query
with a structural guard, verdict labels, staleness indicator, compatibility with both data formats, and the local
owner view (`scripts/build_owner_dashboard.py`, synthetic fixtures only; real build is B6).

**Tests:** CI-parity run (fresh Python 3.12 venv from `requirements.txt`, data-free copy, the `tests.yml` command):
7,162 tests, `FAILED (failures=1, skipped=155)`; the one failure is the pre-existing Windows capture-lock environment failure
`tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused` (it passes on GitHub's Linux runner, REPORTED in M07b);
registry-collision check exit 0. Against the A0 baseline (7,013 tests; `FAILED (failures=1, skipped=155)`): +149 tests, all in the 10 new `tests/safety/test_m08_*` modules; no existing module changed its count; the
skipped set (155) and the failing test are identical.
The first A10 full run also failed the three §52 leakage guards on the new owner view (finding 8);
they were fixed without changing the guards, and the full run was repeated. Nothing here is evidence of predictive or trading value.

## 2026-12-06 — Mission M08 Part B: owner decisions P1–P21 applied in local code (not committed, not pushed, not merged, not deployed)

Owner addendum after gate G1 (run 47634219165). Records: `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/`
(`CHECKPOINT.md`, `OWNER_QUESTIONS.md` Part B table and O-M08-12 to O-M08-14, `evidence/`). Nothing below is evidence
of predictive or trading value.

**Findings:**

1. **HIGH — the protected D20 study is treated as potentially seen since 2026-08-31 (P4).** The public page carried
   protected rows from that date: 2 experiment rows, 1 event-impact row at a protected window, and 1 coverage row of
   the protected predictor. No confirmatory claim may rest on the study, and a future confirmatory test needs a new
   sealed holdout (M10). The protections stay and history is not rewritten (P3).
   Record: `docs/quanonic/methodology/D20_BLINDNESS_STATUS.md`. VERIFIED (counts and git metadata only).
2. **HIGH, closed in local code — `denylist-reader-v1` missed identifier-form protected column names.** Examples:
   `…_60d`, `market_return_60d`. The §2.1.3 acceptance test found the gap on the real copy, which holds **0** such
   columns, so nothing protected was read. The diagnostics stopped as required. `denylist-reader-v2` only adds
   denials: excluded windows as name tokens and the predictor's identifier spellings. It passes every applicable
   check (TESTED). Whether the diagnostics may resume is owner question **O-M08-12**. Until then the B2–B4 database
   counts, the P20 coverage counts, B6 and B8 have not run. Record: `evidence/HARNESS_ACCEPTANCE.md`.
3. **MEDIUM — the protected predictor's coverage line is in the public stage 7 logs of past `pipeline.yml` runs.** It
   is one percentage line per run, not a value (seen in run 47634219165 and earlier). **P21:** stage scripts now run
   under `src/safety/stage_output.py` (`stage-output-filter-v1`). It replaces protected lines in printed
   output only. Stored data, computations and exit codes are unchanged; the test proves byte-identical databases.
   Past logs are not touched (GitHub retention; no history action, P3). TESTED.
4. **MEDIUM — `scripts/evaluate_signals.py` scores signals on the protected d20 label** (`HORIZONS`). It stores and
   prints those evaluations. The workflow is manual dispatch only; the last run was 2026-09-04. The public
   `docs/signals.html` now shows aggregates only:
   - no per-signal table (P6);
   - no evaluation at a protected window;
   - printed output filtered (P21).

   Scoring is unchanged. Owner question **O-M08-14**; recommendation: a new evaluation version in M09; do not
   dispatch the workflow until then. TESTED (display); VERIFIED (code reading).
5. **MEDIUM — TD-25 (Polygon `SPY` 403): probable root cause found.** Display-only "now" anchors made the benchmark
   ask for current-day minute bars. The plan does not serve the current day before it ends (REPORTED, vendor
   documentation). **P20:** `SPY` minute requests now follow event anchors only.

   The stage 4 line "of which skipped (not covered by Polygon)" was not a subset of the line above it. It now reads
   as a separate count.

   TESTED (synthetic; no API call). The effect on a real run and the database coverage are NOT VERIFIED.
   Owner question **O-M08-13**. Record: `evidence/POLYGON_DIAGNOSIS.md`.
6. **LOW — B2 (signals):** run 47634219165 created 3 signals and skipped 629 as duplicates. From the code
   (`src/signals/engine.py`), a duplicate is the same strategy, versions, instrument and information state. It is
   counted and not written, so regeneration over unchanged information is idempotent by design. VERIFIED (code and
   log). Whether any of the 3 links to a protected model needs the database: NOT VERIFIED (O-M08-12).
7. **LOW — B3 (feature revisions):** stage 7 recorded 32,665 revisions on the first new-code run and 237 on run
   47634219165; stage 6 recorded about 190 on both.

   A revision is written when the digest of `value_json, as_of, source, feature_version, calculation` changes
   (`src/research/revisions.py`). The first run's count fits a one-time change of a digested column for almost every
   row. Which column, and whether about 200 per run is legitimate steady state or churn, needs the database.
   NOT VERIFIED (O-M08-12).
8. **LOW — a stale comment in `pipeline.yml`.** The comment above the data-health step (around line 400) still says
   the report's JSON and Markdown go to the run summary. P12 removed the Markdown append. The comment was not changed:
   P12 allowed only the two-line deletion. Fix it in the next workflow change.

**Implemented locally (TESTED unless noted; nothing deployed):**

- **P6, P8, P9, P10, P11:** the public payload is `public_projection(build_full_payload())` (`public-view-v1`):
  - the OWNER-ONLY sections and fields are absent and listed in `meta.public_view.unpublished`;
  - person names become roles;
  - a visible not-advice notice is shown;
  - the frontend renders the pre-M08, `terminal-data-v2` and `public-view-v1` formats, with "not published" notes
    and the trading views intercepted.

  The owner view shows the moved sections (section 7), behind the reader.
- **P7:** the owner view is on the three §52 guards' read-only lists under a structural criterion
  (`tests/_owner_view_criterion.py`). Planted violating scripts and a reader-bypass mutation fail all three guards.
- **P12:** the two `cat … >> $GITHUB_STEP_SUMMARY` lines are deleted.
- **P18:** the roadmap is filled.
- **P19:** the ledger-push failure mode is documented (`POST_MERGE_WATCH.md` §5).
- **P20, P21:** as above.
- Manifest: `docs/quanonic/dashboard/EXPOSURE_MANIFEST.md`, Part B section.

## 2026-12-06 (second entry today) — Mission M08 Part B: database diagnostics after owner decision O-M08-12 (a)

Through `denylist-reader-v2` on the read-only copy (`evidence/DIAGNOSTICS_B2_B4_P20_B6_B8.md`). Counts only; the
copy's SHA-256 was unchanged and 0 operations were denied. No stage was run. This entry adds to the Part B entry
above.

1. **MEDIUM — stages 6 and 7 flip the `source` of one `event.*` feature on every run (B3).** About 189
   observations are affected. Stage 7 restores what stage 6 changed, and the next stage 6 changes it again: 189 of
   189 rows, by digest. Values are unchanged, and about 380 append-only revision rows are added per run. So the
   "about 200 revisions per run" in stages 6 and 7 are mostly churn. The rest is 45 price-derived value changes,
   which fit new candles (NOT VERIFIED row by row). The first new-code run's 32,665 revisions include 18,646 that
   changed only the calculation text, a one-time re-stamp. Not fixed: stage changes are limited to P20 and P21.
   Owner question **O-M08-15**. VERIFIED.
2. **TD-25 root cause confirmed (P20).** The only forbidden `SPY` minute fetch covers the run's start time ± the
   margin, on the current day. No US trading day lacks `SPY` minute bars: the 9 gaps are weekends and Labor Day.
   After the P20 fix the 403 is expected to stop; confirm on the first full run. VERIFIED (database); the effect of
   the fix is NOT VERIFIED.
3. **B2 closed.** Duplicates are idempotent regeneration by design. The first new-code run created 0 because its
   629 candidates were 628 duplicates and 1 abstention (suppressed). 0 of the run day's signals are excluded by
   rule v2. VERIFIED.
4. **B4 closed.** Stage 3 of run 47634219165 deleted 0 reports: the manifest shows 133 produced, 100 retained and 0
   deleted, and `events` holds 233. VERIFIED.
5. **LOW — the denylist reader denies `PRAGMA page_count`,** so the generator cannot show the database size when run
   behind the reader. This is expected; for the B8 local build the helper treated the size as unavailable, with no
   reader change. **P13:** the public page built locally from the real copy is 423,313 bytes (was 800,412), with 0
   NEVER hits and no OWNER-ONLY field. The 350 KB target is not met; the data-file split stays deferred. TESTED.

## 2026-12-06 (third entry today) — Mission M08 Part B: independent review B9 of commit B

One fresh read-only reviewer (no tests, no scripts, no protected path) read `60f1009..f6b689b`. The four addendum
checks **PASS**:

- P12 is the only workflow change;
- P7 leaves every other script's guard as it was;
- P21 changes printed output only;
- there is no vendor, key or plan change.

The findings were verified in the code and fixed in the working tree, after commit B. They are **not committed**:
commit C needs the owner's instruction. Each fix has a test, and undoing the fix makes that test fail (mutation
check, data-free copy).

1. **MEDIUM — F1: the daily summary named the companies whose rating changed.**
   - Cause: `run_daily.py` puts `DailySummaryGenerator` text into `meta.daily_summary`. The text includes "Upgraded
     since last check: …" and "Downgraded since last check: …". These are per-company rating changes, which P8 makes
     owner-only. `public-view-v1` kept `meta` whole.
   - Fix: `public_daily_summary` (`src/dashboard.py`) removes those sentences and keeps the counts and the sector
     sentence. The removal is listed as `meta.daily_summary[rating changes]`. If any trace of a rating change
     survives, or the value is not text, the whole summary is withheld (fail closed).
   - Only `daily.yml` (`run_daily.py`) passes a summary; stage 16 does not. The live page until the merge may carry
     these names (P2 cleans it).
   - TESTED (FIXTURE).
2. **LOW — F6: `docs/signals.html` applied no protection rule v2 to its counts.** All three queries now carry rule
   v2's predicate, as the main page does. The withheld note now counts every excluded evaluation. TESTED (FIXTURE).
3. **LOW — F4, F5: gaps in the P21 output filter.**
   - F4: the traceback of an uncaught exception, and the text of `SystemExit("text")`, were printed after the filter
     was removed. Fix: a filtered `sys.excepthook` and a filtered message exit.
   - F5: a write error deferred by line buffering was swallowed. Fix: it is raised again when nothing else is failing.
   - Exit codes are unchanged (0, 1, 3 and None tested in a subprocess). TESTED.
4. **LOW — F3: the P7 criterion was text-only.** Spacing, aliases, keyword unpacking, quoted or qualified table names
   and dynamic imports could dodge it. It now also checks the parsed source:
   - an import allowlist (the standard library plus six repository modules);
   - no opener or code-loader call by any spelling;
   - no `apply` keyword or "apply" dict key;
   - a by-path load only of `run_health_summary.py`;
   - a source that does not parse fails.

   The reviewer's 12 bypasses are planted and fail all three guards. The real script meets the criterion. TESTED.
5. **LOW — F2: the owner view's collectors skipped `DenylistReader.rows`'s protected-table pre-check.** They now get
   `_PreCheckedConnection`, the same pre-check in front of the reader's connection.
   - On this machine's SQLite (3.49.1) the authorizer already refuses a `COUNT(*)` of a protected table, so the
     pre-check is a second layer for other SQLite versions. VERIFIED (synthetic database).
   - The owner view rebuilt from the real copy is unchanged: exit 0, 144,503 bytes, 0 withheld, 0 denied reads, copy
     SHA-256 unchanged. TESTED (real copy, read-only).
6. **LOW — F8: one collector's non-database error aborted the whole owner view.** Now any collector failure withholds
   only its section, and the notes tell a stopped read from a failed query. An empty section shows "not available in
   this database" instead of a bare heading. TESTED (FIXTURE).
7. **LOW — F7, F9 (public page).**
   - F7: the "awaiting a person" cell showed 0 when the review queue is unpublished. It now shows a dash marked as not
     published.
   - F9: two empty-table rows spanned 10 columns on 9-column tables. Fixed.

   TESTED (static).
8. **INFO, recorded, not changed:**
   - **F10:** remaining weak spots in the tests: a 400-character window check, a substring helper, and a source-text
     check of the filter.
   - **F11:** scripts in the workflows that P21 does not wrap: `run_health_summary.py`, `db_publication.py`,
     `notify_workflow_failure.py` (`pipeline.yml`) and `run_daily.py` (`daily.yml`). The report files that are
     uploaded as artifacts are not filtered either. Whether any of them carries a protected identifier is NOT
     VERIFIED. This is a candidate for M09; P21 covered the stages only.
   - **F12:** `render_page` does not itself refuse an unprojected payload. Only `generate_report`, through
     `build_payload`, projects. Every path that writes `docs/index.html` goes through `generate_report` (VERIFIED by
     the reviewer). A fail-closed check in `render_page` would need the fixture tests changed. Deferred to M09.

## 2026-12-06 (fourth entry today) — M08 post-merge check: the live `docs/signals.html` was still the pre-M08 page (replacement in the working tree; not committed, not pushed, not deployed)

PR 5 was merged (`fb5a081`) and *Rebuild Dashboard (All Phases)* pushed `f205f06`. A read-only check then ran
`scripts/public_exposure_audit.py` on copies of the two public pages from `origin/main`, outside the repository:

- **`docs/index.html`:** 0 NEVER-class hits; 1 INFO hit, the protection rule's version name in
  `meta.protection.rule`. All 23 owner-only paths (P6 7, P8 3, P10 10, P11 3) are absent and listed as unpublished.
  The "not investment advice" notice is visible. 423,557 bytes: the 350 KB target is still not met (P13). TESTED.
- **P9 not exercised:** the four lists that can hold a person's name are empty or absent on this page. NOT VERIFIED
  on live data.
- **Daily summary not on this page:** the B9 F1 filter was not exercised. Check the first page `daily.yml` writes.
- **Finding: `docs/signals.html` was still the page written on 2026-09-04 (`32971a2`).** It carried the per-signal
  table (5 rows: instrument, direction, status, strength, confidence, expected return and more), which P6 makes
  owner-only, and it lacked the M08 notice. It had 0 NEVER-class hits. TESTED.
  - Cause: the M08 change to `scripts/evaluate_signals.py` takes effect only when `evaluate_signals.yml` runs. That
    workflow is manual-dispatch only, and O-M08-14 recommends not dispatching it while it scores on the d20 label.
  - The post-merge rebuild writes `docs/index.html` only.
  - Whether the old page's cohort figures meet protection rule v2 is NOT VERIFIED: the page predates rule v2 there.

**Owner decision (b), 2026-12-06:** replace the live page with a static one that has no per-signal table and runs no
scoring.

- The replacement keeps the page's title and look, shows the notice, says the page is withdrawn, and shows no
  figures.
- The old cohort and suppression tables are dropped too: they came from the same scoring that O-M08-14 questions
  (fail closed).
- Audit: 0 NEVER-class hits, no table, no external request, 1,968 bytes. TESTED.
- Not committed, not pushed, not deployed.

**Open:** a later `evaluate_signals.yml` run would overwrite this page with the M08 version (aggregates only, rule
v2), which still scores on the d20 label until O-M08-14 is settled.

## 2026-12-06 (fifth entry today) — M08 post-merge: `main` fails one test since the rebuild; the test now knows the public view (second commit on PR 6; not merged, not deployed)

PR 6's `Tests` run 47687784557 failed: 7,380 tests, 1 failure, 187 skipped. The failing test is
`tests.safety.test_m08_dashboard_exposure.TestBothDataFormatsRender.test_the_published_page_if_present_has_a_known_format`.

- **Cause:** the test reads the committed `docs/index.html`. For a page in the current format it required every
  top-level section of the full-format fixture. The rebuilt page on `main` (`f205f06`) is the public projection
  (`public-view-v1`), which leaves out the 14 owner-only sections by design. Part A wrote the test; Part B changed the
  public format and did not update it. The failure reproduces on a data-free copy of `main` alone. TESTED.
- **Why no earlier run saw it:**
  - Every run before PR 6 had the pre-rebuild page: the local runs, PR 5's CI, and `main`'s run for the merge
    `fb5a081` (success).
  - `f205f06` was pushed by the workflow, and no `Tests` run exists for it: a commit pushed by a workflow does not
    start other workflows.
  - For `8dff2c3` no unit tests ran before the push, only the exposure audit, a structural check, the pre-push scan
    and a trial merge. A run on the branch alone would have passed, because the branch was behind `main`.
- **Fix (owner approval):** a current-format page must now carry the `public-view-v1` marker and none of the
  owner-only sections, and it must have every section of the projected fixture.
  - Dropped requirement: the 14 owner-only sections are no longer required; they must be absent instead.
  - Unchanged: the pre-M08 branch and the render check.
  - Stricter: an unprojected full page, which the old test accepted, now fails.
  - Mutation checks: 4 good pages pass and 4 bad pages fail. TESTED.
- **Open, candidate for M09:** commits pushed by workflows (`daily.yml`, `pipeline.yml`, the rebuild) never run
  `Tests`, so the published-page test only runs when a person pushes or opens a pull request.


## 2026-12-08 — M09 Part A: research store, encrypted publication, M08 carry-overs (local commit only; not pushed, not deployed)

Mission records: `docs/quanonic/missions/M09_data_expansion_2026_12_08/` (`CHANGE_MANIFEST.md`, `OWNER_QUESTIONS.md`,
`LEGACY_HEALTH.md`, `PART_A_REPORT.md`). Nothing below is deployed.

- **Blocks the merge (O-M09-2).** In the workflows, the database download step runs before `pip install`. Under
  `db-publication-v2` the download decrypts with `cryptography`, which is installed only by the later step. §2.6 allows
  no step reordering in M09. Recommendation: move the install step before the download.
- **Workflow comments (O-M09-7).** The publish steps' comments still say the asset is `.db`. From the first v2 publish
  it is `.db.enc`. Not edited (§2.6).
- **A9.2 (O-M08-15, D12 (a)), `feature-source-owner-v1`.** Stage 7 owns `event.independent_source_count`. Stage 7 was
  chosen because its value is the one stored after a run today, so the stored state does not change. Existing
  revision rows stay. TESTED.
- **A9.1 (O-M08-14), `signal-eval-v2`.** It is the default and writes new v2 tables; the v1 rows are untouched. The
  dashboard still reads v1 `signal_evaluations` (O-M09-8). TESTED.
- **A9.5 (O-M08-6 (c), F11).** The two uploaded report files are counts only (`public-report-v1`). The 18 workflow
  scripts that were not wrapped now print through `stage-output-filter-v1`. Open: the version-comparison report is
  still appended to the public run summary and can hold up to 300 characters of database error text for a failed
  section (O-M09-10). NOT VERIFIED whether a real run ever produced one.
- **A9.6 (F12).** `render_page` refuses an unprojected payload. TESTED.
- **A9.7.** `daily.yml`'s `reduce_database_size` step is an explicit skip (no row changes). `archive_articles.yml`
  (dispatch only) still calls the script without an archive directory (O-M09-9).
- **A9.8.** 7 local user paths in 5 M03–M05 records were replaced with `<user>`. None of those records is marked
  append-only, so no append-only record still holds one. The M02–M07 `*_hashes.txt` lists are historical snapshots:
  their digests of those 5 files no longer match the current files. This is expected and is not an integrity failure.
- **A10 (D13, report only; `LEGACY_HEALTH.md`).** Evidence: the 10 most recent `daily.yml` runs (read-only logs).
  - Yahoo Finance and CoinDesk fail as XML in 10 / 10 runs.
  - The backtest queries yfinance with the stored ticker (no `-USD`, no BVB handling).
  - The old backtest checked 0 of 1,437 due rows and still marked every one checked with no outcome, so those rows
    are never retried (code reading).
  - The legacy alert e-mail is rejected with SMTP 535 in 7 / 10 runs.
  - `FINNHUB_API_KEY` and `ALPHA_VANTAGE_API_KEY` are not set.
  - Owner decisions L1–L6 are listed, not taken.
- **Pre-existing, seen while testing:** on a Windows console with code page 1252, `src/check_registry_collisions.py`
  raises `UnicodeEncodeError` when its output is redirected (registry names with Romanian letters). UTF-8 output and
  the Linux CI are unaffected. The output is byte-identical before and after the A9.5 wrap. TESTED.
- **Still open from M08:** commits pushed by workflows never start `Tests`.


## 2026-12-09 — M09 Part B: live sample, owner decisions of gate G1, workflow reorder (local work; not pushed, not deployed)

Mission records: `docs/quanonic/missions/M09_data_expansion_2026_12_08/` (`CHANGE_MANIFEST.md` C-32..C-45,
`OWNER_QUESTIONS.md` Part B, `evidence/B1_LIVE_SAMPLE.md`, `evidence/B2_VERDICTS.md`, `evidence/A1_SIZING.md`).
Nothing below is deployed.

- **Closed by owner decisions at G1:**
  - O-M09-2: the install step now precedes the download in all 24 jobs; a static test proves it.
  - O-M09-7: workflow comments describe `.db.enc`, except the one inside `daily.yml`'s frozen concurrency block.
  - O-M09-9: the explicit skip in `archive_articles.yml`.
  - O-M09-10: the version-comparison report is counts only by default.

  All TESTED. The Part A entry's first two items and the O-M09-10 note are resolved by these changes.
- **Survivorship in `universe-v1` (`static-reference`, O-M09-13).** The vendor asset master misses most delisted
  names: 8 of the sample's 10. 10,503 of 10,925 inactive common stocks carry today's `OTC` label and are excluded as
  `exchange-not-allowed`. The universe is survivorship-biased until a point-in-time listing history exists. Every
  research result that uses it must say so.
- **Reused tickers (O-M09-15).** Bars requested by symbol with the default `asof` splice two companies (`S`: Sprint
  and SentinelOne; `SHLD`: Sears and an ETF). Those series are in the sample store. `universe-v1` excludes the
  symbols, but any other reader must not use them.
- **News history (O-M09-14).** The source returns no headline before 2026-04-29, so D7 (headlines from 2016) is not
  achievable from it.
- **Corporate actions (O-M09-16).** `ACTION_TYPES` requests no spin-offs and no mergers. The PCLN → BKNG rename is
  absent from the vendor's data.
- **Universe storage (O-M09-17).** Every evaluated security is stored per session: 33,603 rows. A daily build
  2016–2026 is about 93 million rows and 20 GB.
- **Quality metric not yet meaningful.** SEC acceptance → first Benzinga headline (`sec-benzinga-match-v1`) is
  dominated by earnings previews: median −514 min, 83% of matches before the acceptance. It needs a results filter
  before use.
- **Unexplained gap.** RAD has no bar on 75 sessions from 2019-01-02 (counted as missing, never imputed). Cause NOT
  VERIFIED.
- **Fixed in Part B (TESTED):**
  - SEC symbology rows made every SEC-listed symbol ambiguous;
  - zero-volume carry-forward bars counted as trades;
  - active `uncertain` names had no CIK link;
  - a full bars run skipped `uncertain` types;
  - news month windows lost their last day.
- **Sizing (B3).** `research-sizing-v2` with measured rates. The full backfill is about 28 h (SEC A2.1 at least
  26.5 h at 8/s; per-request latency NOT VERIFIED) and about 6.6 GB without the universe.
- **O-M09-5 measured.** Submissions needed 4.85× fewer requests than A2.1 on the sample (threshold 5×), so A2.1 stays.
  Both paths agree on 249 of 249 filings. Full-history trade-off: O-M09-12.
- **Pre-existing, seen while measuring.** Two Alpaca documentation pages disagree on whether historical SIP data needs
  a subscription. On the account used, SIP daily bars from 2016 were returned.

## 2026-12-09 (second entry today) — M09 B5: independent review, fixes and record corrections (local work; not pushed, not deployed)

Mission records: `docs/quanonic/missions/M09_data_expansion_2026_12_08/` (`evidence/B5_VERIFICATION.md`,
`CHANGE_MANIFEST.md` C-46..C-52, `OWNER_QUESTIONS.md` O-M09-15 and O-M09-18). The entry above stays as written; this
entry corrects it where the review found it wrong.

- **Review.** A fresh read-only reviewer checked `origin/main`..HEAD (`dd62954`..`e319523`): APPROVE WITH FINDINGS,
  nothing blocking. No guard weakened; the workflow diff is exactly §2.6 items 1–6; publish cannot upload plaintext;
  the store cannot be published or committed; production ingests no M09 data; no secret, e-mail or user path.
- **Corrections to the Part B records:**
  - D6 bar coverage is **99.20% over 10 delisted names**. The earlier 99.82% covered 9 and left RAD out without a
    reason. The verdict (EODHD not recommended for bars) is unchanged.
  - **Reused tickers.** The entry above says `universe-v1` excludes the spliced symbols. That holds for `S` and `SHLD`
    only. `ambiguous-symbol` needs two vendor holders; the vendor intervals carry no dates and the asset master lacks
    most delisted companies. When one current security holds a reused ticker, the earlier company's bars are
    attributed to it, and it can be a member before it existed. Not guarded in `universe-v1`; O-M09-15 now covers the
    universe.
  - The `sec-current-ticker-v1` CIK link was listed under the O-M09-1 OWNER DECISION label, but it was added after
    G1. It is new owner question O-M09-18.
  - Corporate actions: 790 distinct actions in 793 stored rows (3 repeated records).
- **Fixed in B5 (TESTED):**
  - the version-comparison public view refused itself when a window-reuse count was 20 or 60;
  - the news checkpoint scope did not name the window rule, so a window done before `news-window-v2` would be skipped;
  - the CIK link matched any symbol of a security, not only its current ticker.
- **Recorded, not fixed:**
  - `public_report.code()` admits short lowercase free text (docstring corrected; use it only on code columns);
  - an SEC 8-K confirms a registrant, not common stock: some trusts and partnerships file 8-Ks (O-M09-18);
  - a full-day halt reported as a zero-volume bar makes a name `insufficient-history` until the 60-session window
    passes it (fails closed);
  - `.gitignore` has no rule for a renamed copy of the research store (`*.db`) or SQLite sidecar files inside the
    working tree. The store lives outside the repository by design and publication refuses it, but nothing scans
    tracked files for the store marker.

## 2026-12-13 — M10A Part A: research framework (security master v2, universe-v2, engines, seal) (local work; not pushed, not deployed)

- **Scope (implemented, TESTED on synthetic fixtures only; not run on real data, not deployed):** research-store-v2
  (17 additive tables), the point-in-time security master, as-of bars v2, actions v2, returns and delisting returns,
  universe-v2, M10 events and subtypes, event-study-v2, backtest-v2 with IBKR Tiered costs, the pre-registration, the
  holdout seal and unseal tool, the Stage B gate, research-data-quality-v2 and the local "Research (local)" owner-view
  section. No vendor call was made in Part A. Synthetic-fixture success is not evidence of real-market value.
- **Recorded, not fixed:**
  - `research-data-quality-v1` still checks day-to-day price jumps over the whole store; with the seal it reads only
    development dates, so a jump that spans 2025-11-30 is not checked (v2 does not repeat the v1 jump check).
  - `universe-v2-build` evaluates every security per session with per-date queries; its CPU time on the full store is
    NOT VERIFIED (the runbook says so). A slow build is resumable per day.
  - Security-master cessation evidence (trading stopped) uses bars up to 2025-11-30 only, so a delisting inside the
    holdout is corroborated by SEC forms alone.
  - Not modelled in backtest-v2: short borrow fees and availability (long/short is secondary only); the exchange fee
    is an assumption of 0.0030 USD a share (NOT VERIFIED); FINRA TAF is applied at the published rate although a fee
    holiday was announced for October–December 2026 (NOT VERIFIED).
  - NOT VERIFIED until the Part B sample: CERT* certification forms as listing evidence, the Form 25 effective date
    (+10 days), the R1 cover page for `dei` values, the stock-dividend semantics and the worthless-removal and unit
    fields of the vendor's corporate actions.
  - The M09 runbook (`missions/M09_data_expansion_2026_12_08/RUNBOOK_RESEARCH_BACKFILL.md`) still lists the unscoped
    `alpaca-bars` step; it was left unchanged as an M09 record. The M10A runbook supersedes it and the CLI help marks
    the source SUPERSEDED (owner question Q-M10A-14).

## 2026-12-13 — M10A Part B: findings of the live sample (local work; not pushed, not deployed)

- **Finding F-B1, recorded, not fixed (owner question Q-M10A-15; VERIFIED on the Part B sample store, SAMPLE: NOT
  EVIDENCE of market-wide rates):** `security-master-v2` attributes every 8-A12B, CERT\*, Form 25 / 25-NSE and 15-\*
  of a CIK to its common stock, but large issuers file them mostly for notes and preferred shares (132 Form 25 /
  25-NSE in the sample against about 11 common-stock delistings). Result in the strict sample build: false
  delistings (JPM, PG, XOM, Sprint) and the note exchange taken as the common stock's (AAPL, MSFT, BKNG). The R1 cover
  parser (`dei-cover-v1`) misaligns multi-class covers (XOM: no class title in 43 of 43 rows, so `uncertain` and no
  link; PG: no exchange before 2024-08); the symbols `*` and a replacement character became links; `class-key-v1`
  splits META on the par-value wording. The runbook now holds the cover step, the master builds and everything after
  them until Q-M10A-15 is resolved. The Form 25 + 10-day effective date is consistent with the five acquisitions of
  the sample.
- **Fixed in Part B (TESTED):**
  - universe-v2 member and count rows left the master build id out of their fact hash, so a universe built again
    under a newer master build was dropped as duplicates and reads by build were incomplete; the hash now covers the
    build id (no real store held such rows);
  - one SEC document answering HTTP 5xx on every attempt (measured: an R1 page, HTTP 504) stopped the cover step on
    every resume; `server-error-skip-v1` gives an R1 page one 5xx back-off then reads the primary document, skips a
    document that still fails without writing a fact, and stops after three in a row (also for subtype documents);
    403, 429 and network-error stops are unchanged.
- **Changed by the owner's G1 addendum (TESTED):** `subtype-scope-v2` fetches subtype documents only for 8-Ks of
  universe-v2 members on the decision session, after universe-v2-build (estimate ≈53,300 strict requests, was
  ≈165,000); holdout filings wait for the one-time unseal (≈8,300 requests, estimate).
- **Further Part B sample findings (2026-12-14; VERIFIED on the sample store, SAMPLE: NOT EVIDENCE of market-wide
  rates):**
  - **Fixed (TESTED):** `delisting-corroborated-v1` read trading cessation from bars the build cannot see: the master
    reads bars up to 2025-11-30 (the seal), so a Form 25 dated in the holdout found "no bar in 5 sessions" and was
    corroborated (sample: two false PG ends in 2026). Cessation now needs the 5 sessions to end on or before the last
    development day (or an explicit later limit). This contradicted the Part A note above, which says holdout
    delistings are corroborated by SEC forms alone. Sample builds made before the fix are superseded by later builds.
  - **F-B2, recorded, not fixed (part of Q-M10A-15):** with a wrong open segment (F-B1: an 8-A12B of Sprint notes in
    2024), the bars of Sprint's link `S` were requested as of 2026-11-30 and the vendor returned SentinelOne's bars
    (from 2021-06-30); `bar-validation-v1` passed them, because a segment with an unknown start skips the start check
    and no check compares the first bar with the requested start. The vendor `asof` itself is correct (minute bars
    of `S` on 2020-03-31 are Sprint's full session; on 2021-06-30 SentinelOne's IPO day). Proposed with Q-M10A-15: a
    validation check that the first bar is within 5 sessions of the requested start when the security was listed
    then, and one series per (link, segment) with `asof` inside that segment.
  - Recorded: SEC's current ticker list (static-reference candidates) is class-blind: JPM's preferred and ETN symbols
    (`JPM-PC`, `VYLD`, `AMJB`) became candidates for the common stock; a symbol with a hyphen gets HTTP 400 from the
    vendor, which stops the bars run (fail closed, resumable, but the same target stops every resume).
  - Recorded: the vendor's corporate actions v2 hold almost no mergers or symbol changes in the sampled months before
    2020-04 (none for CELG 2019-11, TWX 2018-06, PCLN to BKNG 2018-02), nor Sprint's 2020-04 merger; their delisting
    returns are missing with a named reason (never imputed).
  - Recorded: `--minute-pairs` takes (security, symbol, session) as given and does not check them against the master;
    the sample store holds one deliberate reused-ticker probe (`SHLD` on 2024-06-03, a later instrument, stored under
    the Sears security id). The engines do not read minute bars in M10A.
  - **F-B3, recorded, not fixed (part of Q-M10A-15):** `bar-validation-v1` outcomes are not enforced for `sec-tagged`
    links (universe-v2 and the engines never read them), although the A3 module text said the universe uses only
    validated links (text corrected in Part B). Enforcing the check as it stands would cause survivorship bias: the
    bars target of a delisted security takes `asof` = the day before `listed_to`, and `listed_to` is the Form 25
    effective date (filing + 10 days), after the last trade, so `covers-asof` failed for CELG, XLNX, ATVI, CTXS, TWTR,
    JCP and RAD in the sample. Sample consequences of the three findings together: META counted twice (2,725
    strict member-days over 2,492 sessions; the class-key split), and Sprint a static-reference member on 391
    sessions from 2024-05 with SentinelOne's bars (F-B2).
  - Measured on the sample (CPU, no request): universe-v2-build over the 2,492 development sessions took 95 s
    (strict) and 111 s (static-reference) for 32 securities, about 1.2 ms per security and session; a linear
    extrapolation to 10,000 securities is about 8 hours (NOT VERIFIED; resumable per day).
  - **F-B4, recorded, not fixed (part of Q-M10A-15):** in strict mode a company listed before the evidence window that
    files no 8-A12B in it (sample: XLNX, CTXS) has only a `listed-before-evidence` segment, knowable when its
    delisting is proven, and a dei cover opens a segment only for a CIK with no segment at all: such companies are
    never strict members while they trade (survivorship bias against later-acquired companies). F-B4b: bars are
    requested from the link start, so every security waits about 50 sessions for the 50-of-60 lookback after its
    first link (MSFT not a member on 2019-11-21); prices before the link are knowable and could be requested.
  - Measured (manual judgement of 17 sample documents): `subtype-rules-v1` precision 14 of 17 (5.02: 11 of 13; 1.01:
    3 of 4). Errors: "Named Executive Officers" read as an appointment (KO), board-leadership changes not covered
    (ORLY), disposition agreements not covered (GE); the complete submission includes exhibits (3 of 17 sections ran
    into them). Candidate `subtype-rules-v2` (owner decision).

## 2026-12-14 — M10A B3: independent read-only review of `origin/main..HEAD` (findings and fixes)

An independent read-only review of the four M10A commits found no blocking breach: no guard weakened, no workflow
changed, research data local, the production pipeline reading no research data, no secret. Its should-fix findings
were checked against the code and fixed with tests before the push (`tests/research_store/test_m10a_review_fixes.py`,
17 tests; all 17 fail or error on the code before the fix: 3 on the behaviour itself, 14 because the parameters
and functions they use came with the fix; the reviewer's own inline runs showed those behaviours).

- **F1, fixed (seal):** `holdout._d` accepted any text `date.fromisoformat` accepts (`20251130`, `2025-W48-7`) while
  the readers compared the raw text in SQL, so `daily_bars_v2(sid, '2025-11-01', '20251130')` passed the check and
  returned holdout bars. Text dates must now be canonical `YYYY-MM-DD` (refused otherwise, start included), and the
  daily, minute and v1-labelled bar paths check every returned row again (`holdout.guard_rows`). No caller passed such
  a form; the CLIs check their own dates.
- **F2, fixed (holdout direction):** the holdout event study chose the trade direction d from holdout rows, although
  the pre-registration (section 5) defines d as the sign of the development CAAR; a holdout run could "confirm" a
  flipped hypothesis. A holdout event study now needs `--direction-from` (the development event study of the same
  hash and mode) and never re-chooses d; a direction hypothesis without a development d is not evaluated on the
  holdout; a holdout backtest refuses a study without development directions or of another hash.
- **F3, fixed (pre-registration binding):** the suppressed "tests only" option `--prereg-file` of
  `research_engines.py` and `research_unseal_holdout.py` let any document's hash be recorded, checked and unsealed.
  The option is removed (tests patch the repository root instead); the hash is `prereg-hash-v1` (CRLF written as LF,
  so one committed text has one hash on every checkout, the trap `.gitattributes` documents for another file);
  `record-prereg` needs `--confirm-m10b-start` and, like the unseal, refuses while the committed file has uncommitted
  changes (`git status`; a failing git refuses; code run from a copy that is not a git working tree is not checked).
  The deflated-Sharpe trial count now counts every non-sample variant under every recorded hash (it restarted with
  each new hash); the draft pre-registration text is aligned and marked for the architect to confirm.
- **F4, fixed (backtest corporate actions):** `backtest-v2` traded raw bars without actions: a 2:1 split tripped the
  wide stop and booked -50%; dividends were never credited; SPY buy-and-hold was price-only; a split in the 20-session
  lookback inflated the volatility estimate. Open positions now take `return-convention-v1` effects at the open of
  the effect session (`returns_v2.holding_effect`, shared rules with the event study): splits rescale shares, entry
  and stop; cash dividends are credited (a short pays them); a merger or redemption closes at the documented
  consideration; an effect without a documented value closes at the last close and is counted. The volatility uses
  action-adjusted returns; SPY is a total return. Costs are charged on a consideration exit (conservative).
- **F5, fixed (exits):** a missing bar on the planned exit session held the position to the end of the window; it now
  closes at the next open with a bar (`<reason>:late`, counted as `late_exits`). A full-stop liquidation is kept until
  every position is closed (a position without a bar that day was dropped from the liquidation).
- **F6, fixed (unsealed reader paths):** corporate actions v2 were returned for holdout effective dates (merger rates and
  dividends are prices), and universe inputs (prior close, dollar volume) for any date. Actions are now returned only
  up to the readable period (development end, or holdout end with the unseal); `universe_v2` and the inherited v1
  `universe` are sealed by date in v2, and the v1 `universe` refuses holdout dates. **Recorded, not changed:** the v1
  bar paths (`raw_bars`, `adjusted_bars`, `iter_bar_closes`) still return bars after 2026-11-30; they serve the M09
  tools only and no M10 engine reads v1 bars (`require_v2_scope`).
- **F7, recorded, not fixed (part of Q-M10A-15):** trading cessation can be "corroborated" by a gap in what was fetched:
  bars are requested only inside a link's interval, so a Form 25 effective after a `sec-tagged` link's `valid_to`
  finds no bar after it and closes the segment. The Part B `sessions_until` fix covers only the holdout. With
  Q-M10A-15 option (a): cessation counts only sessions the fetched series covers (one series per link and segment).
- **F8, fixed and corrected:** the `-100%` sensitivity of missing exits promised by the backtest docstring is now
  computed (`net_return_missing_exits_worthless`, long positions closed by `backtest-missing-exit-v1` valued at zero).
  Corrections of claims, recorded here rather than by editing the reports: `PART_A_REPORT.md` row A1 ("seal enforced
  in the v1 and v2 readers", TESTED) was incomplete until F1 and F6 were fixed; its section 3 ("every v2 price path
  calls guard_range") was checked by name only, and the behaviour is now tested; `evidence/B1_B2_SAMPLE.md` section
  5.4 tags the subtype precision 14/17 TESTED, but it is a manual judgement (REPORTED).
- **F9, fixed (placebo):** the placebo drew any member of the month on any day of it (a security could be drawn on a
  day it was not a member) and its entries had no earnings or delisting exits. Each draw is now a (session, security)
  pair from that session's members, and the security's earnings and delisting exits apply. A random entry has no
  event of its own, so it has no contrary-event exit (a named relaxation in the module text).
- **F10, fixed:** a cover whose R1 page failed with a 5xx and whose primary document had no dei fact was recorded for
  ever as `parse_source=none` (skipped by every later run). It is now retried by a later run (`r1_5xx_retry`).
- **F11, partly fixed:** the backtest's liquidity check used the last 60 bars and the last bar's close; it now uses the
  bars in the 60 sessions before the entry and the prior SESSION's close (`no-prior-bar` otherwise). The sample-run
  refusal now also compares real paths (`os.path.realpath`, `samefile`), but a COPY of the full store cannot be told
  apart (recorded). Recorded, not changed: in long/short, short-sale proceeds fund longs (no margin model; named in
  the module text); `class_key` is decided from all cover facts, including later ones (a minor look-ahead in security
  ids; part of Q-M10A-15, `class-key-v2`); the repository owner's GitHub handle appears in three changed mission
  records, as in many files on `main` (owner decision whether to keep it).
- The Part B sample dry run was re-run on the fixed engines (sample store, development dates, `SAMPLE: NOT EVIDENCE`);
  its outputs stay local in `_research_store\reports\`.

## 2026-12-15 — M10A2 Part A: class-aware listing evidence, `security-master-v3`, universe-v3 (local work; not pushed, not deployed)

Implemented offline and TESTED on synthetic fixtures only (NOT VERIFIED on live data until the M10A2 Part B sample);
nothing deployed. Resolves the Q-M10A-15 option (a) findings F-B1..F-B4 and the B3 review's F7 and class-key
look-ahead **in code**; their live re-verification is Part B. Design: `docs/quanonic/research/SECURITY_MASTER_V3_DESIGN.md`.

- **Superseded and refused (outputs kept):** `dei-cover-v1`, `class-key-v1`, `security-master-v2`, `bars-v2-asof`,
  `bar-validation-v1`, `universe-v2`, `subtype-scope-v2`, `stage-gate-e11-v1` (mapping in the mission's
  `CHANGE_MANIFEST.md`). The backfill CLI refuses their steps before any request; the M09 `alpaca-bars` step stays
  refused in the runbooks and unused by every engine.
- **F7 (M10A B3) addressed by design:** cessation is no longer read from bars at all; segments close only on cover
  evidence inside `cessation-coverage-v1`, and bars are scoped to the segment (`bars-window-v2`).
- **Recorded limitation — coverage of rule (b):** `cover-selection-v1` fetches every 10-K but not every 10-Q, so a
  10-Q inside the 120-day window of an 8-K 2.01/3.01 makes the window `coverage_gap:periodic-cover-not-fetched` and
  the segment stays open until the next complete 10-K cover (rule a). Fail closed; counted by reason in
  `research-evidence-v3`. A later `cover-selection-v2` could fetch the periodic filings inside those windows.
- **Recorded limitation — split-like moves:** `bar-validation-v2` fails a move whose close ratio is split-like (±3%)
  with no split action (for example a −50% crash). A rise is split-like only from 2× (so a +50% takeover premium is
  kept). Counted by reason; the Part B sample measures the rate.
- **Recorded relaxation — vendor anomalies:** `symbol-echo` and `outside-window` fail a series from its first bar (an
  exclusion based on the vendor response, not on later prices).
- **Recorded limitation — pre-2019 delistings:** issuers delisted before mid-2019 have no tagged cover, so neither
  family has segments for them (owner question Q-M10A2-3; the secondary family's 2016–2019 months carry survivorship).
- **Owner-view inputs changed, structure unchanged:** `research-owner-section-v1` now reads the latest
  `stage-gate-e11-v2` verdict (a v1 verdict is shown only when no v2 exists, marked superseded) and the v3 table
  counts; the JSON structure the dashboard validates is unchanged.
- **Seal hardened (`seal-date-ny-max-v1`):** a tz-aware datetime takes the later of its written and New York dates;
  epoch, compact and SEC-stamp forms are refused (strictly stronger). New `evidence-seal-v1`: the development master
  reads SEC evidence knowable by 2025-11-30 only.
- **Open (G1):** Q-M10A2-1, the accepted Q-M10A-7 rule against class-aware segments (class-aware implemented);
  Q-M10A2-2, events of multi-class issuers (excluded as `multi-class-ambiguous` until decided).
- **Found by the synthetic end-to-end run and fixed (TESTED, FIXTURE):** a post-delisting cover line with `*` / `*`
  kept the class listed (now: a cover lists a class only with a valid symbol or a known exchange); `cover-selection-v1`
  gave no cover to a CIK whose listing forms all came after its covers and that filed no 10-K after 2019-06-15
  (`cover-selection-v2` adds the first 10-K/10-Q of every CIK); issuers without an L2 row got no cover
  (`submissions-for-covers`); a series asked the vendor as of a day its symbol no longer mapped (a rename, an unclosed
  delisting), which would have dropped the whole history (now `asof` = a cover date that showed the symbol).
- **Recorded, not changed:** the synthetic M10A baseline reproduces F-B1 (JPM, XOM, AAPL/MSFT exchange, META,
  GOOGL/GOOG) but not F-B2 or the junk links, which came from details of real covers; v3 guards against both are tested
  directly. Rule (b) closures are knowable only at the end of their 120-day window, so a delisted security stays
  `listed` point in time until then and is excluded by its bars (`no-prior-bar`).

## 2026-12-16 — M10A2 Part B: live sample, G1 addendum and independent review (local work; not pushed, not deployed)

Live sample re-verification on a NEW sample store (34 CIKs; SEC and Alpaca within the §8.2 caps; counts in the
mission's `evidence/B_LIVE_RUNS.md`) and the §8.5 independent read-only review (`evidence/independent_review.md`).
Every engine number of the sample is `SAMPLE: NOT EVIDENCE` and stays local.

- **Fixed (live-sample defects, TESTED):** `subtype-scope-v3` read "built" from count rows, so a built strict day
  without candidates refused the whole range (now the build's `done` checkpoints); the v3 CLI counted a scope record's
  targets twice in the run totals; the strict subtype range now starts at 2019-07-01 like its universe.
- **Fixed (G1-6, TESTED):** `backtest-v2` kept a position whose bars ended inside an open segment at its stale close
  until the end of the window, uncounted (1,424 and 1,513 sessions on the sample data for Sprint and Celgene with their
  closure unset). `exit-rules-v2`, then `exit-rules-v3` after the review (F8): `backtest-bars-ended-v1` closes it at its
  last close on its planned exit session or the run's last session, counted, inside the sensitivities
  (`net_return_missing_exits_adverse` covers shorts). The gate refuses `exit-rules-v1`/`-v2` backtests.
- **Fixed (review F3, a defect of M10A code seen on the live sample):** corporate actions were matched by subject OR
  other symbol, so an acquirer held across its target's cash merger was taken out at the target's consideration (a
  WMT long, 2024-11-19..2024-12-03, in the sample backtest) and actions were not scoped to the symbol's window.
  `action-subject-v1`; outputs without it are refused by the gate. Not changed: the superseded M10A
  `research-data-quality-v2` report still prices delisting returns from unscoped actions (descriptive, superseded by v3).
- **Fixed (review F1, F2, Q-M10A2-6):** `rule-b-chronological-v1` (a later cover no longer erases a rule (b) closure
  that was knowable earlier) and `class-key-v3` (one key per class whatever the wording). Builds record their rules and
  older builds are refused. On the sample: no closure, date or membership changes; one segment re-keyed (JCP
  `common-of` -> `common`); 8 more segments carry a `coverage_gap` note (an 8-K 2.01/3.01 of a listed issuer, such as
  a completed acquisition, whose 120-day window holds an unfetched 10-Q; they stay open). **Known consequence of F1
  (to measure on the full build):** an issuer with an 8-K 2.01 or 3.01 and no periodic filing at all in the next 120
  days is closed by rule (b) and gets a second segment at its next listing cover. 0 cases on the sample.
- **Fixed (review F4, F5, F7, F9):** development-only evidence and master reads without an unseal (holdout 8-Ks had
  entered engine `event_counts`, counts only); inverted seal ranges refused; the return scope default is
  `bars-v3-segment` only; `stage_gate.evaluate` checks its inputs itself.
- **Recorded, not changed:** (F6) the strict `open` row's `evidence` and `company_name` describe the segment as of the
  build, not as of the row's `knowable_at` (descriptive; no point-in-time decision reads them). (F10) event-study
  variant keys do not carry the universe or bar version; the outputs state family, period and `actions`, and the gate
  refuses outputs without them. (PLAUSIBLE, not proven) `bar-validation-v2` places the rename boundary with the later
  rename cover.
- **Known limits seen on the sample:** `bar-validation-v2` fails a genuine move whose ratio is split-like with no split
  action (SentinelOne, 2023-06-02); coverage gaps date two closures late (RAD +88 days: an unfetched 10-Q in the
  window; JCP +247 days: its own 10-Q of 2020-07-21 still listed the class, then a gap) — neither changes a
  membership; `cover-selection-v2` dates META's rename on the first fetched cover (2023-02-02).
- **Owner options recorded:** fetching every 10-Q cover from 2019-06-15 (G1-9; about 113,400–123,700 SEC requests,
  one session at 8/s or three at the measured 2.38/s; not done); option (b) after the full L1+L2 counts (WP8 market
  counts: 30,672 Form 25 / 25-NSE / 8-A12B originals 2016–2025).

## 2026-12-20 — M10A3 Part A: `sec-fetch-parallel-v1`, parallel SEC fetching under the 8/s cap (local work; not pushed, not deployed)

- **Added (experimental/opt-in):** `src/research_store/sec_parallel.py` and `--sec-concurrency N` (1-6; default 1 =
  the serial path, unchanged, until the owner decides at G1, Q-M10A3-1). N>1 is accepted by `sec`, `sec-cover-v2` and
  `sec-subtype-docs` only. Design and proofs: `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md`. No stored fact, fact
  version, table or schema changes. Live EDGAR behaviour is NOT VERIFIED until Part B.
- **Fixed (pre-existing, found in WP1 by reading the code):** a Ctrl+C between the writes of one unit could leave half
  of it in the store, committed by the run's end: an `rs_filings_8k` row without its `rs_filing_items` (8-K step) or a
  cover filing without all its class rows (`sec-cover-v2`). A resume treats such a unit as done (`has_filing`,
  `has_cover_facts_v2`) and never completes it. Every unit is now written inside `ResearchStoreWriter.unit()` (a
  savepoint: all or nothing), in both modes. Stored data: the 8-K and `sec-cover-v2` steps have not run on the main
  store (REPORTED, M10A3 prompt §1), so it holds no such unit; earlier sample stores were not checked (never read by
  production).
- **Recorded, not changed (pre-existing):** (1) the serial path's Ctrl+C can wait for the request in progress, up to
  its 60 s timeout (a blocking socket read on Windows is not interrupted); N=1 must stay identical, so only N>1 waits
  in 0.2 s polls (bound about 6 s). (2) The SEC limiter is per process: two SEC-calling processes would each get 8/s
  (the owner rule "one SEC process at a time" stays essential). (3) `ingest_quarter` declares a `header_unparseable`
  count that is never incremented: a malformed header raises and stops the run (exit 1) in both modes (fail closed).
- **Known limits of `sec-fetch-parallel-v1` (by design, documented):** on a stop the written prefix can be shorter
  than serial's (at most 4 x N fetched units discarded, fetched again on `--resume`); the `http_*` counters can miss
  responses abandoned in flight (`requests_used` counts every start); with two simultaneous different errors the one
  reported is not deterministic; a target repeated in a cover or subtype list can cost one extra request; subtype
  classification runs in the writer thread (13-115 ms per synthetic document) and could bound the rate on very large
  documents (Part B measures it).
- **Found by CI parity on `c1d755c` (test-only; fixed in the M10A3 test helper):** three M10A3 Ctrl+C tests passed
  under pytest but failed in the full `unittest discover` run ("KeyboardInterrupt not raised", exit 0 or 4 instead of
  130). Cause, pre-existing: `tests/capture/test_capture_failures_25_9g.py` calls `run_capture.main` in-process, which
  installs SIGINT/SIGTERM/SIGBREAK handlers that only set a stop flag and never restores them, so every later test in
  the process runs with Ctrl+C turned into a flag (`_thread.interrupt_main` calls the installed handler). Fix: the
  M10A3 `Interrupter` installs Python's default SIGINT handler for its scope and restores the previous one (as in a
  real CLI run). Recorded, not changed: the capture test's handler leak (any future in-process Ctrl+C test in the
  full suite meets it). Production code unaffected: `research_backfill.py` installs no signal handler.

## 2026-12-20 — M10A3 Part B: live sample, independent review fixes (local work; not pushed, not deployed)

- **Measured (live, new sample stores only):** `sec-fetch-parallel-v1` at N = 4 sustained 7.63 requests/s on a
  market-wide 8-K quarter (N = 1: 3.10/s without its back-off tail); no 403, no 429; equal canonical rows N = 1 vs
  N = 4 for the 8-K and cover-v2 steps on 34 issuers. Evidence: the M10A3 mission folder, `evidence/B_*.md`.
- **Fixed (found by the independent review of Part B; `evidence/independent_review.md`):** (R1) at N > 1 a vendor stop
  (403, 429/network persistence) could be reported as `FAILED: unexpected RuntimeError` (exit 1) instead of its own
  message (exit 5): the gate was aborted before the stop was recorded; the gate now records the first stop before the
  abort. (R2) at N > 1 one URL refused every time retried to "HTTP 403 persisted after 5 back-offs" instead of
  serial's "3 consecutive HTTP 403 refusals": each call now also counts its own consecutive 403s. (R3) the subtype
  step keeps at most 2 x N documents ahead of the writer (was 4 x N). (R5) the 8-K step's `stopped` checkpoint no
  longer counts the rows of a unit rolled back by the error (both modes). (R9) a Ctrl+C inside the budget charge gives
  the in-flight slot back. Each with a test that fails on the pre-fix code.
- **Recorded, not changed:** (1) `ParallelFetcher.close()` does not join its daemon workers (a join could wait for a
  hanging request up to 60 s); (2) a Ctrl+C in the single instruction between `gate.start()` and its `try` can leak
  one in-flight slot (main thread only, symbol-only `--sample` lookups; the run is ending); (3) the gate's
  stricter-than-needed edges (a start recorded for a budget refusal, a limiter grant taken again, a microsecond window
  edge); (4) live NOT VERIFIED: the subtype step at N > 1 (rate, document memory) and the console delivery of Ctrl+C
  (Part B used `_thread.interrupt_main()`).

## 2026-12-23 — M10A4: a stuck filing header no longer stops the 8-K step (local work; not pushed, not deployed)

- **Fixed (`sec-header-skip-v1`; design note `docs/quanonic/research/SEC_FETCH_PARALLEL_V1.md` section 8):** one 8-K
  header answering HTTP 502 or 504 ended the whole market-wide run (exit 5) and held every worker for about a minute. It
  is now skipped, listed in the checkpoint and asked for again; the quarter stays open while a filing is missing.
- **Hazard recorded (handled here, still true for any later change of this step):** `writer._amendment_link` depends on
  the order in which one CIK's filings are written, and `fact_hash` does not cover the link fields. The step orders by
  the form in the index, the link goes by the form in the header. Any reordering needs a comparison of whole rows
  (`store_digest`), not of hashes.
- **Recorded, not changed (out of scope of M10A4):** (1) `sec-cover-v2` and `sec-subtype-docs` write a `done`
  checkpoint although `failed_5xx` is above 0, and their primary documents still use the long back-off that pauses every
  worker (owner question Q-M10A4-1). (2) A `master.idx` that answers 404 closes its quarter as `done` with no filing,
  unless filings are listed as missing. (3) A quarter stopped for another reason (request cap, Ctrl+C, 403) can still be
  passed over with a later `--from`; only a quarter with missing filings is protected.
- **After the independent review of M10A4 (same day; fixed before the push, with tests):** a quarter with a listed missing
  filing is no longer closed when SEC's index stops listing it (it is refused, exit 2); the quarter's retry rounds have
  a 15-minute limit by the clock. **Recorded, not changed:** (4) an outage in the 8-K step now ends with the "documents
  in a row" message, which the owner's helper script does not recognise as temporary (Q-M10A4-2). (5) If the index drops
  an original that is not listed as missing, an amendment of it stored in that run keeps `unresolved:no-original-in-store`
  even when the original comes back (also true of the code before M10A4).
- **Correction to (4), same day:** the owner's helper script was read afterwards; it already accepts the "documents in a
  row" message as temporary. Nothing to do.
- **Test that depends on the clock (found in the M10A4 full suite, 2026-12-23; not changed, out of scope):**
  `tests/scripts/test_td35_scope_c_fusion_gate.py`, `test_older_superseded_run_does_not_block_a_confirmed_latest_run`, failed
  once because its two populate runs had the same `started_at`. Very likely the coarse Windows clock (steps of up to
  15.6 ms, runs 16 to 45 ms apart). The gate's refusal is correct. The test should give the runs distinct start times.
