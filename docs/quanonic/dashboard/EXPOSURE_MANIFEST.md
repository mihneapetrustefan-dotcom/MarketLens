# Public dashboard — inventory and exposure manifest (M08, A9.1 / A9.2)

**Rules:** `public-exposure-v1` (`src/safety/public_exposure.py`), built on protection rule
`protected-content-exclusion-v2` (`src/safety/protected_content.py`). **Data format:** `terminal-data-v2`
(`src/dashboard.py`, `DASHBOARD_FORMAT_VERSION`).

**Classes:**

- **PUBLIC-SAFE:** may stay on the public page.
- **OWNER-ONLY:** should be visible to the owner only. Where such an element is public today it is **not removed in
  M08** (brief A9.4.2). It is listed in `OWNER_QUESTIONS.md` (O-M08-7) with a recommendation.
  **Superseded by M08 Part B** (owner decisions P6, P8, P9, P10, P11, 2026-12-06): the OWNER-ONLY elements are now
  removed from the public page. See *M08 Part B: OWNER-ONLY removed from the public page* at the end of this file.
- **NEVER:** derived from the protected D20 study (its predictor, d20/d60 windows and labels, anchor-v2 labels,
  protected experiments, the protected-windows table), or a secret, account identifier, e-mail address or absolute user
  path. NEVER content is removed from all output. Every collector query on a table that protection rule v2 constrains
  carries the rule's SQL predicate, so such rows are never selected. `sanitize_public_payload` then drops any row that
  still carries a protected marker, including inside JSON-encoded strings (tested:
  `tests/safety/test_m08_dashboard_exposure.py`; see *Enforcement and tests*).

The classification is by **field**, from the generator code. No real value was read to make it. Sizes are byte counts
from `scripts/public_exposure_audit.py --sizes`.

---

## A9.1 Inventory

| Part | What | Where |
|---|---|---|
| Data layer | `DashboardGenerator.build_payload()` builds one dict from ~30 collectors (`_collect_*`). Each collector tolerates missing tables. The result passes `sanitize_public_payload()`. | `src/dashboard.py` |
| Layout layer | `render_page(data, template)` embeds the payload as `var D = <strict JSON>;` (one line) into a page template. `PAGE_TEMPLATES = {"terminal": _HTML_TEMPLATE}` is a single-page application with hash routing, inline CSS and JS, and no external asset. A future presentation page is a new template over the same payload (A9.4.6). | `src/dashboard.py` |
| Writers | `run_daily.py` (in `daily.yml`) builds with live inputs: recommendations, market data, macro, news. `scripts/build_dashboard.py` (pipeline stage 16, `rebuild_dashboard.yml`) builds from the database only. Both write `docs/index.html`. `scripts/evaluate_signals.py` (`evaluate_signals.yml`) writes `docs/signals.html`. | — |
| Update path | `daily.yml` and `archive_articles.yml` commit `docs/`. `pipeline.yml` commits `docs/index.html` only after a successful publication. `rebuild_dashboard.yml` (manual) commits `docs/index.html`. `evaluate_signals.yml` commits `docs/signals.html`. GitHub Pages serves `docs/` on `main` (`docs/.nojekyll`). | `.github/workflows/` |
| Data sources | The published database (TD-35 pointer, downloaded per run). For `daily.yml` also the run's live collections. | — |
| Other files under `docs/` | Hand-written reports (`*.md`). These are not generated, not part of the page and not in the audit allowlist. `docs/recovery/` and `docs/QUANT_MODELS_V4_*` are always excluded. | — |

**Sizes at the baseline (`origin/main` `a7a5cc7`, A9.4.4):**

| File | Raw bytes | gzip-6 bytes | Layout/code part | Embedded data | Data, compact JSON |
|---|---|---|---|---|---|
| `docs/index.html` | 800,412 | 134,071 | 269,289 | 531,123 | 496,848 |
| `docs/signals.html` | 11,451 | 2,362 | — | — | — |

Largest data keys (compact bytes):

| Key | Bytes |
|---|---|
| `price_history` | 97,917 |
| `current_recs` | 91,901 |
| `experiments` | 71,484 |
| `rec_index` | 61,613 |
| `universe` | 33,889 |
| `market_data` | 29,116 |
| `memory` | 25,964 |
| `outcomes` | 19,396 |
| `attribution` | 19,302 |
| everything else together | < 45,000 |

`portfolio`, `backtests`, `paper`, `execution`, `broker_detail`, `operations`, `constraints` and `challengers` hold ≤ 127 bytes each today: they are empty or not available.

---

## A9.2 Classification — generated data fields (`D.*`)

| Key / field | Class | Justification |
|---|---|---|
| `meta.generated_at`, `db_size_mb`, `total_companies`, `total_sectors`, `watchlist_count` | PUBLIC-SAFE | Page metadata and counts. |
| `meta.daily_summary` | PUBLIC-SAFE | Generated prose about public news. |
| `meta.format_version`, `meta.generated_by`, `meta.runs` (stage names, last confirmed UTC times) | PUBLIC-SAFE | Version labels, workflow name and timestamps. Drives the staleness indicator (A9.4.7). |
| `meta.protection` (rule names, count of withheld items) | PUBLIC-SAFE | A version label and a count. The rule name is an INFO-class pattern, not protected content. |
| `flow[*]` (stage label, row count) | PUBLIC-SAFE | Table row counts. |
| `health.*` (sizes, article counts, coverage, oldest and latest article date, `news_table`) | PUBLIC-SAFE | Aggregates over public news. |
| `events.*` (totals, by type, by corroboration) | PUBLIC-SAFE | Counts. |
| `impact.total`, `impact.quality` | PUBLIC-SAFE | Counts. |
| `impact.by_window[*]` for ordinary windows (window, n, mean abnormal return) | PUBLIC-SAFE | Aggregate event-study result. |
| `impact.by_window[*]` for **d20 / d60** | **NEVER** | Protected horizon. Not selected since M08. Was public before (O-M08-1). |
| `research.total`, `quality`, `feature_count` | PUBLIC-SAFE | Counts. |
| `research.feature_coverage[*]` (feature name, coverage count) | PUBLIC-SAFE | Names and counts, no values. |
| `research.feature_coverage` row of **`market.return_60d`** | **NEVER** | Protected predictor. Not selected since M08. Was public before (O-M08-1). |
| `models.models[*]` (qualified id, label, sizes, small-sample flag, beats-baselines flag, evaluation metrics, status, times, versions), `models.verdicts[*]`, `models.active`, `models.predictions` (count) | PUBLIC-SAFE | Research transparency. Every model carries its derived verdict (A9.4.3). |
| `models.models[*]` trained on a **d20 / d60 / anchor-v2** label | **NEVER** | Protected labels. Not selected since M08. |
| `models.promotions[*].approved_by` / `reason` | OWNER-ONLY | A person's name and governance notes. The rest of the row (ids, statuses, time) is public-safe. |
| `signals.total`, `by_status`, `by_direction`, `suppression`, `evaluations` | PUBLIC-SAFE | Aggregates and the overall cohort's evaluation. |
| `signals.recent[*]` (instrument, ticker, company, direction, strength, confidence, expected return, cutoff, model status) | OWNER-ONLY | Directional calls tied to named instruments. EXPERIMENTAL models that do not beat the baselines. |
| `outcomes.total`, `by_status`, `accuracy`, `hits`, `misses`, `neutrals`, `quality`, `coverage`, `cohorts`, `method_version`, `measured_at`, `data_as_of`, `by_direction`, `by_confidence`, `by_strength`, `by_regime`, `by_model_status`, `decay` | PUBLIC-SAFE | Aggregate realised performance (honest reporting). |
| `outcomes.recent[*]`, `outcomes.by_instrument[*]` | OWNER-ONLY | Per-instrument realised returns of model calls. |
| `attribution.*` aggregates (by status, horizon, kind, coverage, primary and contributing error types, model-level counts) | PUBLIC-SAFE | Counts and error-type categories. |
| `attribution.recent[*]`, `attribution.review[*]` | OWNER-ONLY | Per-signal diagnostics with subject ids. |
| `memory.*` aggregates (by class and quality, patterns, timeline, snapshots, contradictions) | PUBLIC-SAFE | Counts and pattern statistics. |
| `memory.recent[*]`, `memory.instrument_memory`, `memory.top_patterns[*]` where they name instruments with expected and actual returns | OWNER-ONLY | Per-instrument trading experience. |
| `experiments.*` (counts, families, listing of ordinary experiments with statements and effects) | PUBLIC-SAFE | Research transparency, including failures. |
| `experiments.listing` rows of the **protected D20 study** or naming d20/d60 windows | **NEVER** | Protected experiments. Not selected since M08. Was public before (O-M08-1). |
| `researchlab.*` (questions, triage, conclusions, cycles, hypotheses, candidates, snooping counts) | PUBLIC-SAFE | Research process, aggregated or textual. The protected table is not read. |
| `researchlab.protected` | **NEVER** (always empty) | `autoresearch_protected_windows` is protected by name. The key stays empty for format compatibility. |
| `researchlab.cycles[*].actor` | OWNER-ONLY | A person or agent name. |
| `challengers.*` (counts, listing, queue states) | PUBLIC-SAFE | Research process. |
| `challengers.reviews[*].reviewer` / `reason` | OWNER-ONLY | A person's name and review notes. |
| `legacy.*` aggregates (`total_recs`, `checked`, `correct`, `accuracy`, `accuracy_trend`, `calibration`, `by_rec`, `sector_breakdown`, `verified_*`) | PUBLIC-SAFE | The original product's track record, aggregated. |
| `legacy.recent[*]`, `rec_index.*`, `current_recs.*` (per-company BUY/HOLD/SELL sentiment ratings with confidence) | OWNER-ONLY | Directional ratings tied to named companies. They are the original public product, so this is the owner's call (O-M08-7). |
| `legacy.watchlist`, `meta.watchlist_count` | PUBLIC-SAFE | The watchlist is a file in the public repository. |
| `legacy.portfolio_history`, `portfolio_result` | OWNER-ONLY | A strategy simulation with capital figures. |
| `universe`, `sector_summary`, `unmapped`, `lexicon`, `source_summary` | PUBLIC-SAFE | Reference data: the company list, sectors, the sentiment lexicon and news-source counts. |
| `market_data`, `price_history`, `risk_data`, `macro.*` | PUBLIC-SAFE (exposure) | Public market and macro data. Vendor redistribution terms are a separate owner check (O-M08-7). |
| `portfolio.*` (portfolios, cash, positions, detail) | OWNER-ONLY | Capital and positions. Empty today. |
| `constraints.*` (risk limits, trading state) | OWNER-ONLY | The risk posture. Empty today. |
| `backtests.*` (runs, initial capital, equity curves, trades by instrument with PnL) | OWNER-ONLY | Strategy and capital detail. Empty today. |
| `paper.*` (sessions, equity, cash, PnL, reconciliations) | OWNER-ONLY | Trading-session detail. Empty today. |
| `execution.*` (brokers, capabilities, accounts, orders, fills, rejections, reconciliations, audit) | OWNER-ONLY | The execution set-up. Empty today. |
| `execution.accounts[*].account_id`, `broker_detail.brokers[*].accounts`, `tradingloop.account`, `operations.sessions[*].account_id` holding a **broker account number** (e.g. IBKR `DU…`/`U…`) | **NEVER** | Account identifier. Rows carrying one are dropped by the sanitizer's account pattern. Internal account names are OWNER-ONLY. |
| `broker_detail.*` (instrument mappings, raw broker payload, health, accounts) | OWNER-ONLY | Broker internals. Empty today. |
| `tradingloop.*` (account cash, equity and buying power, cycles, positions, deltas, orders, fills, eligibility) | OWNER-ONLY | Live-loop state and capital. Empty today. |
| `operations.*` (readiness, sessions with capital limits and operators, promotion requests, alerts, breaches) | OWNER-ONLY | Operational posture and people. Empty today. |
| Any field holding a **secret or token**, an **e-mail address** or an **absolute user path** | **NEVER** | Generic patterns, sanitized. 0 found by the audit at `a7a5cc7`. |

## A9.2 Classification — displayed elements (views of the terminal page)

| View (`#/…`) | Data it shows | Class |
|---|---|---|
| Header: brand, search, staleness indicator (last daily and pipeline run and age, A9.4.7) | `meta.*` | PUBLIC-SAFE |
| `overview` — summary cards, pipeline flow, news and events headlines | `meta`, `flow`, `health`, `events`, `impact`, `models` counts | PUBLIC-SAFE |
| `markets`, company pages, `sectors` | `universe`, `market_data`, `price_history`, `sector_summary` | PUBLIC-SAFE (vendor terms: O-M08-7) |
| Per-company recommendation panel | `rec_index`, `current_recs` | OWNER-ONLY (O-M08-7) |
| `watchlist` (stub) | `legacy.watchlist` | PUBLIC-SAFE |
| `news`, `events` | `health`, `events`, `source_summary` | PUBLIC-SAFE |
| `signals` — counts, statuses, evaluation | `signals` aggregates | PUBLIC-SAFE |
| `signals` — the per-signal table | `signals.recent` | OWNER-ONLY (O-M08-7) |
| `portfolio`, `risk`, `backtests`, `paper`, `execution`, `tradingloop` | the owner-only sections above | OWNER-ONLY (empty today; O-M08-7) |
| `recommendations` (sentiment track record) | `legacy` aggregates (PUBLIC-SAFE), `legacy.recent` (OWNER-ONLY) | mixed |
| `models` — model table with verdict labels | `models` | PUBLIC-SAFE |
| `outcomes` — aggregates (PUBLIC-SAFE) and the per-instrument table (OWNER-ONLY) | `outcomes` | mixed |
| `experiments`, `researchlab`, `challengers` | as above | PUBLIC-SAFE (person names OWNER-ONLY) |
| `attribution`, `memory` — aggregates (PUBLIC-SAFE) and per-subject tables (OWNER-ONLY) | as above | mixed |

## Other generated public files

| File | Content | Class |
|---|---|---|
| `docs/signals.html` (`scripts/evaluate_signals.py`) | Per-signal table (instrument, direction, status, strength, confidence, expected return) and the evaluation cohorts | Table: OWNER-ONLY (O-M08-7). Cohorts: PUBLIC-SAFE. 0 NEVER hits at `a7a5cc7`. |
| `docs/.nojekyll` | Empty marker | PUBLIC-SAFE |

## Enforcement and tests

- **NEVER:**
  - collector SQL. Every `_rows` / `_scalar` query on a table that protection rule v2 constrains (52 of the 192
    tables of the full `src/data_access` schema) carries a predicate:
    - `_keep(conn, table, alias)`, the rule's own `exclusion_predicate`;
    - `_keep_pattern`, for memory patterns, whose subject (`horizon`, `trained_model_id`) sits inside
      `conditions_json`; a pattern whose conditions are not valid JSON is not selected (fail closed);
    - `_not_protected_challenger`, for challenger results, reviews, paper-loop sessions and validations, which link to
      a challenger only by `challenger_id`.
    A structural test (`TestEveryConstrainedReadCarriesThePredicate`) fails if a query on such a table lacks one.
  - `sanitize_public_payload`: whole rows dropped, count in `meta.protection.withheld_items`. A string that holds a
    JSON object or array is decoded (bounded: 1,000,000 characters, 3 nested levels) and inspected as a structure,
    so `{"horizon": "d20"}` is caught.
  - the template scan;
  - `scripts/public_exposure_audit.py` (counts only; it uses the same JSON-string decoding).
  - Tests: `tests/safety/test_m08_dashboard_exposure.py`. Planted synthetic rows linked to protected models,
    predictions, horizons and experiments, for the signals, outcomes, attribution, memory, research-lab and challenger
    collectors; a mutation of the predicates makes them fail.
- **What a scan cannot see.** A row *linked* to the protected study carries no protected marker in its own values.
  Examples: a signal derived from a protected model, and that signal's outcomes, attributions, experiences and orders;
  research and challenger rows of a protected experiment. Only the SQL predicate removes such rows. A scan of a
  published page cannot prove they are absent (O-M08-1).
- **Pooled aggregates** follow rule v2 unchanged. The rule excludes per-model cohorts of protected models and
  protected horizons. It keeps overall pools at other horizons, which may include rows of protected-model signals
  (O-M08-9).
- **OWNER-ONLY:** not enforced in M08. It is a decision (O-M08-7). The local owner view (`scripts/build_owner_dashboard.py`, A9.5) is where these details belong.
- **New fields:** a new collector key must be added to this manifest with its class. The A10 review checks the diff of `build_payload` against this file.

---

## M08 Part B: OWNER-ONLY removed from the public page

Recorded 2026-12-06. Owner decisions P6, P8, P9, P10 and P11 (`OWNER_QUESTIONS.md`, Part B decision table). This
section supersedes the *not enforced in M08* lines above; the rows above stay as the Part A record.

**Mechanism.** `DashboardGenerator.build_full_payload()` builds the full payload (protection rule v2 in the collectors'
SQL, then `sanitize_public_payload`). `build_payload()` returns `public_projection(full)`, version **`public-view-v1`**
(`src/dashboard.py`). The projection deletes every OWNER-ONLY section and field: they are **absent**, not emptied. It
lists them in `meta.public_view.unpublished`, adds the public notice, and replaces person names with roles. The full
payload goes only to the local owner view (`scripts/build_owner_dashboard.py`, section 7), which is never committed or
published.

| Element | Decision | Public page now | Owner view |
|---|---|---|---|
| `signals.recent` (the per-signal table) | P6 | removed; the table shows a "not published" note | section 7 |
| `outcomes.recent`, `outcomes.by_instrument` | P6 | removed; note in place of the tables | section 7 |
| `attribution.recent`, `attribution.review` | P6 | removed; note in place of the tables | section 7 |
| `memory.recent`, `memory.instrument_memory` | P6 | removed; note in place of the tables | section 7 |
| `memory.top_patterns` rows conditioned on an instrument | P6 | those rows removed; others kept | section 7 (all patterns) |
| `current_recs`, `rec_index`, `legacy.recent` (BUY/HOLD/SELL ratings) | P8 | removed; company pages and the recommendations view show the note | section 7 |
| `portfolio`, `constraints`, `backtests`, `paper`, `execution`, `broker_detail`, `tradingloop`, `operations`, `portfolio_result`, `legacy.portfolio_history` | P10 | removed; each trading view shows one "not published" page | section 7 |
| `market_data`, `price_history`, `risk_data` (vendor market data) | P11 | removed; price panels show the note | section 7 (cached prices; point counts for price history) |
| `models.promotions[*]` approver and reason, `challengers.reviews[*]` reviewer and reason, `researchlab.cycles[*].actor`, `researchlab.by_actor` | P9 | names replaced by roles (below) | original names |
| `docs/signals.html` per-signal table | P6 | removed; aggregates only; evaluations at a protected window not shown (rule v2, P5) | the per-signal table is in section 7 |

The aggregates next to every removed element (counts, statuses, cohorts, accuracy, error types, pattern statistics)
stay public, unchanged.

**Role mapping (P9).** Roles are `owner`, `architect` and `agent`:

- an actor value that names automation (bot, agent, pipeline, workflow, GitHub Actions, scheduler, cron, system,
  autoresearch, claude, script, stage, CI, runner) becomes `agent`;
- a value that is already a role keeps it;
- any other recorded value is a person, and becomes `owner`;
- `architect` is never assigned automatically. It appears only where the stored value already says `architect`;
- each replaced name is also replaced inside the reason texts of the same payload;
- `researchlab.by_actor` counts are merged by role.

The owner view shows the original names.

**Frontend.** The page renders three formats: pre-M08, `terminal-data-v2` and `public-view-v1` (sections absent). A
normalisation shim gives every absent section and field an empty value before any view or the sidebar reads it. Each
table or panel whose data moved shows *Nepublicat pe pagina publica...* instead of an empty-state message. The trading
views (`portfolio`, `risk`, `backtests`, `paper`, `execution`, `tradingloop`) are intercepted in `render()`. A visible
notice under the header reads: *Continut de cercetare generat de modele experimentale care nu bat baseline-urile
simple. Nu este o recomandare de investitii.*

**Tests.**

- `tests/safety/test_m08_public_view.py`:
  - a planted row in every moved place, absent from the public payload and the page;
  - aggregates kept, and the full payload not mutated;
  - roles;
  - the three formats, including a new fixture with the sections absent
    (`tests/safety/fixtures/m08_dashboard_payload_public_view_v1.json`);
  - static checks of the shim, the notes and the intercept;
  - two mutation checks: forgetting one moved field or section leaks its planted row, and the test catches it.
- `tests/safety/test_m08_part_b.py`: `docs/signals.html`.
- `tests/safety/test_m08_owner_view.py`: section 7 of the owner view, behind the reader.

**Owner view on the §52 lists (P7).** `scripts/build_owner_dashboard.py` is on the read-only lists of the three
leakage guards. The structural criterion is in `tests/_owner_view_criterion.py`: the database only through
`DenylistReader`, no other opener, never the apply mode, no SQL write, no import of a stage write path. Planted
violating scripts fail all three guards.

**Not yet measured.** Page size after Part B (P13, report only) is measured in B8 on the local build. That build is
waiting on owner question O-M08-12.

## Part B — independent review B9 corrections (2026-12-06; working tree, after commit B)

- **`meta.daily_summary` (row above: PUBLIC-SAFE) is corrected to PARTLY OWNER-ONLY (P8).** Its "Upgraded / Downgraded
  since last check: <companies>" sentences are per-company rating changes. `public-view-v1` removes them in
  `public_daily_summary` (`src/dashboard.py`) and lists `meta.daily_summary[rating changes]` as unpublished. The
  counts and the sector sentence stay public. If anything is left unclear, the whole summary is withheld. The
  version label is unchanged: `public-view-v1` has not been published yet.
- **`docs/signals.html`:** protection rule v2 now applies to every count, as on the main page.
- **Public page:** the review-queue count shows a "not published" dash instead of 0.

