# 01 — Master backlog

> Mission M01, 2026-11-17. Static, read-only audit: **nothing was executed, tested or validated at runtime**.
> `IMPLEMENTED-TESTED-STATIC` means code and matching test *source* exist; the tests were not run on this laptop.
> The machine-readable twin of this file is [`01_MASTER_BACKLOG.csv`](01_MASTER_BACKLOG.csv) (same rows, same ids).
> Generated from the CSV; the CSV is the source of truth.

Severity: **S0** safety-critical · **S1** research correctness · **S2** integrity/reliability · **S3** performance/maintainability/docs · `n/a` for non-defect status rows.

## Statistics

Total items: **256**.

| Status | Count |
|---|---|
| `CONFIRMED-DEFECT` | 106 |
| `PLAUSIBLE-DEFECT` | 55 |
| `ABSENT/NOT-IMPLEMENTED` | 8 |
| `BLOCKED-BY-DECISION` | 10 |
| `PROTECTED/INACCESSIBLE` | 1 |
| `IMPLEMENTED-OPT-IN` | 16 |
| `IMPLEMENTED-TESTED-STATIC` | 45 |
| `RESOLVED-SINCE-REPORT` | 15 |

| Severity | Count |
|---|---|
| S0 | 10 |
| S1 | 39 |
| S2 | 98 |
| S3 | 74 |
| n/a | 35 |

| Domain | Items | CONFIRMED-DEFECT | PLAUSIBLE-DEFECT | S0 | S1 | S2 | S3 |
|---|---|---|---|---|---|---|---|
| A — Architecture, pipeline orchestration and workflows | 15 | 10 | 3 | 1 | 1 | 5 | 7 |
| B — News ingestion, archive and provenance | 14 | 8 | 2 | 0 | 1 | 10 | 3 |
| C — Entity resolution, event extraction and events repository | 15 | 8 | 2 | 0 | 4 | 7 | 4 |
| D — Fusion and canonical identity | 15 | 9 | 3 | 0 | 5 | 7 | 3 |
| E — Market data, price basis and availability | 13 | 3 | 6 | 0 | 5 | 5 | 3 |
| F — Labels and event studies | 14 | 10 | 2 | 0 | 8 | 3 | 2 |
| G — Features, datasets, training, evaluation, model types and inference | 20 | 8 | 3 | 0 | 3 | 5 | 8 |
| H — Predictions and signals | 13 | 4 | 3 | 0 | 1 | 8 | 4 |
| I — Outcomes, attribution, memory, experiments, challengers, autoresearch, adaptive | 23 | 8 | 5 | 0 | 8 | 8 | 3 |
| J — Portfolio, risk, backtest, paper, trading loop, execution, IBKR and capture | 47 | 22 | 13 | 5 | 1 | 23 | 18 |
| K — Data architecture, schema, migrations, repositories and transactions | 18 | 4 | 9 | 1 | 2 | 8 | 6 |
| L — TD-35 publication, release and CI governance | 11 | 3 | 1 | 1 | 0 | 4 | 4 |
| M — Documentation alignment | 12 | 8 | 1 | 1 | 0 | 2 | 9 |
| N — Previously claimed fixes | 26 | 1 | 2 | 1 | 0 | 3 | 0 |

## Index

| id | dom | sev | status | title | root cause | WP |
|---|---|---|---|---|---|---|
| [QB-001](#qb-001) | A | S1 | `CONFIRMED-DEFECT` | Pipeline stage graph: failed upstream stages do not gate downstream stages (except 7 -> 8/8b) | RC-05 | WP-5 |
| [QB-002](#qb-002) | A | S2 | `CONFIRMED-DEFECT` | Opt-in stages 6b/8b/11b failures are not counted in the run verdict | RC-05 | WP-5 |
| [QB-003](#qb-003) | A | S3 | `CONFIRMED-DEFECT` | `\|\| true` in the dashboard commit swallows rebase and push failures | RC-05 | WP-5 |
| [QB-004](#qb-004) | A | S2 | `CONFIRMED-DEFECT` | Committed (deployed) workflows still publish with `gh release upload --clobber`; safe method exists only locally | RC-06 | OG-3 |
| [QB-005](#qb-005) | A | S3 | `CONFIRMED-DEFECT` | `monthly_backfill.yml` and `migrate_phase1.yml` are byte-identical duplicates (same display name, no schedule, no dependency install) | RC-14 | OG-7 |
| [QB-006](#qb-006) | A | S3 | `CONFIRMED-DEFECT` | `archive_articles.yml` carries the same display name as `daily.yml` and runs a stale subset of the daily job | RC-14 | OG-7 |
| [QB-007](#qb-007) | A | S2 | `PLAUSIBLE-DEFECT` | Concurrency: two groups for writers; CAS converts silent overwrite into whole-run loss; single-pending-slot cancellation in `marketlens-data-write` | RC-06 | OG-3 |
| [QB-008](#qb-008) | A | S3 | `IMPLEMENTED-OPT-IN` | `QUANT_PIT_PATH` opt-in gates (6b, 8b, 11b) | — | — |
| [QB-009](#qb-009) | A | S2 | `CONFIRMED-DEFECT` | Dispatch inputs interpolated directly into shell (`${{ inputs.* }}` with `eval`) | RC-15 | WP-1 |
| [QB-010](#qb-010) | A | S3 | `CONFIRMED-DEFECT` | Workflow hygiene: no `timeout-minutes` except pipeline.yml; actions pinned by tag; download runs on unpinned system python3 | RC-15 | WP-5 |
| [QB-011](#qb-011) | A | S3 | `CONFIRMED-DEFECT` | Secrets referenced (names only) and permission blocks | RC-15 | WP-5 |
| [QB-012](#qb-012) | A | n/a | `IMPLEMENTED-TESTED-STATIC` | daily.yml: archives pushed to main before publication; publication can then fail | — | — |
| [QB-013](#qb-013) | A | S0 | `CONFIRMED-DEFECT` | verify_phases.yml downloads the production database, then runs the unrestricted test suite on that runner | RC-02 | WP-1 |
| [QB-014](#qb-014) | A | S3 | `PLAUSIBLE-DEFECT` | Workflows run project scripts without installing requirements.txt | RC-15 | WP-5 |
| [QB-015](#qb-015) | A | S2 | `PLAUSIBLE-DEFECT` | No alerting when publication fails (TD-22) | RC-05 | WP-5 |
| [QB-016](#qb-016) | B | S3 | `ABSENT/NOT-IMPLEMENTED` | Production ingestion path is legacy run_daily -> `articles`; `src/news/*` never runs in production | RC-07 | OG-4 |
| [QB-017](#qb-017) | B | S3 | `IMPLEMENTED-TESTED-STATIC` | C1 archive durability fix (verified hand-off) — present in working tree, uncommitted | — | — |
| [QB-018](#qb-018) | B | S2 | `CONFIRMED-DEFECT` | Archiving proceeds even when the canonical sync failed (continue-on-error) -> rows leave `articles` before reaching `news_articles` | RC-05 | WP-5 |
| [QB-019](#qb-019) | B | S2 | `CONFIRMED-DEFECT` | Daily canonical sync rewrites `duplicate_of` when a group winner has been archived | RC-07 | WP-3 |
| [QB-020](#qb-020) | B | S2 | `CONFIRMED-DEFECT` | Cross-source corroboration is stored as duplication (`duplicate_of`, level TITLE_SOURCE_TIME) | RC-07 | WP-3 |
| [QB-021](#qb-021) | B | S2 | `CONFIRMED-DEFECT` | Legacy duplicate groups: per-run scope, random ids, size frozen at first sight, transitive same-source inflation | RC-07 | WP-3 |
| [QB-022](#qb-022) | B | S2 | `CONFIRMED-DEFECT` | URL-less articles collide on `url=''` and are silently dropped forever after the first | RC-07 | WP-3 |
| [QB-023](#qb-023) | B | S2 | `CONFIRMED-DEFECT` | Canonical URL is weak and source identity conflates provider with publisher | RC-07 | WP-3 |
| [QB-024](#qb-024) | B | S2 | `PLAUSIBLE-DEFECT` | Legacy `NewsDatabase.archive_old_articles` overwrites a corrupt archive with only the new batch | RC-01 | WP-2 |
| [QB-025](#qb-025) | B | S2 | `PLAUSIBLE-DEFECT` | Raw provider payloads are not retained; `reduce_database_size.py` would delete any after 14 days without archive | RC-01 | WP-2 |
| [QB-026](#qb-026) | B | S2 | `CONFIRMED-DEFECT` | Collectors have no retry/backoff/rate limiting; source outages are silent; Alpha Vantage multi-ticker query semantics unverified | RC-05 | WP-3 |
| [QB-027](#qb-027) | B | S2 | `CONFIRMED-DEFECT` | Google News backfill (the majority of the corpus) records the SEARCH QUERY as the source; no workflow runs it | RC-07 | WP-3 |
| [QB-028](#qb-028) | B | S1 | `BLOCKED-BY-DECISION` | Article timestamp provenance (collected_at / stored_at / ingested_at; Q3) | RC-04 | OG-4 |
| [QB-029](#qb-029) | B | S3 | `ABSENT/NOT-IMPLEMENTED` | Provider licensing / terms documentation gaps | RC-16 | OG-7 |
| [QB-030](#qb-030) | C | S2 | `CONFIRMED-DEFECT` | `EventRepository.save` INSERT OR REPLACE: what each re-save destroys | RC-01 | WP-2 |
| [QB-031](#qb-031) | C | S2 | `IMPLEMENTED-TESTED-STATIC` | D8 first-seen preservation in populate_events (report-content-v1) | — | — |
| [QB-032](#qb-032) | C | S1 | `BLOCKED-BY-DECISION` | NULL `events.ingestion_time` (TD-36): consumers tolerate it; none uses collection time as an availability bound | RC-04 | OG-4 |
| [QB-033](#qb-033) | C | S1 | `CONFIRMED-DEFECT` | PRIMARY participant decided by SQL row order (entity_id), not by the article; drives the event-study instrument | RC-07 | WP-3 |
| [QB-034](#qb-034) | C | S1 | `CONFIRMED-DEFECT` | Event type and attribute rules use raw substring matching; taxonomy docstring promises whole phrases | RC-08 | WP-3 |
| [QB-035](#qb-035) | C | S2 | `ABSENT/NOT-IMPLEMENTED` | Event time vs publication time: no event-time extraction; no look-ahead introduced by extraction | RC-04 | OG-1 |
| [QB-036](#qb-036) | C | S3 | `CONFIRMED-DEFECT` | N+1 entity query in populate_events live loader | RC-17 | WP-5 |
| [QB-037](#qb-037) | C | S1 | `CONFIRMED-DEFECT` | `article_entities` links carry no provenance and are built with today's registry; wrong links are never retracted | RC-07 | WP-3 |
| [QB-038](#qb-038) | C | S2 | `PLAUSIBLE-DEFECT` | Entity resolver: substring context disambiguation, weak "financial context" gate, name-derived entity ids | RC-08 | WP-3 |
| [QB-039](#qb-039) | C | S3 | `CONFIRMED-DEFECT` | Source credibility: static exact-name table; module claims it is not wired, but it is 20% of event confidence | RC-08 | WP-3 |
| [QB-040](#qb-040) | C | S2 | `BLOCKED-BY-DECISION` | TD-18: constant confidence components; `min_confidence=0.3` can never reject an event | RC-08 | OG-4 |
| [QB-041](#qb-041) | C | S3 | `IMPLEMENTED-TESTED-STATIC` | `_hydrate` child-row ordering fix (12 Nov) — verify only | — | — |
| [QB-042](#qb-042) | C | S2 | `CONFIRMED-DEFECT` | Report retention deletes when an archive file is only partially readable (fail-open) | RC-01 | WP-2 |
| [QB-043](#qb-043) | C | S2 | `CONFIRMED-DEFECT` | `populate_events.py --apply` timestamp rewriting vs D6/D8 — deployed vs working tree | RC-01 | OG-4 |
| [QB-044](#qb-044) | D | S2 | `CONFIRMED-DEFECT` | fusion_contradictions gains a fresh duplicate set on every run | RC-01 | WP-2 |
| [QB-045](#qb-045) | D | S2 | `CONFIRMED-DEFECT` | Review cases have `resolved` reset to 0 on every run | RC-01 | WP-2 |
| [QB-046](#qb-046) | D | S1 | `CONFIRMED-DEFECT` | Contradictions (including resolved ones) force CONTRADICTED/RETRACTED; resolution is never persisted or loaded | RC-01 | WP-2 |
| [QB-047](#qb-047) | D | S1 | `CONFIRMED-DEFECT` | Substring denial/cancellation/retraction markers produce false positives that force state and force merges | RC-08 | WP-3 |
| [QB-048](#qb-048) | D | S2 | `CONFIRMED-DEFECT` | fusion_timeline: occurred_at restamped every run AND stable key collapses distinct entries | RC-01 | OG-4 |
| [QB-049](#qb-049) | D | S1 | `CONFIRMED-DEFECT` | Identity registration makes every written id "protected": superseded report_set rows are never pruned and reports end up in two canonical events | RC-07 | OG-4 |
| [QB-050](#qb-050) | D | S2 | `PLAUSIBLE-DEFECT` | Nondeterministic candidate tie-break on uuid4 engine ids | RC-07 | WP-3 |
| [QB-051](#qb-051) | D | S1 | `PLAUSIBLE-DEFECT` | Q2 "unchanged decision" recipe is defeated by batch-order effects; changed decisions overwrite history | RC-01 | OG-4 |
| [QB-052](#qb-052) | D | S3 | `IMPLEMENTED-TESTED-STATIC` | C4 fail-closed on engine errors | — | — |
| [QB-053](#qb-053) | D | S3 | `IMPLEMENTED-TESTED-STATIC` | Scope C fusion input gate (TD-35 Stage 2) | — | — |
| [QB-054](#qb-054) | D | S2 | `CONFIRMED-DEFECT` | Idempotency of `fuse_events.py --apply` run twice | RC-01 | WP-2 |
| [QB-055](#qb-055) | D | S2 | `PLAUSIBLE-DEFECT` | Fingerprint scheme (opt-in) silently merges engine groups sharing a fingerprint | RC-07 | OG-4 |
| [QB-056](#qb-056) | D | S1 | `IMPLEMENTED-OPT-IN` | Fusion output is a current-state view; fused attributes used as "contemporaneous" features | RC-04 | OG-1 |
| [QB-057](#qb-057) | D | S3 | `CONFIRMED-DEFECT` | N+1 and quadratic loops in fusion | RC-17 | WP-5 |
| [QB-058](#qb-058) | D | S2 | `CONFIRMED-DEFECT` | Referential integrity of fusion tables not enforced | RC-12 | WP-5 |
| [QB-059](#qb-059) | E | S3 | `IMPLEMENTED-TESTED-STATIC` | price-basis-v1 and price_candle_vintages on incremental daily fetches | — | — |
| [QB-060](#qb-060) | E | S1 | `CONFIRMED-DEFECT` | Non-incremental daily fetch skips the vintage check AND ignores an open vintage, so bases mix through INSERT OR IGNORE | RC-10 | WP-3 |
| [QB-061](#qb-061) | E | S1 | `CONFIRMED-DEFECT` | Failed or forbidden provider fetches are recorded as covered and never retried (includes TD-25 SPY 403) | RC-10 | WP-3 |
| [QB-062](#qb-062) | E | S1 | `PLAUSIBLE-DEFECT` | A partial-day daily bar is stored as final and never replaced; it can also open a false basis break | RC-10 | WP-3 |
| [QB-063](#qb-063) | E | S1 | `PLAUSIBLE-DEFECT` | Minute bars have no basis check, and event studies merge them with daily bars | RC-10 | WP-3 |
| [QB-064](#qb-064) | E | S3 | `IMPLEMENTED-TESTED-STATIC` | pit-availability-v1 rule | — | — |
| [QB-065](#qb-065) | E | S3 | `IMPLEMENTED-TESTED-STATIC` | Calendar: timezone, DST, holidays, half-days | — | — |
| [QB-066](#qb-066) | E | S1 | `CONFIRMED-DEFECT` | Legacy pipeline consumers bypass the availability and basis rules | RC-04 | OG-1 |
| [QB-067](#qb-067) | E | S2 | `PLAUSIBLE-DEFECT` | Portfolio valuation and the backtest clock use the bar stamp, not availability | RC-10 | WP-3 |
| [QB-068](#qb-068) | E | S2 | `PLAUSIBLE-DEFECT` | Benchmark (SPY) daily handling: full refetch each run, and one tolerance breach freezes the benchmark | RC-10 | WP-3 |
| [QB-069](#qb-069) | E | S2 | `BLOCKED-BY-DECISION` | A basis break has no resolution path | RC-10 | OG-6 |
| [QB-070](#qb-070) | E | S2 | `PLAUSIBLE-DEFECT` | Operational IBKR minute bars are archived into price_candle_cache as research bars | RC-10 | WP-3 |
| [QB-071](#qb-071) | F | S1 | `CONFIRMED-DEFECT` | Legacy stage 5: price_before is the event-day close for intraday/pre-market events without minute bars (L1) | RC-04 | OG-1 |
| [QB-072](#qb-072) | F | S1 | `CONFIRMED-DEFECT` | Legacy pre-event volatility and volume baselines include the event session AND mix minute with daily bars (L2, L3, extended) | RC-04 | OG-1 |
| [QB-073](#qb-073) | F | S1 | `CONFIRMED-DEFECT` | Legacy dN windows cover N+1 sessions and have two lengths depending on event timing (L4) | RC-04 | OG-1 |
| [QB-074](#qb-074) | F | S1 | `CONFIRMED-DEFECT` | Legacy minute ("intraday_Nm") windows silently fall back to the next daily bar | RC-04 | OG-1 |
| [QB-075](#qb-075) | F | S1 | `CONFIRMED-DEFECT` | Stage 6 stamps legacy baseline statistics as point-in-time features (as_of = cutoff) | RC-04 | OG-1 |
| [QB-076](#qb-076) | F | S2 | `CONFIRMED-DEFECT` | Legacy labels are deleted and rewritten every run; L6 post-volatility drift; volatility labels never produced | RC-01 | OG-1 |
| [QB-077](#qb-077) | F | S1 | `CONFIRMED-DEFECT` | research_labels.measured_at for dN is the session START stamp, ~16 h before the close is published (C6 purge too permissive) | RC-04 | WP-4 |
| [QB-078](#qb-078) | F | S3 | `CONFIRMED-DEFECT` | Every event study and research observation is fully rebuilt each run, with N+1 query loops | RC-17 | WP-5 |
| [QB-079](#qb-079) | F | S2 | `PLAUSIBLE-DEFECT` | Stale child rows survive an event-study rewrite | RC-01 | WP-2 |
| [QB-080](#qb-080) | F | n/a | `IMPLEMENTED-OPT-IN` | pit-session-v1 / pit-study-v1 path: windows d1,d3,d5,d10 only; resolved/pending/excluded with named reasons; regular-hours and close-margin cutoffs excluded | — | — |
| [QB-081](#qb-081) | F | S3 | `IMPLEMENTED-OPT-IN` | Resolved-label immutability and pit_label_revisions are enforced in Python only; no UPDATE/DELETE path found | — | — |
| [QB-082](#qb-082) | F | S2 | `CONFIRMED-DEFECT` | pit_event_baselines (source of *_pit training features and the reaction-volume outcome) is rewritten every run without revision | RC-01 | WP-2 |
| [QB-083](#qb-083) | F | S1 | `PLAUSIBLE-DEFECT` | A resolved pit label stays tied to its original cutoff but training joins it to the observation's CURRENT cutoff and features | RC-13 | WP-4 |
| [QB-084](#qb-084) | F | S1 | `CONFIRMED-DEFECT` | Consumers: scheduled training reads research_labels (legacy) by default; pit labels only via opt-in 8b | RC-04 | OG-1 |
| [QB-085](#qb-085) | G | S3 | `IMPLEMENTED-TESTED-STATIC` | pit-features-v1 training/scoring parity | — | — |
| [QB-086](#qb-086) | G | n/a | `IMPLEMENTED-TESTED-STATIC` | compute_features.py PIT fix (C2) verified | — | — |
| [QB-087](#qb-087) | G | n/a | `IMPLEMENTED-TESTED-STATIC` | Walk-forward folds, embargo, exclusions, training-only preprocessing, determinism | — | — |
| [QB-088](#qb-088) | G | S1 | `CONFIRMED-DEFECT` | C6 purge in the single-split path uses raw measured_at (no +1 day), unlike walk-forward | RC-04 | WP-4 |
| [QB-089](#qb-089) | G | S1 | `CONFIRMED-DEFECT` | Baseline population parity and regression baselines (M2, M3); single split overstates the effective sample | RC-13 | WP-4 |
| [QB-090](#qb-090) | G | n/a | `IMPLEMENTED-TESTED-STATIC` | `unjudged` semantics and the TD-16 quality gate | — | — |
| [QB-091](#qb-091) | G | S3 | `ABSENT/NOT-IMPLEMENTED` | DECISION_STUMP declared but untrainable | RC-13 | WP-4 |
| [QB-092](#qb-092) | G | S2 | `CONFIRMED-DEFECT` | Feature stage applies availability but not bar finality (L5) or the price-basis guard | RC-04 | WP-3 |
| [QB-093](#qb-093) | G | S3 | `CONFIRMED-DEFECT` | LINEAR_REGRESSION parameters are stored as family "ridge_regression" | RC-13 | WP-4 |
| [QB-094](#qb-094) | G | S3 | `CONFIRMED-DEFECT` | BASELINE_RANDOM is a constant, not a random baseline | RC-13 | WP-4 |
| [QB-095](#qb-095) | G | S2 | `CONFIRMED-DEFECT` | `--experimental` selection takes the newest trained model regardless of verdict or label version | RC-09 | WP-4 |
| [QB-096](#qb-096) | G | S2 | `CONFIRMED-DEFECT` | Legacy and point-in-time models share one model identity (qualified_id) | RC-09 | WP-4 |
| [QB-097](#qb-097) | G | S2 | `ABSENT/NOT-IMPLEMENTED` | Calibration and drift monitoring have no scheduled caller | RC-12 | WP-5 |
| [QB-098](#qb-098) | G | S3 | `IMPLEMENTED-TESTED-STATIC` | Cost-aware usefulness is labelled a diagnostic, not a backtest | — | — |
| [QB-099](#qb-099) | G | S3 | `RESOLVED-SINCE-REPORT` | `_clean_rows` (TD-26): complete-case over the union of features | — | — |
| [QB-100](#qb-100) | G | n/a | `RESOLVED-SINCE-REPORT` | Averaging predictions across historical models (12 Nov §F Signals) | — | — |
| [QB-101](#qb-101) | G | S3 | `PLAUSIBLE-DEFECT` | The deployed model's feature set is selected on all rows and is never itself evaluated out of sample | RC-13 | WP-4 |
| [QB-102](#qb-102) | H | S1 | `RESOLVED-SINCE-REPORT` | One current prediction per specification and horizon | — | — |
| [QB-103](#qb-103) | H | S2 | `CONFIRMED-DEFECT` | P(up) - 0.5 is used for direction only; classifier-only candidates can never pass (strength None) | RC-11 | OG-7 |
| [QB-104](#qb-104) | H | S3 | `RESOLVED-SINCE-REPORT` | Probabilities excluded from expected return | — | — |
| [QB-105](#qb-105) | H | S2 | `CONFIRMED-DEFECT` | signal_id and identity hash use different version fields; strategy configuration version is lost | RC-09 | WP-4 |
| [QB-106](#qb-106) | H | S2 | `CONFIRMED-DEFECT` | Confidence ceiling vs downstream 0.40 floor: a single-specification regression signal can never be sized | RC-11 | OG-7 |
| [QB-107](#qb-107) | H | S2 | `RESOLVED-SINCE-REPORT` | Stale-at-birth suppression | — | — |
| [QB-108](#qb-108) | H | S3 | `RESOLVED-SINCE-REPORT` | --allow-small-sample keeps the caveat and the confidence halving | — | — |
| [QB-109](#qb-109) | H | S2 | `RESOLVED-SINCE-REPORT` | Save and supersede in one transaction | — | — |
| [QB-110](#qb-110) | H | S2 | `RESOLVED-SINCE-REPORT` | SignalEngine late-signal fix (C7) — verified; equal-cutoff gap remains | — | — |
| [QB-111](#qb-111) | H | S2 | `CONFIRMED-DEFECT` | Experimental predictions are not marked as such when persisted; signals consume them without a flag | RC-09 | WP-4 |
| [QB-112](#qb-112) | H | S3 | `PLAUSIBLE-DEFECT` | signals_as_of returns current lifecycle status and later backfills | RC-09 | WP-4 |
| [QB-113](#qb-113) | H | S2 | `PLAUSIBLE-DEFECT` | current_predictions horizon filter fails open on unknown label/spec | RC-09 | WP-4 |
| [QB-114](#qb-114) | H | S3 | `PLAUSIBLE-DEFECT` | evaluate_signals scores against legacy labels and replaces rows despite "never rewritten" | RC-01 | OG-1 |
| [QB-115](#qb-115) | I | S1 | `IMPLEMENTED-OPT-IN` | Outcome method v1 remains the scheduled default; v2 opt-in and gated | RC-04 | OG-2 |
| [QB-116](#qb-116) | I | S1 | `CONFIRMED-DEFECT` | Known v1 errors: reference offset for pre-market/intraday claims, unbounded gaps, cross-horizon and cross-target scoring | RC-04 | OG-2 |
| [QB-117](#qb-117) | I | S1 | `RESOLVED-SINCE-REPORT` | --rescore never overwrites settled rows, in every method version; revisions table | — | — |
| [QB-118](#qb-118) | I | S2 | `CONFIRMED-DEFECT` | Rescore "agreement" test ignores abnormal_return, error, MFE/MAE and inputs_digest | RC-01 | WP-2 |
| [QB-119](#qb-119) | I | S3 | `RESOLVED-SINCE-REPORT` | Model attribution in outcomes (formerly unordered contributions) — fixed; residual tie-key edge and live status | — | — |
| [QB-120](#qb-120) | I | S1 | `CONFIRMED-DEFECT` | Scheduled attribution freezes PENDING outcomes as UNKNOWN forever; recompute leaves two primaries | RC-01 | WP-2 |
| [QB-121](#qb-121) | I | S1 | `CONFIRMED-DEFECT` | Attribution identity omits outcome_method_version; dashboard pools versions and subject kinds | RC-09 | WP-4 |
| [QB-122](#qb-122) | I | S1 | `CONFIRMED-DEFECT` | Memory "unexpected" class uses whole-history cohort bands (point-in-time leak) | RC-13 | WP-4 |
| [QB-123](#qb-123) | I | S2 | `CONFIRMED-DEFECT` | Memory identity omits outcome method version; rows rewritten, not appended | RC-01 | WP-2 |
| [QB-124](#qb-124) | I | n/a | `IMPLEMENTED-TESTED-STATIC` | Memory is downstream-only (no write to models/thresholds) — static claim | — | — |
| [QB-125](#qb-125) | I | n/a | `IMPLEMENTED-TESTED-STATIC` | Experiment reproducibility and lineage (seed, fingerprint, data cutoff, cohort digest) | — | — |
| [QB-126](#qb-126) | I | S2 | `CONFIRMED-DEFECT` | code_version records the HEAD commit and ignores the dirty working tree | RC-09 | WP-4 |
| [QB-127](#qb-127) | I | S2 | `PLAUSIBLE-DEFECT` | Experiment cache key excludes code version | RC-09 | WP-4 |
| [QB-128](#qb-128) | I | n/a | `IMPLEMENTED-TESTED-STATIC` | Challenger lifecycle and human gate | — | — |
| [QB-129](#qb-129) | I | S1 | `PLAUSIBLE-DEFECT` | Challenger contamination: evaluated on the trailing holdout of the same record; reuse barely counted; text asserts "never selected on it" | RC-13 | WP-4 |
| [QB-130](#qb-130) | I | S2 | `CONFIRMED-DEFECT` | Window-use ledger keys exact day strings; overlapping windows count as fresh | RC-13 | WP-4 |
| [QB-131](#qb-131) | I | S2 | `PLAUSIBLE-DEFECT` | Protected-window check fails open on missing bounds; no window declared by default; D20 protection not mirrored | RC-13 | WP-4 |
| [QB-132](#qb-132) | I | S2 | `PLAUSIBLE-DEFECT` | Leakage guard allows unknown fields; `quality` and `model_status` classed as decision-time | RC-13 | WP-4 |
| [QB-133](#qb-133) | I | n/a | `IMPLEMENTED-TESTED-STATIC` | Autoresearch, experiments and challengers cannot change production config, models, thresholds, risk or execution (no S0 path) | — | — |
| [QB-134](#qb-134) | I | S3 | `IMPLEMENTED-TESTED-STATIC` | Model promotion governance | — | — |
| [QB-135](#qb-135) | I | S3 | `IMPLEMENTED-TESTED-STATIC` | Adaptive layer is shadow-only; flags are informational, not enforced | — | — |
| [QB-136](#qb-136) | I | S1 | `RESOLVED-SINCE-REPORT` | C3 outcome fix (per-subject bar cache) — static verification | — | — |
| [QB-137](#qb-137) | J | S0 | `CONFIRMED-DEFECT` | Intake falls back to the full TARGET quantity for any approved intent whose delta was dropped, re-ordering positions already held or pending | RC-11 | WP-1 |
| [QB-138](#qb-138) | J | S2 | `CONFIRMED-DEFECT` | Approval binding: intake checks the decision's state, not that the intent belongs to it; no expiry, account, strategy or single-use binding | RC-03 | WP-1 |
| [QB-139](#qb-139) | J | S3 | `IMPLEMENTED-OPT-IN` | Workflows cannot reach a real broker; paper-session/trading-loop workflows are dispatch-only, mock transport forced | — | — |
| [QB-140](#qb-140) | J | S3 | `PLAUSIBLE-DEFECT` | Kill switch / mode read at cycle start only; not re-checked immediately before submission | RC-03 | WP-1 |
| [QB-141](#qb-141) | J | S3 | `CONFIRMED-DEFECT` | Health inputs `risk_known` and `database_ok` are hard-coded True | RC-03 | WP-1 |
| [QB-142](#qb-142) | J | S1 | `CONFIRMED-DEFECT` | SHORT signals are sized with a POSITIVE target weight: risk projects them as longs; backtest and paper BUY on short signals | RC-11 | WP-1 |
| [QB-143](#qb-143) | J | S2 | `CONFIRMED-DEFECT` | Concentration, volatility and drawdown are measured on the PRE-trade book, not the projected one | RC-11 | WP-1 |
| [QB-144](#qb-144) | J | S2 | `PLAUSIBLE-DEFECT` | Skipped measured-risk scopes never downgrade a HARD constraint to INSUFFICIENT_DATA (latent) | RC-03 | WP-1 |
| [QB-145](#qb-145) | J | S2 | `PLAUSIBLE-DEFECT` | Risk engine has no cash/funding check; leverage cap 1.5 allows margin-sized targets for a cash account | RC-11 | OG-7 |
| [QB-146](#qb-146) | J | S2 | `PLAUSIBLE-DEFECT` | Paper session ignores working orders when sizing: a resting order is re-ordered on the next tick | RC-11 | WP-1 |
| [QB-147](#qb-147) | J | S2 | `CONFIRMED-DEFECT` | Paper `--pause`, `--stop` and `--emergency-stop` are not durable | RC-03 | WP-1 |
| [QB-148](#qb-148) | J | S3 | `IMPLEMENTED-OPT-IN` | Backtest order timing: fills strictly after the decision; SAME_BAR_CLOSE is opt-in and warned | — | — |
| [QB-149](#qb-149) | J | S3 | `IMPLEMENTED-OPT-IN` | Backtest costs, corporate actions, survivorship, benchmark: modelled and disclosed as warnings | — | — |
| [QB-150](#qb-150) | J | S2 | `PLAUSIBLE-DEFECT` | Loop P&L agreement compares account-wide broker P&L with our-fills-only local P&L at an absolute $0.01 tolerance, ignoring fees and FX | RC-11 | WP-1 |
| [QB-151](#qb-151) | J | S3 | `IMPLEMENTED-TESTED-STATIC` | Real-money gates and TradingMode fail closed; the environment is a brake only | — | — |
| [QB-152](#qb-152) | J | S2 | `IMPLEMENTED-TESTED-STATIC` | Recovery: idempotency restore, in-flight orders marked UNKNOWN, cycle claims; partial fills tracked via remaining quantity | — | — |
| [QB-153](#qb-153) | J | S3 | `ABSENT/NOT-IMPLEMENTED` | Legacy `src/backtest_engine.py` and `src/portfolio_simulator.py` (used by `run_daily.py`) not examined | — | — |
| [QB-154](#qb-154) | J | S3 | `RESOLVED-SINCE-REPORT` | TD-01 (risk decisions could not reach execution) is marked FIXED: confirmed for the loop, with the binding gaps above | — | — |
| [QB-155](#qb-155) | J | S0 | `CONFIRMED-DEFECT` | Durable kill switch and trading mode are not consulted by run_ibkr.py / run_execution.py / run_operations.py (order path bypasses two gates) | RC-03 | WP-1 |
| [QB-156](#qb-156) | J | S0 | `CONFIRMED-DEFECT` | Risk approval at the CLI boundary binds only the instrument; not side, quantity, price, age, account, strategy, single use; decision_id not recorded on the order | RC-03 | WP-1 |
| [QB-157](#qb-157) | J | S0 | `CONFIRMED-DEFECT` | `--dry-run` does not stop submission; run_ibkr.py `--dry-run --submit --allow-paper-orders` sends the order to IBKR and writes the DB | RC-02 | WP-1 |
| [QB-158](#qb-158) | J | S3 | `CONFIRMED-DEFECT` | Cancel finalised on acknowledgement | RC-03 | WP-1 |
| [QB-159](#qb-159) | J | S0 | `CONFIRMED-DEFECT` | No paper-account verification on the order path: "paper" is a self-declared label, the gateway session decides the real account | RC-03 | WP-1 |
| [QB-160](#qb-160) | J | S2 | `CONFIRMED-DEFECT` | One CLI flag opens two "independent" gates (`--allow-paper-orders` overrides IBKR_PAPER_ORDERING_ENABLED and grants PAPER_EXECUTION) | RC-03 | WP-1 |
| [QB-161](#qb-161) | J | S2 | `PLAUSIBLE-DEFECT` | Capture read-only guard is incomplete: public `transport.request()` passes through; ContractResolver keeps the unwrapped transport | RC-03 | WP-1 |
| [QB-162](#qb-162) | J | S3 | `CONFIRMED-DEFECT` | run_ibkr.py registers the MOCK account id on the real transport when IBKR_ACCOUNT_ID is unset | RC-03 | WP-1 |
| [QB-163](#qb-163) | J | S2 | `CONFIRMED-DEFECT` | Real IBKR account identifiers committed in tracked source and printed to stdout | RC-15 | WP-1 |
| [QB-164](#qb-164) | J | S2 | `PLAUSIBLE-DEFECT` | Ambiguous transport failures after the request was sent are classified as REJECTED, not UNKNOWN | RC-03 | WP-1 |
| [QB-165](#qb-165) | J | S2 | `CONFIRMED-DEFECT` | IBKR order-confirmation questions are auto-confirmed without inspection | RC-03 | WP-1 |
| [QB-166](#qb-166) | J | S3 | `CONFIRMED-DEFECT` | Configuration parsing: invalid numeric env values silently fall back to defaults | RC-15 | WP-1 |
| [QB-167](#qb-167) | J | S2 | `CONFIRMED-DEFECT` | Unknown-order resolution declares FAILED ("it cannot fill") when the lookup by client id simply misses | RC-03 | WP-1 |
| [QB-168](#qb-168) | J | S2 | `PLAUSIBLE-DEFECT` | Mock (CI) execution history is written into the canonical database under broker_id "ibkr" | RC-02 | WP-1 |
| [QB-169](#qb-169) | J | S3 | `CONFIRMED-DEFECT` | Restore loads only the newest 10,000 orders; older idempotency keys and old in-flight orders are lost | RC-03 | WP-1 |
| [QB-170](#qb-170) | J | S2 | `PLAUSIBLE-DEFECT` | Double submission across processes/DB copies; no venue-side duplicate check | RC-03 | WP-1 |
| [QB-171](#qb-171) | J | S2 | `CONFIRMED-DEFECT` | A fresh ledger and full capital per process in run_execution.py (paper venue forgets positions and cash) | RC-03 | WP-1 |
| [QB-172](#qb-172) | J | S2 | `CONFIRMED-DEFECT` | Intent expiry (`expires_at`) is carried but never enforced at the execution boundary | RC-03 | WP-1 |
| [QB-173](#qb-173) | J | S2 | `CONFIRMED-DEFECT` | IBKRGateway.quote ignores IBKR's realtime/delayed marker: delayed data is reported AVAILABLE and "fresh enough to trade on" | RC-16 | WP-1 |
| [QB-174](#qb-174) | J | S2 | `BLOCKED-BY-DECISION` | Capture records no account identity; whether a LIVE session may block or feed read-only capture is an open owner decision (options a/b/c) | RC-16 | OG-5 |
| [QB-175](#qb-175) | J | S2 | `PLAUSIBLE-DEFECT` | No separation between read-only and order-capable broker sessions; the guard is per process object only | RC-03 | WP-1 |
| [QB-176](#qb-176) | J | S2 | `PLAUSIBLE-DEFECT` | Capture clock-skew detection is one-sided; "venue time" is the gateway's `_updated` cache stamp | RC-16 | WP-1 |
| [QB-177](#qb-177) | J | S3 | `PLAUSIBLE-DEFECT` | Request pacing is per process; capture, loop and CLIs on one gateway do not share a budget; snapshot subscriptions are never released | RC-16 | WP-1 |
| [QB-178](#qb-178) | J | S3 | `IMPLEMENTED-TESTED-STATIC` | Capture retention: bars pruned only after a research copy exists (correct); market_data_cycles pruned unconditionally after 30 days | — | — |
| [QB-179](#qb-179) | J | S3 | `PLAUSIBLE-DEFECT` | Market-data billing exposure is controlled only in the validation tool; capture has no cost ceiling or account attribution | RC-16 | OG-5 |
| [QB-180](#qb-180) | J | S3 | `CONFIRMED-DEFECT` | Production script imports the tests package | RC-15 | WP-1 |
| [QB-181](#qb-181) | J | S3 | `IMPLEMENTED-TESTED-STATIC` | Partial fills, over-fills, broker as authority for fills | — | — |
| [QB-182](#qb-182) | J | S2 | `IMPLEMENTED-TESTED-STATIC` | Capture write guard on the named gateway/transport methods | — | — |
| [QB-183](#qb-183) | J | S3 | `IMPLEMENTED-OPT-IN` | Capture reconnect and session boundaries | — | — |
| [QB-184](#qb-184) | K | S3 | `RESOLVED-SINCE-REPORT` | Schema catalogue headline reproduces exactly (227 declarations / 225 names / 44 files) | — | — |
| [QB-185](#qb-185) | K | S3 | `RESOLVED-SINCE-REPORT` | Catalogue vs code sample (>=20 tables incl. critical): keys match; catalogue hides that version columns are not in the keys | — | — |
| [QB-186](#qb-186) | K | S3 | `IMPLEMENTED-OPT-IN` | Schema drift: `event_evidence` declared twice with different shapes | — | — |
| [QB-187](#qb-187) | K | S2 | `CONFIRMED-DEFECT` | FK inventory: 7 executable REFERENCES clauses (docs say 9); no production connection enables `PRAGMA foreign_keys` | RC-12 | WP-5 |
| [QB-188](#qb-188) | K | S2 | `CONFIRMED-DEFECT` | Parent/child relations without FK; orphan checker exists but is unscheduled and non-gating (TD-27) | RC-12 | WP-5 |
| [QB-189](#qb-189) | K | S2 | `PLAUSIBLE-DEFECT` | No WAL / busy_timeout / shared connection factory for the pipeline database | RC-12 | WP-2 |
| [QB-190](#qb-190) | K | S3 | `IMPLEMENTED-TESTED-STATIC` | `model_evaluations` table rebuild: the one non-additive forward migration (contradiction #6) — guarded, but commits the caller's pending work | — | WP-4 |
| [QB-191](#qb-191) | K | S1 | `PLAUSIBLE-DEFECT` | `research_features` has no version in its key; compute_features deletes and rewrites an observation's features every run with no revision trail | RC-01 | WP-2 |
| [QB-192](#qb-192) | K | S1 | `CONFIRMED-DEFECT` | build_research_observations deletes ALL `research_labels` of an observation, including labels written by other stages | RC-01 | WP-2 |
| [QB-193](#qb-193) | K | S2 | `PLAUSIBLE-DEFECT` | `predictions` has no natural-key UNIQUE; `--rescore` creates duplicates; INSERT OR REPLACE there is effectively a plain INSERT | RC-01 | WP-2 |
| [QB-194](#qb-194) | K | S0 | `CONFIRMED-DEFECT` | Pipeline scripts default `--db` to the protected `data/marketlens.db`, and "dry run" is not read-only | RC-02 | WP-1 |
| [QB-195](#qb-195) | K | S2 | `PLAUSIBLE-DEFECT` | `execution_fills`: INSERT OR REPLACE over a UNIQUE idempotency index, and a fallback fill_id shared by all fills of an order | RC-01 | WP-2 |
| [QB-196](#qb-196) | K | S2 | `PLAUSIBLE-DEFECT` | Other INSERT OR REPLACE sites that overwrite governance/history records | RC-01 | WP-2 |
| [QB-197](#qb-197) | K | S2 | `PLAUSIBLE-DEFECT` | Data-access contracts: tables written by several modules with different conflict policies | RC-01 | WP-2 |
| [QB-198](#qb-198) | L | S2 | `BLOCKED-BY-DECISION` | GitHub runner pushes to the ledger branch use the job token; protection of `db-publication-ledger` is a manual prerequisite that is not verifiable here | RC-06 | OG-3 |
| [QB-199](#qb-199) | L | n/a | `IMPLEMENTED-TESTED-STATIC` | Publication protocol core (content-addressed asset, SHA-256 verify, hash-chained ledger, CAS non-force push) | — | — |
| [QB-200](#qb-200) | L | S2 | `BLOCKED-BY-DECISION` | Unbounded growth of immutable release assets; no retention policy; GitHub per-release asset limits | RC-06 | OG-3 |
| [QB-201](#qb-201) | L | S3 | `PLAUSIBLE-DEFECT` | Ledger timestamps must be non-decreasing across different runners' clocks | RC-06 | OG-3 |
| [QB-202](#qb-202) | L | S0 | `CONFIRMED-DEFECT` | CI test suite (tests.yml) reads the protected ledger on every push to main and every pull request | RC-02 | WP-1 |
| [QB-203](#qb-203) | L | S3 | `CONFIRMED-DEFECT` | Ledger provenance: `workflow` holds the display name (ambiguous for duplicated names) and no code commit is recorded | RC-06 | WP-5 |
| [QB-204](#qb-204) | L | S2 | `BLOCKED-BY-DECISION` | TD-35 authorization layers are conflated across reports: architecture approved, implementation exists locally, deployment not authorized | RC-06 | OG-3 |
| [QB-205](#qb-205) | L | S2 | `BLOCKED-BY-DECISION` | B-1, B-2, B-3, B-6 (TD-35 adoption blockers) still open | RC-06 | OG-3 |
| [QB-206](#qb-206) | L | n/a | `IMPLEMENTED-TESTED-STATIC` | B-4 (durability evidence before state) and B-5 (legacy bootstrap retired): closure confirmed from code and test source | — | — |
| [QB-207](#qb-207) | L | S3 | `ABSENT/NOT-IMPLEMENTED` | Proposed TD-37 / TD-38 / TD-39 are not registered | RC-06 | OG-3 |
| [QB-208](#qb-208) | M | S2 | `CONFIRMED-DEFECT` | Catalogue §5 "Immutable and append-only records" presents working-tree-only guards as enforced, without deployment status | RC-14 | WP-5 |
| [QB-209](#qb-209) | M | S2 | `CONFIRMED-DEFECT` | Contradiction #10 re-verified, plus concrete wrong claims in the root README | RC-14 | WP-5 |
| [QB-210](#qb-210) | M | S0 | `CONFIRMED-DEFECT` | Root README "local run" section instructs unsafe steps | RC-02 | WP-1 |
| [QB-211](#qb-211) | M | S3 | `RESOLVED-SINCE-REPORT` | docs/quanonic runbooks: no unsafe step found; one fail-open gap | — | — |
| [QB-212](#qb-212) | M | S3 | `PROTECTED/INACCESSIBLE` | Contradiction #14 (T6B/T7/run #19 artifacts not on this laptop; hard-coded source-profile paths) | — | — |
| [QB-213](#qb-213) | M | S3 | `CONFIRMED-DEFECT` | Catalogue additive-migration count ("10 such statements under src/data_access/") does not match code | RC-14 | WP-5 |
| [QB-214](#qb-214) | N | S2 | `PLAUSIBLE-DEFECT` | Publication retry can report a landed push as a lost CAS race (exit 4) | RC-06 | OG-3 |
| [QB-215](#qb-215) | N | S2 | `BLOCKED-BY-DECISION` | Every claimed fix is uncommitted; workflows depend on untracked files | RC-06 | OG-3 |
| [QB-216](#qb-216) | N | S0 | `CONFIRMED-DEFECT` | Protected-DB guards are "skip if absent", so the full suite reads protected DBs on any machine that holds them | RC-02 | WP-1 |
| [QB-217](#qb-217) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C1 archive durability (verified atomic hand-off, idempotent, chunked delete; archives pushed before publication) | — | — |
| [QB-218](#qb-218) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C2 scheduled feature stage applies pit-availability-v1; event history excludes the event itself | — | — |
| [QB-219](#qb-219) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C3 outcome measurement per subject, horizon must elapse, PENDING when no candle, per-instrument clock | — | — |
| [QB-220](#qb-220) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C4 fusion fails closed on engine errors (exit 1, no canonical write) | — | — |
| [QB-221](#qb-221) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C5 stage 6 deletes only its own feature rows; training only if stage 7 succeeded | — | — |
| [QB-222](#qb-222) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C6 training-label purge exists but only on the --validation single path | — | — |
| [QB-223](#qb-223) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C7 one active signal per strategy and instrument; late arrival stored superseded | — | — |
| [QB-224](#qb-224) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C8 run_execution.py refuses an approved decision that approved no change | — | — |
| [QB-225](#qb-225) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | C9 EventRepository._hydrate orders child rows by key | — | — |
| [QB-226](#qb-226) | N | S2 | `PLAUSIBLE-DEFECT` | C10 publication push-outcome classification (contains, push_refused, lost response, durability run selection) | RC-06 | OG-3 |
| [QB-227](#qb-227) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | Q1 pit-availability-v1 candle availability rule | — | — |
| [QB-228](#qb-228) | N | n/a | `IMPLEMENTED-OPT-IN` | Q2 pit-session-v1 label definition reused unchanged; d20 never produced | — | OG-1 |
| [QB-229](#qb-229) | N | n/a | `IMPLEMENTED-OPT-IN` | Q3 pit-study-v1 + build_pit_labels; resolved labels immutable; differences to pit_label_revisions | — | OG-1 |
| [QB-230](#qb-230) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | Q4 price-basis-v1 / price_candle_vintages (break kept aside, benchmark checked, read guard) | — | — |
| [QB-231](#qb-231) | N | n/a | `IMPLEMENTED-OPT-IN` | Q5 pit-features-v1 / all-numeric-v1 feature policies shared by training and scoring | — | OG-1 |
| [QB-232](#qb-232) | N | n/a | `IMPLEMENTED-OPT-IN` | Q6 outcome method v2 + outcome_measurement_revisions; settled rows immutable | — | OG-2 |
| [QB-233](#qb-233) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | Q7 walk-forward-v1 is the scheduled default; no fold means unjudged | — | — |
| [QB-234](#qb-234) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | Q8 eval-contract-v1 (separate metrics, seeded cluster bootstrap, Bonferroni, cost-aware diagnostic) | — | — |
| [QB-235](#qb-235) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | Q9 M2–M5: one scoring population, regression baselines, predict skips in-sample rows | — | — |
| [QB-236](#qb-236) | N | n/a | `IMPLEMENTED-OPT-IN` | Q10 pit-baseline-v1 isolated research baseline (refuses without authorization and protected window) | — | — |
| [QB-237](#qb-237) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | Q11 signal changes S1–S6 (one prediction per spec, classifier direction, caveat kept, born-expired suppression, history conflict, one transaction) | — | — |
| [QB-238](#qb-238) | N | n/a | `IMPLEMENTED-OPT-IN` | Q12 opt-in steps 6b/8b/11b gated on vars.QUANT_PIT_PATH == 'enabled' | — | OG-1 |
| [QB-239](#qb-239) | N | n/a | `IMPLEMENTED-TESTED-STATIC` | Q13 NYSE holiday table cached per year | — | — |
| [QB-240](#qb-240) | K | S3 | `PLAUSIBLE-DEFECT` | cache_price_candles store_candles/store_vintage report len(rows), not rows inserted (INSERT OR IGNORE overstates writes) | RC-12 | WP-5 |
| [QB-241](#qb-241) | K | S2 | `PLAUSIBLE-DEFECT` | signals.signal_identity_hash is indexed but not UNIQUE; idempotency relies on an application check (TOCTOU with two writers) | RC-01 | WP-2 |
| [QB-242](#qb-242) | K | n/a | `IMPLEMENTED-TESTED-STATIC` | Status rows: price_candle_cache first-writer-wins within tolerance is by design (price-basis-v1); canonical identity ROLLBACK_STATEMENTS drop tables only as a documented rollback helper | — | — |
| [QB-243](#qb-243) | M | S3 | `CONFIRMED-DEFECT` | Open-decision register is counted as 13 decisions; it contains 12 B-* sections plus an 'other open items' block | RC-14 | WP-5 |
| [QB-244](#qb-244) | M | S3 | `CONFIRMED-DEFECT` | Register entry of 2026-11-13 is titled opt-in, but walk-forward, price-basis-v1 and the signal fixes become the scheduled default on merge | RC-14 | WP-5 |
| [QB-245](#qb-245) | M | S3 | `CONFIRMED-DEFECT` | TD-29/TD-30/TD-31 were never updated by reference after the 12 and 13 Nov fixes | RC-14 | WP-5 |
| [QB-246](#qb-246) | M | S3 | `CONFIRMED-DEFECT` | TD-20 still lists a production switch to fingerprint as an owner option, which D3 now excludes | RC-14 | WP-5 |
| [QB-247](#qb-247) | M | S3 | `ABSENT/NOT-IMPLEMENTED` | Mission brief cites handover §5.14, which does not exist (master handover has sections 1–10); §8–§9 used instead | RC-14 | — |
| [QB-248](#qb-248) | L | S3 | `CONFIRMED-DEFECT` | TD-23 dashboard publishes non-strict JSON (NaN/Infinity allowed) | RC-12 | WP-5 |
| [QB-249](#qb-249) | G | S1 | `CONFIRMED-DEFECT` | TD-34 FeatureEngine cache key omits context metadata (event.novelty_365d can be served from another context) | RC-13 | WP-4 |
| [QB-250](#qb-250) | E | S2 | `PLAUSIBLE-DEFECT` | TD-33 verifier NYSE calendar table ends 2026-12-31 (deadline about six weeks away) | RC-10 | WP-3 |
| [QB-251](#qb-251) | K | S3 | `PLAUSIBLE-DEFECT` | TD-09 six unused feature tables remain declared | RC-14 | WP-5 |
| [QB-252](#qb-252) | M | S3 | `PLAUSIBLE-DEFECT` | TD-28 historical recovery procedure exists and is unused/undocumented for operators | RC-14 | WP-5 |
| [QB-253](#qb-253) | I | S2 | `PLAUSIBLE-DEFECT` | Audit finding experiments.duplicate_comparisons: 18 never investigated | RC-13 | WP-4 |
| [QB-254](#qb-254) | G | S2 | `PLAUSIBLE-DEFECT` | compute_features resolves the archive as <dirname(--db)>/archives; with a DB outside the repo news features become near-null while reporting success | RC-02 | WP-3 |
| [QB-255](#qb-255) | G | S3 | `PLAUSIBLE-DEFECT` | technical.rsi_14 documented as Wilder's RSI but reported implemented unsmoothed | RC-14 | WP-4 |
| [QB-256](#qb-256) | C | S3 | `PLAUSIBLE-DEFECT` | T5 archive scan: --limit/--since bound only the active query, not archived rows | RC-17 | WP-5 |

## Domain A — Architecture, pipeline orchestration and workflows

### QB-001

**Pipeline stage graph: failed upstream stages do not gate downstream stages (except 7 -> 8/8b)**

| Field | Value |
|---|---|
| source_refs | raw:AL-01; raw:HI-20 — new; 12Nov §C10 (pipeline orchestration) \| merged HI-20: architectural decision "a consumer of an upstream stage fails closed on that stage's reported errors" (TD 2026-11-12) |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/pipeline.yml:143-347, 205-228, 243-264 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in .github/workflows/pipeline.yml, scripts/predict.py] \| HI-20: .github/workflows/pipeline.yml:261-264, 285-288, 299-302, 314-317, 339-342 |
| failure_scenario | Every stage is `continue-on-error: true` with the implicit `if: success()`; only stage 8/8b test `steps.s07.outcome == 'success'`. If stage 7 (compute features) fails part-way, stage 8 is skipped (correct) but stage 9 still scores current observations against the feature table the comment at 212-214 calls untrustworthy, stage 10 turns those predictions into signals, stage 11 measures them, and the whole DB is then published (351-366). Same pattern: stage 2 populate fails -> 3 fuse runs on the previous event set; stage 5/6 fail -> 6b/7 run on stale studies/observations. Whether the partial table is actually inconsistent depends on each script's transaction boundaries (not verified per script). \| HI-20: if step 11 fails, step 12 attributes yesterday's outcomes, 13 builds memory and 14/15 mine it, with no marker that inputs are stale. No upstream-status check was found in attribute_errors.py/build_memory.py in this sweep (not exhaustively searched). |
| root_cause_id | RC-05 |
| severity | S1 |
| depends_on | AL-02 (publication after partial run), AL-03 (summary exit semantics) |
| downstream_effects | see depends_on |
| owner_gate | none (pipeline design); no D1-D10 conflict |
| proposed_fix | add `if: steps.s07.outcome == 'success'` (or `!= 'failure'`) to s09; propagate to s10 (`steps.s09.outcome == 'success'`), s11 on s10; gate s03 on s02, s06 on s05, s07 on s06; mark skipped-by-dependency distinctly in the summary. |
| closure_criterion | every stage that consumes the output of stage N has an `if:` that is false when stage N's outcome is `failure`; a static YAML check (test parsing pipeline.yml) asserts the dependency table. |
| required_tests | hermetic YAML-parse test (stdlib/yaml on the workflow text) asserting the `if:` conditions of s03, s06, s07, s09, s10, s11 reference their upstream outcome. |
| work_package | WP-5 |

### QB-002

**Opt-in stages 6b/8b/11b failures are not counted in the run verdict**

| Field | Value |
|---|---|
| source_refs | raw:AL-02 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/pipeline.yml:401-403, 413-423 [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | With `vars.QUANT_PIT_PATH == 'enabled'`, if 6b (PIT labels) or 11b (outcome method v2) fails while all legacy stages succeed and publish succeeds, `FAILED=0` and the job exits 0 (green). The failure is only visible in the summary table row. A silent failure of the corrected methodology path is exactly what the opt-in is meant to evaluate. |
| root_cause_id | RC-05 |
| severity | S2 |
| depends_on | AL-10 (opt-in gate) |
| downstream_effects | see depends_on |
| owner_gate | QUANT_PIT_PATH enablement is an owner decision (CLAUDE.md); fix itself needs none |
| proposed_fix | include s06b, s08b, s11b in the FAILED loop (skipped outcomes already ignored). |
| closure_criterion | pipeline.yml loop lists all 19 stage ids; YAML-parse test checks the set of ids in the loop equals the set of `id: s*` steps. |
| required_tests | static workflow-parse test as above. |
| work_package | WP-5 |

### QB-003

**`|| true` in the dashboard commit swallows rebase and push failures**

| Field | Value |
|---|---|
| source_refs | raw:AL-03 — 12Nov §F (`\|\| true` row); TD register `\|\| true` |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/pipeline.yml:368-377 (HEAD: pipeline.yml:342-345 same pattern) [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml] |
| failure_scenario | If `git pull --rebase` conflicts on docs/index.html (daily.yml commits `docs/` three times a day), the rebase is left in progress, `git push` then fails (or pushes nothing), both swallowed; the step is green and the Report step does not show this step's outcome. The published DB and the committed dashboard silently diverge until a later run. `git add docs/index.html \|\| true` also hides a missing file (dashboard stage 16 failure already counted separately). Only docs/index.html is staged; any other file build_dashboard.py writes is not committed by this workflow (not verified which files it writes). |
| root_cause_id | RC-05 |
| severity | S3 |
| depends_on | none on DB integrity (publish precedes it) |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | give the step an `id`, drop `\|\| true` on pull/push (use the daily.yml rebase-or-abort pattern restricted to regenerated files), add its outcome to the Report table. |
| closure_criterion | no `\|\| true` on `git pull`/`git push` in pipeline.yml; Report table includes the dashboard-commit outcome. |
| required_tests | static workflow-parse test forbidding `\|\| true` after `git push`/`git pull` in workflows. |
| work_package | WP-5 |

### QB-004

**Committed (deployed) workflows still publish with `gh release upload --clobber`; safe method exists only locally**

| Field | Value |
|---|---|
| source_refs | raw:AL-04; raw:KM-19 — TD-19, TD-35 (scope B), 12Nov §F `--clobber` \| merged KM-19: `git show HEAD:.github/workflows/<f>` for all 26 files; worktree pipeline.yml:362, daily.yml:154, train_models.yml:86 (comments only); OPERATIONS_AND_RUNBOOKS.md:51-53, 102 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | HEAD:.github/workflows/daily.yml:154-155; HEAD:pipeline.yml:324-325; HEAD:archive_articles.yml:135; HEAD:{backfill_article_entities 116, build_event_studies 91, build_research_observations 99, cache_price_candles 106, compute_features 94, evaluate_signals 76, fuse_events 99, generate_signals 109, migrate_phase1 59, monthly_backfill 59, populate_events 112, predict 120, reduce_db_size 62, run_paper_session 161, run_trading_loop 164, train_models 93, migrate_db_to_release 64}; working tree: all writers call scripts/db_publication.py publish (no `--clobber` anywhere outside comments) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] \| KM-19: 24 of 26 committed workflows contain `--clobber` (1-5 occurrences each); in the working tree `--clobber` appears only in comments (e.g. pipeline.yml:362) and the publish step uses `scripts/db_publication.py publish` (pipeline.yml:366, daily.yml:158). OPERATIONS R4 states this correctly. |
| failure_scenario | At HEAD (what GitHub runs), daily.yml is in concurrency group `marketlens-daily-pipeline`, every other writer in `marketlens-data-write`. A manual research run overlapping a daily run: both download the same `db-latest/marketlens.db`, both `--clobber` (delete-then-upload); the last finisher silently overwrites the other's work, and during the delete window a concurrent download gets 404 (incident documented in archive_articles.yml:22-32). Lost rows from the overwritten run are irreproducible when they are collected news. \| KM-19: deployed behaviour = last-writer-wins replacement of the single `db-latest` asset (TD-19/TD-21): two workflows overlapping lose one run's writes. |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | AL-05 (deployment ordering of the fix), AL-12..AL-18 (new protocol) |
| downstream_effects | see depends_on |
| owner_gate | deployment authorization (TD-35 Stage 0 vs Stage 1/2, see AL-21); bootstrap prerequisites (B-items) |
| proposed_fix | commit the scope-B workflows together with scripts/db_publication.py and src/pipeline/ after owner authorization and bootstrap (AL-05). |
| closure_criterion | `git ls-tree HEAD` workflows contain no `release upload ... --clobber`; every committed writer calls `db_publication.py publish`. |
| required_tests | static test over `.github/workflows/*.yml` asserting no `--clobber` and that every `contents: write` workflow touching data/marketlens.db uses db_publication.py. |
| work_package | OG-3 |

### QB-005

**`monthly_backfill.yml` and `migrate_phase1.yml` are byte-identical duplicates (same display name, no schedule, no dependency install)**

| Field | Value |
|---|---|
| source_refs | raw:AL-07; raw:KM-20 — new (pre-flight hash VERIFIED) \| merged KM-20: .github/workflows/archive_articles.yml:1; daily.yml:1; monthly_backfill.yml; migrate_phase1.yml |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/monthly_backfill.yml:1-47 (= migrate_phase1.yml) [M01 verification: quote matched mechanically in .github/workflows/migrate_phase1.yml, .github/workflows/monthly_backfill.yml] \| KM-20: `name: MarketLens Daily Pipeline` in both archive_articles.yml and daily.yml (archive_articles' crons are commented out, :54-56); `Phase 1 - Migrate Registries to Canonical Tables` in both migrate_phase1.yml and monthly_backfill.yml; `cmp` identical in the working tree and identical blob ids in HEA… |
| failure_scenario | Operationally: two entries with the same name in the Actions UI, two separate dispatch triggers for the same one-shot migration, neither scheduled — the file name "monthly_backfill" implies a monthly backfill that does not exist (no cron). Both share the `marketlens-data-write` group so they serialize; under scope B a second run either republishes ("unchanged" if idempotent) or loses CAS. Neither installs requirements.txt before `python scripts/migrate_registries_to_canonical.py` (lines 30-36): if that script imports any third-party package, the run fails before publish (import set not verified here). \| KM-20: an operator dispatching or reading "MarketLens Daily Pipeline" in the Actions UI can pick the wrong workflow; "monthly_backfill" does not backfill anything. |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | none |
| downstream_effects | see depends_on |
| owner_gate | D-NEW-WORKFLOW-DEDUP (deleting a workflow file) |
| proposed_fix | delete monthly_backfill.yml (or give it its intended monthly job) after owner approval; add `pip install -r requirements.txt` to the remaining one. |
| closure_criterion | no two workflow files share a `name:`; static test enforces unique names. |
| required_tests | static test asserting unique `name:` across `.github/workflows/*.yml`. |
| work_package | OG-7 |

### QB-006

**`archive_articles.yml` carries the same display name as `daily.yml` and runs a stale subset of the daily job**

| Field | Value |
|---|---|
| source_refs | raw:AL-08 — TD-19 incident (archive_articles.yml:19-51) |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/archive_articles.yml:1, 52-64, 91-112; .github/workflows/daily.yml:1, 106-108 [M01 verification: quote matched mechanically in .github/workflows/archive_articles.yml, .github/workflows/daily.yml, scripts/migrate_news_to_canonical.py] |
| failure_scenario | Schedule is disabled (only `workflow_dispatch`), so no automatic collision. A manual dispatch (indistinguishable by name in the Actions UI from daily.yml) runs run_daily.py + archive + reduce WITHOUT the TD-02 canonical sync that daily.yml runs before archiving (daily.yml:96-108), in a different concurrency group. Articles collected in that run that are later archived by it are not synced to `news_articles` in that run. Under scope B, overlap with daily.yml now yields a CAS rejection (work of one run discarded) instead of silent overwrite. |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | AL-09 |
| downstream_effects | see depends_on |
| owner_gate | D-NEW-WORKFLOW-DEDUP |
| proposed_fix | rename (e.g. "Archive Articles (manual)") and reduce to archive + publish, or add the canonical-sync step; or delete after owner approval. |
| closure_criterion | unique workflow names; the archive workflow contains no run_daily.py or contains the canonical sync before archiving. |
| required_tests | static unique-name test (AL-07). |
| work_package | OG-7 |

### QB-007

**Concurrency: two groups for writers; CAS converts silent overwrite into whole-run loss; single-pending-slot cancellation in `marketlens-data-write`**

| Field | Value |
|---|---|
| source_refs | raw:AL-09 — TD-19 (`db-latest`), daily.yml:29-57 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/daily.yml:29-57; pipeline.yml:74-78; src/pipeline/db_publication.py:650-658 [M01 verification: quote matched mechanically in .github/workflows/daily.yml, .github/workflows/pipeline.yml, src/pipeline/db_publication.py] |
| failure_scenario | (1) A manual research run (data-write) overlapping a daily run: whichever publishes second gets exit 4 and all its work (e.g. a 2h30m Polygon price cache) is discarded; no automatic re-run. (2) The scheduled pipeline (Sun/Wed 02:00) shares `marketlens-data-write` with ~18 manual workflows; GitHub keeps one pending run per group and cancels older pending ones, so a scheduled pipeline queued behind a long manual run can be cancelled by a later manual dispatch (same mechanism daily.yml documents). Schedules themselves do not overlap (daily 13:00/16:30/21:15; pipeline 02:00, timeout 240 min → ends by 06:00). |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | AL-04, AL-12 |
| downstream_effects | see depends_on |
| owner_gate | none for documenting; any retry policy must respect "no rebase/no retry with new parent" (scope B design) — a retry means a fresh job. |
| proposed_fix | document expected exit-4 handling in the runbook; optionally a summary line telling the operator to re-dispatch; consider `concurrency` for scheduled pipeline in its own group. |
| closure_criterion | runbook entry + Report step messaging; or measured absence of cancelled scheduled pipeline runs. |
| required_tests | none code-level (operational). |
| work_package | OG-3 |

### QB-008

**`QUANT_PIT_PATH` opt-in gates (6b, 8b, 11b)**

| Field | Value |
|---|---|
| source_refs | raw:AL-10 — CLAUDE.md (never enable QUANT_PIT_PATH), 12Nov §C10 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/pipeline.yml:186-228, 266-274 [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, CLAUDE.md] |
| failure_scenario | n/a for the gate itself (fails off by default). Caveat: comment 219-223 states that when 8b runs, stage 9 scores with "the most recently trained model for the label", i.e. enabling the variable may change what the legacy predict/signal stages consume — "additive" is claimed but model selection in predict.py was not verified (see Not verifiable). 8b additionally requires 6b success; 11b has no dependency on 6b/8b. |
| root_cause_id | — |
| severity | S3 |
| depends_on | AL-02 |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION to enable; auditor did not read or set the variable |
| proposed_fix | none required; verify predict.py model selection by label version before enablement. |
| closure_criterion | documented confirmation that s09 selects the legacy-label model when 8b ran. |
| required_tests | hermetic temp-DB test of predict model selection with two label versions. |
| work_package | — |

### QB-009

**Dispatch inputs interpolated directly into shell (`${{ inputs.* }}` with `eval`)**

| Field | Value |
|---|---|
| source_refs | raw:AL-11; raw:J1-04; raw:J2-16 — new \| merged J1-04: .github/workflows/run_trading_loop.yml; .github/workflows/run_paper_session.yml \| merged J2-16:  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/run_paper_session.yml:122-142; run_trading_loop.yml:283-305; evaluate_portfolio_risk.yml:70-79; populate_events.yml:252-267 (no eval, still inlined); backfill_article_entities.yml:77-93; fuse_events.yml:64-76; cache_price_candles.yml:68-83 [M01 verification: quote matched mechanically in .github/workflows/backfill_article_entities.yml, .github/workflows/cache_price_candles.yml, .github/workflows/evaluate_portfolio_risk.yml] \| J1-04: .github/workflows/run_trading_loop.yml:119-140; .github/workflows/run_paper_session.yml:123-142 \| J2-16: .github/workflows/run_trading_loop.yml:119-140 (session input interpolated inside single quotes, then `eval python scripts/run_trading_loop.py $ARGS`); .github/workflows/run_paper_session.yml:142 (same eval pattern) |
| failure_scenario | A dispatch input containing `'; <command>; '` is expanded by Actions before the shell parses it and executed by `eval`, in a job holding a `contents: write` token (can push to main and to the ledger branch) — e.g. removing `--mock` or publishing an arbitrary file. Requires write access to dispatch, so exposure is limited to collaborators/compromised accounts. \| J1-04: A `session`, `name` or `cycles` input containing `'; <command>; '` is expanded by Actions into the script text before bash runs, then `eval`'d, executing arbitrary commands with `contents: write` and `GH_TOKEN`. Only users with write access can dispatch, so the exposure is limited to insiders or co… \| J2-16: A dispatcher sets `session` to a value containing a single quote followed by a shell command; the command runs in a job holding GITHUB_TOKEN with release/ledger write (publish step). Requires repository write access to dispatch, so exposure is insider/compromised-token only. |
| root_cause_id | RC-15 |
| severity | S2 |
| depends_on | AL-06 (token can write ledger) |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | pass inputs via `env:` and reference `"$VAR"`; build args as a bash array; remove `eval`; validate numeric inputs. |
| closure_criterion | no `${{ inputs.` / `${{ github.event.inputs.` inside `run:` blocks; no `eval` in workflows. |
| required_tests | static workflow scan test. |
| work_package | WP-1 |

### QB-010

**Workflow hygiene: no `timeout-minutes` except pipeline.yml; actions pinned by tag; download runs on unpinned system python3**

| Field | Value |
|---|---|
| source_refs | raw:AL-15 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | grep of `.github/workflows/*.yml` for `timeout-minutes` → only pipeline.yml:83; `uses: actions/checkout@v4`, `actions/setup-python@v5` in all workflows; daily.yml:66-79 (download with `python3` before setup-python) [M01 verification: quote matched mechanically in .github/workflows/daily.yml, .github/workflows/pipeline.yml] |
| failure_scenario | A hung network call in run_daily.py or a Polygon-bound cache_price_candles run occupies the runner for the default 360 min while holding its concurrency slot (data-write: blocks/cancels pending runs, AL-09). Tag-pinned actions can change under the workflow (supply-chain). System python3 version on `ubuntu-latest` changes with image updates (transport is stdlib-only, so impact is low). |
| root_cause_id | RC-15 |
| severity | S3 |
| depends_on | AL-09 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | add `timeout-minutes` per job (daily ~45, research per measured duration); pin actions to commit SHAs; optionally move setup-python before download. |
| closure_criterion | every job has `timeout-minutes`; static test enforces it. |
| required_tests | static workflow scan. |
| work_package | WP-5 |

### QB-011

**Secrets referenced (names only) and permission blocks**

| Field | Value |
|---|---|
| source_refs | raw:AL-16 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | daily.yml:85-93; archive_articles.yml:92-100; pipeline.yml:162-163; cache_price_candles.yml:66-67; test_email.yml:23-28; tests.yml:1-30 (no `permissions:`); test_email.yml (no `permissions:`); evaluate_portfolio_risk.yml:41-42 (`contents: read`); migrate_db_to_release.yml:28-29 (`contents: read`) [M01 verification: quote matched mechanically in .github/workflows/archive_articles.yml, .github/workflows/cache_price_candles.yml, .github/workflows/daily.yml] |
| failure_scenario | Secret names: GITHUB_TOKEN, SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, ALERT_EMAIL_TO, FINNHUB_API_KEY, ALPHA_VANTAGE_API_KEY, FRED_API_KEY, POLYGON_API_KEY. No IBKR or order-permission secrets in any workflow; run_trading_loop.yml hardcodes `IBKR_ENVIRONMENT: paper` and `--mock`. tests.yml and test_email.yml inherit the repository default token permission (may be write-all depending on repo settings, not verifiable offline): the full test suite (arbitrary repo code, including PR code from the same repo) runs with that token. Read-only consumers (evaluate_portfolio_risk, migrate_db_to_release) correctly use `contents: read`; other read-only consumers (rebuild_dashboard, run_backtest, verify_phases) — see AL-19. |
| root_cause_id | RC-15 |
| severity | S3 |
| depends_on | AL-20 (CI and protected ledger) |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | add `permissions: contents: read` to tests.yml and test_email.yml. |
| closure_criterion | every workflow declares `permissions:`. |
| required_tests | static workflow scan. |
| work_package | WP-5 |

### QB-012

**daily.yml: archives pushed to main before publication; publication can then fail**

| Field | Value |
|---|---|
| source_refs | raw:AL-17 — TD-35 (archive durability), TD-21/22 (to confirm in register) |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/daily.yml:115-158; scripts/archive_old_articles.py:33-37, 174-228 (append_verified: identical records not re-appended); src/data_access/article_archive.py:57-69 (read side: first-wins, duplicates counted) [M01 verification: quote matched mechanically in .github/workflows/daily.yml, scripts/archive_old_articles.py, src/data_access/article_archive.py] |
| failure_scenario | Ordering is correct for durability (archive copy exists before the DB without the rows becomes current). But if `publish` then fails (CAS exit 4, `upload_failed`, ...), main already has the archive commit while the current DB still contains the rows; the next run archives the same rows again. Correctness depends on the archiver de-duplicating by article identity; if it appends blindly, archives accumulate duplicates. Also `git pull --rebase` failure stops the job before publish (fail closed, but the day's collected news in that run is not published and is lost from the DB until re-collected). VERIFIED: `append_verified` skips records already present with identical content, so a re-archive after a failed publish adds nothing. Residual: a row whose content changed between the two runs (e.g. sentiment recomputed, Q4) is appended as a second version, and readers resolve FIRST-WINS, i.e. the… |
| root_cause_id | — |
| severity | n/a |
| depends_on | AL-05; TD-35 Q4 (sentiment recomputation evidence) |
| downstream_effects | see depends_on |
| owner_gate | Q4 (open) |
| proposed_fix | none required for durability; document first-wins semantics for re-archived changed rows alongside Q4. |
| closure_criterion | Q4 answered; archive reader semantics documented. |
| required_tests | temp-dir test: run the archiver twice over the same DB snapshot and assert no duplicate archived rows. |
| work_package | — |

### QB-013

**verify_phases.yml downloads the production database, then runs the unrestricted test suite on that runner**

| Field | Value |
|---|---|
| source_refs | raw:AL-19 — CLAUDE.md ("Do not run the unrestricted test suite on a machine holding these files"); new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/verify_phases.yml:19-38; tests/adaptive/test_corpus_recovery.py:32-33, 53-58, 147-160; tests/adaptive/test_event_boundary.py:43, 392, 471 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in .github/workflows/verify_phases.yml, CLAUDE.md, scripts/db_publication.py] |
| failure_scenario | Manual dispatch puts the current published production DB at data/marketlens.db, then runs every test discovered from the repo root (`-s .`, no `-t`). Tests that skip on a clean checkout (`skipUnless(os.path.exists(... data/marketlens.db))` in test_corpus_recovery.py and test_event_boundary.py) now open the production DB (read-only `mode=ro`) and print `-v` results to Actions logs. The real-ledger tests (AL-18) run too. There is no publish step and permissions are `contents: read`, so the release is not changed. The risks are protected data in logs and test results that depend on production state. Discovery from `.` also differs from tests.yml (`-s tests -t .`; see the shadowing comment at tests.yml:24-26). |
| root_cause_id | RC-02 |
| severity | S0 |
| depends_on | AL-18 |
| downstream_effects | see depends_on |
| owner_gate | B-TEST |
| proposed_fix | drop the unittest step (keep scripts/verify_phases.py), or run tests before the download with a guard that fails if data/marketlens.db exists. |
| closure_criterion | no workflow runs `unittest discover` after a database download step. |
| required_tests | static workflow scan: no `unittest`/`pytest` step after a `db_publication.py download` step in the same job. |
| work_package | WP-1 |

### QB-014

**Workflows run project scripts without installing requirements.txt**

| Field | Value |
|---|---|
| source_refs | raw:AL-25 — new |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | rebuild_dashboard.yml:42-48; reduce_db_size.yml:33-39; evaluate_portfolio_risk.yml:65-79; monthly_backfill.yml / migrate_phase1.yml:30-36; requirements.txt (feedparser, pandas, yfinance, requests) [M01 verification: quote matched mechanically in .github/workflows/evaluate_portfolio_risk.yml, .github/workflows/migrate_phase1.yml, .github/workflows/monthly_backfill.yml] |
| failure_scenario | reduce_database_size.py imports only stdlib (40-44), so it is fine. build_dashboard.py, migrate_registries_to_canonical.py and evaluate_portfolio_risk.py import project packages whose transitive imports were not traced. If any reaches pandas/requests/feedparser, the job fails with ImportError before publish: fail closed, no data harm. |
| root_cause_id | RC-15 |
| severity | S3 |
| depends_on | AL-07 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | add `pip install -r requirements.txt` to every job that runs project code. |
| closure_criterion | static scan: every job running `python scripts/` or `python run_*.py` has an install step (except the stdlib-only db_publication transport). |
| required_tests | static workflow scan. |
| work_package | WP-5 |

### QB-015

**No alerting when publication fails (TD-22)**

| Field | Value |
|---|---|
| source_refs | raw:AL-26 — TD-22 (monitoring reports; nothing alerts) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/daily.yml:149-158 (no failure notification); pipeline.yml:379-439 (summary + exit 1 only) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | After adoption, a persistent exit 3 (e.g. `push_refused` because B-1 rules block the bot, or `upload_failed` at the B-6 asset limit) turns every daily run red, but nothing alerts. SMTP secrets exist but are only used for market alerts. News is collected on runners and discarded every run until someone looks. |
| root_cause_id | RC-05 |
| severity | S2 |
| depends_on | AL-13, AL-22 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | add an `if: failure()` step that sends the existing email alert with the publication exit reason (no secrets in the body). |
| closure_criterion | a failing publish produces a notification; a static test checks the step exists in daily.yml and pipeline.yml. |
| required_tests | static workflow scan; unit test of the alert formatter on synthetic exit reasons. |
| work_package | WP-5 |


## Domain B — News ingestion, archive and provenance

### QB-016

**Production ingestion path is legacy run_daily -> `articles`; `src/news/*` never runs in production**

| Field | Value |
|---|---|
| source_refs | raw:BC-01 — .github/workflows/daily.yml; run_daily.py; src/pipeline_core.py; src/news_database.py; scripts/migrate_news_to_canonical.py; TD-02, TD-02b, TD-08 |
| status | ABSENT/NOT-IMPLEMENTED |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/daily.yml (steps "Run daily pipeline" -> `python run_daily.py`; "Sync canonical news table" -> `python scripts/migrate_news_to_canonical.py`); run_daily.py:137-176; src/pipeline_core.py:26-41; src/news_database.py:139-179 [M01 verification: quote matched mechanically in .github/workflows/daily.yml, run_daily.py, scripts/migrate_news_to_canonical.py] |
| failure_scenario | Path is: daily.yml (3 crons) -> run_daily.py -> RSSCollector(13 feeds in src/sources.py) + FinnhubNewsCollector + AlphaVantageNewsCollector -> NewsCleaner -> DuplicateDetector -> detectors/sentiment/impact -> NewsDatabase.save_articles -> table `articles` (INSERT OR IGNORE by url). `news_articles` is filled only by a whole-table copy (migrate_news_to_canonical.py, INSERT OR REPLACE). `src/news/*` (ingestion/normalizer/dedup/providers, raw_articles, ingestion_checkpoints, upsert versioning) is referenced only by scripts/verify_phases.py and src/impact/polygon_connector.py (RateLimiter). Consequence: no raw payload is kept (raw_articles empty), no provider id, no fingerprint/content_fingerprint, no version/updated_at history, and canonical rows carry provider='legacy'. |
| root_cause_id | RC-07 |
| severity | S3 |
| depends_on | BC-04, BC-05, BC-07, BC-10 all stem from the copy-based canonical table. |
| downstream_effects | see depends_on |
| owner_gate | D-NEW-NEWS-PATH (wire or retire src/news) |
| proposed_fix | decide one writer; if src/news is wired, persist raw payloads and use upsert() (version-preserving) rather than bulk INSERT OR REPLACE. |
| closure_criterion | a scheduled workflow writes news_articles through NewsRepository.upsert with provider/raw_id populated, or src/news is formally retired in docs. |
| required_tests | hermetic temp-db test that the daily entry point writes news_articles with provider != 'legacy' and raw_id set. |
| work_package | OG-4 |

### QB-017

**C1 archive durability fix (verified hand-off) — present in working tree, uncommitted**

| Field | Value |
|---|---|
| source_refs | raw:BC-02 — scripts/archive_old_articles.py; tests/scripts/test_archive_durability.py; daily.yml; QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12 §C1 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/archive_old_articles.py:141-228 (read-to-end, idempotent skip, temp+fsync+read-back+os.replace), :302-337 (only verified ids deleted, chunked 500, single transaction with rollback); daily.yml "Commit and push article archives (BEFORE the database is published)" precedes "Publish database"; tests/scripts/test_archive_durability.py:89-255 (TestVerifiedHandOff, TestFailuresNeverLoseRows, TestDeletion, TestDeletionFailure, TestWorkflowsPushArchivesBeforePublishing) [M01 verification: quote matched mechanically in .github/workflows/daily.yml, scripts/archive_old_articles.py, tests/scripts/test_archive_durability.py] |
| failure_scenario | none found for the stated guarantees. Residual notes: (a) git status shows `?? tests/scripts/test_archive_durability.py` and ` M scripts/archive_old_articles.py` -> nothing is deployed until committed; (b) archive month key and cutoff use `published_at` first (TIMESTAMP_CANDIDATES line 91), not the collection clock, so a row with missing/unparsable published_at is never archived (stays live forever; safe but unbounded) and a backdated provider date (Finnhub days_back=7) archives on publication age, not collection age; (c) `_remove_stale_temporaries` deletes any `*.tmp` in the archive dir, including files not created by this script. |
| root_cause_id | — |
| severity | S3 |
| depends_on | BC-03 (sync-before-archive ordering), BC-09 |
| downstream_effects | see depends_on |
| owner_gate | commit/deploy is the owner's. |
| proposed_fix | commit with tests; optionally restrict temp cleanup to `articles_*.jsonl.gz.tmp`. |
| closure_criterion | committed on main and running in daily.yml. |
| required_tests | existing file covers it; add test that a non-archiver `*.tmp` file is not removed. |
| work_package | — |

### QB-018

**Archiving proceeds even when the canonical sync failed (continue-on-error) -> rows leave `articles` before reaching `news_articles`**

| Field | Value |
|---|---|
| source_refs | raw:BC-03 — .github/workflows/daily.yml; scripts/migrate_news_to_canonical.py:263-329; .github/workflows/archive_articles.yml |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | daily.yml step "Sync canonical news table (TD-02)" has `continue-on-error: true`, next step "Archive old articles" is unconditional; scripts/migrate_news_to_canonical.py:263-281 (orphaned_link_ids only considers article_entities), :303-322 (recovery restricted to `wanted` = orphaned entity links); :332-346 (verify compares only rows still live in `articles`) [M01 verification: quote matched mechanically in .github/workflows/archive_articles.yml, .github/workflows/daily.yml, scripts/migrate_news_to_canonical.py] |
| failure_scenario | Day N: sync step raises (e.g. schema/lock error) -> step marked success-with-error -> archive moves rows whose published_at is >60 days old out of `articles`. Rows ingested late with an old published_at (or any backlog) that had not yet been synced, and that have NO article_entities link, are never copied to news_articles: next day's sync reads only live `articles`; recover_from_archives only recovers ids referenced by article_entities; verify() only checks live rows, so it reports VERIFIED. The canonical table silently lacks these articles. archive_articles.yml (crons commented out, workflow_dispatch) runs run_daily + archive with no sync at all — documented cause of 503 orphaned links (script docstring 268-273). |
| root_cause_id | RC-05 |
| severity | S2 |
| depends_on | news_articles completeness, event extraction coverage (populate_events reads news + archive). |
| downstream_effects | see depends_on |
| owner_gate | none (workflow change needs owner approval to deploy). |
| proposed_fix | make archive step conditional on sync success, or have recover_from_archives recover every archived id absent from news_articles; make verify() include archive ids. |
| closure_criterion | after a simulated failed sync + archive, the next sync restores all archived-but-missing rows. |
| required_tests | temp db + temp archives dir: insert old article without entity links, skip sync, archive, run migrate -> row present in news_articles. |
| work_package | WP-5 |

### QB-019

**Daily canonical sync rewrites `duplicate_of` when a group winner has been archived**

| Field | Value |
|---|---|
| source_refs | raw:BC-04 — scripts/migrate_news_to_canonical.py:123-146, 149-209, 212-260; src/data_access/news_repository.py:155-202 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/migrate_news_to_canonical.py:136-146 (winners computed from live `articles` only), :155-166 (duplicate_of assigned from that winner), :224 + :247 (every live row rewritten each run); news_repository.py:155-163, 197-201 (INSERT OR REPLACE) [M01 verification: quote matched mechanically in scripts/migrate_news_to_canonical.py, src/data_access/news_repository.py] |
| failure_scenario | group G = {A (published day 0), B (day 0 + 2h), C (day 1)}. Day 0 sync: A canonical, B,C duplicate_of=A. Day ~60: A's published_at crosses the 60-day cutoff before B/C (archive keys on published_at) -> A archived and deleted from `articles`. Next sync: winners for G = B; B rewritten with duplicate_of=NULL, match_level NONE; C rewritten duplicate_of=B. news_articles still holds A (never deleted) also with duplicate_of NULL -> group now has two "originals"; B's prior duplicate status is destroyed with no version bump. Even when all members are archived on the same day this is avoided only by coincidence of identical published_at ordering. Violates the CLAUDE.md rule "never rewrite canonical identities" for derived duplicate links and makes `query()`/`count()` (which filter `duplicate_of IS NULL`) non-reproducible over time. |
| root_cause_id | RC-07 |
| severity | S2 |
| depends_on | BC-05; any consumer filtering duplicate_of IS NULL (news_repository.query/count/count_by_source). |
| downstream_effects | see depends_on |
| owner_gate | none (relates to D6/D8 first-seen preservation in spirit). |
| proposed_fix | compute winners once and persist; on sync, never change duplicate_of of an existing news_articles row (INSERT OR IGNORE for existing ids, or read existing duplicate_of first); include archived members when choosing winners. |
| closure_criterion | re-running sync after archiving the winner leaves every existing row's duplicate_of byte-identical. |
| required_tests | temp db: 3-member group, sync, delete winner from `articles`, sync again -> assert all duplicate_of unchanged. |
| work_package | WP-3 |

### QB-020

**Cross-source corroboration is stored as duplication (`duplicate_of`, level TITLE_SOURCE_TIME)**

| Field | Value |
|---|---|
| source_refs | raw:BC-05 — src/duplicate_detector.py:244-313; scripts/migrate_news_to_canonical.py:155-166; src/data_access/news_repository.py:277-278, 320-321, 331; TD register line ~5235 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/duplicate_detector.py:279-285 (groups are built ONLY across different sources: same-source pairs skipped); migrate_news_to_canonical.py:159-166 (every non-winner member of such a group gets duplicate_of + TITLE_SOURCE_TIME, comment claims "matched on normalised title and source within a time window") [M01 verification: quote matched mechanically in scripts/migrate_news_to_canonical.py, src/data_access/news_repository.py, src/duplicate_detector.py] |
| failure_scenario | Reuters-via-CNBC and MarketWatch both report "Fed raises rates" -> legacy groups them as independent corroboration (size 2). Migration marks the MarketWatch row duplicate_of=CNBC row. NewsRepository.query()/count()/count_by_source() default to `duplicate_of IS NULL`, so the independent second source disappears from canonical counts and per-source counts; the match level label is factually wrong (legacy never applied a time window, and the pair is by construction different-source). |
| root_cause_id | RC-07 |
| severity | S2 |
| depends_on | BC-04; per-source statistics; any corroboration count derived from news_articles. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | store legacy group as a corroboration/cluster id (new column or link table, versioned), leave duplicate_of NULL for cross-source members. |
| closure_criterion | no migrated row has duplicate_of pointing to a row with a different source_name unless an exact-URL/content match exists. |
| required_tests | temp db: two-source legacy group -> both rows have duplicate_of NULL and share a cluster id. |
| work_package | WP-3 |

### QB-021

**Legacy duplicate groups: per-run scope, random ids, size frozen at first sight, transitive same-source inflation**

| Field | Value |
|---|---|
| source_refs | raw:BC-06 — src/duplicate_detector.py:244-313, 315-346; src/news_database.py:139-179 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | duplicate_detector.py:276-304 (union over one batch only; `group_id = str(uuid.uuid4())`; `size = len(member_indices)`); news_database.py:157-169 (INSERT OR IGNORE: the first stored copy wins forever) [M01 verification: quote matched mechanically in src/duplicate_detector.py, src/news_database.py] |
| failure_scenario | (1) Story first seen at 13:00 by source X only -> stored size=1. At 16:30, source Y reports it; batch contains X again (feed still lists it) + Y -> new uuid group, size 2, but X's row is IGNORED (already stored, size 1, old group id); Y's row stored with a group id no other stored row shares. Corroboration is never accumulated across runs. (2) Transitive chain: A(src1)~B(src2)~C(src1) -> one group, size 3, though only 2 distinct sources: docstring 250-259 says same-source articles are never grouped but DSU transitivity groups them; size counts articles, not distinct sources -> inflated "independent sources" count used by ConfidenceEngine. |
| root_cause_id | RC-07 |
| severity | S2 |
| depends_on | BC-04/05 winners are computed per frozen uuid group; legacy confidence/recommendations. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | count distinct sources per component; cluster against stored recent rows; deterministic group id; record cluster membership in a separate append-only table rather than freezing on the article row. |
| closure_criterion | group size == number of distinct sources; a later corroborating article links to the earlier stored row's group. |
| required_tests | synthetic 3-article chain (src1,src2,src1) -> size 2; two runs (X then X+Y) -> X and Y share a group. |
| work_package | WP-3 |

### QB-022

**URL-less articles collide on `url=''` and are silently dropped forever after the first**

| Field | Value |
|---|---|
| source_refs | raw:BC-07 — src/rss_collector.py:88-95, 152-158; src/news_cleaner.py:102-126, 128-141; src/duplicate_detector.py:176-190; src/news_database.py:82-101, 157-169 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | rss_collector.py:91 (`url=getattr(entry, "link", "").strip()`), :156 (skip only if no title AND no url); news_cleaner.py:113-114 (`if not url: return ""`), is_valid checks only title; news_database.py:85 (`url TEXT UNIQUE NOT NULL`), :158 INSERT OR IGNORE [M01 verification: quote matched mechanically in src/duplicate_detector.py, src/news_cleaner.py, src/news_database.py] |
| failure_scenario | an RSS entry with a valid title but no `link` passes collection, cleaning and dedup (dedup explicitly exempts empty URLs, 176-178), reaches save_articles with url='' -> the first such row ever is stored; every later URL-less article (any source, any day) hits UNIQUE('') and is IGNORED with no log of the reason (counted as "already known"). Silent data loss; frequency in production UNVERIFIED (protected DB not opened). |
| root_cause_id | RC-07 |
| severity | S2 |
| depends_on | coverage of sources that omit links (e.g. some press-release feeds). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | reject URL-less articles explicitly with a named reason (fail closed) or key them on a content hash; never store ''. |
| closure_criterion | two URL-less articles with different titles -> both either stored distinctly or both rejected with a logged reason. |
| required_tests | :memory: NewsDatabase, save two articles with url='' -> assert behaviour + log reason. |
| work_package | WP-3 |

### QB-023

**Canonical URL is weak and source identity conflates provider with publisher**

| Field | Value |
|---|---|
| source_refs | raw:BC-08 — src/news_cleaner.py:46-49, 102-126; src/finnhub_news_collector.py:115-124; src/alpha_vantage_news_collector.py:127-136; scripts/migrate_news_to_canonical.py:72-75, 110-120, 178-187 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | news_cleaner.py:115-126 (only tracking params and fragment removed; scheme/host case, `www.`, trailing slash, http vs https, AMP and Google-News/redirect URLs untouched); finnhub :120 `"source": item.get("source", "Finnhub")`; alpha vantage :132 same pattern; migrate :180 `provider=LEGACY_PROVIDER` [M01 verification: quote matched mechanically in scripts/migrate_news_to_canonical.py, src/alpha_vantage_news_collector.py, src/finnhub_news_collector.py] |
| failure_scenario | (1) `http://feeds.marketwatch.com/...` vs `https://www.marketwatch.com/.../` for the same story are stored as two rows (UNIQUE is case/scheme sensitive), then grouped as cross-source corroboration if the source strings differ. (2) Finnhub and Alpha Vantage store the upstream publisher name (e.g. "Yahoo", "MarketWatch") as `source`; the provider that delivered it is never recorded, so an aggregator copy of a MarketWatch story and the RSS "MarketWatch Top Stories" row count as two independent sources in DuplicateDetector (different source strings), inflating corroboration; migration then stamps provider='legacy' for all. No content hash is computed in the legacy path (fingerprint/content_fingerprint NULL in migration, :196-197). |
| root_cause_id | RC-07 |
| severity | S2 |
| depends_on | BC-06 inflation; canonical provenance. |
| downstream_effects | see depends_on |
| owner_gate | none (Q1 hash recipe is about event report hashes, not this). |
| proposed_fix | add provider column on ingest; normalize scheme/host/trailing slash; compute a content hash at ingest; map publisher names to canonical source ids. |
| closure_criterion | same article via two URL spellings dedups; provider recorded per row. |
| required_tests | cleaner unit tests for scheme/host/slash variants; collector tests asserting provider field. |
| work_package | WP-3 |

### QB-024

**Legacy `NewsDatabase.archive_old_articles` overwrites a corrupt archive with only the new batch**

| Field | Value |
|---|---|
| source_refs | raw:BC-09 — src/news_database.py:224-285; tests/test_news_database.py:167-207 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/news_database.py:261-278 [M01 verification: quote matched mechanically in src/news_database.py, tests/test_news_database.py] |
| failure_scenario | archive JSON file truncated by an interrupted earlier write -> json.load raises -> `existing = []` -> file rewritten (non-atomic "w") containing ONLY the new batch -> every previously archived article in that file is destroyed, and the DB rows are deleted too. The write is also non-atomic: a crash during json.dump leaves a truncated file (rows survive that crash because the DELETE runs after, but the prior archive content is lost). Grep found callers only in tests/test_news_database.py; production uses scripts/archive_old_articles.py. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | none in production today. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | remove or deprecate the method, or apply the same verified hand-off as scripts/archive_old_articles.py (fail closed on unreadable archive). |
| closure_criterion | unreadable archive -> no write, no delete. |
| required_tests | temp dir with corrupt archive file -> archive_old_articles raises/returns 0, file bytes unchanged, rows still present. |
| work_package | WP-2 |

### QB-025

**Raw provider payloads are not retained; `reduce_database_size.py` would delete any after 14 days without archive**

| Field | Value |
|---|---|
| source_refs | raw:BC-10 — scripts/reduce_database_size.py:88-109, 141; daily.yml "Keep database size under control"; src/news/ingestion.py:111-113 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/reduce_database_size.py:102-105 [M01 verification: quote matched mechanically in .github/workflows/daily.yml, scripts/reduce_database_size.py, src/news/ingestion.py] |
| failure_scenario | if src/news ingestion is ever wired (BC-01), every raw payload older than 14 days is hard-deleted on each daily run with no archive, contradicting the stated purpose "preserve the original provider response for reproducibility" and the TD-35 provenance design (raw fetched_at is the collection clock). Today: no raw payload is ever retained, so collected_at cannot be re-derived from provider data. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | BC-01; Q3 timestamp provenance. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION on raw retention. |
| proposed_fix | archive raw rows (same verified hand-off) before pruning, or drop the prune step. |
| closure_criterion | no DELETE on raw_articles without verified archive. |
| required_tests | temp db with old raw rows -> pruning archives them first. |
| work_package | WP-2 |

### QB-026

**Collectors have no retry/backoff/rate limiting; source outages are silent; Alpha Vantage multi-ticker query semantics unverified**

| Field | Value |
|---|---|
| source_refs | raw:BC-11 — src/rss_collector.py:127-165; src/finnhub_news_collector.py:62-138; src/alpha_vantage_news_collector.py:62-110; run_daily.py:144-164 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | rss_collector.py:162-163 (broad except -> []); finnhub :91-95 (one call per ticker, no throttle, any error -> []); alpha_vantage :92-95 (`tickers_param = ",".join(tickers)` in ONE call, limit=50), :120-123 (time_published parsed and labelled UTC) [M01 verification: quote matched mechanically in run_daily.py, src/alpha_vantage_news_collector.py, src/finnhub_news_collector.py] |
| failure_scenario | (1) a transient DNS/HTTP error drops a whole source for that run with only a log line; run fails only if ALL sources return zero (run_daily.py:162). No per-source coverage/outage record exists, so later research cannot distinguish "no news" from "source down". (2) Finnhub free tier is rate-limited per minute; one request per stock ticker with no throttling -> later tickers fail silently (UNVERIFIED limit). (3) Alpha Vantage NEWS_SENTIMENT with a comma list is documented by the provider as articles mentioning ALL listed tickers (UNVERIFIED here) -> near-zero results; and `time_published` timezone is assumed UTC without documentation in repo (UNVERIFIED) -> published_at could be shifted by the US/Eastern offset. |
| root_cause_id | RC-05 |
| severity | S2 |
| depends_on | coverage gaps; published_at correctness for AV rows. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | bounded retry with backoff; record per-source fetch outcome (ok/error/count) per run; confirm AV semantics and timezone in a provider catalog entry; throttle Finnhub. |
| closure_criterion | run log/table records every source's outcome; AV/Finnhub assumptions documented with citation. |
| required_tests | mocked fetch raising once then succeeding -> article collected; mocked failure -> outcome row recorded. <!-- Files read (Domain C, part 1): src/events/extractor.py (full); src/events/taxonomy.py (rules, 150-158, 194, 202); scripts/populate_events.py (99-113, 120-761); src/events/content_hash.py (full); src/data_access/event_repository.py (full); src/domain/event_models.py (27-35, 111-112, 210-262); src/pointintime/view.py (291-344); src/impact/engine.py (105-130); scripts/cache_price_candles.py… |
| work_package | WP-3 |

### QB-027

**Google News backfill (the majority of the corpus) records the SEARCH QUERY as the source; no workflow runs it**

| Field | Value |
|---|---|
| source_refs | raw:BC-19 — src/google_news_sources.py:64-78; run_weekly_backfill.py (run_backfill, main); src/duplicate_detector.py:194-242, 279-285; src/source_credibility.py:69-83 (comment: "83% of this corpus arrives as 'Google News: <Company>'") |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | google_news_sources.py:75 `"name": f"Google News: {entity}"`; RSSCollector stores that as article.source (rss_collector.py:88-95) [M01 verification: quote matched mechanically in run_weekly_backfill.py, src/duplicate_detector.py, src/google_news_sources.py] |
| failure_scenario | (1) Reuters and CNBC stories about Apple, both returned by the "Apple" query, share source "Google News: Apple": DuplicateDetector never groups them as corroboration (same-source pairs skipped) and, if their titles are >=0.75 Jaccard, collapse_same_source_near_duplicates DROPS one — distinct publishers lost. (2) The SAME publisher's two related stories returned by the "Apple" and "Microsoft" queries are "different sources" -> counted as independent corroboration. (3) The publisher is never recorded, so credibility is capped at aggregator (BC-22) and provider/publisher provenance is unrecoverable. (4) `when:60d` returns items up to 60 days old: collected_at far after published_at (TD-35). The query uses an undocumented Google feature (module docstring) — licensing/terms not reviewed (BC-28). |
| root_cause_id | RC-07 |
| severity | S2 |
| depends_on | BC-06, BC-08, BC-22; corroboration counts; TD-35. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION whether the backfill remains a sanctioned source. |
| proposed_fix | store channel ("google_news_search", query) separately from publisher (from the RSS `<source>` element); dedupe/group on publisher. |
| closure_criterion | new rows carry publisher + channel; grouping uses publisher. |
| required_tests | synthetic feed with two publishers under one query -> both kept, grouped as 2 sources. |
| work_package | WP-3 |

### QB-028

**Article timestamp provenance (collected_at / stored_at / ingested_at; Q3)**

| Field | Value |
|---|---|
| source_refs | raw:BC-27 — src/models.py:47-48, 54-70; src/finnhub_news_collector.py:108-123; src/alpha_vantage_news_collector.py:119-135; src/news_database.py:110-121; scripts/migrate_news_to_canonical.py:170-176; src/domain/news_models.py:127-132 (HEAD diff); src/events/extractor.py:50-81 |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (code) |
| evidence | collected_at = per-object `datetime.now(UTC)` at NewsArticle construction (models.py:48) i.e. parse time, not HTTP fetch time; Finnhub/AV set it per item after the response; stored_at = insert time (news_database.py:121); canonical ingested_at = collected_at only (migrate :176, no stored_at fallback); events.ingestion_time = ingested_at or collected_at (extractor.py:50) [M01 verification: quote matched mechanically in scripts/migrate_news_to_canonical.py, src/alpha_vantage_news_collector.py, src/domain/models.py] |
| failure_scenario | (1) collected_at is "first seen" only for the first INSERT: re-collection is IGNORED, which correctly preserves first-seen (D8 spirit). (2) collected_at is when the platform parsed the item, while the row only becomes usable at stored_at (seconds to 22 minutes later per TD-36 report) and durable only after publication (D10): which clock is "available" is exactly Q3. (3) Finnhub returns items up to 7 days old and Google News 60 days old, so published_at << collected_at for many rows; any cutoff on published_at is platform look-ahead (TD-35). (4) AV published_at timezone assumed UTC (BC-11, UNVERIFIED). |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | BC-14, BC-19, TD-35. |
| downstream_effects | see depends_on |
| owner_gate | Q3; D7 (no news_articles.stored_at for now); D10. |
| proposed_fix | after Q3, record the chosen availability clock per article and use it in every cutoff; record per-run fetch time from the run ledger. |
| closure_criterion | Q3 decided; one documented clock used by features/cutoffs. |
| required_tests | synthetic article with published < collected < stored -> cutoff respects the decided clock. |
| work_package | OG-4 |

### QB-029

**Provider licensing / terms documentation gaps**

| Field | Value |
|---|---|
| source_refs | raw:BC-28 — docs/quanonic/DATA_PROVENANCE_AND_SOURCE_CATALOG.md:81-90; src/sources.py:12-38; src/google_news_sources.py:24-30; src/finnhub_news_collector.py; src/alpha_vantage_news_collector.py; src/rss_collector.py:97-109 |
| status | ABSENT/NOT-IMPLEMENTED |
| evidence_label | CONFIRMED (doc) |
| evidence | provenance catalog §7 lists Polygon, IBKR, yfinance, BVB, crypto; redistribution "No licence review ... NOT VERIFIED"; no row for the 13 RSS publishers, Google News search RSS (self-described as undocumented), Finnhub or Alpha Vantage news terms; rss_collector.py:104-108 sends a spoofed browser User-Agent to bypass a source's bot block (Profit.ro) [M01 verification: quote matched mechanically in docs/quanonic/DATA_PROVENANCE_AND_SOURCE_CATALOG.md, src/alpha_vantage_news_collector.py, src/finnhub_news_collector.py] |
| failure_scenario | article titles/summaries are stored, archived in git (data/archives) and shown on a public dashboard (docs/index.html) without a recorded licence basis; a deliberate UA spoof to defeat a publisher's bot block may breach that site's terms. Not a code defect; governance gap. |
| root_cause_id | RC-16 |
| severity | S3 |
| depends_on | BC-19 |
| downstream_effects | see depends_on |
| owner_gate | D-NEW-LICENSING |
| proposed_fix | add a per-provider terms row (RSS publishers, Google News, Finnhub, AV) with source, date checked and allowed use; decide on the UA spoof. |
| closure_criterion | every collector has a catalog row with evidence tag. |
| required_tests | none (documentation); optional static test that every source in sources.py has a catalog entry. |
| work_package | OG-7 |


## Domain C — Entity resolution, event extraction and events repository

### QB-030

**`EventRepository.save` INSERT OR REPLACE: what each re-save destroys**

| Field | Value |
|---|---|
| source_refs | raw:BC-12 — src/data_access/event_repository.py:156-220, 222-247, 249-271; scripts/populate_events.py:704-732; .github/workflows/pipeline.yml:151 (`populate_events.py --apply`); TD-36; D6, D8 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | event_repository.py:180-197 (whole-row REPLACE of `events` incl. status, version, supersedes_event_id, created_at, updated_at, ingestion_time); :199-201 (commit=False deletes ALL event_participants/event_evidence/event_instruments/event_sectors rows of the event); :203-218 (commit=True path never removes stale children); src/events/content_hash.py:38-40 (ingestion_time, version, supersedes_event_id, updated_at excluded from the equality hash), :179-187 (changed content inherits nothing) [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, scripts/populate_events.py, src/data_access/event_repository.py] |
| failure_scenario | (1) CHANGED content (outlet edits summary; credibility tier change alters `source_quality`; different participant set): the previous content, created_at and detection_time are overwritten; no prior version survives. D6 requires immutable versions keyed by (report identity, content hash); `report_versions` does not exist (grep: only a docstring in content_hash.py). (2) Every re-save resets status to DETECTED, version to 1, supersedes_event_id/updated_at to None: any supersede()/update_status() result would be erased (no production caller found: latent). (3) In production deferred mode, evidence attached by `add_evidence()` and instrument/sector rows from other stages are deleted every run (no production caller found: latent). (4) `ingestion_time` is overwritten even for UNCHANGED content (excluded from the hash): a historical NULL silently becomes non-NULL on the next run (TD-36 deployme… |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | BC-13, BC-14; fuse_events consumes `events`; research observations keyed on report/canonical ids (TD-20/TD-27). |
| downstream_effects | see depends_on |
| owner_gate | D6 (required, not implemented), D8 (honoured only for unchanged content), Q1 (recipe), TD-36 backfill authorization. |
| proposed_fix | implement D6 append-only `report_versions`; make `events` writes never touch status/version/ingestion_time unless a versioned change is recorded; reconcile only children owned by the extraction. |
| closure_criterion | changed re-extraction leaves earlier content + clocks retrievable; unchanged re-extraction writes zero bytes. |
| required_tests | temp db: save, change summary, save -> two versions with distinct first-seen; add_evidence then populate re-save -> extra evidence preserved or explicitly owned. |
| work_package | WP-2 |

### QB-031

**D8 first-seen preservation in populate_events (report-content-v1)**

| Field | Value |
|---|---|
| source_refs | raw:BC-13 — scripts/populate_events.py:701-743; src/events/content_hash.py:24-70, 124-187; tests/events/test_td35_stage1_timestamp_preservation.py (name only) |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | populate_events.py:717; content_hash.py:162-187 [M01 verification: quote matched mechanically in scripts/populate_events.py, src/events/content_hash.py, tests/events/test_td35_stage1_timestamp_preservation.py] |
| failure_scenario | residual (PLAUSIBLE): the recipe hashes `confidence` components (source_quality from the credibility tier map; entity_resolution_confidence) and participant ROLES. A tier-table change, or a change in the order the live loader returns entity ids (BC-15), marks every affected report "changed" and resets first-seen clocks with no version (BC-12). Naive datetimes raise ValueError inside T1 -> whole stage rolls back; EventEvidence/StructuredEvent __post_init__ also reject non-UTC offsets (event_models.py:27-35, 111-112, 226-229) and populate calls extract_from_article outside any per-article try (populate_events.py:580), so one malformed legacy published_at aborts the whole stage (fail-closed, but total). |
| root_cause_id | — |
| severity | S2 |
| depends_on | BC-12, BC-15, BC-22. |
| downstream_effects | see depends_on |
| owner_gate | Q1 (open), D6, D8 |
| proposed_fix | owner to decide whether confidence components belong to the claim (Q1); per-article exclusion with a named reason for naive/non-UTC timestamps. |
| closure_criterion | Q1 recorded; tier-table change behaves per Q1 with a version row if "changed". |
| required_tests | temp db: save, change tier map, re-run -> expected first-seen behaviour; article with naive published_at -> excluded with reason, others written. |
| work_package | — |

### QB-032

**NULL `events.ingestion_time` (TD-36): consumers tolerate it; none uses collection time as an availability bound**

| Field | Value |
|---|---|
| source_refs | raw:BC-14 — src/events/extractor.py:42-81, 380; scripts/populate_events.py:276-318, 436-447, 499-506; src/pointintime/view.py:291-344; src/impact/engine.py:115-124; scripts/cache_price_candles.py:204-226; scripts/build_event_studies.py:130-139; TD-35, TD-36 |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (code) |
| evidence | view.py:328-341 (ingestion_time used only when publication_time is absent); event_models.py:260-261 (publication_time mandatory, so that branch never runs for stored events); cache_price_candles.py:225 (`market_visibility_time(event_time, publication_time)` without ingestion); populate_events.py:499-506 (production scans active table only) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | every consumer handles NULL without error. But event-study anchors and cutoffs are publication-time based: a Finnhub item published 6 days before collection (days_back=7, finnhub_news_collector.py:87-89) is treated as available at publication (TD-35 look-ahead for platform-realism). Population is mixed: live re-extracted reports get ingestion_time once TD-36 code deploys; reports whose article is archived are never re-extracted in production and keep NULL forever; naive/missing collected_at stays NULL by design. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | research observations, features (TD-35). |
| downstream_effects | see depends_on |
| owner_gate | Q3 (open), TD-36 backfill not authorized, D2/D4. |
| proposed_fix | after Q3, carry platform availability = max(publication_time, ingestion_time) into canonical events and cutoffs; exclude NULL-ingestion reports from strict platform-basis experiments with a named reason. |
| closure_criterion | one documented availability field used by every cutoff; NULL count reported per run. |
| required_tests | synthetic report with publication < ingestion -> availability = ingestion; NULL -> excluded with reason in strict mode. |
| work_package | OG-4 |

### QB-033

**PRIMARY participant decided by SQL row order (entity_id), not by the article; drives the event-study instrument**

| Field | Value |
|---|---|
| source_refs | raw:BC-15 — scripts/populate_events.py:299-303 (live), :268-272 (archive); src/events/extractor.py:247-272; scripts/fuse_events.py:256-261; scripts/cache_price_candles.py:157-175; src/data_access/news_schema.py:85-90 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | populate_events.py:299-302 (no ORDER BY); :271 `ORDER BY article_id, entity_id`; extractor.py:268-269; cache_price_candles.py:170-171 (`cep.role = 'primary'` picks the priced instrument) [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in scripts/cache_price_candles.py, scripts/fuse_events.py, scripts/populate_events.py] |
| failure_scenario | "TSMC wins contract from Apple" resolved to {cmp-apple, cmp-tsmc}: PRIMARY = whichever id sorts first (Apple), so the canonical event's primary instrument, event-study returns and outcome labels are Apple's. The extractor docstring claims headline order, but article_entities stores no mention order. When fusion merges reports whose first entity differs, the canonical event gets several 'primary' rows (fuse_events.py:256-261 copies roles) and resolve_event_instruments returns one row per primary -> the same event studied on several instruments. |
| root_cause_id | RC-07 |
| severity | S1 |
| depends_on | event studies, research observations, signals; BC-13 (roles hashed). |
| downstream_effects | see depends_on |
| owner_gate | none (a role-rule change is a new extraction version). |
| proposed_fix | store mention position (versioned link table) and choose PRIMARY from title position; until then mark multi-entity roles UNKNOWN and exclude them from single-instrument studies with a named reason. |
| closure_criterion | role derived from text position; one primary per canonical event or explicit multi-primary handling. |
| required_tests | synthetic "B acquires A" with ids sorted A<B -> PRIMARY is B; two-report fusion with different primaries -> deterministic handling. |
| work_package | WP-3 |

### QB-034

**Event type and attribute rules use raw substring matching; taxonomy docstring promises whole phrases**

| Field | Value |
|---|---|
| source_refs | raw:BC-16 — src/events/extractor.py:147-177, 181-226; src/events/taxonomy.py:150-155, 194, 202 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | extractor.py:165-168 (`any(neg in lowered ...)`, `if phrase in lowered`); taxonomy.py:152-153 ("matched case-insensitively as whole phrases"); taxonomy.py:194 LITIGATION "sues"; :202 LISTING_CHANGE "lists on"; extractor.py:199-212 ("beat", "miss", "below", "raise", "cut") [M01 verification: quote matched mechanically in src/events/extractor.py, src/events/taxonomy.py] |
| failure_scenario | (1) "Acme issues bonds to fund plant" contains "issues" ⊃ "sues" -> extra LITIGATION report. (2) "specialists on Wall Street" ⊃ "lists on" -> LISTING_CHANGE. (3) GUIDANCE text "reaffirms guidance, chief executive says" — "executive" ⊃ "cut" -> subtype guidance_cut. (4) "upbeat" ⊃ "beat" -> earnings_beat; "commission"/"dismissed" ⊃ "miss" -> earnings_miss. (5) Negations are substrings over title+summary too. Misclassified type/subtype flows into fingerprints, canonical events and features. |
| root_cause_id | RC-08 |
| severity | S1 |
| depends_on | canonical event mix, fingerprint identity (TD-20), features by type/subtype. |
| downstream_effects | see depends_on |
| owner_gate | classification change = new extraction version beside v1 (CLAUDE.md); owner approval. |
| proposed_fix | word-boundary regex in a new rule-set version; keep v1 outputs; scope attribute rules to the matched sentence. |
| closure_criterion | the examples classify correctly under v2; v1 rows untouched. |
| required_tests | unit tests of classify()/extract_attributes() with the synthetic strings above. |
| work_package | WP-3 |

### QB-035

**Event time vs publication time: no event-time extraction; no look-ahead introduced by extraction**

| Field | Value |
|---|---|
| source_refs | raw:BC-17 — src/events/extractor.py:281-299, 344-387; scripts/populate_events.py:306-317, 436-447; scripts/cache_price_candles.py:210-215 |
| status | ABSENT/NOT-IMPLEMENTED |
| evidence_label | CONFIRMED (code) |
| evidence | extractor.py:346 `event_time = article.get("event_time")` (no loader supplies it); :297 temporal_certainty 1.0/0.5; :344 detection_time = now [M01 verification: quote matched mechanically in scripts/cache_price_candles.py, scripts/populate_events.py, src/events/extractor.py] |
| failure_scenario | every report has event_time NULL and temporal_certainty=0.5 (a constant confidence component, cf. TD-18). No text date is parsed, so extraction adds no look-ahead. Retrospective articles ("results announced last month") are anchored at publication, so a stale event is studied as new information. |
| root_cause_id | RC-04 |
| severity | S2 |
| depends_on | BC-14; TD-18. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | flag retrospective language and exclude from event studies with a named reason before attempting date extraction. |
| closure_criterion | retrospective exclusions counted per run. |
| required_tests | synthetic retrospective headline -> excluded with reason. |
| work_package | OG-1 |

### QB-036

**N+1 entity query in populate_events live loader**

| Field | Value |
|---|---|
| source_refs | raw:BC-18 — scripts/populate_events.py:276-318 vs :252-273 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | populate_events.py:298-302 (one SELECT per article); archive path batches 500 ids (:264-272) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | tens of thousands of live articles -> tens of thousands of round trips per scheduled run, plus the `IN (SELECT DISTINCT ...)` subquery. Performance; also the source of the unordered entity list (BC-15). |
| root_cause_id | RC-17 |
| severity | S3 |
| depends_on | BC-15 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | reuse `_entity_ids_for` for live rows. |
| closure_criterion | one query per 500 ids; same order as archive path. |
| required_tests | temp db -> live vs batched loader outputs identical. <!-- Files read (addendum): run_weekly_backfill.py (1-120); src/google_news_sources.py (full); scripts/backfill_article_entities.py (full); src/entities/resolver.py (full, plus line lookups 169, 198, 252, 267, 288); src/entities/alias_index.py (39-56, 133-135); src/entities/index_builder.py (26-121); src/source_credibility.py (full); src/domain/event_models.py (131-162); src/events/retention.py (268-420, 527-579); src/data_access/article_arch… |
| work_package | WP-5 |

### QB-037

**`article_entities` links carry no provenance and are built with today's registry; wrong links are never retracted**

| Field | Value |
|---|---|
| source_refs | raw:BC-20 — scripts/backfill_article_entities.py (resolve_articles, main: INSERT OR IGNORE over the whole table, ORDER BY published_at DESC, no --since in pipeline.yml:146); src/data_access/news_schema.py:84-91; src/entities/index_builder.py:48-121 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | news_schema.py:84-91 (columns article_id, entity_type, entity_id only: no created_at, resolver version, method, confidence); backfill: `build_index_from_registries(COMPANY_REGISTRY, ...)` at run time, `INSERT OR IGNORE INTO article_entities` [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, scripts/backfill_article_entities.py, src/data_access/news_schema.py] |
| failure_scenario | company X is added to COMPANY_REGISTRY in October; the next pipeline run links July articles to X; populate_events then creates July-dated reports (publication_time July) for X. Research cutoffs on publication time treat X's July events as available in July although the platform could only produce them in October (look-ahead in the entity universe / survivorship: the registry is today's list of interesting companies). A resolver bug fixed later leaves the old wrong links forever (append-only, no retraction). resolution_confidence is not stored, so events get a constant entity_resolution_confidence 0.5 (TD-18). |
| root_cause_id | RC-07 |
| severity | S1 |
| depends_on | BC-15, BC-23, populate_events, features. |
| downstream_effects | see depends_on |
| owner_gate | none (schema change = new versioned table). |
| proposed_fix | versioned link table with created_at, resolver/registry version, method, confidence; PIT consumers use links created <= cutoff. |
| closure_criterion | every link has created_at + resolver version; a PIT query excludes links created after the cutoff. |
| required_tests | temp db: registry v1 run, add company, v2 run -> new links stamped v2/later time; PIT filter excludes them. |
| work_package | WP-3 |

### QB-038

**Entity resolver: substring context disambiguation, weak "financial context" gate, name-derived entity ids**

| Field | Value |
|---|---|
| source_refs | raw:BC-21 — src/entities/resolver.py:169, 198-215, 252-253, 262-291; src/entities/alias_index.py:39-56; src/entities/index_builder.py:33-46, 75-80; src/providers/registry_adapter.py (_slugify, not read); tests/entities/test_resolver.py (exists, not read) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | resolver.py:288 `normalized_alias in context_normalized` (substring over the space-joined normalized context); :267 `len(tokens & _FINANCIAL_CONTEXT_TERMS) >= 2`; :169 bare unique ticker -> RESOLVED 0.95 with no context check; index_builder.py:75-76 `company_id = _slugify(entry["canonical_name"])` [M01 verification: quote matched mechanically in src/entities/alias_index.py, src/entities/index_builder.py, src/entities/resolver.py] |
| failure_scenario | (1) Ticker shared by two entities, context "...artificial intelligence spending..." — alias "intel" is a substring of "intelligence" -> Intel chosen as HIGH_CONFIDENCE 0.75 by context. (2) Ambiguity-prone "Apple"/"Shell"/"Target" is accepted whenever any two of 30 generic words ("market", "billion") appear — nearly every finance article — so the ambiguity guard is close to inert for this corpus. (3) Entity id = slug of canonical_name: correcting a canonical name in the registry mints a new entity id and orphans every historical link/event participant for the old id. Case handling: lowercase never treated as ticker (:252-253), correct. Inputs are the legacy detectors' JSON (BC-20), so detector errors propagate. |
| root_cause_id | RC-08 |
| severity | S2 |
| depends_on | BC-15, BC-20, event participants. |
| downstream_effects | see depends_on |
| owner_gate | identity change needs a versioned migration (CLAUDE.md: never rewrite canonical identities). |
| proposed_fix | token-boundary matching for context; stricter, entity-specific context terms; stable registry ids independent of names. |
| closure_criterion | the three scenarios resolve as AMBIGUOUS / unchanged id. |
| required_tests | resolver unit tests with the synthetic contexts; registry rename keeps entity id. |
| work_package | WP-3 |

### QB-039

**Source credibility: static exact-name table; module claims it is not wired, but it is 20% of event confidence**

| Field | Value |
|---|---|
| source_refs | raw:BC-22 — src/source_credibility.py:19-24, 32-57, 81-116; scripts/populate_events.py:583-588; src/events/extractor.py:95-108, 293; src/domain/event_models.py:131-137 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | source_credibility.py:19-24 ("NOT wired into ConfidenceEngine ... doesn't change any recommendation") vs populate_events.py:587 `source_tier=get_source_tier(article.get("source_name"))` and event_models.py:134 `"source_quality": 0.20` [M01 verification: quote matched mechanically in scripts/populate_events.py, src/domain/event_models.py, src/events/extractor.py] |
| failure_scenario | computed by exact string lookup on 21 names + one prefix rule. Finnhub/Alpha Vantage rows carry publisher strings ("Yahoo", "Reuters" variants, BC-08) that miss the table unless spelled exactly -> "unclassified" 0.4; Google News rows (majority) -> aggregator 0.6 regardless of real publisher (BC-19). Any edit to SOURCE_TIERS changes report-content-v1 hashes and resets first-seen (BC-13). Documentation misstates its role. |
| root_cause_id | RC-08 |
| severity | S3 |
| depends_on | BC-13, BC-23. |
| downstream_effects | see depends_on |
| owner_gate | TD-18 decision. |
| proposed_fix | correct the docstring; version the tier table; map publishers via news_sources ids. |
| closure_criterion | docstring matches usage; tier table version recorded per report. |
| required_tests | get_source_tier for provider publisher variants. |
| work_package | WP-3 |

### QB-040

**TD-18: constant confidence components; `min_confidence=0.3` can never reject an event**

| Field | Value |
|---|---|
| source_refs | raw:BC-23 — src/domain/event_models.py:131-142; src/events/extractor.py:169-171, 276-299, 364-366; scripts/populate_events.py:491-492, 580-588; TD-18 (register 400-421) |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (code) |
| evidence | weights 0.35/0.25/0.20/0.10/0.10; extraction_certainty >= 0.5 (extractor.py:171); entity_resolution_confidence = 0.5 when no confidences passed (:288; populate passes none); source_quality >= 0.4; temporal 0.5 (event_time never set); corroboration 0.0 [M01 verification: quote matched mechanically in scripts/populate_events.py, src/domain/event_models.py, src/events/extractor.py] |
| failure_scenario | minimum score = 0.35*0.5 + 0.25*0.5 + 0.20*0.4 + 0.10*0.5 + 0 = 0.43 > 0.30, so the min-confidence gate is inert; scores live in ~0.43-0.56 (TD-18 measured 0.45-0.56), the HIGH band (>=0.7) is unreachable, and 10% of weight is structurally zero. Confidence bands shown or used downstream are misleading. |
| root_cause_id | RC-08 |
| severity | S2 |
| depends_on | BC-17, BC-20, BC-22. |
| downstream_effects | see depends_on |
| owner_gate | TD-18 (owner decision: "Not decided here — it changes every event confidence"). |
| proposed_fix | per TD-18 options, as a new confidence version beside v1. |
| closure_criterion | decision recorded; gate either removed or reachable. |
| required_tests | unit test asserting the minimum achievable score vs the threshold. |
| work_package | OG-4 |

### QB-041

**`_hydrate` child-row ordering fix (12 Nov) — verify only**

| Field | Value |
|---|---|
| source_refs | raw:BC-24 — src/data_access/event_repository.py:301-351; tests/data_access/test_event_hydration_order.py:59-87 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | event_repository.py:316-317 `ORDER BY entity_id, role`, :322-323 `ORDER BY article_id`, :326 and :329 ORDER BY instrument_id / sector_id; HEAD version has no ORDER BY in _hydrate (git show HEAD grep) [M01 verification: quote matched mechanically in src/data_access/event_repository.py, tests/data_access/test_event_hydration_order.py] |
| failure_scenario | none for the fix. Note: ordering is deterministic but alphabetical, so "first PRIMARY participant" consumers inherit the BC-15 problem. |
| root_cause_id | — |
| severity | S3 |
| depends_on | BC-15 |
| downstream_effects | see depends_on |
| owner_gate | commit/deploy. |
| proposed_fix | commit with its test. |
| closure_criterion | on main and scheduled. |
| required_tests | existing file (4 tests by name). |
| work_package | — |

### QB-042

**Report retention deletes when an archive file is only partially readable (fail-open)**

| Field | Value |
|---|---|
| source_refs | raw:BC-25 — scripts/populate_events.py:668-678; src/events/retention.py:378-401; src/data_access/article_archive.py:236-258, 284-305 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | article_archive.py:249-255 (unreadable file: rest abandoned, recorded only in stats.files_unreadable); :301-305 `contains()` -> False for ids not read; retention.py:395-401 (not live and `archive_contains` False -> DELETE_ARTICLE_GONE); populate_events.py:668-678 builds the plan without checking archive.stats.files_unreadable (the completeness refusal at :475-480 applies only to the opt-in --include-archived scan) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | articles_2026-07.jsonl.gz has a corrupt gzip member midway (or a truncated copy on the runner). Reports for July articles whose records lie after the damage are not live and "not archived" -> deleted with their children and article_event_links in T1 -> canonical ids change on re-fusion and research_observations/event_studies dangle: the TD-20 loss chain via a different trigger. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | TD-20, TD-27, fuse_events. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | if archive.stats.files_unreadable is non-empty (or no archive files exist while archived months are expected), downgrade every DELETE_ARTICLE_GONE to KEEP_UNRESOLVED and fail loudly. |
| closure_criterion | with a damaged archive, the plan deletes nothing. |
| required_tests | temp db + temp archive with truncated gzip member -> zero deletions, warning emitted. |
| work_package | WP-2 |

### QB-043

**`populate_events.py --apply` timestamp rewriting vs D6/D8 — deployed vs working tree**

| Field | Value |
|---|---|
| source_refs | raw:BC-26 — .github/workflows/pipeline.yml:151; scripts/populate_events.py:701-743 (working tree); git show HEAD:scripts/populate_events.py (lines ~317-318: `repo.save(event)`, `repo.link_article(...)`); src/data_access/event_repository.py:222-247; src/events/content_hash.py (UNTRACKED); D6, D8, TD-36 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | HEAD (committed) populate calls `repo.save(event)` (commit=True) with a fresh `detection_time = datetime.now(timezone.utc)` (extractor.py:344) and `link_article` INSERT OR REPLACE (event_repository.py:243-246, refreshes created_at); no content-hash comparison exists at HEAD (content_hash.py is untracked). Working tree: D8 preserved for unchanged content (BC-13), links keep created_at (ON CONFLICT DO NOTHING, :235-242), but changed content still overwrites first-seen and ingestion_time is rewritten (BC-12). [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, scripts/populate_events.py, src/data_access/event_repository.py] |
| failure_scenario | committed code that pipeline.yml runs overwrites events.created_at / detection_time and article_event_links.created_at on every scheduled run for every re-extracted report — first-seen evidence is destroyed each run (conflicts with D8). The working-tree fix is not deployed; even after deployment, any content change destroys the prior version's availability (conflicts with D6: "changed content creates a new version ... history is immutable") and the next run backfills ingestion_time into historical rows without an authorization record (TD-36 note). |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | BC-12, BC-13, BC-14; fusion decided_at (Q2, out of this domain). |
| downstream_effects | see depends_on |
| owner_gate | D6/Q1 for changed content (TD-35 Stage 3); D8 part is decision-independent |
| proposed_fix | owner decides deployment of Stage 1; implement D6 versions before enabling the ingestion_time write on historical rows. |
| closure_criterion | two consecutive scheduled runs leave created_at/detection_time/link created_at unchanged for unchanged reports, and changed reports produce a version row. |
| required_tests | hermetic two-run test on a temp db copy (exists in tests/events/test_td35_stage1_timestamp_preservation.py by name; add a changed-content version test). |
| work_package | OG-4 |

### QB-256

**T5 archive scan: --limit/--since bound only the active query, not archived rows**

| Field | Value |
|---|---|
| source_refs | register U20 (L2729-2733) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | REPORTED |
| evidence | docs/TECHNICAL_DEBT_REGISTER.md:2729-2733; scripts/populate_events.py archive path not re-read |
| failure_scenario | a bounded run scans every archived article |
| root_cause_id | RC-17 |
| severity | S3 |
| depends_on | — |
| downstream_effects | runtime |
| owner_gate | none |
| proposed_fix | apply the same bounds to the archive scan |
| closure_criterion | bounded run reads only bounded archive rows |
| required_tests | temp archive with rows outside the bound |
| work_package | WP-5 |


## Domain D — Fusion and canonical identity

### QB-044

**fusion_contradictions gains a fresh duplicate set on every run**

| Field | Value |
|---|---|
| source_refs | raw:DE-01 — src/fusion/corroboration.py; scripts/fuse_events.py; src/data_access/fusion_schema.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/fusion/corroboration.py:133-134, 161-162; scripts/fuse_events.py:335-341; src/data_access/fusion_schema.py:107-116 [M01 verification: quote matched mechanically in scripts/fuse_events.py, src/data_access/fusion_schema.py, src/fusion/corroboration.py] |
| failure_scenario | FusionEngine starts from empty state each run and mints contradiction ids with uuid4. persist() writes them with INSERT OR REPLACE keyed on that uuid, so the REPLACE never matches. Canonical rows whose id is unchanged between runs (the normal case under report_set when membership is stable) are not pruned, so their old contradiction rows stay and a new identical set is appended. After N scheduled runs a canonical event with k contradictions has N*k rows. Any consumer counting contradictions (dashboards, quality metrics, review queues) is inflated with run count. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | DE-03 (contradictions feed corroboration state); DE-06 (retention keeps registered rows, so their contradictions are never cascaded either). |
| downstream_effects | see depends_on |
| owner_gate | none (D5 covers fusion_timeline only). Fix must not delete existing rows without an owner decision (precision requirement 7/8). |
| proposed_fix | Derive contradiction_id deterministically from (persisted canonical_event_id, contradiction_type, field_name, report_id_a, report_id_b); for existing duplicates, add a versioned de-dup view rather than deleting rows. |
| closure_criterion | Running persist() twice over the same synthetic input leaves COUNT(*) of fusion_contradictions unchanged. |
| required_tests | temp-dir SQLite; two reports with conflicting attribute; run fuse persist twice; assert row count stable and ids identical. |
| work_package | WP-2 |

### QB-045

**Review cases have `resolved` reset to 0 on every run**

| Field | Value |
|---|---|
| source_refs | raw:DE-02 — scripts/fuse_events.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:355-362 [M01 verification: quote matched mechanically in scripts/fuse_events.py] |
| failure_scenario | A human marks review case rev-X resolved=1. The next scheduled fuse_events --apply regenerates the same case (same report_id\|reason), INSERT OR REPLACE deletes the row and reinserts it with resolved=0 and a new created_at (engine _now()). Human review work is silently erased every run; created_at never reflects first detection. canonical_event_id is also rewritten, moving the case between groups. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | any review workflow; D8 (first-seen preservation) also violated for created_at. |
| downstream_effects | see depends_on |
| owner_gate | D8 (preserve first-seen evidence for unchanged content) — current behaviour conflicts with D8 for review cases. |
| proposed_fix | INSERT ... ON CONFLICT(review_id) DO UPDATE that never touches resolved/created_at; or INSERT OR IGNORE plus separate update of canonical_event_id recorded as history. |
| closure_criterion | resolved=1 and original created_at survive a re-run. |
| required_tests | synthetic temp DB; create review case; set resolved=1; rerun persist; assert resolved==1 and created_at unchanged. |
| work_package | WP-2 |

### QB-046

**Contradictions (including resolved ones) force CONTRADICTED/RETRACTED; resolution is never persisted or loaded**

| Field | Value |
|---|---|
| source_refs | raw:DE-03 — src/fusion/corroboration.py; src/fusion/engine.py; src/data_access/fusion_schema.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/fusion/corroboration.py:191-197, 252; src/fusion/engine.py:201-206, 223-244; src/data_access/fusion_schema.py:107-116 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in src/data_access/fusion_schema.py, src/fusion/corroboration.py, src/fusion/engine.py] |
| failure_scenario | determine_corroboration_state ignores `c.resolved`; only quality_confidence respects it. A denial later resolved (e.g. a "denies" report that was a false positive) still sets corroboration_state=contradicted and lifecycle DENIED. In addition fusion_contradictions has no `resolved` column and the engine rebuilds contradictions from scratch every run, so a resolution can never be recorded or survive; the state is a pure function of substring matches (see DE-04). |
| root_cause_id | RC-01 |
| severity | S1 |
| depends_on | DE-04; any feature or signal reading corroboration_state or lifecycle_state. |
| downstream_effects | see depends_on |
| owner_gate | none; a semantics change would need a new versioned state recipe (research-correctness rule). |
| proposed_fix | filter `not c.resolved` in determine_corroboration_state; persist resolution in an append-only table keyed by a deterministic contradiction id; version the derivation. |
| closure_criterion | a resolved denial no longer yields CONTRADICTED; resolution survives re-run. |
| required_tests | pure-function test of determine_corroboration_state with resolved=True denial; persistence round-trip in temp DB. |
| work_package | WP-2 |

### QB-047

**Substring denial/cancellation/retraction markers produce false positives that force state and force merges**

| Field | Value |
|---|---|
| source_refs | raw:DE-04 — src/fusion/corroboration.py; src/fusion/engine.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/fusion/corroboration.py:52-58, 86-104; src/fusion/engine.py:288-303 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in src/fusion/corroboration.py, src/fusion/engine.py] |
| failure_scenario | Plain `in` substring over lowercased title+description+first excerpt, no word boundaries, no negation, no subject check. Concrete false positives: - "Market correction: Nasdaq falls 10%" -> RETRACTION (corroboration RETRACTED, lifecycle RETRACTED). - "Company retracted its guidance" / "retracted full-year outlook" -> RETRACTION. - "A spokesperson declined to confirm the talks" (standard rumour boilerplate that SUPPORTS the report) -> DIRECT_DENIAL. - "FDA denied approval for drug X" (the event itself is a regulatory denial) -> DIRECT_DENIAL of the regulatory event. - "Flights cancelled due to storm", "abandoned mine", "investor walks away with 30% gain", "scrapped tariffs" -> CANCELLATION. - "did not deny the report" / "never denied" -> DIRECT_DENIAL (negation inverts meaning). - "undenied", "re-cancelled" etc. also match (no word boundary). In engine.py:297 a detected denial also force… |
| root_cause_id | RC-08 |
| severity | S1 |
| depends_on | DE-03; canonical identity churn (DE-06). |
| downstream_effects | see depends_on |
| owner_gate | none; changing detection is a new versioned recipe. |
| proposed_fix | word-boundary regex, negation window, require subject/target match to the canonical event, drop "correction:" (or require it at string start of a newswire correction notice), and stop using denial detection to force merges on marginal scores. |
| closure_criterion | the listed strings classify as None (or as the correct event) in a synthetic test. |
| required_tests | table-driven unit test of detect_denial over the strings above (synthetic EventReport objects only). |
| work_package | WP-3 |

### QB-048

**fusion_timeline: occurred_at restamped every run AND stable key collapses distinct entries**

| Field | Value |
|---|---|
| source_refs | raw:DE-05 — scripts/fuse_events.py; src/fusion/engine.py; D5 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:343-353; src/fusion/engine.py:72-84, 159-163, 174-183, 212-215, 239-244; docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:28, 100-103 [M01 verification: quote matched mechanically in docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md, scripts/fuse_events.py, src/fusion/engine.py] |
| failure_scenario | (a) occurred_at is the run's wall clock, so every run overwrites all timeline timestamps; state_as_of() reconstruction from persisted rows is meaningless. (b) The key (canonical id, entry_type, report_id) is NOT unique per entry: one merged report can emit two STATE_CHANGE entries (corroboration change at engine.py:212-215 and lifecycle change at 239-244), several ATTRIBUTE_CHANGE entries (one per new attribute, 179-183), and several CONTRADICTION entries (159-163). All collapse to one row; the last write wins within the same run. E.g. a denial report produces corroboration single_source->contradicted and lifecycle reported->denied; only the lifecycle row survives. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | any audit trail reliance on fusion_timeline. |
| downstream_effects | see depends_on |
| owner_gate | D5 (freeze: existing mechanism must not be extended; key-collision repair needs owner confirmation) |
| proposed_fix | at Stage 4, append-only versioned canonical history replaces the table; do not patch the current writer. |
| closure_criterion | Stage 4 design explicitly addresses entry uniqueness and first-seen time; existing rows untouched. |
| required_tests | (Stage 4) synthetic denial merge producing two STATE_CHANGE entries; assert both persisted. |
| work_package | OG-4 |

### QB-049

**Identity registration makes every written id "protected": superseded report_set rows are never pruned and reports end up in two canonical events**

| Field | Value |
|---|---|
| source_refs | raw:DE-06; raw:DE-12 — scripts/fuse_events.py; src/events/identity.py; src/events/retention.py; D3 \| merged DE-12: scripts/build_event_studies.py; scripts/cache_price_candles.py; scripts/build_research_observations.py; scripts/compute_features.py; scripts/generate_signals.py; src/events/retention.py docstring; TD… |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:227-231, 262-271, 282-294; src/events/identity.py:282-322, 539-556; src/events/retention.py:468-486, 520-522 [M01 verification: quote matched mechanically in scripts/fuse_events.py, src/events/identity.py, src/events/retention.py] \| DE-12: scripts/cache_price_candles.py:157-175; scripts/build_event_studies.py:90-93, 207, 222-246; scripts/build_research_observations.py:120-123, 151-154; scripts/compute_features.py:424-431; scripts/generate_signals.py:208; src/events/retention.py:76-94 |
| failure_scenario | Under the default report_set scheme (D3), run 1 writes ce-A for reports {r1,r2} and registers ce-A in canonical_event_identity. Run 2: new report r3 joins the group, new id ce-B = hash{r1,r2,r3}. Retention would classify ce-A as DELETE_RECOMPUTED, but ce-A is in ids_with_lineage (it was registered), so it is KEPT. No transition is recorded (the rename branch only fires when legacy_id != cid, which never happens under report_set). Result: canonical_events now holds ce-A AND ce-B, canonical_event_reports links r1,r2 to both, both have status 'active' identity, and no alias connects them. Every membership change adds another live duplicate. Downstream consumers that iterate canonical_events (research observations, event studies, signals — to be confirmed in DE consumer sweep) see the same occurrence multiple times: duplicate observations, overlapping labels, inflated sample counts. The des… \| DE-12: Keyed on canonical id: event_studies.event_id (+study_id hash) and its returns/volume/volatility children, research_observations.event_id (+observation_id hash), signals (generate_signals.py:208), compute_features LEFT JOIN, fusion_decisions/timeline/contradictions/review_cases. On a membership cha… |
| root_cause_id | RC-07 |
| severity | S1 |
| depends_on | research_observations / event_studies / signals keyed on canonical id (consumer sweep below); TD-20. |
| downstream_effects | see depends_on |
| owner_gate | D3 constraint (report_set retained); D-NEW-IDENTITY-PRUNE |
| proposed_fix | when a produced id's report set strictly contains (or overlaps) a kept registered id's report set, record a supersession/merge transition (old->new) and set identity status 'superseded'; consumers read only active ids or resolve via aliases. |
| closure_criterion | after a synthetic membership change, exactly one active canonical id exists for the group and the old id resolves via canonical_event_aliases. |
| required_tests | temp DB; run persist with {r1,r2}, then {r1,r2,r3}; assert one active identity, one transition, no report linked to two active canonical events. |
| work_package | OG-4 |

### QB-050

**Nondeterministic candidate tie-break on uuid4 engine ids**

| Field | Value |
|---|---|
| source_refs | raw:DE-07 — src/fusion/blocking.py; src/fusion/engine.py; src/fusion/scoring.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/fusion/blocking.py:152-158; src/fusion/engine.py:98, 288-319; src/fusion/scoring.py:246-249 [M01 verification: quote matched mechanically in src/fusion/blocking.py, src/fusion/engine.py, src/fusion/scoring.py] |
| failure_scenario | The last tie-breaker is the engine-minted uuid4 id, which differs every run. Two canonical events with equal hit counts and equal fingerprint arise when report B scores POSSIBLE/NEEDS_REVIEW against E1 and is deliberately spun off as E2 (engine.py:305-319) with the same type/entities/3-day bucket. A later-processed report C that is SAME_EVENT with both is attached to whichever ranks first; best_match returns the first SAME_EVENT. Grouping then differs run to run, report_set ids churn, and each churn adds a protected duplicate (DE-06). tests/fusion/test_blocking_determinism.py exists (not read in detail yet) — determinism test likely covers fingerprint tiebreak but cannot cover uuid ties. |
| root_cause_id | RC-07 |
| severity | S2 |
| depends_on | DE-06; Q2 decided_at churn (DE-08). |
| downstream_effects | see depends_on |
| owner_gate | none. |
| proposed_fix | tie-break on a content-derived key (sorted report ids of the candidate or first report id). |
| closure_criterion | identical input in two processes with different PYTHONHASHSEED and uuid streams yields identical groupings. |
| required_tests | synthetic three-report scenario with equal fingerprints; run engine twice with patched uuid; assert same grouping. |
| work_package | WP-3 |

### QB-051

**Q2 "unchanged decision" recipe is defeated by batch-order effects; changed decisions overwrite history**

| Field | Value |
|---|---|
| source_refs | raw:DE-08 — src/events/content_hash.py; scripts/fuse_events.py; docs Stage 1 report; owner decisions Q2/D8 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/events/content_hash.py:57-69, 201-204; scripts/fuse_events.py:152, 301-330; docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:121-123 [M01 verification: quote matched mechanically in docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md, scripts/fuse_events.py, src/events/content_hash.py] |
| failure_scenario | Implemented recipe fusion-decision-eq-v1 extends the owner's proposed Q2 tuple with score and reason (documented in Stage 1 report; Q2 itself is listed as an open question in the owner-decisions doc and no record of owner approval of the extension was found). Reports are fused NEWEST FIRST, so every new report enters the blocking index before older reports are re-decided; older reports' candidate_count, score/reason and the report_set canonical_event_id change whenever a newer report lands in their block or group. Every such change is "changed", so decided_at is replaced by the current run time via INSERT OR REPLACE and the earlier decided_at (and earlier decision) is lost — the D8 preservation applies only to groups untouched by new data, and no history of decision versions is kept (precision requirement 7: temporal history additive). Additionally, newest-first ordering means an old re… |
| root_cause_id | RC-01 |
| severity | S1 |
| depends_on | TD-35 Stage 3/4 availability; DE-06; DE-07. |
| downstream_effects | see depends_on |
| owner_gate | Q2 |
| proposed_fix | owner to confirm Q2; append decision versions (decision_id, version) instead of replacing; process in chronological order for PIT-faithful decisions or record ordering explicitly. |
| closure_criterion | owner decision recorded; changed decisions append a version row; first decided_at retrievable. |
| required_tests | synthetic temp DB; fuse {r_old}; then add newer r_new in same block; assert r_old's original decided_at is still retrievable. |
| work_package | OG-4 |

### QB-052

**C4 fail-closed on engine errors**

| Field | Value |
|---|---|
| source_refs | raw:DE-09 — scripts/fuse_events.py; src/fusion/engine.py; docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md §C4 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:465-481, 520-529; src/fusion/engine.py:331-338 [M01 verification: quote matched mechanically in docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md, scripts/fuse_events.py, src/fusion/engine.py] |
| failure_scenario | none found. Residual: persist() exceptions are caught at 525-529 with rollback + re-raise (fail closed). |
| root_cause_id | — |
| severity | S3 |
| depends_on | pipeline.yml step handling. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | n/a |
| closure_criterion | a test injecting a process_report exception asserts exit 1 and zero canonical writes. |
| required_tests | as above, temp DB. |
| work_package | — |

### QB-053

**Scope C fusion input gate (TD-35 Stage 2)**

| Field | Value |
|---|---|
| source_refs | raw:DE-10 — src/pipeline/fusion_input_gate.py; scripts/fuse_events.py; docs/QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md (not re-read) |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:424-455; src/pipeline/fusion_input_gate.py:291-408 [M01 verification: quote matched mechanically in docs/QUANONIC_TD35_STAGE2_SCOPE_C_FUSION_INPUT_GATING_2026_11_11.md, scripts/fuse_events.py, src/pipeline/fusion_input_gate.py] |
| failure_scenario | none found. Residual: (a) under `--limit` the completeness check is skipped by design (line 406); retention keeps out-of-scope rows (KEEP_OUT_OF_SCAN_SCOPE), acceptable; (b) the gate verifies INPUT only and does not protect against output-side defects DE-01/02/05/06. |
| root_cause_id | — |
| severity | S3 |
| depends_on | none |
| downstream_effects | see depends_on |
| owner_gate | D10 / constraint A satisfied as designed. |
| proposed_fix | none. |
| closure_criterion | n/a |
| required_tests | existing. |
| work_package | — |

### QB-054

**Idempotency of `fuse_events.py --apply` run twice**

| Field | Value |
|---|---|
| source_refs | raw:DE-11 — scripts/fuse_events.py; tests/scripts/test_fuse_events.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | tests/scripts/test_fuse_events.py:142-147; scripts/fuse_events.py:335-362 [M01 verification: quote matched mechanically in scripts/fuse_events.py, tests/scripts/test_fuse_events.py] |
| failure_scenario | Second identical run: canonical_events, reports, participants, decisions (decided_at preserved if unchanged) and identity rows are stable. NOT stable: fusion_contradictions grows (DE-01); fusion_timeline.occurred_at restamped (DE-05); fusion_review_cases.created_at restamped and resolved reset (DE-02). The only rerun test uses a fixture without contradictions or reviews and checks only COUNT(canonical_events). |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | DE-01, DE-02, DE-05. |
| downstream_effects | see depends_on |
| owner_gate | D5 for timeline only. |
| proposed_fix | rerun test snapshotting every fusion table (timeline excluded under D5) and asserting equality. |
| closure_criterion | snapshot equality with a contradiction-bearing fixture. |
| required_tests | synthetic denial + attribute-conflict fixture in a temp dir; two --apply runs; compare table dumps. |
| work_package | WP-2 |

### QB-055

**Fingerprint scheme (opt-in) silently merges engine groups sharing a fingerprint**

| Field | Value |
|---|---|
| source_refs | raw:DE-13 — scripts/fuse_events.py; src/events/identity.py; src/fusion/engine.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:201-211, 236-265; src/events/identity.py:263-269; src/fusion/engine.py:305-319 [M01 verification: quote matched mechanically in scripts/fuse_events.py, src/events/identity.py, src/fusion/engine.py] |
| failure_scenario | With --identity-scheme fingerprint, two engine events the engine deliberately kept SEPARATE (POSSIBLE_SAME / NEEDS_REVIEW spin-off) but sharing type/entities/3-day bucket get one id. The second INSERT OR REPLACE overwrites the first's attributes and states; reports and participants union. The review case says "a separate event was created rather than merging" while the persisted data merged them. |
| root_cause_id | RC-07 |
| severity | S2 |
| depends_on | any future identity migration. |
| downstream_effects | see depends_on |
| owner_gate | D3 — input to the separate migration design. |
| proposed_fix | detect id_map collisions (two engine ids -> one cid) and fail closed or record an explicit merge transition. |
| closure_criterion | collision detected in a synthetic test. |
| required_tests | synthetic two-group same-fingerprint fixture with scheme=fingerprint. |
| work_package | OG-4 |

### QB-056

**Fusion output is a current-state view; fused attributes used as "contemporaneous" features**

| Field | Value |
|---|---|
| source_refs | raw:DE-14 — scripts/fuse_events.py; scripts/build_research_observations.py; scripts/compute_features.py; src/modeling/dataset.py; TD-32 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:152; src/fusion/engine.py:196-206; scripts/build_research_observations.py:27-33, 151-154, 181-182; scripts/compute_features.py:424-431; src/modeling/dataset.py:64, 72, 117 [M01 verification: quote matched mechanically in scripts/build_research_observations.py, scripts/compute_features.py, scripts/fuse_events.py] |
| failure_scenario | quality_confidence / independent_source_count are computed over every report fused at run time, including reports published after the cutoff and later (substring) contradictions, yet stored with as_of = cutoff. dataset.py excludes them only under PIT_FEATURE_POLICY; LEGACY_FEATURE_POLICY ("all-numeric-v1") admits them. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | legacy models/baselines. |
| downstream_effects | see depends_on |
| owner_gate | D5/Stage 4; TD-32 open. |
| proposed_fix | make PIT policy the default for new experiments; label legacy results. |
| closure_criterion | no experiment can select the legacy policy without an explicit label. |
| required_tests | dataset builder test asserting FINAL_STATE_FEATURES excluded by default. |
| work_package | OG-1 |

### QB-057

**N+1 and quadratic loops in fusion**

| Field | Value |
|---|---|
| source_refs | raw:DE-15 — scripts/fuse_events.py; src/data_access/event_repository.py; src/fusion/engine.py; src/events/retention.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:152-161 (repo.get per id; event_repository.py:353-355 plus 3 hydration queries); scripts/fuse_events.py:302-311 (SELECT per decision); src/fusion/engine.py:89-90, 202, 262 (linear scans); src/events/retention.py:575-578 [M01 verification: quote matched mechanically in scripts/fuse_events.py, src/data_access/event_repository.py, src/events/retention.py] |
| failure_scenario | ~5 queries per report plus O(reports x contradictions) scans on a full rebuild every run; acceptable at ~1.5k reports, degrades with corpus growth. |
| root_cause_id | RC-17 |
| severity | S3 |
| depends_on | pipeline duration. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | bulk hydrate; index contradictions by canonical id; batch SELECT stored decisions. |
| closure_criterion | O(1) queries per table per run. |
| required_tests | query-count test using sqlite3 trace callback on a synthetic DB. |
| work_package | WP-5 |

### QB-058

**Referential integrity of fusion tables not enforced**

| Field | Value |
|---|---|
| source_refs | raw:DE-16 — src/data_access/fusion_schema.py; scripts/fuse_events.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/data_access/fusion_schema.py:70-141; scripts/fuse_events.py:304, 340, 352, 361 [M01 verification: quote matched mechanically in scripts/fuse_events.py, src/data_access/fusion_schema.py] |
| failure_scenario | No foreign keys (canonical_event_reports.report_id -> events; *.canonical_event_id -> canonical_events). persist() uses id_map.get(), so an unmapped engine id becomes NULL silently in fusion_decisions / fusion_review_cases (nullable) and an IntegrityError only for NOT NULL tables. Integrity is checked only by audit scripts after the fact. |
| root_cause_id | RC-12 |
| severity | S2 |
| depends_on | TD-27. |
| downstream_effects | see depends_on |
| owner_gate | none (additive). |
| proposed_fix | id_map[...] (KeyError = fail closed); integrity check inside the persist transaction. |
| closure_criterion | persist fails closed on any unmapped id. |
| required_tests | synthetic engine output with a dangling decision id. |
| work_package | WP-5 |


## Domain E — Market data, price basis and availability

### QB-059

**price-basis-v1 and price_candle_vintages on incremental daily fetches**

| Field | Value |
|---|---|
| source_refs | raw:DE-17 — scripts/cache_price_candles.py; src/marketdata/price_basis.py; docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md (not re-read) |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/cache_price_candles.py:301-329, 356-380, 398-428; src/marketdata/price_basis.py:100-159 [M01 verification: quote matched mechanically in docs/QUANONIC_QUANT_ENGINE_PIT_TRANSFORMATION_2026_11_13.md, scripts/cache_price_candles.py, src/marketdata/price_basis.py] |
| failure_scenario | none on the incremental path. Limits: DE-18 (non-incremental bypass), DE-21 (minute bars), DE-27 (no resolution path). |
| root_cause_id | — |
| severity | S3 |
| depends_on | guarded consumers in the table. |
| downstream_effects | see depends_on |
| owner_gate | rebasing history is an owner decision (price_basis.py:44-46). |
| proposed_fix | none. |
| closure_criterion | n/a |
| required_tests | existing. |
| work_package | — |

### QB-060

**Non-incremental daily fetch skips the vintage check AND ignores an open vintage, so bases mix through INSERT OR IGNORE**

| Field | Value |
|---|---|
| source_refs | raw:DE-18 — scripts/cache_price_candles.py; src/marketdata/price_basis.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/cache_price_candles.py:265-298, 383-395, 417-427, 521-530 [M01 verification: quote matched mechanically in scripts/cache_price_candles.py, src/marketdata/price_basis.py] |
| failure_scenario | Instrument X has daily rows from Jan to Jun 2026, fetched 2026-05-01 (basis B1). A 2:1 split happens on 2026-06-15. Then an older event is added (for example by TD-20 T5 archive-aware scanning or a backfill), which moves d_start = min(anchors) - 250 days before every recorded range_start. covered_through() (WHERE range_start <= start) returns None, so plan_daily_fetch returns incremental=False. refresh_daily then runs NO check_vintage and ignores any open vintage. INSERT OR IGNORE adds every session not already stored on basis B2 beside the stored B1 rows, and record_request marks the whole range as covered. No inconsistent check is recorded, so PriceBasisGuard.crossing() returns None. Every return that spans the join is a fabricated move of about -50% or +100%, and it passes the price-basis-v1 guard. Only suspected_breaks() would report it. |
| root_cause_id | RC-10 |
| severity | S1 |
| depends_on | guarded consumers (PIT labels, outcomes v2, pit_study) silently accept the mixed series. |
| downstream_effects | see depends_on |
| owner_gate | none for the fix; repairing rows that are already mixed is a history rewrite (owner decision). |
| proposed_fix | run check_vintage whenever the fetched range overlaps stored sessions, and honour an open vintage on every path. |
| closure_criterion | a synthetic split plus an earlier anchor yields a recorded break and no B2 rows in price_candle_cache. |
| required_tests | temp DB with a fake connector returning B1 then B2 bars, then an older anchor; assert the series stays on one basis. |
| work_package | WP-3 |

### QB-061

**Failed or forbidden provider fetches are recorded as covered and never retried (includes TD-25 SPY 403)**

| Field | Value |
|---|---|
| source_refs | raw:DE-19 — src/impact/polygon_connector.py; scripts/cache_price_candles.py; TD-25 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/polygon_connector.py:136-145, 214-223; scripts/cache_price_candles.py:144-152, 239-262, 424-427, 563-569; docs/TECHNICAL_DEBT_REGISTER.md:882-912 [M01 verification: quote matched mechanically in docs/TECHNICAL_DEBT_REGISTER.md, scripts/cache_price_candles.py, src/impact/polygon_connector.py] |
| failure_scenario | The connector turns every failure (403, 429, 5xx, network error, unexpected status) into an empty list. The caller stores 0 rows and records the request. Once requested_at is past range_end, is_range_cached() is True for good. With the SPY minute 403 (TD-25), each event day's benchmark minute window is permanently recorded as "covered, empty". Intraday abnormal returns for those days stay unmeasurable, and fixing the entitlement later will not backfill them. Daily fetches behave the same way: a transient failure records [d_start, now] as covered, and later runs only fetch incrementally from `through - 10 days`, which leaves a permanent hole. |
| root_cause_id | RC-10 |
| severity | S1 |
| depends_on | event studies, intraday labels, outcomes. |
| downstream_effects | see depends_on |
| owner_gate | the TD-25 benchmark and entitlement decision is still open. |
| proposed_fix | return a failure status from the connector; record coverage only on success. |
| closure_criterion | a 403 leaves the range uncovered so it is retried. |
| required_tests | fake connector raising HTTPError 403; assert no price_cache_requests row is written. |
| work_package | WP-3 |

### QB-062

**A partial-day daily bar is stored as final and never replaced; it can also open a false basis break**

| Field | Value |
|---|---|
| source_refs | raw:DE-20 — scripts/cache_price_candles.py; src/marketdata/candle_availability.py; src/impact/polygon_connector.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/cache_price_candles.py:290, 236, 313-318, 342-353, 390-394; src/impact/polygon_connector.py:142; src/marketdata/candle_availability.py:117-149 [M01 verification: quote matched mechanically in scripts/cache_price_candles.py, src/impact/polygon_connector.py, src/marketdata/candle_availability.py] |
| failure_scenario | Scheduled runs happen during the US session (recent commits at 17:37 and 20:10 UTC). If Polygon returns today's aggregate (status DELAYED is accepted), the partial close and volume are stored with INSERT OR IGNORE and never overwritten. pit-availability-v1 works from the stamp only, not from fetched_at, so after 16:15 ET the partial bar counts as the official close and its volume as final. On the next incremental fetch, check_vintage compares the final close with the stored partial close. An intraday move above 0.5% records consistent=0 and opens a permanent vintage: the instrument (or SPY) series is frozen. |
| root_cause_id | RC-10 |
| severity | S1 |
| depends_on | DE-26, DE-27. |
| downstream_effects | see depends_on |
| owner_gate | none. |
| proposed_fix | cap the daily fetch at the last session whose close_available_at <= now; treat a bar with fetched_at < close_available_at as unavailable. |
| closure_criterion | a synthetic same-day bar is neither stored nor treated as available. |
| required_tests | fake connector returning a same-day bar at 15:00 ET. |
| work_package | WP-3 |

### QB-063

**Minute bars have no basis check, and event studies merge them with daily bars**

| Field | Value |
|---|---|
| source_refs | raw:DE-21 — scripts/cache_price_candles.py; src/marketdata/price_basis.py; scripts/build_event_studies.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/cache_price_candles.py:141-152, 557-569; src/marketdata/price_basis.py:108-125; scripts/build_event_studies.py:96-121 [M01 verification: quote matched mechanically in scripts/build_event_studies.py, scripts/cache_price_candles.py, src/marketdata/price_basis.py] |
| failure_scenario | Minute bars are inserted without a vintage check, and no 1m check is ever recorded, so the guard cannot see a break at minute level. Minute bars fetched after a split (basis B2) end up beside a frozen B1 daily series (DE-27). build_event_studies merges both into one series, so a study can take price_before from a minute bar and price_after from a daily bar on another basis. |
| root_cause_id | RC-10 |
| severity | S1 |
| depends_on | legacy event studies, intraday windows. |
| downstream_effects | see depends_on |
| owner_gate | none. |
| proposed_fix | refuse minute fetches while a daily vintage is open; record checks per interval. |
| closure_criterion | a synthetic split produces no mixed-basis study. |
| required_tests | fake connector with a split between the daily and the minute fetch. |
| work_package | WP-3 |

### QB-064

**pit-availability-v1 rule**

| Field | Value |
|---|---|
| source_refs | raw:DE-22 — src/marketdata/candle_availability.py; src/marketdata/calendar.py |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/marketdata/candle_availability.py:67-75, 97-158 [M01 verification: quote matched mechanically in src/marketdata/calendar.py, src/marketdata/candle_availability.py] |
| failure_scenario | The rule matches the spec, and venues without a rule get nothing. Residuals: (a) availability depends on the stamp only, not on fetched_at (DE-20); (b) every instrument with the `us_and_intl-` prefix gets the NYSE calendar (INFERENCE: a non-US listing would get the wrong rule); (c) the crypto rule is unverified, as the docstring says; (d) volume uses 20:00 ET even on early-close days, which is conservative. |
| root_cause_id | — |
| severity | S3 |
| depends_on | DE-20. |
| downstream_effects | see depends_on |
| owner_gate | none. |
| proposed_fix | add a fetched_at condition; take the venue from the exchange, not from the id prefix. |
| closure_criterion | n/a |
| required_tests | a bar fetched before its close is unresolved. |
| work_package | — |

### QB-065

**Calendar: timezone, DST, holidays, half-days**

| Field | Value |
|---|---|
| source_refs | raw:DE-23 — src/marketdata/calendar.py |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/marketdata/calendar.py:27-31, 95-148, 166-180 [M01 verification: quote matched mechanically in src/marketdata/calendar.py] |
| failure_scenario | Rule-based holidays (Juneteenth from 2022, the Saturday New Year rule, observed shifts) and 13:00 early closes read correctly, and zoneinfo handles DST. Unscheduled closures (for example 2025-01-09) are treated as sessions. session_labels.reaction_session() can then pick a closed day as R0, and the label is excluded instead of moving to the next session. TD-33 is separate and still open. |
| root_cause_id | — |
| severity | S3 |
| depends_on | pit-session-v1 label coverage. |
| downstream_effects | see depends_on |
| owner_gate | none. |
| proposed_fix | add a dated exception list. |
| closure_criterion | 2025-01-09 is reported as closed. |
| required_tests | unit tests for 2025-01-09 and 2018-12-05. |
| work_package | — |

### QB-066

**Legacy pipeline consumers bypass the availability and basis rules**

| Field | Value |
|---|---|
| source_refs | raw:DE-24 — scripts/build_event_studies.py; scripts/build_research_observations.py; src/outcomes/measurement.py; src/modeling/dataset.py; pipeline.yml |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/build_event_studies.py:96-121, 234-245; scripts/build_research_observations.py:27-40; src/outcomes/measurement.py:100-161; src/modeling/dataset.py:62-75; pipeline.yml lines 179, 184, 264 (grep) [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, scripts/build_event_studies.py, scripts/build_research_observations.py] |
| failure_scenario | build_event_studies reads every candle with no availability or basis check, and writes baseline statistics and labels. build_research_observations turns those statistics into features with as_of = cutoff. Outcomes v1, the pipeline default, has no basis check. These are excluded only when the PIT feature policy or the v2 method is chosen. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | DE-18, DE-21. |
| downstream_effects | see depends_on |
| owner_gate | retiring legacy outputs is an owner decision (they stay beside v2 under the versioning rule). |
| proposed_fix | tag legacy outputs as non-PIT and refuse them by default in new experiments. |
| closure_criterion | the dataset builder refuses legacy items unless they are explicitly labelled. |
| required_tests | a dataset test where the default policy excludes legacy features. |
| work_package | OG-1 |

### QB-067

**Portfolio valuation and the backtest clock use the bar stamp, not availability**

| Field | Value |
|---|---|
| source_refs | raw:DE-25 — src/portfolio/valuation.py; src/backtest/calendar.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/portfolio/valuation.py:150-165; src/backtest/calendar.py:183-188, 240-250 [M01 verification: quote matched mechanically in src/backtest/calendar.py, src/portfolio/valuation.py] |
| failure_scenario | A US day bar is stamped at NY midnight, the start of the session. prices_as_of(14:00 UTC on day D) returns bar D, whose close is only known at 20:15 UTC, so it reads a future close. In backtests, fills happen strictly after the stamp, so they are not look-ahead, but crypto bars are valued roughly 20 hours before their close is known. |
| root_cause_id | RC-10 |
| severity | S2 |
| depends_on | risk reports, backtest valuations. |
| downstream_effects | see depends_on |
| owner_gate | none. |
| proposed_fix | filter on close_available_at <= as_of. |
| closure_criterion | a valuation at an intraday time returns the previous session. |
| required_tests | synthetic cache; prices_as_of at an intraday time. |
| work_package | WP-3 |

### QB-068

**Benchmark (SPY) daily handling: full refetch each run, and one tolerance breach freezes the benchmark**

| Field | Value |
|---|---|
| source_refs | raw:DE-26 — scripts/cache_price_candles.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/cache_price_candles.py:113-135 [M01 verification: quote matched mechanically in scripts/cache_price_candles.py] |
| failure_scenario | d_end lies in the future, so the whole SPY range is refetched and compared on every run. A single session that differs by more than 0.5% (a partial bar, or a provider revision) opens a permanent SPY vintage. After that SPY is never extended, and every later abnormal return is unmeasurable for all instruments. (The benchmark vintage check itself is tested: test_price_basis.py:156.) |
| root_cause_id | RC-10 |
| severity | S2 |
| depends_on | DE-20, DE-27, TD-25. |
| downstream_effects | see depends_on |
| owner_gate | the TD-25 decision is still open. |
| proposed_fix | use plan_daily_fetch for the benchmark; require split-sized evidence before opening a vintage. |
| closure_criterion | a 1% revision does not freeze SPY. |
| required_tests | fake connector revising one SPY close by 1%. |
| work_package | WP-3 |

### QB-069

**A basis break has no resolution path**

| Field | Value |
|---|---|
| source_refs | raw:DE-27 — scripts/cache_price_candles.py; src/marketdata/price_basis.py |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/cache_price_candles.py:342-353, 532-537; src/marketdata/price_basis.py:44-46 [M01 verification: quote matched mechanically in scripts/cache_price_candles.py, src/marketdata/price_basis.py] |
| failure_scenario | Once a vintage is open, nothing closes it. The instrument's series is never extended again and its later labels are excluded. That is correct fail-closed behaviour, but with false positives (DE-20, DE-26) the loss has no limit. |
| root_cause_id | RC-10 |
| severity | S2 |
| depends_on | DE-20, DE-26. |
| downstream_effects | see depends_on |
| owner_gate | owner decision on re-basing (a new vintage series beside the old one). |
| proposed_fix | a versioned per-vintage series that consumers select explicitly. |
| closure_criterion | the owner decision is recorded. |
| required_tests | after the decision. |
| work_package | OG-6 |

### QB-070

**Operational IBKR minute bars are archived into price_candle_cache as research bars**

| Field | Value |
|---|---|
| source_refs | raw:DE-28 — src/marketdata/intraday.py; src/capture/runner.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/marketdata/intraday.py:423, 505-512; src/capture/runner.py:840-856 [M01 verification: quote matched mechanically in src/capture/runner.py, src/marketdata/intraday.py] |
| failure_scenario | Raw IBKR minute bars are written with adjusted_close = close and source 'ibkr_operational_archive'. If they reach the research database, consumers that ignore `source` (build_event_studies, the COALESCE read in the intraday view) mix them with split-adjusted Polygon minute bars. price_basis.audit reports mixed sources for 1d only. |
| root_cause_id | RC-10 |
| severity | S2 |
| depends_on | DE-21. |
| downstream_effects | see depends_on |
| owner_gate | none. |
| proposed_fix | filter by source in consumers; audit 1m sources as well. |
| closure_criterion | event studies refuse windows that mix sources. |
| required_tests | synthetic cache with both sources in one window. |
| work_package | WP-3 |

### QB-250

**TD-33 verifier NYSE calendar table ends 2026-12-31 (deadline about six weeks away)**

| Field | Value |
|---|---|
| source_refs | TD-33 (register L4151) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | REPORTED |
| evidence | src/research/td29_td30_verifier.py (register cites the table; the end date string was not found by a quick grep, so the representation was not confirmed) |
| failure_scenario | from 2027-01-01 the verifier treats every session as unknown or misclassifies holidays |
| root_cause_id | RC-10 |
| severity | S2 |
| depends_on | — |
| downstream_effects | TD-29/TD-30 verification |
| owner_gate | none |
| proposed_fix | derive holidays from src/marketdata/calendar.py or extend the table with a test that fails 60 days before its end |
| closure_criterion | test asserting table coverage ≥ today + 365 days |
| required_tests | static coverage test |
| work_package | WP-3 |


## Domain F — Labels and event studies

### QB-071

**Legacy stage 5: price_before is the event-day close for intraday/pre-market events without minute bars (L1)**

| Field | Value |
|---|---|
| source_refs | raw:FG-01 — 13 Nov report §2.1 L1; 12 Nov §F Labels row |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/engine.py:214-219, 128-130, 253-271; src/pointintime/view.py:160-177 (known = stamp <= as_of); scripts/build_event_studies.py:96-121, 234-245 [M01 verification: quote matched mechanically in scripts/build_event_studies.py, src/impact/engine.py, src/pointintime/view.py] |
| failure_scenario | Event first reported 10:00 NY on day D; the D daily bar is stamped 00:00 NY (<= anchor) so it is "known"; if no 1m bar exists before the anchor, price_before = D close (published 16:00, after the reaction). Every dN raw/abnormal return then omits the reaction. When minute bars ARE cached (cache_price_candles caches ±65 min per event day) the baseline is the last minute bar instead, so price_before has two different bases depending on minute coverage. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | research_labels (stage 6) -> scheduled training stage 8 (v1 labels, default) -> predict -> signals. |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision (QUANT_PIT_PATH, 13 Nov §8 decision 1) |
| proposed_fix | keep legacy unchanged (versioning rule); retire it as training source once pit-session-v1 is adopted; mark research_labels v1 as contaminated in metadata. |
| closure_criterion | scheduled training no longer reads research_labels v1, or legacy labels carry a recorded contamination flag. |
| required_tests | synthetic 2-instrument cache with and without minute bars; assert legacy price_before basis differs (reproduction exists: test_legacy_takes_the_event_days_own_close_for_an_intraday_event, per report, not re-verified here). |
| work_package | OG-1 |

### QB-072

**Legacy pre-event volatility and volume baselines include the event session AND mix minute with daily bars (L2, L3, extended)**

| Field | Value |
|---|---|
| source_refs | raw:FG-02 — 13 Nov §2.1 L2/L3 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/engine.py:300-322 (volume), 324-338 (volatility), 340-347; scripts/build_event_studies.py:107-121 (merged daily+1m series passed as `candles`) [M01 verification: quote matched mechanically in scripts/build_event_studies.py, src/impact/engine.py] |
| failure_scenario | (a) the event-day daily bar (stamp <= anchor) is in `known`, so its close and full-day volume enter the "pre-event" baseline. (b) NEW: `known` also contains every cached 1m bar from earlier events' days and from this event's pre-anchor minutes, so the volume mean averages one-minute volumes with full-day volumes and pre-volatility is computed over a series alternating daily and minute returns. `event_volume` is `_candle_at_or_after(candles, anchor)`, which is a 1m bar when minute coverage exists and a full-day bar otherwise. relative_volume / volume_zscore are therefore not comparable across observations. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | FG-05 (features as_of = cutoff claimed clean), stage-8 v1 training. |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision |
| proposed_fix | legacy stays frozen; pit-study-v1 must use daily-only final bars (verify in FG-10); exclude phase-6 statistics from all model feature sets. |
| closure_criterion | no scheduled model consumes liquidity.baseline_* / volatility.pre_volatility from source phase6_event_study. |
| required_tests | synthetic series with minute bars of volume 1 and daily bars of volume 1e6; assert legacy baseline mean is between the two (reproduces), pit baseline uses daily only. |
| work_package | OG-1 |

### QB-073

**Legacy dN windows cover N+1 sessions and have two lengths depending on event timing (L4)**

| Field | Value |
|---|---|
| source_refs | raw:FG-03 — 13 Nov §2.1 L4; 12 Nov §F |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/engine.py:136-165 (future = sessions >= anchor; end = future[N]); src/domain/impact_models.py:93-97 (d1 = 0..1, ..., d20 = 0..20); engine.py:270-271 (after = candle at or after end) [M01 verification: quote matched mechanically in src/attribution/engine.py, src/backtest/engine.py, src/domain/impact_models.py] |
| failure_scenario | After-close event on D: base = D close, end = future[1] = D+2 -> d1 spans sessions D+1 and D+2 (N+1 = 2). Pre-market event on D: base = D close (post-reaction, FG-01), end = D+2 -> relative to the reaction session D the window ends 2 sessions later, while for the after-close event (reaction D+1) it ends 1 session later. Same label name, two horizons. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | research_labels.dN.*; C6 purge uses measured_at of these windows (FG-07). |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision; production label choice (13 Nov §8 decision 2) |
| proposed_fix | none to legacy; pit rows store sessions_after_reaction and sessions_in_interval (verify FG-10). |
| closure_criterion | legacy labels not used for training/evaluation. |
| required_tests | report names test_legacy_dN_ends_one_session_later_for_a_pre_market_event (not re-verified). |
| work_package | OG-1 |

### QB-074

**Legacy minute ("intraday_Nm") windows silently fall back to the next daily bar**

| Field | Value |
|---|---|
| source_refs | raw:FG-04 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/engine.py:147-149, 269-271, 132-134; scripts/build_research_observations.py:209-221 (labels written with measured_at = anchor + N min) [M01 verification: quote matched mechanically in scripts/build_research_observations.py, src/impact/engine.py] |
| failure_scenario | Instrument with no 1m bars for the event day (`--skip-minute`, uncovered ticker, Polygon gap, after-hours event outside minute coverage). intraday_5m end = anchor+5m; first candle at or after is the NEXT daily bar (stamped 00:00 next day, priced at that day's close). The stored `intraday_5m.raw_return` is a ~1-day return, and stage 6 writes it as a label with measured_at = anchor+5 min, i.e. claiming availability ~1 day early. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | research_labels intraday_*; dashboards/impact speed classification (engine.py:480-483). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | in a new version, require the after-bar to be a 1m bar within a tolerance of `end`; otherwise MISSING_CANDLES. |
| closure_criterion | synthetic test where no minute bars exist yields no intraday label. |
| required_tests | hermetic in-memory cache with daily bars only; assert intraday_5m not produced. |
| work_package | OG-1 |

### QB-075

**Stage 6 stamps legacy baseline statistics as point-in-time features (as_of = cutoff)**

| Field | Value |
|---|---|
| source_refs | raw:FG-05 — 13 Nov §2.4 pit-features-v1 ("legacy phase-6 statistics, replaced by *_pit") |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/build_research_observations.py:34-39 (docstring claim), 170-177 (as_of = cutoff), 191-202 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in scripts/build_research_observations.py] |
| failure_scenario | liquidity.baseline_mean_volume / baseline_std_volume / volatility.pre_volatility contain the event session (FG-02) yet pass every as_of <= cutoff leakage gate because as_of is assigned, not derived. Any feature set that includes them (legacy v1 training default) trains on reaction-day information. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | stage-8 default training (see Domain G parity items). |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision |
| proposed_fix | exclude source phase6_event_study statistics from every feature policy (pit-features-v1 claims this; verify in Domain G). |
| closure_criterion | dataset builder for the scheduled default refuses these names. |
| required_tests | synthetic observation with a 50% event-day move; assert feature not in training matrix under the scheduled default. |
| work_package | OG-1 |

### QB-076

**Legacy labels are deleted and rewritten every run; L6 post-volatility drift; volatility labels never produced**

| Field | Value |
|---|---|
| source_refs | raw:FG-06 — 13 Nov §2.1 L6; CLAUDE.md "never rewrite historical labels" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/build_research_observations.py:305-312 (DELETE then INSERT research_labels), 236-243, 135-141; src/impact/engine.py:329-338 (post_candles = every later bar), scripts/build_event_studies.py:127-184 (INSERT OR REPLACE, computed_at restamped) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | (a) every run recomputes all labels from the current cache; a split re-basing, a fused publication time change or cache growth silently changes historical label values, and nothing records the prior value. (b) post_volatility uses every bar after the anchor, so event_study_volatility.volatility_change_pct changes as the cache grows (L6). (c) NEW: the volatility row is stored under window_name "overall", which is not in DEFAULT_WINDOWS, so `window_end` returns None and no `*.volatility_change_pct` label is ever written, contrary to the docstring (lines 41-44). L6 therefore affects stage-5 tables, impact score and dimensions (engine.py:502-507, 589-592), not research_labels. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | any evaluation that reads research_labels is non-reproducible across runs. |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision |
| proposed_fix | freeze legacy (version as v1, stop rewriting) or retire; correct docstring in a later documented change. |
| closure_criterion | two consecutive runs over a grown cache leave stored legacy labels byte-identical, or legacy labels are no longer produced. |
| required_tests | temp DB, build twice with an appended bar; compare labels. |
| work_package | OG-1 |

### QB-077

**research_labels.measured_at for dN is the session START stamp, ~16 h before the close is published (C6 purge too permissive)**

| Field | Value |
|---|---|
| source_refs | raw:FG-07 — 12 Nov §C6 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/build_research_observations.py:135-141, 213-218; src/impact/engine.py:154-165 (end = daily stamp, 00:00 NY) [M01 verification: quote matched mechanically in scripts/build_research_observations.py, src/impact/engine.py] |
| failure_scenario | d5 label ending on session S has measured_at = S 00:00 NY; the price used is S close (16:00 NY). C6 keeps a training row when measured_at < first test cutoff. A test row with cutoff S 10:00 NY keeps a training label whose value depends on the S close, published after the test cutoff: a same-day overlap of up to one session. Also intraday labels (FG-04). |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | scripts/train_models.py C6 purge (verify in Domain G). |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision |
| proposed_fix | purge on availability time (close publication) or use pit labels' resolved_at. |
| closure_criterion | purge test with test cutoff intraday on the label's end session drops the training row. |
| required_tests | synthetic purge test, intraday test cutoff on end session. |
| work_package | WP-4 |

### QB-078

**Every event study and research observation is fully rebuilt each run, with N+1 query loops**

| Field | Value |
|---|---|
| source_refs | raw:FG-08 — mission check "full rebuild"/"N+1" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/build_event_studies.py:207-263 (all events studied, all held in memory, one SELECT per event at 224-226); scripts/build_research_observations.py:335-347 (all studies), 152-243 (up to 8 queries per observation: canonical_events, instruments, volume, volatility, study_id, returns, volume, volatility) [M01 verification: quote matched mechanically in scripts/build_event_studies.py, scripts/build_research_observations.py] |
| failure_scenario | run time and memory grow linearly with the whole corpus every pipeline run; with continue-on-error a timeout leaves stage 6 reading half-updated studies (stage 5 commits once at the end, so partial is less likely; stage 6 also commits once). Each run also restamps computed_at and observation_created_at, so audit timestamps say nothing about when values were first produced. |
| root_cause_id | RC-17 |
| severity | S3 |
| depends_on | pipeline wall-clock; publication size. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | incremental build keyed on inputs digest (as pit-study-v1 does with inputs_digest), batched lookups. |
| closure_criterion | query count per run O(instruments) on a synthetic 1,000-event fixture. |
| required_tests | sqlite3 trace callback counting statements on a temp DB. |
| work_package | WP-5 |

### QB-079

**Stale child rows survive an event-study rewrite**

| Field | Value |
|---|---|
| source_refs | raw:FG-09 — new |
| status | PLAUSIBLE-DEFECT |
| evidence_label | INFERENCE |
| evidence | scripts/build_event_studies.py:127-184 (INSERT OR REPLACE per child key only); src/data_access/impact_schema.py:71-113 (PK (study_id, window_name), no REFERENCES/cascade found); scripts/build_research_observations.py:209-212 (reads returns by study_id regardless of quality) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | a study that had returns becomes UNUSABLE on a later run (e.g. fusion changes first_reported_at so visibility is INCONSISTENT, or history shrinks after a basis-break exclusion): the parent is replaced, returns dict is empty, old child rows remain, and stage 6 still writes their labels (the observation is marked INVALID, so a consumer that does not filter quality uses stale labels). |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | research_labels consumers that do not filter on quality_level. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | delete child rows for the study id within the same transaction before inserting. |
| closure_criterion | synthetic two-run test where the second run is unusable leaves no child rows. |
| required_tests | temp DB two-run test. |
| work_package | WP-2 |

### QB-080

**pit-session-v1 / pit-study-v1 path: windows d1,d3,d5,d10 only; resolved/pending/excluded with named reasons; regular-hours and close-margin cutoffs excluded**

| Field | Value |
|---|---|
| source_refs | raw:FG-10 — 13 Nov §2.1, §3 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/pit_study.py:91 (SCHEDULED_WINDOWS, no d20), 103-109, 160-195 (final = availability resolved AND fetched after close publication), 238-297 (baseline from sessions whose close was published before the cutoff; consecutive-session returns; volume only when volume_known), 333-419, 452-475; src/impact/session_labels.py (header semantics; EXCLUDE_DURING_SESSION when `r0.opens_at <= cutoff`); scripts/build_pit_labels.py (whole file: reads research_observations + price_candle_cache, writes only pit_* tables, exposes no window argument); .github/workflows/pipeline.yml:199-203 (6b gated on vars.QUANT_PIT_PATH) [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, scripts/build_pit_labels.py, src/impact/pit_study.py] |
| failure_scenario | none found in the core semantics. d1 spans base close -> R1 close (sessions_in_interval = 2), stored on every row. Never run on GitHub or on real data (13 Nov §8). |
| root_cause_id | — |
| severity | n/a |
| depends_on | 8b training (FG-20), outcome v2. |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision (enable QUANT_PIT_PATH); production label choice |
| proposed_fix | none for semantics; see FG-11..FG-13 for integrity gaps. |
| closure_criterion | owner enables the path and a GitHub run of 6b/8b/11b is recorded. |
| required_tests | present (READ, not run): tests/impact/test_pit_study.py (incl. test_d20_is_not_a_scheduled_window, test_an_intraday_event_gets_no_label_instead_of_a_future_close, test_pre_event_volatility_and_volume_exclude_the_event_session, test_a_bar_fetched_before_its_close_is_not_an_official_close), tests/impact/test_session_labels.py (test_intraday_event_is_excluded, test_inside_the_close_dissemination_margin_is_excluded), tests/scripts/test_build_pit_labels.py. |
| work_package | — |

### QB-081

**Resolved-label immutability and pit_label_revisions are enforced in Python only; no UPDATE/DELETE path found**

| Field | Value |
|---|---|
| source_refs | raw:FG-11 — 13 Nov §2.1 "A resolved label is immutable" |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/pit_study.py:519-558; src/data_access/pit_schema.py:64-163 (PKs only, no trigger); grep of src/ and scripts/ for writers of pit_event_labels / pit_label_revisions / pit_event_baselines: only pit_study.py:530, 532, 543. [M01 verification: quote matched mechanically in src/data_access/pit_schema.py, src/impact/pit_study.py] |
| failure_scenario | no UPDATE/DELETE statement exists against these tables. Latent: (a) rows are written with INSERT OR REPLACE guarded only by a SELECT in the same function, so any second writer overwrites a resolved row; (b) no trigger refuses UPDATE/DELETE of resolved rows or of revisions; (c) revision PK includes the recomputed digest, so an A->B->A->B oscillation logs only the first B. |
| root_cause_id | — |
| severity | S3 |
| depends_on | label reproducibility. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | additive BEFORE UPDATE/DELETE triggers for status='resolved' rows and for pit_label_revisions. |
| closure_criterion | synthetic test that a direct UPDATE of a resolved row raises. |
| required_tests | in-memory trigger test; Python path covered by tests/scripts/test_build_pit_labels.py:158 test_a_resolved_label_is_never_rewritten_when_prices_change (READ, not run). |
| work_package | — |

### QB-082

**pit_event_baselines (source of *_pit training features and the reaction-volume outcome) is rewritten every run without revision**

| Field | Value |
|---|---|
| source_refs | raw:FG-12; raw:NT-05; raw:KM-11 — new \| merged NT-05: 2026-11-13 §2.1 ("A resolved label is immutable"), §2.4 (`*_pit` features) \| merged KM-11: src/impact/pit_study.py:519-558 (read; file untracked); src/data_access/pit_schema.py:121-163; tests/scripts/test_build_pit_labels.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/pit_study.py:532-533, 555-556 (unconditional INSERT OR REPLACE), 505-516; src/modeling/dataset.py:127-140; src/impact/pit_study.py:398-405 (volatility_change_pct frozen inside the resolved label row) [M01 verification: quote matched mechanically in src/impact/pit_study.py, src/modeling/dataset.py] \| NT-05: src/impact/pit_study.py:532-533, 556; src/modeling/dataset.py:127-140, 253-256 \| KM-11: labels: a stored RESOLVED row is never replaced, differences -> pit_label_revisions (:540-553). Baselines: `INSERT OR REPLACE INTO pit_event_baselines` every run (:556), PK (observation_id, study_version) — the pre-event volatility/volume/relative-volume inputs and their digest are replaced with th… |
| failure_scenario | a late-backfilled bar, a new basis-break record or a moved cutoff changes the pre-event baseline; the stored baseline (training features *_pit and outcomes relative_volume / volume_zscore / reaction_volume) is replaced silently, while the resolved label keeps volatility_change_pct computed from the old pre_volatility. Runs are not reproducible and stored label and baseline disagree; the baseline digest is stored but never compared. \| NT-05: The labels are protected by the immutability and revision rule, but the `*_pit` baseline features fed to PIT training are replaced unconditionally on each 6b run. For example, a later vintage or a re-fetch changes a pre-event bar. A walk-forward run then cannot be reproduced from the stored state, … \| KM-11: a late-arriving or revised pre-cutoff bar changes the baseline; the kept resolved label now sits beside a baseline row (and digest) that was not the one in force when the label resolved; the earlier baseline values are lost. Also `counts["revisions"]` increments even when INSERT OR IGNORE drops a d… |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | walk-forward dataset_digest drifts run to run. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | keep outcome fields of the baseline row immutable once final (revision log like labels); log digest changes of feature fields. |
| closure_criterion | two runs with a changed pre-cutoff bar leave a revision record and the original outcome values. |
| required_tests | temp DB two-run test. |
| work_package | WP-2 |

### QB-083

**A resolved pit label stays tied to its original cutoff but training joins it to the observation's CURRENT cutoff and features**

| Field | Value |
|---|---|
| source_refs | raw:FG-13 — new; 12 Nov §F Identity row (canonical-id churn) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/pit_study.py:536-558 and 408-413 (cutoff is in the digest; differing recomputation keeps the old row); src/data_access/pit_schema.py:117 (PK without cutoff); src/modeling/dataset.py:208-216, 264-276 (joined by observation_id only; Row.cutoff from research_observations; pit_event_labels.cutoff never compared); scripts/build_research_observations.py:122-125, 149-150 [M01 verification: quote matched mechanically in scripts/build_research_observations.py, src/data_access/pit_schema.py, src/impact/pit_study.py] |
| failure_scenario | fusion re-run moves canonical_events.first_reported_at; observation_id is unchanged, stage 6 writes a new information_cutoff, stage 7 computes features at it, the pit label keeps the old cutoff. If the new cutoff is later than the label's outcome session, features such as market.return_5d at the new cutoff contain the label's realized move (look-ahead); if earlier, the label's base close is after the feature cutoff. verify_fold cannot see it because it only uses resolved_at and the new cutoff. |
| root_cause_id | RC-13 |
| severity | S1 |
| depends_on | FG-20, outcome v2 alignment. |
| downstream_effects | see depends_on |
| owner_gate | none for the guard |
| proposed_fix | in load_rows exclude, with a named reason, any pit row whose stored cutoff differs from information_cutoff. |
| closure_criterion | synthetic test with a moved cutoff yields an excluded row with that reason. |
| required_tests | temp DB: build pit labels, move information_cutoff, rebuild, load_rows. |
| work_package | WP-4 |

### QB-084

**Consumers: scheduled training reads research_labels (legacy) by default; pit labels only via opt-in 8b**

| Field | Value |
|---|---|
| source_refs | raw:FG-14; raw:NT-01 — mission check \| merged NT-01: 2026-11-12 §C2/§D ("look-ahead removed"); 2026-11-13 §2.1 L1-L3, §2.4 (pit-features-v1), §7, §8 owner decision 1 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/pipeline.yml:210-217 (stage 8, no --label-version), 224-228 (8b); scripts/train_models.py:576-578 (default v1); src/modeling/dataset.py:219-228 (v1 -> research_labels), 201-216 (pit -> pit_event_labels), 243-251 (feature policy applied only when pit); scripts/train_models.py:131-203, 238-256 (single path -> research_labels) [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, scripts/train_models.py, src/modeling/dataset.py] \| NT-01: src/modeling/dataset.py:183-186, 219-228, 243-249; scripts/train_models.py:576-577 (default label version v1); .github/workflows/pipeline.yml:210-217 (s08 with no `--label-version`) |
| failure_scenario | until QUANT_PIT_PATH is enabled every scheduled model is trained/evaluated on research_labels (FG-01..FG-07) with all-numeric-v1 features, which admit the contaminated phase-6 statistics (FG-05) and final fused-state features (TD-32). Walk-forward rigour is applied to contaminated inputs, so its verdicts look stronger than they are. Other research_labels readers (dashboard, experiments, research scripts) were not enumerated here. \| NT-01: The scheduled stage 8 runs with label version v1 and feature policy all-numeric-v1. It admits `volatility.pre_volatility` and `liquidity.baseline_*_volume` (the 11-13 report itself says these include the event session, L2/L3), final fused-state features (TD-32) and phase-8 rows computed before the … |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | stage 9 predictions, signals, outcomes. |
| downstream_effects | see depends_on |
| owner_gate | B-PIT; B-LABEL |
| proposed_fix | owner decision; meanwhile persist a "legacy labels, known look-ahead" note on every v1 evaluation. |
| closure_criterion | stage 8 trains on pit-session-v1, or v1 evaluations carry the note. |
| required_tests | tests/scripts/test_train_walk_forward.py:347 test_the_default_label_version_stays_legacy documents the default (READ, not run). |
| work_package | OG-1 |


## Domain G — Features, datasets, training, evaluation, model types and inference

### QB-085

**pit-features-v1 training/scoring parity**

| Field | Value |
|---|---|
| source_refs | raw:FG-15 — 13 Nov §2.4 M5 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/dataset.py:108-124 (one policy function), 127-140, 243-256; src/modeling/inference.py:323-351 (same function, same *_pit source), 352-363 [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | same function and same baseline source in both paths. Differences: (a) at scoring the policy is called with as_of=None/cutoff=None and the as_of rule is applied separately, dropping the WHOLE row as leaky instead of the single feature (stricter, so fail-closed); (b) a feature with NULL as_of is admitted in both paths (dataset.py:121-123), so the as_of rule is fail-open for rows with no as_of (any non-phase8 source); (c) the pit path is selected by `label_version` string only. |
| root_cause_id | — |
| severity | S3 |
| depends_on | FG-13. |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision |
| proposed_fix | treat NULL as_of as unknown and exclude with a named reason in both paths. |
| closure_criterion | synthetic feature with NULL as_of is excluded in training and scoring. |
| required_tests | tests/scripts/test_train_walk_forward.py:298 and :357 exist (READ, not run); add a NULL-as_of case. |
| work_package | — |

### QB-086

**compute_features.py PIT fix (C2) verified**

| Field | Value |
|---|---|
| source_refs | raw:FG-16 — 12 Nov §C2 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/compute_features.py:184-205 (candles_known_at: close_known / volume_known, unresolved availability never known), 209-221 (prior_events strictly before cutoff), 224-226 and 394-401 (calculation tag carries pit-availability-v1), 474-487; src/features/engine.py:75-92 (articles/events filtered through PointInTimeView) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | none for the stated fix. See FG-23 for the remaining finality/basis gap. |
| root_cause_id | — |
| severity | n/a |
| depends_on | dataset.py REASON_UNTAGGED relies on the calculation tag. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | none |
| closure_criterion | n/a |
| required_tests | tests/scripts/test_feature_point_in_time.py, tests/scripts/test_compute_features.py (exist; READ names only, not run). |
| work_package | — |

### QB-087

**Walk-forward folds, embargo, exclusions, training-only preprocessing, determinism**

| Field | Value |
|---|---|
| source_refs | raw:FG-17 — 13 Nov §2.4; 12 Nov §F |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/walk_forward.py:99-117 (config, seed 20261113), 201-228 (expanding folds, never split a shared cutoff), 277-345 (unresolved/embargo/shared-information/missing exclusions, each recorded), 348-380 (independent verify_fold, run raises on any violation at 495-497), 231-248 (feature selection from training rows), 500-513 (regime terciles from training rows), algorithms.py:100-150 (standardisation inside fit); scripts/train_models.py:562, 128, 480-482 (EMBARGO_DAYS 6.0 passed into the walk-forward config) [M01 verification: quote matched mechanically in scripts/train_models.py, src/modeling/algorithms.py, src/modeling/walk_forward.py] |
| failure_scenario | no defect found in fold logic. Notes: embargo is calendar days on cutoffs (6 d) on top of the exact resolution purge; folds are by row count, so fold length in time varies; no target encoding exists in the scheduled path (categoricals are dropped, dataset.py:240-242); bootstrap seeds are derived deterministically (walk_forward.py:435-438). |
| root_cause_id | — |
| severity | n/a |
| depends_on | inputs contaminated under v1 (FG-14). |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision |
| proposed_fix | none |
| closure_criterion | n/a |
| required_tests | tests/modeling/test_walk_forward.py:50-183 (folds, purge, embargo, shared report, verifier, training-only standardisation and selection) (READ, not run). |
| work_package | — |

### QB-088

**C6 purge in the single-split path uses raw measured_at (no +1 day), unlike walk-forward**

| Field | Value |
|---|---|
| source_refs | raw:FG-18; raw:NT-02 — 12 Nov §C6 \| merged NT-02: 2026-11-12 §C6, §D ("Training-label purge -> train_models.py (stage 8)") |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/train_models.py:238-256, 266-292 (end < first_test with raw measured_at), 636-640; contrast src/modeling/dataset.py:76-78, 227 (LEGACY_RESOLUTION_ALLOWANCE = 1 day) [M01 verification: quote matched mechanically in scripts/train_models.py, src/modeling/dataset.py] \| NT-02: scripts/train_models.py:570, 597-601, 635-650; src/modeling/walk_forward.py:283-293 |
| failure_scenario | see FG-07: a training label ending on session S (measured_at S 00:00 NY, value uses S close) is kept when the first test cutoff is S 10:00 NY. Applies to `--validation single` only (non-default since 13 Nov). Also the single path has no shared-report/article purge. \| NT-02: None for correctness: walk-forward applies a stricter exact-resolution purge. The 11-12 report's wiring claim for C6 is stale. Anyone verifying C6 on stage 8 output finds no "Eliminate din antrenare" line. |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | historical model_evaluations rows produced by the single split. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | use dataset.load_rows resolution times in the single path, or retire it. |
| closure_criterion | purge test with an intraday first test cutoff on the label end session. |
| required_tests | extend tests/scripts/test_training_label_purge.py. |
| work_package | WP-4 |

### QB-089

**Baseline population parity and regression baselines (M2, M3); single split overstates the effective sample**

| Field | Value |
|---|---|
| source_refs | raw:FG-19 — 12 Nov §F Modelling; 13 Nov §2.4 M2/M3 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/engine.py:46-66 (regression baselines historical mean + constant zero), 371-388 (all scored on the model's answered rows), 352-358 and 445-451 (cluster_count passed in, not recomputed); scripts/train_models.py:650-651, 699-702 (cluster_count = clusters of ALL test rows); src/domain/model_models.py ModelEvaluation.effective_sample_size/small_sample/is_deployable (cluster_count or sample_size; small_sample < 30 blocks); walk-forward: walk_forward.py:515-527 one population per fold [M01 verification: quote matched mechanically in scripts/train_models.py, src/domain/model_models.py, src/modeling/engine.py] |
| failure_scenario | single split, model abstains on rows with a missing feature: sample_size becomes the answered count, but cluster_count stays the cluster count of all test rows. If the answered rows come from 12 instruments while the test set spans 79, effective_sample_size = 79, small_sample False, and is_deployable can be True on 12 effective clusters. Walk-forward counts clusters on the scored rows (walk_forward.py:556) and is not affected. |
| root_cause_id | RC-13 |
| severity | S1 |
| depends_on | TD-16 gate on single-split models. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | recompute cluster_count from the answered rows in engine.evaluate (needs cluster ids passed in). |
| closure_criterion | synthetic test with abstentions concentrated in clusters yields small_sample True. |
| required_tests | walk-forward parity tests exist (test_walk_forward.py:192, 206, 377); no test of engine.evaluate's answered-row population was located by name. |
| work_package | WP-4 |

### QB-090

**`unjudged` semantics and the TD-16 quality gate**

| Field | Value |
|---|---|
| source_refs | raw:FG-20 — TD-16; 13 Nov §2.4 "No folds means no verdict" |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/train_models.py:409-418 (no valid fold -> no comparisons, beats_all None), 325-332 (three-state persistence); src/domain/model_models.py ModelEvaluation.beats_all_baselines (None when no comparisons), is_deployable (None/False/True; small_sample blocks); src/modeling/selection.py:350-405; src/modeling/promotion.py:164-172 (refuses when not may_be_promoted) [M01 verification: quote matched mechanically in scripts/train_models.py, src/domain/model_models.py, src/modeling/promotion.py] |
| failure_scenario | gate is correct as written. Residual: an unjudged or NOT-qualified model is still persisted with status EVALUATED and is selectable under EXPERIMENTAL (FG-26). For the walk-forward path, if a lower-bound comparison has no interval its gate is skipped (train_models.py:425-431) but the 30-cluster small_sample rule then blocks deployment, since intervals exist from 20 clusters. |
| root_cause_id | — |
| severity | n/a |
| depends_on | FG-26. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | none |
| closure_criterion | n/a |
| required_tests | tests/modeling/test_model_quality_gate.py:190 test_a_model_with_no_evaluation_is_unjudged_not_eligible, :314 test_an_unjudged_model_cannot_be_promoted; tests/scripts/test_train_walk_forward.py:151 (READ, not run). |
| work_package | — |

### QB-091

**DECISION_STUMP declared but untrainable**

| Field | Value |
|---|---|
| source_refs | raw:FG-21; raw:KM-21 — mission check \| merged KM-21: src/domain/model_models.py:76; src/modeling/algorithms.py:330 |
| status | ABSENT/NOT-IMPLEMENTED |
| evidence_label | CONFIRMED (code) |
| evidence | src/domain/model_models.py:76; src/modeling/algorithms.py:314-330 (no FITTERS entry; fit raises ValueError) [M01 verification: quote matched mechanically in src/domain/model_models.py, src/modeling/algorithms.py] \| KM-21: DECISION_STUMP appears only in model_models.py:76 under src/; algorithms.py has no stump branch and ends in `raise ValueError(f"unsupported model family: {family}")` (:330). |
| failure_scenario | any configuration, experiment template or challenger naming decision_stump fails at fit time; a persisted row with this family would load (ModelFamily accepts it) and predict_one would fall through to the linear path and abstain. Fail-closed. \| KM-21: a model spec using the family fails at fit time. |
| root_cause_id | RC-13 |
| severity | S3 |
| depends_on | none scheduled. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (implement or remove from the enum as a new version) |
| proposed_fix | owner decision. |
| closure_criterion | enum and FITTERS agree. |
| required_tests | tests/modeling/test_modeling.py:375-377 asserts the raise (READ, not run). |
| work_package | WP-4 |

### QB-092

**Feature stage applies availability but not bar finality (L5) or the price-basis guard**

| Field | Value |
|---|---|
| source_refs | raw:FG-23 — 13 Nov §2.1 L5, §2.2 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/compute_features.py:154-165 (load_candles reads no fetched_at), 184-205; grep: PriceBasisGuard / price_basis not referenced in scripts/compute_features.py or src/features/ (only pit_study, measurement_v2, outcomes/pipeline, build_pit_labels, run_pit_baseline) [M01 verification: quote matched mechanically in scripts/compute_features.py] |
| failure_scenario | a daily bar fetched at 12:00 on day D (partial session, never overwritten by INSERT OR IGNORE) is "known" for any cutoff after D's close publication, so market.return_1d / volatility.realized_20d use a noon price as the official close; a pre-fix mixed-basis series yields a fabricated split return in return/volatility features. pit-features-v1 admits these because they carry the availability tag. Same values at scoring, so no skew, but wrong inputs in both. |
| root_cause_id | RC-04 |
| severity | S2 |
| depends_on | all models; regime terciles. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | new feature input rule version (e.g. inputs pit-availability-v1 + finality + price-basis-v1) beside the current tag. |
| closure_criterion | synthetic bar with fetched_at before close is not used by the feature stage. |
| required_tests | hermetic temp DB with a partial bar and a basis break. |
| work_package | WP-3 |

### QB-093

**LINEAR_REGRESSION parameters are stored as family "ridge_regression"**

| Field | Value |
|---|---|
| source_refs | raw:FG-24 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/algorithms.py:320 (LINEAR_REGRESSION -> fit_ridge alpha=0), 117, 142, 146 (fit_ridge always writes RIDGE_REGRESSION.value) [M01 verification: quote matched mechanically in src/modeling/algorithms.py] |
| failure_scenario | a linear model persisted to trained_models has family linear_regression while parameters_json.family is ridge_regression; any audit or dispatcher keyed on parameters.family misreports it. No scheduled caller today. |
| root_cause_id | RC-13 |
| severity | S3 |
| depends_on | none scheduled |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | pass the family into fit_ridge. |
| closure_criterion | fit(LINEAR_REGRESSION) returns family linear_regression. |
| required_tests | unit test on fit(). |
| work_package | WP-4 |

### QB-094

**BASELINE_RANDOM is a constant, not a random baseline**

| Field | Value |
|---|---|
| source_refs | raw:FG-25 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/algorithms.py:89-93, 256-258 [M01 verification: quote matched mechanically in src/modeling/algorithms.py] |
| failure_scenario | every row re-seeds with 42 and takes the first draw, so all predictions are identical (1.0 if base_rate exceeds that first draw, else 0.0). Any comparison against "random guessing" would compare against a constant. No caller uses it today (grep). |
| root_cause_id | RC-13 |
| severity | S3 |
| depends_on | none scheduled |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | derive the per-row draw from seed + row index / observation id. |
| closure_criterion | predictions vary across rows deterministically. |
| required_tests | unit test on predict_batch. |
| work_package | WP-4 |

### QB-095

**`--experimental` selection takes the newest trained model regardless of verdict or label version**

| Field | Value |
|---|---|
| source_refs | raw:FG-26 — TD-16; pipeline.yml stage 9 comment |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/selection.py:340-347 (candidates filtered by label_name only), 403-405 (`return pool[0]`); scripts/predict.py:84, 108 (label d5.abnormal_return, EXPERIMENTAL); .github/workflows/pipeline.yml:243-246; src/modeling/promotion.py:176-189 (incumbent retirement by label_name only) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | pool[0] is the newest by trained_at with no filter on verdict, degeneracy or label_version (docstring says "newest evaluated"; status is EVALUATED for every persisted model, so it holds formally). When 8b succeeds, stage 9 scores with the pit model; when 8b fails or is disabled, the legacy model; when 8 fails but an older pit model is newest, that one. The model definition behind the experimental signals flips between label versions run to run without any field recording the switch beyond trained_model_id. Promoting a pit model retires the legacy ACTIVE model of the same label name and vice versa. |
| root_cause_id | RC-09 |
| severity | S2 |
| depends_on | signals, outcomes, attribution; FG-27. |
| downstream_effects | see depends_on |
| owner_gate | PIT adoption decision |
| proposed_fix | select/promote by (label_name, label_version); predict.py takes --label-version. |
| closure_criterion | with a newer pit model present, `predict --label-version v1` scores the v1 model. |
| required_tests | tests/modeling/test_model_quality_gate.py:269 test_experimental_policy_returns_the_newest_evaluated_model and :290 test_a_label_mismatch_is_not_rescued_by_the_gate exist (READ, not run); add a label-version case. |
| work_package | WP-4 |

### QB-096

**Legacy and point-in-time models share one model identity (qualified_id)**

| Field | Value |
|---|---|
| source_refs | raw:FG-27 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/domain/model_models.py:130-131 (`qualified_id = model_id:version`); scripts/train_models.py:367-388 (same model_id "ridge_abnormal_return"/"logistic_direction", version "v1" for both label versions; only feature_set_id differs); src/modeling/engine.py:313-315 (predictions carry the spec qualified_id); src/signals/strategy.py:177-190 (grouped by model_qualified_id) [M01 verification: quote matched mechanically in scripts/train_models.py, src/domain/model_models.py, src/modeling/engine.py] |
| failure_scenario | a v1 (legacy-label) model and a pit-session-v1 model both appear as ridge_abnormal_return:v1. Signal generation keeps one prediction per qualified_id (newest trained), so the two definitions are treated as refits of one specification; any aggregate keyed on qualified_id (outcomes, attribution, dashboards) mixes leaked-label and PIT models. CLAUDE.md: a change of meaning is a new version. |
| root_cause_id | RC-09 |
| severity | S2 |
| depends_on | FG-26, outcome v2 attribution. |
| downstream_effects | see depends_on |
| owner_gate | none (identity versioning is additive) |
| proposed_fix | give the pit specification its own model_id or version (e.g. version "pit-v1"); never rewrite existing rows. |
| closure_criterion | the two specifications have different qualified_ids. |
| required_tests | synthetic train of both versions; assert distinct qualified_ids and no cross-version supersession in current_predictions. |
| work_package | WP-4 |

### QB-097

**Calibration and drift monitoring have no scheduled caller**

| Field | Value |
|---|---|
| source_refs | raw:FG-28 — mission check |
| status | ABSENT/NOT-IMPLEMENTED |
| evidence_label | CONFIRMED (code) |
| evidence | grep of src/, scripts/, .github/: src/modeling/calibration.py imported only by scripts/research_f6c.py (no workflow references it); ModelingEngine.detect_drift (src/modeling/engine.py:483-518) referenced only in tests/modeling/test_modeling.py (the paper detect_drift in src/paper/comparison.py:210 is a different function, called by run_paper_session.py); engine.evaluate computes compute_calibration only in the single split (engine.py:420-422); walk-forward classification metrics include a calibration table/ECE (evaluation.py:143-205) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | a deployed or experimental model is never checked for feature drift or calibration decay after training; the only automatic check is retraining every run. |
| root_cause_id | RC-12 |
| severity | S2 |
| depends_on | model quality between promotions. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (whether to schedule monitoring; no workflow change by auditors) |
| proposed_fix | owner decision. |
| closure_criterion | a scheduled step writes drift/calibration records for the selected model. |
| required_tests | hermetic test of the wired step on synthetic predictions. |
| work_package | WP-5 |

### QB-098

**Cost-aware usefulness is labelled a diagnostic, not a backtest**

| Field | Value |
|---|---|
| source_refs | raw:FG-29 — 13 Nov §2.5 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/evaluation.py:280-335 (docstring "THIS IS NOT A BACKTEST", `assumptions` key); src/modeling/walk_forward.py:625-650 (label_interval note: starts at the prior close, untradeable); stored only in walk_forward_runs.summary_json (walk_forward_schema.py:129), no other reader found [M01 verification: quote matched mechanically in src/data_access/walk_forward_schema.py, src/modeling/evaluation.py, src/modeling/walk_forward.py] |
| failure_scenario | minor: the persisted dict carries backtest-like keys (max_drawdown_of_cumulative_net, total_net) but no explicit "diagnostic_not_backtest" field; a future dashboard reader could present it as performance. Overlapping events are summed as if sequential. |
| root_cause_id | — |
| severity | S3 |
| depends_on | none today. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | add an explicit `kind: "diagnostic, not a backtest"` field in a new contract version. |
| closure_criterion | persisted summary carries the field. |
| required_tests | tests/modeling/test_walk_forward.py:300 test_costs_are_charged_once_per_traded_event, :309 test_noise_leaves_nothing_after_costs (READ, not run). |
| work_package | — |

### QB-099

**`_clean_rows` (TD-26): complete-case over the union of features**

| Field | Value |
|---|---|
| source_refs | raw:FG-30 — TD-26 (register lines 1083-1110, 3235, 3627) |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/algorithms.py:36-54 (unchanged complete-case, no per-column report); walk-forward default first selects columns with >= 60% training coverage (walk_forward.py:231-248) and records per-fold dropped features and missing-feature exclusions (prepare_fold 316-327); fit_final does the same (657-680); single split passes every numeric feature to engine.train (train_models.py:689-704) [M01 verification: quote matched mechanically in scripts/train_models.py, src/modeling/algorithms.py, src/modeling/walk_forward.py] |
| failure_scenario | `--validation single` can still empty the fit set because of one sparse column and does not say which; the scheduled default no longer does (columns below coverage are dropped by name and reported). |
| root_cause_id | — |
| severity | S3 |
| depends_on | FG-18, FG-19 (single path). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | retire the single split or reuse select_features there. |
| closure_criterion | single split reports dropped columns. |
| required_tests | tests/modeling/test_walk_forward.py:174, 206 (READ, not run). |
| work_package | — |

### QB-100

**Averaging predictions across historical models (12 Nov §F Signals)**

| Field | Value |
|---|---|
| source_refs | raw:FG-31 — 12 Nov §F Signals row; 13 Nov §2.6 S1 |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/strategy.py:145-190 (one prediction per model_qualified_id, newest trained, deterministic tie-break, horizon filter); scripts/generate_signals.py:166 (caller); src/modeling/inference.py scores with one selected model per run [M01 verification: quote matched mechanically in scripts/generate_signals.py, src/modeling/inference.py, src/signals/strategy.py] |
| failure_scenario | averaging is gone. Predictions with an empty model_qualified_id are all kept (strategy.py:183-185) and would still be pooled; and because of FG-27 a legacy and a PIT model collapse into one key. |
| root_cause_id | — |
| severity | n/a |
| depends_on | FG-27 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | see FG-27. |
| closure_criterion | n/a |
| required_tests | tests/signals/test_signal_output_consistency.py:59, 66, 78 (READ, not run). |
| work_package | — |

### QB-101

**The deployed model's feature set is selected on all rows and is never itself evaluated out of sample**

| Field | Value |
|---|---|
| source_refs | raw:FG-32 — new |
| status | PLAUSIBLE-DEFECT |
| evidence_label | INFERENCE |
| evidence | src/modeling/walk_forward.py:657-680 (fit_final reselects columns on all resolved rows); 316-318 (each fold selects its own columns); scripts/train_models.py:516-532 (deployed model's evaluation = pooled fold record) [M01 verification: quote matched mechanically in scripts/train_models.py, src/modeling/walk_forward.py] |
| failure_scenario | the walk-forward evaluates the selection PROCEDURE; the deployed column set can differ from every fold's (e.g. a feature whose coverage rose in recent data). The gate then certifies a model whose exact specification has no out-of-sample record. Standard practice, but the persisted evaluation does not record the difference. |
| root_cause_id | RC-13 |
| severity | S3 |
| depends_on | promotion decisions. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | persist the deployed columns beside each fold's columns and flag when they differ. |
| closure_criterion | evaluation notes list the column-set difference. |
| required_tests | synthetic dataset with late-arriving coverage. |
| work_package | WP-4 |

### QB-249

**TD-34 FeatureEngine cache key omits context metadata (event.novelty_365d can be served from another context)**

| Field | Value |
|---|---|
| source_refs | TD-34 (register L4226) |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/features/engine.py:226-231 key = (feature_id, version, instrument_id, cutoff) — re-verified by the M01 main agent |
| failure_scenario | two events for the same instrument and cutoff with different event history share one cached novelty value; the second observation gets the first one's feature |
| root_cause_id | RC-13 |
| severity | S1 |
| depends_on | — |
| downstream_effects | training and scoring features |
| owner_gate | register says owner decision on the fix shape |
| proposed_fix | include a digest of the context fields each feature reads (or the event id) in the key; bump feature version |
| closure_criterion | two contexts differing only in event history yield different values |
| required_tests | FeatureEngine unit test with two contexts, same instrument and cutoff |
| work_package | WP-4 |

### QB-254

**compute_features resolves the archive as <dirname(--db)>/archives; with a DB outside the repo news features become near-null while reporting success**

| Field | Value |
|---|---|
| source_refs | register U25 (L3396-3404, 3780-3792) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | REPORTED |
| evidence | scripts/compute_features.py:61, 316 (archive under data/archives documented); path derivation not re-read in M01 |
| failure_scenario | --db pointing at a disposable copy elsewhere silently loses archived news inputs |
| root_cause_id | RC-02 |
| severity | S2 |
| depends_on | — |
| downstream_effects | features on disposable copies |
| owner_gate | none |
| proposed_fix | explicit --archive-dir; refuse when the directory is missing |
| closure_criterion | missing archive dir is an error |
| required_tests | temp DB without archive dir → refused |
| work_package | WP-3 |

### QB-255

**technical.rsi_14 documented as Wilder's RSI but reported implemented unsmoothed**

| Field | Value |
|---|---|
| source_refs | register U27 (L3578-3590, 3847) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | REPORTED |
| evidence | src/features/library.py:179, 416-417 (docstring says Wilder); implementation not re-read in M01 |
| failure_scenario | feature values differ from the documented definition |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | — |
| downstream_effects | feature semantics |
| owner_gate | a fix changes meaning → new feature version |
| proposed_fix | either correct the docstring or add rsi_14 v2 (Wilder) beside v1 |
| closure_criterion | definition and implementation agree |
| required_tests | known-answer RSI test |
| work_package | WP-4 |


## Domain H — Predictions and signals

### QB-102

**One current prediction per specification and horizon**

| Field | Value |
|---|---|
| source_refs | raw:HI-01 — 2026-11-13 report "Signals" fixes; TD register 2026-11-12 "predictions from every historical model are averaged per row" |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/strategy.py:145-193; scripts/generate_signals.py:155-175 [M01 verification: quote matched mechanically in scripts/generate_signals.py, src/signals/strategy.py] |
| failure_scenario | n/a for the main path (newest trained model per model_qualified_id kept; ties by predicted_at then prediction_id). Residual fail-open edges recorded separately as HI-12. |
| root_cause_id | — |
| severity | S1 |
| depends_on | agreement (classify_agreement counts distinct specs), confidence, expected_return. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | none for the main path. |
| closure_criterion | test proving refits collapse to one per spec and other-horizon models are excluded (see test coverage note at end of H section). |
| required_tests | synthetic predictions list with 3 refits of one spec + 1 other-horizon model; assert kept == newest only, counts == {superseded_refit:2, other_horizon:1}. |
| work_package | — |

### QB-103

**P(up) - 0.5 is used for direction only; classifier-only candidates can never pass (strength None)**

| Field | Value |
|---|---|
| source_refs | raw:HI-02 — mandatory check "P(up)-0.5 as signal strength" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/strategy.py:129-142, 381-397; src/signals/validator.py:157-164 [M01 verification: quote matched mechanically in src/signals/strategy.py, src/signals/validator.py] |
| failure_scenario | a candidate whose only usable contributions are logistic (probability_up set) gets combined=None -> strength None; direction is LONG/SHORT from mean(P(up)-0.5) -> validator always appends BELOW_STRENGTH_THRESHOLD. A classifier-only specification (e.g. walk-forward challenger `logistic_l2`) can never yield an ACTIVE signal, regardless of P(up). In mixed ridge+logistic sets, direction comes from the ridge mean only (line 396); the classifier votes only via agreement. P(up)-0.5 is never used as strength. |
| root_cause_id | RC-11 |
| severity | S2 |
| depends_on | HI-05 (confidence for mixed sets comes only from the classifier's confidence). |
| downstream_effects | see depends_on |
| owner_gate | D-NEW-THRESHOLDS |
| proposed_fix | either document that classifier-only signals are always suppressed (and add a distinct suppression reason such as `no_return_forecast`) or define a versioned strength for probabilistic views (new strategy version). |
| closure_criterion | explicit, tested behaviour for classifier-only candidates with a named reason. |
| required_tests | candidate with one logistic contribution P(up)=0.9 -> assert status and suppression reason; mixed ridge(-0.02)+logistic(0.9) -> assert documented direction. |
| work_package | OG-7 |

### QB-104

**Probabilities excluded from expected return**

| Field | Value |
|---|---|
| source_refs | raw:HI-03 — 2026-11-13 report (S2 "0.55 and +0.01 averaged into 28 %") |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/strategy.py:376-386 [M01 verification: quote matched mechanically in src/signals/strategy.py] |
| failure_scenario | n/a. Side gap: `Signal.probability_up` is copied from `candidate.probability_up` (validator.py:220), but MLDirectionalStrategy never sets probability_up on the candidate (strategy.py:426-455) -> the signals.probability_up column is always NULL even when a classifier contributed (contribution rows do carry it). S3. |
| root_cause_id | — |
| severity | S3 |
| depends_on | any consumer reading signals.probability_up. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | populate candidate.probability_up (e.g. mean P(up) of classifier contributions) or drop the column from the signal contract. |
| closure_criterion | field populated or removed, with a test. |
| required_tests | logistic contribution -> stored signal row has non-NULL probability_up (temp DB). |
| work_package | — |

### QB-105

**signal_id and identity hash use different version fields; strategy configuration version is lost**

| Field | Value |
|---|---|
| source_refs | raw:HI-04 — TD register 2026-11-12 "signal_id and the identity hash use different version fields (latent)"; 2026-11-13 "a different claim can no longer overwrite a stored signal id" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/strategy.py:322-330; src/signals/validator.py:100-105, 231; src/signals/engine.py:108-113, 173-189; src/data_access/signal_repository.py:118-160 [M01 verification: quote matched mechanically in src/data_access/signal_repository.py, src/signals/engine.py, src/signals/strategy.py] |
| failure_scenario | (a) The strategy's configuration_version (e.g. a changed strength_scale) feeds candidate_id -> signal_id, but the validator overwrites provenance.configuration_version with the VALIDATOR config version, which feeds the identity hash. If STRATEGY.configuration_version moves v1->v2 while ValidationConfig stays "v1", the identity hash is unchanged -> find_by_identity returns the old signal -> the new configuration's claim for an already-seen cutoff is silently counted as a duplicate and never stored. (b) If only the validator version changes, signal_id is unchanged but the identity differs -> history_conflict -> not written (counted duplicates_skipped/history_conflicts). (c) The strategy's own configuration_version is not stored on any signal row (the column holds the validator version), so stored signals cannot be traced to the strategy parameters that produced them. INSERT OR REPLACE his… |
| root_cause_id | RC-09 |
| severity | S2 |
| depends_on | signal_outcomes/evaluate_signals, attribution and memory that group by configuration_version. |
| downstream_effects | see depends_on |
| owner_gate | none (new field = additive schema change; owner approves schema changes) |
| proposed_fix | add `validation_config_version` as a separate additive column; keep provenance.configuration_version = strategy configuration; derive signal_id and identity from the same tuple (new identity version beside the old; never rewrite stored hashes). |
| closure_criterion | signal_id and identity derived from identical inputs; both versions stored; test for (a) and (b). |
| required_tests | temp DB; generate with strategy cfg v1, then cfg v2 same cutoff -> assert second claim is stored (not a duplicate); validator v2 same cutoff -> assert behaviour documented. |
| work_package | WP-4 |

### QB-106

**Confidence ceiling vs downstream 0.40 floor: a single-specification regression signal can never be sized**

| Field | Value |
|---|---|
| source_refs | raw:HI-05 — mandatory check; src/trading/loop.py comment "all four eligible signals carry confidence 0.30" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/strategy.py:110-126, 196-229, 387-400; src/modeling/engine.py:311-329; src/signals/validator.py:72; src/portfolio/constraints.py:149-157; src/trading/loop.py:655-668 [M01 verification: quote matched mechanically in src/modeling/engine.py, src/portfolio/constraints.py, src/signals/strategy.py] |
| failure_scenario | Ridge (regression) predictions carry confidence=None (engine.py only sets confidence for LOGISTIC_REGRESSION) -> base 0.5. predict.py scores with ONE selected model per label -> one specification -> INSUFFICIENT_EVIDENCE factor 0.6. Ceiling = 0.5 x quality x 0.6 x sample: high 0.30, medium 0.24, low 0.15; small-sample halves again. Generation floor 0.25 passes only "high"-quality, non-small-sample signals (0.30); the HARD portfolio floor 0.40 rejects every one of them. Only >=2 agreeing distinct specs (0.50) or a classifier contribution (base = classifier confidence) can exceed 0.40 — and classifier-only candidates are always suppressed (HI-02). Units: for regression models confidence carries no model information at all (constant 0.5 placeholder x data-quality x agreement). |
| root_cause_id | RC-11 |
| severity | S2 |
| depends_on | portfolio sizing, trading loop, paper sessions (no signal can add exposure). |
| downstream_effects | see depends_on |
| owner_gate | D-NEW-THRESHOLDS |
| proposed_fix | document the reachable confidence set per model family; decide whether regression models need an uncertainty source (e.g. walk-forward residual dispersion) as a new strategy version. |
| closure_criterion | a table of reachable confidence values per (family, #specs, quality) in docs plus a test asserting the ceiling. |
| required_tests | compute_confidence(None,'high',INSUFFICIENT_EVIDENCE) == 0.30; medium -> 0.24 < 0.25. |
| work_package | OG-7 |

### QB-107

**Stale-at-birth suppression**

| Field | Value |
|---|---|
| source_refs | raw:HI-06 — 2026-11-13 report (S4) |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/validator.py:198-209, 226-228 [M01 verification: quote matched mechanically in src/signals/validator.py] |
| failure_scenario | n/a (validity 5 d from cutoff < freshness 7 d is now handled). |
| root_cause_id | — |
| severity | S2 |
| depends_on | superseding (a suppressed signal does not supersede). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | none |
| closure_criterion | test present (see test note). |
| required_tests | cutoff = now - 6 d -> STALE_PREDICTION, not ACTIVE. |
| work_package | — |

### QB-108

**--allow-small-sample keeps the caveat and the confidence halving**

| Field | Value |
|---|---|
| source_refs | raw:HI-07 — TD 2026-11-12 "--allow-small-sample removes the caveat"; 2026-11-13 fix |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/generate_signals.py:297-307; src/signals/validator.py:88-91, 192-196; src/signals/strategy.py:418-419 [M01 verification: quote matched mechanically in scripts/generate_signals.py, src/signals/strategy.py, src/signals/validator.py] |
| failure_scenario | n/a. Note: the flag is per trained model with ANY small_sample=1 evaluation (generate_signals.py:89-94), and the validator detects it by substring "small-sample" in caveats (validator.py:193-194) — a fragile text coupling (S3). |
| root_cause_id | — |
| severity | S3 |
| depends_on | HI-05 (halved confidence). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | carry a structured `small_sample_evidence` flag in candidate metadata. |
| closure_criterion | validator reads a structured flag; test. |
| required_tests | context.small_sample_evidence=True with suppress off -> ACTIVE possible, caveat present, confidence halved. |
| work_package | — |

### QB-109

**Save and supersede in one transaction**

| Field | Value |
|---|---|
| source_refs | raw:HI-08 — TD 2026-11-12 "save and supersede are separate commits" |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/engine.py:211-226; src/data_access/signal_repository.py:137-160, 284-293 [M01 verification: quote matched mechanically in src/data_access/signal_repository.py, src/signals/engine.py] |
| failure_scenario | n/a. Note: `expire_stale` (engine.py:278-280) commits separately after the batch; acceptable. |
| root_cause_id | — |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | none |
| closure_criterion | test present (see test note). |
| required_tests | monkeypatched supersede raising -> no new signal row persisted. |
| work_package | — |

### QB-110

**SignalEngine late-signal fix (C7) — verified; equal-cutoff gap remains**

| Field | Value |
|---|---|
| source_refs | raw:HI-09 — 2026-11-12 report §C7 |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/engine.py:115-160, 205-231 [M01 verification: quote matched mechanically in src/signals/engine.py] |
| failure_scenario | C7 verified: a signal older than an ACTIVE one is stored and immediately superseded by it. Gap: both lookups are strict and keyed on strategy_id only (not version). Two ACTIVE signals of the same strategy and instrument with the SAME cutoff (e.g. strategy_version v1 and v2, or two observations of one instrument sharing a cutoff — distinct observations/events at the same timestamp) are neither older nor newer -> both stay ACTIVE, possibly in opposite directions. Comparison is also lexical on ISO strings; mixed offsets (+00:00 vs Z or other offsets) would mis-order. |
| root_cause_id | — |
| severity | S2 |
| depends_on | portfolio sees two live views. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | define a tie rule (e.g. same cutoff -> later created supersedes earlier, recorded) and normalise cutoffs to UTC before comparison. |
| closure_criterion | invariant test "at most one ACTIVE per (strategy_id, instrument_id)". |
| required_tests | two non-suppressed candidates, same instrument, same cutoff, different observation -> assert one ACTIVE. |
| work_package | — |

### QB-111

**Experimental predictions are not marked as such when persisted; signals consume them without a flag**

| Field | Value |
|---|---|
| source_refs | raw:HI-10 — scripts/predict.py docstring "Everything produced is marked experimental" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/predict.py:98-102, 161-168, 201; src/modeling/inference.py:120-128, 445-481; scripts/generate_signals.py:124-132 [M01 verification: quote matched mechanically in scripts/generate_signals.py, scripts/predict.py, src/modeling/inference.py] |
| failure_scenario | `--experimental` sets only `ScoringReport.is_experimental` (printed). save_predictions writes no flag; the predictions schema has no such column (grep of model_schema.py for "experimental": no hit). generate_signals reads every prediction with no model-status filter, so a signal built from an unpromoted model is indistinguishable in `signals` from one built from an ACTIVE model, unless a consumer re-joins trained_models.status at read time (status can change later, so the decision-time state is lost). |
| root_cause_id | RC-09 |
| severity | S2 |
| depends_on | signals, dashboard, outcomes, attribution, memory. |
| downstream_effects | see depends_on |
| owner_gate | none (additive column needs owner approval of schema change) |
| proposed_fix | record model status/selection policy at prediction time (additive column) and propagate to signal provenance. |
| closure_criterion | stored prediction and signal rows carry decision-time model status; test. |
| required_tests | temp DB; score with EXPERIMENTAL policy -> stored row flagged; signal provenance flagged. |
| work_package | WP-4 |

### QB-112

**signals_as_of returns current lifecycle status and later backfills**

| Field | Value |
|---|---|
| source_refs | raw:HI-11 — new |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/data_access/signal_repository.py:284-338 [M01 verification: quote matched mechanically in src/data_access/signal_repository.py] |
| failure_scenario | "What the system believed at a past moment" ignores created_at and returns the CURRENT status (supersede/expire mutate status in place, lines 284-308). A replay at T includes signals generated after T by a backfill and shows them SUPERSEDED/EXPIRED although they were ACTIVE at T. Any backtest/replay using it is not a faithful as-of reconstruction. |
| root_cause_id | RC-09 |
| severity | S3 |
| depends_on | replay/backtest consumers (not traced in this sweep). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | add created_at <= moment option and a status-transition log; derive as-of status from it. |
| closure_criterion | as-of query returns status at T. |
| required_tests | signal created, superseded later -> signals_as_of(before supersession) shows ACTIVE. |
| work_package | WP-4 |

### QB-113

**current_predictions horizon filter fails open on unknown label/spec**

| Field | Value |
|---|---|
| source_refs | raw:HI-12 — new |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/strategy.py:177-185; scripts/generate_signals.py:97-105 [M01 verification: quote matched mechanically in scripts/generate_signals.py, src/signals/strategy.py] |
| failure_scenario | a prediction whose trained_models row is missing or has NULL label_name passes the horizon filter (label ""), and a prediction with empty model_qualified_id is always kept; both then enter the expected-return mean. Contradicts the project's fail-closed rule. The label prefix also does not distinguish label_version (legacy vs pit-session-v1) — `d5.` models of both label versions are mixed as one specification only if their qualified ids collide; otherwise both vote as distinct specs and can lift agreement (HI-05). |
| root_cause_id | RC-09 |
| severity | S2 |
| depends_on | HI-05 agreement factor. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | exclude with a named reason (`unknown_horizon`, `unknown_specification`) and count it. |
| closure_criterion | tests for both edges. |
| required_tests | prediction with unknown trained_model_id -> excluded with reason. ### Test-source note for Domain H (tests were NOT run) Test SOURCE exists for HI-01, HI-03, HI-06, HI-07, HI-08: `tests/signals/test_signal_output_consistency.py` (test names read: `test_only_the_most_recently_trained_refit_of_a_specification_speaks`, `test_a_probability_never_enters_the_expected_return`, `test_classifiers_alone_give_a_direction_but_claim_no_return`, `test_allowing_small_samples_keeps_the_caveat_and_the_confidenc… |
| work_package | WP-4 |

### QB-114

**evaluate_signals scores against legacy labels and replaces rows despite "never rewritten"**

| Field | Value |
|---|---|
| source_refs | raw:HI-35 — docs §5 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/evaluate_signals.py:1-40, 98-117; src/signals/evaluation.py:124-139; src/data_access/signal_outcome_schema.py:11, 49 [M01 verification: quote matched mechanically in scripts/evaluate_signals.py, src/data_access/signal_outcome_schema.py, src/signals/evaluation.py] |
| failure_scenario | persist_outcome is an unconditional INSERT OR REPLACE on (signal_id, horizon), no method version; a re-run after a label change rewrites the stored result (caller-side skip not verified). Realized returns come from Phase 7 legacy labels, recorded by the 2026-11-13 report as look-ahead-biased (event-day close base). Manual workflow only. |
| root_cause_id | RC-01 |
| severity | S3 |
| depends_on | docs/signals.html. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | version signal_outcomes or retire it in favour of outcome_measurements. |
| closure_criterion | no silent rewrite. |
| required_tests | temp DB; persist twice with different label -> refused or versioned. |
| work_package | OG-1 |


## Domain I — Outcomes, attribution, memory, experiments, challengers, autoresearch, adaptive

### QB-115

**Outcome method v1 remains the scheduled default; v2 opt-in and gated**

| Field | Value |
|---|---|
| source_refs | raw:HI-13 — 2026-11-13 report; docs SIGNALS_OUTCOMES §2.1 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/domain/outcome_models.py:69, 89; scripts/measure_outcomes.py:93-98; .github/workflows/pipeline.yml:261-274 [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, scripts/measure_outcomes.py, src/domain/outcome_models.py] |
| failure_scenario | every scheduled consumer (aggregates, attribution step 12, memory step 13, dashboard) reads v1, whose errors are HI-14. v2 is implemented, not deployed (uncommitted; gated by a repo variable). |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | HI-14, HI-17, HI-18, HI-19, memory, experiments, autoresearch. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION — adopt outcome v2 for aggregates/attribution/memory; enable QUANT_PIT_PATH. |
| proposed_fix | none without owner decision. |
| closure_criterion | owner decision recorded; consumers pinned to an explicit method version. |
| required_tests | tests/outcomes/test_outcome_method_v2.py exists (source); add consumer-level tests per HI-19. |
| work_package | OG-2 |

### QB-116

**Known v1 errors: reference offset for pre-market/intraday claims, unbounded gaps, cross-horizon and cross-target scoring**

| Field | Value |
|---|---|
| source_refs | raw:HI-14 — 2026-11-13 report (O1, reference rule); TD register 2026-11-12 "forecast error computed against every horizon" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/outcomes/measurement.py:144-161, 164-189, 384-392; src/outcomes/pipeline.py:700-718 [M01 verification: quote matched mechanically in src/outcomes/measurement.py, src/outcomes/pipeline.py] |
| failure_scenario | (1) Reference: first DAILY bar stamped at/after the cutoff. Daily bars are session-stamped (the v2 code notes the reference session's bar "is stamped at midnight, hours before an intraday claim", pipeline.py:662-663), so a claim at 08:00 or 14:00 on session D takes D+1's close: the D reaction after the cutoff is never measured; for a pre-market claim the whole first session is skipped. (2) Gaps: no bound between cutoff and reference bar; a gap of weeks still yields AVAILABLE (only audited read-only by `suspect_reference_gaps`, pipeline.py:207-227). (3) Cross-horizon: the same expected_return (a 5-session forecast) is subtracted from the realized return on EVERY horizon 15m..10d (pipeline passes `expected_return` for every window, line 712). (4) Cross-target: the forecast is a d5 ABNORMAL return; v1 scores it against a RAW simple return (no benchmark leg in v1). |
| root_cause_id | RC-04 |
| severity | S1 |
| depends_on | outcome_aggregates, attribution (magnitude/prediction errors), memory patterns, experiment proposals, autoresearch questions, dashboard. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION — v2 adoption; whether to re-measure stored v1 rows under v2. |
| proposed_fix | adopt v2 for consumers; label every v1-derived figure as such meanwhile. |
| closure_criterion | consumers default to v2 or explicitly label v1 output. |
| required_tests | synthetic intraday cutoff 14:00 on D with daily bars stamped 00:00 -> v1 reference == D+1 (documents the error); v2 reference == D close. |
| work_package | OG-2 |

### QB-117

**--rescore never overwrites settled rows, in every method version; revisions table**

| Field | Value |
|---|---|
| source_refs | raw:HI-15 — TD register 2026-11-12 "--rescore overwrites in place"; 2026-11-13 fix |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/outcomes/pipeline.py:492-561, 591-597; src/data_access/outcome_schema.py:230-254 [M01 verification: quote matched mechanically in src/data_access/outcome_schema.py, src/outcomes/pipeline.py] |
| failure_scenario | n/a for overwrite — `save` is shared by v1 and v2, so the rule applies to both. PENDING rows are still replaced in place (documented, intended). Residual defect: HI-16. |
| root_cause_id | — |
| severity | S1 |
| depends_on | HI-16 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | — |
| closure_criterion | test source tests/outcomes/test_outcome_method_v2.py (file present; body not read). |
| required_tests | settled row + rescore with different simple_return -> original unchanged, revision 1 appended. |
| work_package | — |

### QB-118

**Rescore "agreement" test ignores abnormal_return, error, MFE/MAE and inputs_digest**

| Field | Value |
|---|---|
| source_refs | raw:HI-16; raw:KM-10 — new \| merged KM-10: src/outcomes/pipeline.py:492-561 (read); src/data_access/outcome_schema.py:230-254; tests/outcomes/test_outcome_method_v2.py, tests/outcomes/test_leakage.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/outcomes/pipeline.py:526-535 [M01 verification: quote matched mechanically in src/outcomes/pipeline.py] \| KM-10: `agrees` = status, simple_return, reference_at, end_at (:531-532). If those match the recomputation is counted "confirmed" and nothing is written — even if abnormal_return, benchmark_return, error, expected_return, mfe/mae, data_as_of or inputs_digest differ. The revisions table stores abnormal_ret… |
| failure_scenario | under v2, a corrected SPY (benchmark) bar changes abnormal_return and the forecast error but not the subject's simple_return/reference_at/end_at -> the recomputation counts as "confirmed" and is discarded; no revision row; the stored abnormal return stays wrong without trace. Same for a changed forecast (error) or excursions (MFE/MAE). inputs_digest is read (stored[4]) but not compared. \| KM-10: SPY candles are revised (vintage) or the benchmark rule changes inside the same method_version; `--rescore` recomputes abnormal_return 0.012 vs stored 0.004 with identical simple_return; the run reports "confirmed", no revision row, and attribution/aggregates keep the old abnormal number with no tr… |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | v2 abnormal-return figures; attribution on v2. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | include inputs_digest (and abnormal_return, error) in the agreement predicate. |
| closure_criterion | a recomputation differing only in the benchmark leg produces a revision. |
| required_tests | temp DB; settled v2 row; change benchmark close only; rescore -> revisions == 1. |
| work_package | WP-2 |

### QB-119

**Model attribution in outcomes (formerly unordered contributions) — fixed; residual tie-key edge and live status**

| Field | Value |
|---|---|
| source_refs | raw:HI-17 — TD 2026-11-12 "unordered contributions decide the attributed model"; O5 |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/outcomes/pipeline.py:113-135, 243-244, 282-299, 321 [M01 verification: quote matched mechanically in src/outcomes/pipeline.py] |
| failure_scenario | ordering is now deterministic (ORDER BY + min with explicit key). Residual: "newest first" negates character codes, so a missing trained_at yields the empty tuple, which sorts BEFORE every real timestamp -> a model with unknown training time is treated as newest; a shorter timestamp prefix also sorts as "newer". `model_status` is read LIVE (docstring 243-244, line 321), not at decision time: after a later promotion, past outcomes are labelled "active" (ties to HI-10). |
| root_cause_id | — |
| severity | S3 |
| depends_on | per-model outcome cohorts; dashboard model quality table. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | parse trained_at with explicit None-last; snapshot model status at decision time. |
| closure_criterion | tests for missing trained_at and promotion-after-the-fact. |
| required_tests | two contributions, one with trained_at NULL -> the dated model is chosen. |
| work_package | — |

### QB-120

**Scheduled attribution freezes PENDING outcomes as UNKNOWN forever; recompute leaves two primaries**

| Field | Value |
|---|---|
| source_refs | raw:HI-18 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/attribution/pipeline.py:77-97, 315-323, 460-467; src/attribution/engine.py:278-291; scripts/attribute_errors.py:74-76; .github/workflows/pipeline.yml:285-288; src/data_access/attribution_schema.py:90-91 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in .github/workflows/pipeline.yml, scripts/attribute_errors.py, src/attribution/engine.py] |
| failure_scenario | day 0: outcome (signal S, 5d) is PENDING; step 12 (`attribute_errors.py --apply`, no --recompute) writes an UNKNOWN/INSUFFICIENT_EVIDENCE primary row. Day 7: the outcome becomes AVAILABLE, but (S, 5d) is in `existing_identities` for attribution method v1 -> skipped. The scheduled run never diagnoses it; every outcome first seen while pending (the engine comment cites 2,199) stays UNKNOWN. With --recompute, INSERT OR REPLACE is keyed by error_type, so the old UNKNOWN primary is NOT replaced when the new primary has another error_type -> two primary rows for one subject/horizon, double-counted by the dashboard primary-role queries (src/dashboard.py:422-476). |
| root_cause_id | RC-01 |
| severity | S1 |
| depends_on | memory (experiences join attribution), autoresearch observations, experiment proposals, dashboard. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | skip only subjects whose stored attribution was made on a settled outcome; on recompute replace the subject's rows for that method in one transaction (or version the change). |
| closure_criterion | a pending-then-available outcome is diagnosed on the next scheduled run; at most one primary per (subject, horizon, method). |
| required_tests | temp DB: pending outcome -> run; mark available -> run without recompute -> primary != UNKNOWN; recompute -> exactly one primary row. |
| work_package | WP-2 |

### QB-121

**Attribution identity omits outcome_method_version; dashboard pools versions and subject kinds**

| Field | Value |
|---|---|
| source_refs | raw:HI-19 — mandatory check "consumers distinguish method versions" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/data_access/attribution_schema.py:86-91; src/attribution/pipeline.py:315-323; src/dashboard.py:288-360, 375-379 [M01 verification: quote matched mechanically in src/attribution/pipeline.py, src/dashboard.py, src/data_access/attribution_schema.py] |
| failure_scenario | (a) `attribute_errors.py --outcome-version v2` under the same attribution method skips every subject already attributed on v1 (existing_identities ignores outcome version), or with --recompute overwrites the v1-based diagnosis in place; outcome_method_version is only a stored column. (b) Dashboard outcome section counts status and hit/miss over ALL method versions AND both subject kinds (signals and predictions pooled, contrary to measure_outcomes "never pooled"); the decay join `m.horizon = a.horizon` ignores method_version; the displayed "method_version" is an arbitrary first row. Once step 11b (v2) runs, every subject/horizon is counted twice. Attribution analytics and memory filter by attribution/outcome version (pipeline.py:91-93, analytics.py:159) — those are correct for their own version. |
| root_cause_id | RC-09 |
| severity | S1 |
| depends_on | HI-13 adoption decision. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (which outcome version consumers show); the filters need none. |
| proposed_fix | add outcome_method_version to attribution identity (new attribution method version, additive); filter dashboard queries by explicit outcome version and subject_kind. |
| closure_criterion | tests with v1+v2 rows show unchanged dashboard counts. |
| required_tests | temp DB with identical v1 and v2 rows -> dashboard totals equal single-version totals. |
| work_package | WP-4 |

### QB-122

**Memory "unexpected" class uses whole-history cohort bands (point-in-time leak)**

| Field | Value |
|---|---|
| source_refs | raw:HI-21 — mandatory check "memory provenance"; docs §4 "Retrieval can answer as of a past date" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/memory/experience.py:208-229, 370-382, 312-316; src/domain/memory_models.py:354-379; src/memory/retrieval.py:295-315 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in src/domain/memory_models.py, src/memory/experience.py, src/memory/retrieval.py] |
| failure_scenario | the p10/p90 band comes from today's `outcome_aggregates`, computed over the entire record including outcomes whose windows closed after a given experience's `available_at`. `experience_class` (e.g. UNEXPECTED_WIN) is stored on the experience. `memory_as_of(T)` filters experiences by available_at <= T and recomputes patterns, but each experience's stored class still embeds the post-T distribution; class_counts at T are therefore not what was knowable at T. The same applies to attribution conclusions consumed by memory (attribution uses whole-history cohorts, attribution/pipeline.py:456). |
| root_cause_id | RC-13 |
| severity | S1 |
| depends_on | memory patterns, autoresearch observations/questions, experiment proposals. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | compute the band from experiences with available_at strictly before the subject's available_at (expanding window), as a new memory version beside v1. |
| closure_criterion | as-of retrieval invariant: adding later outcomes never changes any class visible at T. |
| required_tests | temp DB: build memory, add later extreme outcomes, rebuild -> classes of earlier experiences unchanged. |
| work_package | WP-4 |

### QB-123

**Memory identity omits outcome method version; rows rewritten, not appended**

| Field | Value |
|---|---|
| source_refs | raw:HI-22 — mandatory check "memory dedupe and append-only behaviour" |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/domain/memory_models.py:337-345; src/memory/experience.py:279-287, 395-416; src/memory/patterns.py:404-426; scripts/build_memory.py:71, 148 [M01 verification: quote matched mechanically in scripts/build_memory.py, src/domain/memory_models.py, src/memory/experience.py] |
| failure_scenario | (a) `build_memory.py --outcome-version v2 --apply` under the same memory version produces the same experience_ids as v1 and REPLACES the v1 experiences (outcome_method_version is only a column); a later default run flips them back. (b) Every scheduled run (no --since) rewrites all experiences and deletes/re-inserts all patterns of the memory version: when attribution or model status changes, past experiences change in place with no history — "append-oriented in spirit" (experience.py:402-406) is not append-only; as-of answers are not reproducible over time unless a `memory_snapshots` row was written (manual `--snapshot`). (c) Interaction with HI-18: an outcome first attributed while PENDING keeps primary_error 'unknown'; because `primary_error` is non-empty, the experience passes the completeness check (experience.py:318-325) and is classed VALIDATED/EXPERIMENTAL instead of INCOMPLETE. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | HI-18, HI-19; autoresearch observations. |
| downstream_effects | see depends_on |
| owner_gate | none (key change = new memory version) |
| proposed_fix | include outcome and attribution versions in experience_id (new memory version); treat 'unknown' primary from a non-settled outcome as incomplete; snapshot per run. |
| closure_criterion | v1 and v2 experiences coexist; rebuild history auditable. |
| required_tests | temp DB with v1 and v2 outcomes for one subject -> two experiences after two builds. |
| work_package | WP-2 |

### QB-124

**Memory is downstream-only (no write to models/thresholds) — static claim**

| Field | Value |
|---|---|
| source_refs | raw:HI-23 — docs §4; pipeline.yml comment step 13 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/memory/experience.py:15-19; src/memory/patterns.py:421-462; tests/memory/test_patterns_and_leakage.py (file present) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | n/a (writes observed in this sweep are limited to those tables; full grep of src/memory for INSERT/UPDATE/DELETE showed only memory tables). |
| root_cause_id | — |
| severity | n/a |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | — |
| closure_criterion | keep the source-parsing test. |
| required_tests | existing. |
| work_package | — |

### QB-125

**Experiment reproducibility and lineage (seed, fingerprint, data cutoff, cohort digest)**

| Field | Value |
|---|---|
| source_refs | raw:HI-24 — mandatory check; Phase 25.9D notes in code |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/experiments/engine.py:96-130, 160-215, 218-283, 338-356, 365-455; src/domain/experiment_models.py:439-457 [M01 verification: quote matched mechanically in src/domain/experiment_models.py, src/experiments/engine.py] |
| failure_scenario | n/a for the mechanism (chronological split by available_at, purge/embargo from WalkForwardSplitter, seed, definition fingerprint, data_cutoff bound, digest of rows read). Data-lineage caveat: the cohort is `trading_experiences`, so every experiment inherits v1 outcome errors (HI-14), the memory class leak (HI-21) and frozen-UNKNOWN attributions (HI-18). Defects: HI-25, HI-26. |
| root_cause_id | — |
| severity | n/a |
| depends_on | HI-14, HI-18, HI-21 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | — |
| closure_criterion | — |
| required_tests | existing. |
| work_package | — |

### QB-126

**code_version records the HEAD commit and ignores the dirty working tree**

| Field | Value |
|---|---|
| source_refs | raw:HI-25 — new |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/experiments/engine.py:132-140; src/challengers/registry.py:55-60; src/autoresearch/candidates.py:61-66; src/modeling/promotion.py:83-97 (same pattern for promotion records) [M01 verification: quote matched mechanically in src/autoresearch/candidates.py, src/challengers/registry.py, src/experiments/engine.py] |
| failure_scenario | the repository holds ~190 uncommitted modifications on top of f224abc. An experiment, challenger, candidate or promotion recorded now is stamped `f224abc`, i.e. attributed to code that did not produce it. Reproducing from the recorded version gives different results; lineage is false, not merely incomplete. |
| root_cause_id | RC-09 |
| severity | S2 |
| depends_on | experiment results, challenger reviews, model_promotions audit. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | append a dirty marker plus a digest of the tracked-file changes (or refuse research runs on a dirty tree unless explicitly allowed and recorded). |
| closure_criterion | a dirty tree is visible in every lineage record. |
| required_tests | temp git repo with an uncommitted change -> code_version carries a dirty marker. |
| work_package | WP-4 |

### QB-127

**Experiment cache key excludes code version**

| Field | Value |
|---|---|
| source_refs | raw:HI-26 — new |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/experiments/engine.py:429-454; src/domain/experiment_models.py:447-456; src/challengers/evaluation.py:225-240 [M01 verification: quote matched mechanically in src/challengers/evaluation.py, src/domain/experiment_models.py, src/experiments/engine.py] |
| failure_scenario | an evaluator or metric bug is fixed in code; re-running the same experiment (same definition, seed, rows) returns the pre-fix stored result as a cache hit ("Nothing was recomputed") unless the cache is disabled or method_version bumped. |
| root_cause_id | RC-09 |
| severity | S2 |
| depends_on | HI-25 (code_version itself unreliable). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | include a reliable code/evaluator version in the cache key. |
| closure_criterion | a changed evaluator version forces recomputation. |
| required_tests | temp DB; run; change evaluator version; rerun -> cache_hit False. |
| work_package | WP-4 |

### QB-128

**Challenger lifecycle and human gate**

| Field | Value |
|---|---|
| source_refs | raw:HI-27 — mandatory check; docs §3 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/challengers/workflow.py:366-395, 479-495; src/challengers/evaluation.py:166-180 [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | n/a — `promote_to_production` exists only to refuse; a changed fingerprint for a stored challenger is refused; writes are challenger_* tables only. |
| root_cause_id | — |
| severity | n/a |
| depends_on | HI-28 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | — |
| closure_criterion | — |
| required_tests | existing. |
| work_package | — |

### QB-129

**Challenger contamination: evaluated on the trailing holdout of the same record; reuse barely counted; text asserts "never selected on it"**

| Field | Value |
|---|---|
| source_refs | raw:HI-28 — mandatory check "can a challenger see post-cutoff data or the evaluation set?" |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/challengers/evaluation.py:73-92, 262-270, 352-412; src/experiments/engine.py:218-236; src/domain/autoresearch_models.py:676-706; src/domain/challenger_models.py:724-735 [M01 verification: quote matched mechanically in src/challengers/evaluation.py, src/domain/autoresearch_models.py, src/domain/challenger_models.py] |
| failure_scenario | post-cutoff data is bounded by `dataset_cutoff` on available_at — OK. Evaluation set: a candidate comes from an experiment that split the same `trading_experiences` chronologically; the challenger again takes the trailing holdout of the same record. If the record has grown little, the challenger is evaluated on (most of) the window its candidate was selected on. The reuse ledger matches identical day-keys only (HI-29) and only >= 3 uses raise `test_set_reuse`; the limitation text unconditionally states it was "never fitted or selected on it". A contaminated comparison can pass to human review without a serious warning. |
| root_cause_id | RC-13 |
| severity | S1 |
| depends_on | HI-29; challenger reviews. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION — reserve a protected final window (HI-30). |
| proposed_fix | require the challenger test window to start after the originating experiment's test window (stored on the candidate) or refuse; make the limitation text conditional. |
| closure_criterion | a challenger refuses overlap with its candidate's selection window. |
| required_tests | temp DB; experiment window W; challenger at same cutoff -> refused or flagged. |
| work_package | WP-4 |

### QB-130

**Window-use ledger keys exact day strings; overlapping windows count as fresh**

| Field | Value |
|---|---|
| source_refs | raw:HI-29 — docs §4 defence 3 (data snooping) |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/autoresearch/governance.py:260-292 [M01 verification: quote matched mechanically in src/autoresearch/governance.py] |
| failure_scenario | holdouts 2026-09-01..2026-10-01 and 2026-09-02..2026-10-02 share ~97 % of rows but have different keys, so each shows 0 prior uses. On a record that grows daily the trailing holdout shifts every run; the snooping count and the >= 3 warning practically never accumulate. |
| root_cause_id | RC-13 |
| severity | S2 |
| depends_on | HI-28; autoresearch conclusions; experiments. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | count uses by interval overlap, as a new governance method version. |
| closure_criterion | overlapping windows increment each other's counts. |
| required_tests | two overlapping windows -> window_use_count >= 1. |
| work_package | WP-4 |

### QB-131

**Protected-window check fails open on missing bounds; no window declared by default; D20 protection not mirrored**

| Field | Value |
|---|---|
| source_refs | raw:HI-30 — docs §4 defence 2 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/autoresearch/governance.py:173-207; scripts/run_research.py:312, 338 [M01 verification: quote matched mechanically in scripts/run_research.py, src/autoresearch/governance.py] |
| failure_scenario | a period with an empty start or end is allowed without any overlap check — contrary to the fail-closed handling a few lines below for unparsable bounds. Protected windows exist only if someone ran `run_research.py --protect` (the only `declare_window` caller); the D20 protected ledger (`src/research/protected_ledger.py`, not audited) is not linked to `autoresearch_protected_windows`. Whether production has declared windows: PROTECTED/INACCESSIBLE. |
| root_cause_id | RC-13 |
| severity | S2 |
| depends_on | HI-28. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION — which windows to protect. |
| proposed_fix | fail closed on missing bounds; seed protected windows from an owner-reviewed versioned config. |
| closure_criterion | missing bound -> ProtectedWindowRefused. |
| required_tests | declared window + assert_window_allowed(starts_at=None, ends_at=...) -> raises. |
| work_package | WP-4 |

### QB-132

**Leakage guard allows unknown fields; `quality` and `model_status` classed as decision-time**

| Field | Value |
|---|---|
| source_refs | raw:HI-31 — docs §4 defence 1 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/autoresearch/governance.py:69-75, 104-123; src/memory/experience.py:318-340; src/outcomes/pipeline.py:321 [M01 verification: quote matched mechanically in src/autoresearch/governance.py, src/memory/experience.py, src/outcomes/pipeline.py] |
| failure_scenario | experience `quality` is INCOMPLETE when the outcome is not available or lacks attribution — decided after the outcome; filtering quality='validated' silently drops subjects whose outcome was insufficient/invalid (selection on post-outcome measurability). `model_status` is the LIVE status (HI-17): filtering on 'active' selects by a later promotion. Unknown fields pass by design (reported separately) — fail-open against the project's fail-closed rule. |
| root_cause_id | RC-13 |
| severity | S2 |
| depends_on | autoresearch hypotheses/cohorts; experiments. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | reclassify or snapshot `quality`/`model_status` at decision time; refuse unclassified fields. |
| closure_criterion | tests for both fields and an unknown field. |
| required_tests | assert_decision_time({"quality": "validated"}) -> raises after reclassification. |
| work_package | WP-4 |

### QB-133

**Autoresearch, experiments and challengers cannot change production config, models, thresholds, risk or execution (no S0 path)**

| Field | Value |
|---|---|
| source_refs | raw:HI-32 — mandatory checks (autoresearch uncontrolled changes; S0 search) |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | line grep of INSERT/UPDATE/DELETE in src/experiments, src/challengers, src/autoresearch -> only experiments/experiment_*/hypothesis_families, challenger_*, autoresearch_* tables; src/autoresearch/candidates.py:14-15, 176-190; no import of src.execution/trading/paper/portfolio/capture/providers in these packages nor in src/adaptive, src/memory, src/attribution; only subprocess use is `git rev-parse`; scheduled steps are only `run_experiment.py --propose --apply` and `run_research.py --questions --apply` (pipeline.yml:317, 342) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | none found. (Multi-line SQL with the verb on another line could escape a line grep — INFERENCE that none exists.) |
| root_cause_id | — |
| severity | n/a |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | — |
| closure_criterion | keep the source-parsing safety tests. |
| required_tests | existing. |
| work_package | — |

### QB-134

**Model promotion governance**

| Field | Value |
|---|---|
| source_refs | raw:HI-33 — TD-16; mandatory check "who/what promotes, human gate?" |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/promotion.py:1-40, 129-197, 199-227; no workflow calls promote_model.py (grep of .github/workflows) [M01 verification: quote matched mechanically in scripts/promote_model.py, src/modeling/promotion.py] |
| failure_scenario | promotion requires approver + reason + passing gate; incumbent retired in the same transaction; no scheduled path. Residual: (a) the "human" is a free-text argument — any script can pass a name; the gate is procedural, not authenticated. (b) Incumbents are retired by label_name only, not label_version: promoting a `pit-session-v1` d5 model retires a legacy-label d5 champion and vice versa. |
| root_cause_id | — |
| severity | S3 |
| depends_on | inference selection; signals. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (authenticated approver?; one champion per label version?) |
| proposed_fix | key champion uniqueness on (label_name, label_version). |
| closure_criterion | tests for cross-version promotion. |
| required_tests | temp DB: active legacy d5 + promote pit d5 -> policy explicit. |
| work_package | — |

### QB-135

**Adaptive layer is shadow-only; flags are informational, not enforced**

| Field | Value |
|---|---|
| source_refs | raw:HI-34 — mandatory check (what it adapts, data, guard, risk/execution writes); docs §6 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/adaptive/flags.py:1-40, 43-60; scripts/adaptive_allocation.py:160-208; src/adaptive/event_reassessment.py:630-632; writes in src/adaptive limited to adaptive_* tables plus corpus_versions, cross_version_event_map, recovery_provenance, recovery_runs, research_snapshots; outside src/adaptive only data_access schemas and scripts/adaptive_status.py reference adaptive outputs; no workflow runs scripts/adaptive_*.py [M01 verification: quote matched mechanically in scripts/adaptive_allocation.py, scripts/adaptive_status.py, src/adaptive/event_reassessment.py] |
| failure_scenario | no path writes risk/execution parameters or reaches a broker (no S0). Residual: `adaptive_allocation.py --persist` persists allocation plans while `smart_capital_allocation_enabled` is off (the flag is only reported); only event_reassessment checks flags. "All adaptive flags are off" does not mean the adaptive code paths are disabled. |
| root_cause_id | — |
| severity | S3 |
| depends_on | none today (no consumer of adaptive tables outside the layer). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | refuse `--persist` when the matching flag is off, or document flags as informational. |
| closure_criterion | persisted plans require the flag; test. |
| required_tests | no flag + --persist -> refusal (temp DB). |
| work_package | — |

### QB-136

**C3 outcome fix (per-subject bar cache) — static verification**

| Field | Value |
|---|---|
| source_refs | raw:HI-36 — 2026-11-12 report §C3 |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/outcomes/pipeline.py:604-611, 635, 700-707 [M01 verification: quote matched mechanically in src/outcomes/pipeline.py] |
| failure_scenario | n/a — bars load from each subject's own cutoff. Rows stored before the fix remain (counted read-only by suspect_reference_gaps); re-measurement is an owner decision (HI-14). |
| root_cause_id | — |
| severity | S1 |
| depends_on | HI-14 |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION — re-measure historical v1 rows. |
| proposed_fix | — |
| closure_criterion | — |
| required_tests | existing. |
| work_package | — |

### QB-253

**Audit finding experiments.duplicate_comparisons: 18 never investigated**

| Field | Value |
|---|---|
| source_refs | register U17 (L2231-2234) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | REPORTED |
| evidence | docs/TECHNICAL_DEBT_REGISTER.md:2231-2234 |
| failure_scenario | duplicate experiment comparisons inflate apparent evidence or reuse windows |
| root_cause_id | RC-13 |
| severity | S2 |
| depends_on | — |
| downstream_effects | challenger evaluation |
| owner_gate | none |
| proposed_fix | investigate on a disposable copy; add a uniqueness rule if confirmed |
| closure_criterion | cause recorded; guard or explanation |
| required_tests | synthetic duplicate comparison rejected |
| work_package | WP-4 |


## Domain J — Portfolio, risk, backtest, paper, trading loop, execution, IBKR and capture

### QB-137

**Intake falls back to the full TARGET quantity for any approved intent whose delta was dropped, re-ordering positions already held or pending**

| Field | Value |
|---|---|
| source_refs | raw:J1-01 — src/execution/intake.py; src/trading/targets.py; src/trading/loop.py; src/portfolio/service.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/intake.py:223-243; src/trading/targets.py:337-368; src/trading/loop.py:704-755; src/portfolio/service.py:427-444 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in src/execution/intake.py, src/portfolio/service.py, src/trading/loop.py] |
| failure_scenario | Cycle N submits BUY 100 of A (target 100, held 0); order is working at the broker. Cycle N+1 (new anchor -> new decision_id -> new intent_id) gets an approved decision with intents for A (target 100, weight_delta > 0 because held is still 0) and a new instrument B (target 50). compute_deltas: A outstanding = 100 - 0 - 100(pending) = 0 -> `is_noop` -> `continue` (targets.py:344-345), so A is absent from `quantities`; B gets 50. `deltas.quantities` is non-empty, so the loop calls intake with ALL `evaluation.intents` (loop.py:740-745). Intake finds no quantity for A and uses `intent.target_quantity` = 100 -> a second BUY 100 A with a fresh idempotency key. Result: 200 held against a risk-approved target of 100. The same fallback fires for every delta dropped as `side_disagreement`, `below_broker_minimum`, `position_not_reconciled` or venue quantity-rule rejection (e.g. A held 100, target 9… |
| root_cause_id | RC-11 |
| severity | S0 |
| depends_on | duplicate exposure; reconciliation and outcomes attribute the extra fill; Phase 14 validation may reject fractional quantities (QUANTITY_INCREMENT) but not whole-share targets. Downstream duplicate check in the orchestrator not verified here (other auditor). |
| downstream_effects | duplicate exposure; reconciliation and outcomes attribute the extra fill; Phase 14 validation may reject fractional quantities (QUANTITY_INCREMENT) but not whole-share targets. Downstream duplicate check in the orchestrator not verified here (other auditor). |
| owner_gate | none for the fix; OWNER DECISION on whether paper-venue defects are rated S0. |
| proposed_fix | when `quantities` is supplied, treat a missing instrument as rejected (`reason="no_actionable_delta"`), or have the loop pass only intents whose instrument is in `deltas.quantities`. Keep the target_quantity fallback only for callers that pass `quantities=None` explicitly, and audit those callers. |
| closure_criterion | no request is produced for an instrument absent from a non-None `quantities`; test proves it. |
| required_tests | hermetic test of `intake.from_decision` with an approved decision, two intents, `quantities={B: 50}` -> exactly one request (B). Loop-level test with the mock transport (temp DB): working order for A plus a new signal for B -> cycle N+1 submits only B. |
| work_package | WP-1 |

### QB-138

**Approval binding: intake checks the decision's state, not that the intent belongs to it; no expiry, account, strategy or single-use binding**

| Field | Value |
|---|---|
| source_refs | raw:J1-02 — src/execution/intake.py; src/domain/portfolio_models.py; src/portfolio/service.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/intake.py:200-209, 223-230, 255-257, 285-297; src/domain/portfolio_models.py:899-901, 965-970; src/portfolio/service.py:431-444 [M01 verification: quote matched mechanically in src/domain/portfolio_models.py, src/execution/intake.py, src/portfolio/service.py] |
| failure_scenario | Any caller passing intents from decision X together with an APPROVED decision Y gets requests stamped `risk_approved=True`, because `require_approval` only checks `decision.is_approved` and intake never checks `intent.decision_id == decision.decision_id` or that the intent's instrument/side/quantity is in `decision.approved_changes`. In the loop the two come from the same evaluation, so the current loop caller is not exploitable this way; the binding is by convention. `valid_until` is never set by `build_intents` (service.py:432-444), so `expires_at=None`: no approval age/expiry. No account or strategy is bound into the decision. Single use rests on deterministic idempotency keys (decision_id from as_of), not on consumption of the approval. |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | J1-01 is the concrete case where quantity is not bound to the approval. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | in `from_decision`, reject intents whose `decision_id` differs from the decision's or whose instrument/side is not in `approved_changes`; cap quantity at the approved change's \|target - current\|; set `valid_until` in `build_intents` and reject expired intents at intake. |
| closure_criterion | mismatched decision/intent pair raises; expired intent rejected; tests cover each. |
| required_tests | synthetic RiskDecision/OrderIntent objects only; no DB. |
| work_package | WP-1 |

### QB-139

**Workflows cannot reach a real broker; paper-session/trading-loop workflows are dispatch-only, mock transport forced**

| Field | Value |
|---|---|
| source_refs | raw:J1-05 — .github/workflows/run_trading_loop.yml; scripts/run_trading_loop.py; src/trading/stack.py |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | run_trading_loop.yml:31-80 (only workflow_dispatch; `schedule` commented), 95, 120 (`--mock` unconditional); stack.py:113-125 [M01 verification: quote matched mechanically in .github/workflows/run_trading_loop.yml, scripts/run_trading_loop.py, src/trading/stack.py] |
| failure_scenario | none found. `--mock` is hard-coded, so the transport is MockIBKRTransport; `allow_paper_orders` only enables mock submission. Publication happens only when persist && !dry_run. `--integrity` and `audit_live_safety.py --untracked` run every time (write behaviour of audit_live_safety not examined: other auditor). |
| root_cause_id | — |
| severity | S3 |
| depends_on | removing `--mock` locally connects to a real Client Portal gateway (other auditor). |
| downstream_effects | see depends_on |
| owner_gate | enabling `schedule` is an OWNER DECISION (documented in the workflow). |
| proposed_fix | none required |
| closure_criterion | n/a |
| required_tests | static check that the workflow keeps `--mock` and has no `schedule`. |
| work_package | — |

### QB-140

**Kill switch / mode read at cycle start only; not re-checked immediately before submission**

| Field | Value |
|---|---|
| source_refs | raw:J1-08 — src/trading/loop.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/trading/loop.py:431-439, 552-556, 774-846 [M01 verification: quote matched mechanically in src/trading/loop.py] |
| failure_scenario | an operator runs `--kill-switch on` from another process while a cycle is between the health verdict (:552) and submission (:833). The loop's in-memory ExecutionSafety was set at stage 1 and is not refreshed, so the orders in that cycle are still submitted. The durable switch stops the next cycle. The window is seconds long. |
| root_cause_id | RC-03 |
| severity | S3 |
| depends_on | none |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | re-resolve `modes.kill_switch()` immediately before the submit loop and before each `submit`. |
| closure_criterion | a test that flips the durable switch between risk and submission sees zero submissions. |
| required_tests | temp DB, mock transport, monkeypatched stage hook. |
| work_package | WP-1 |

### QB-141

**Health inputs `risk_known` and `database_ok` are hard-coded True**

| Field | Value |
|---|---|
| source_refs | raw:J1-09 — src/trading/loop.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/trading/loop.py:561, 575 [M01 verification: quote matched mechanically in src/trading/loop.py] |
| failure_scenario | the health report always shows risk and database as known/ok, whatever their state. Risk is in fact enforced later (intake raises on non-approval), so this is a reporting gap, not a bypass. |
| root_cause_id | RC-03 |
| severity | S3 |
| depends_on | readiness and health pages overstate certainty. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | derive from a constraint-set load and a DB integrity probe, or report "not assessed". |
| closure_criterion | values derived or labelled not assessed. |
| required_tests | unit test of assess_health inputs. ### Files read (sub-area 2: risk engine, sizing, backtest, paper) - src/portfolio/risk_engine.py 125-673; src/portfolio/sizing.py 60-281; src/portfolio/constraints.py (grep of defaults 49-163) - src/domain/portfolio_models.py 801-815; src/domain/signal_models.py 87-95, 356-366; src/signals/strategy.py:258 - src/execution/orchestrator.py 320-340 (idempotency key) - src/backtest/execution.py 1-305; src/backtest/calendar.py 20-55, 222-268; src/backtest/engine.py … |
| work_package | WP-1 |

### QB-142

**SHORT signals are sized with a POSITIVE target weight: risk projects them as longs; backtest and paper BUY on short signals**

| Field | Value |
|---|---|
| source_refs | raw:J1-10 — src/portfolio/sizing.py; src/portfolio/risk_engine.py; src/portfolio/service.py; src/backtest/engine.py; src/paper/session.py; src/trading/targets.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/portfolio/sizing.py:194-205, 147-158, 254-275; src/portfolio/risk_engine.py:159-172, 469-476; src/portfolio/service.py:427-437; src/backtest/engine.py:462-467, 541-560; src/paper/session.py:520-526, 620-630; src/signals/strategy.py:258 [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in src/backtest/engine.py, src/paper/session.py, src/portfolio/risk_engine.py] |
| failure_scenario | The strategy emits SHORT when the predicted value is negative (strategy.py:258), and SHORT counts as actionable (signal_models.py:364-366). FixedFraction/VolatilityTarget sizing set `target_weight=+w` for every direction; only `target_quantity` is negated. (1) Risk engine: `_project` replaces the instrument's weight with `+w` (risk_engine.py:162-168), so gross, net, sector and position limits are judged as if the short were a long; `is_increase` and the side come from `target_weight - current_weight` (portfolio_models.py:801-809; service.py:436), so the intent side is "buy". (2) Backtest: `_target_quantity` uses `target_weight` when present (engine.py:554-560), which gives a positive quantity and a BUY. Every SHORT signal in a backtest is traded as a LONG, so short-signal P&L is inverted. (3) Paper session: identical formula (session.py:620-630), so it also BUYs. (4) Trading loop: the t… |
| root_cause_id | RC-11 |
| severity | S1 |
| depends_on | any stored backtest or paper result that included SHORT signals is suspect (not verifiable against data: protected DB). The existing test asserts only a negative quantity (tests/portfolio/test_sizing.py:121-125). |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION on re-labelling historical backtest/paper results (append-only; never rewrite). |
| proposed_fix | set `target_weight = -w` for SHORT in both sizing strategies (and in the trimmed change); bump the sizing version (`fixed_fraction v2`) so old proposals stay attributable. |
| closure_criterion | SHORT signal -> negative target_weight and negative quantity; risk projects a negative weight; backtest and paper SELL (or reject with SHORTING_DISABLED). |
| required_tests | synthetic sizing test asserting the sign of `target_weight`; synthetic backtest on a temp DB with one SHORT signal -> no BUY order; risk-engine test where a short moves net exposure the other way. |
| work_package | WP-1 |

### QB-143

**Concentration, volatility and drawdown are measured on the PRE-trade book, not the projected one**

| Field | Value |
|---|---|
| source_refs | raw:J1-11 — src/portfolio/risk_engine.py; src/portfolio/service.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/portfolio/risk_engine.py:570-616; src/portfolio/service.py:361-362, 380-383 [M01 verification: quote matched mechanically in src/portfolio/risk_engine.py, src/portfolio/service.py] |
| failure_scenario | `metrics` come from `compute_metrics(snapshot)` on the current holdings; the proposal is never folded in. An empty book proposing five 20% positions is checked against HHI 0 (empty), so the concentration limit can never stop a proposal from a flat book; the same applies to volatility. Weight caps still apply (projection-based). In v1 HHI, volatility and drawdown are SOFT (constraints.py:124-144), so the effect is a missed REQUIRES_REVIEW, not an unblocked hard limit. |
| root_cause_id | RC-11 |
| severity | S2 |
| depends_on | docs present "concentration HHI <= 0.25" as a limit (boundaries doc §2), which holds only for the current book. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | compute HHI (and optionally volatility) on `projection.weights` as well, and check the projected value. |
| closure_criterion | projected HHI > cap -> REQUIRES_REVIEW from a flat book. |
| required_tests | synthetic EvaluationInputs, no DB. |
| work_package | WP-1 |

### QB-144

**Skipped measured-risk scopes never downgrade a HARD constraint to INSUFFICIENT_DATA (latent)**

| Field | Value |
|---|---|
| source_refs | raw:J1-12 — src/portfolio/risk_engine.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/portfolio/risk_engine.py:592-616, 238-240 [M01 verification: quote matched mechanically in src/portfolio/risk_engine.py] |
| failure_scenario | a constraint set declaring DRAWDOWN or PORTFOLIO_VOLATILITY as HARD (v2 or custom) still approves when the metric cannot be measured, because the skip text lacks the "could not be evaluated" marker that `_hard_scope_skipped` searches for. This contradicts `_check`'s own rule (risk_engine.py:209-213). It fails open on a substring match. |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | none today with v1. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | route these through `_check(observed=None)` or record a structured `hard_skipped` flag. |
| closure_criterion | HARD drawdown with no equity history -> INSUFFICIENT_DATA. |
| required_tests | synthetic ConstraintSet with HARD drawdown and an empty curve. |
| work_package | WP-1 |

### QB-145

**Risk engine has no cash/funding check; leverage cap 1.5 allows margin-sized targets for a cash account**

| Field | Value |
|---|---|
| source_refs | raw:J1-13 — src/portfolio/risk_engine.py; src/portfolio/constraints.py; src/trading/loop.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/portfolio/risk_engine.py:547-566; src/portfolio/constraints.py:99-116; src/trading/loop.py:639-641 [M01 verification: quote matched mechanically in src/portfolio/constraints.py, src/portfolio/risk_engine.py, src/trading/loop.py] |
| failure_scenario | no stage compares buy notional with available cash. With gross/leverage caps at 1.50 and a position cap of 0.20, seven 20% targets (1.4 gross) are approved. The loop passes `account.cash` only as an equity input (0.0 when unknown, loop.py:639-641). Funding is left to the broker (paper) or to simulator cash checks (backtest execution.py:243-264). Correlation is report-only by design (risk_engine.py:618-624). Stale prices for HELD positions -> INSUFFICIENT_DATA (risk_engine.py:333-340); the engine does not check staleness for NEW instruments (sizing only requires a price). |
| root_cause_id | RC-11 |
| severity | S2 |
| depends_on | J1-01 increases unfunded exposure. |
| downstream_effects | see depends_on |
| owner_gate | D-NEW-CASH-POLICY |
| proposed_fix | add a hard cash/buying-power constraint when cash is known; reject increases when cash is unknown. |
| closure_criterion | proposal exceeding cash -> REDUCED or REJECTED. |
| required_tests | synthetic snapshot with cash < notional. |
| work_package | OG-7 |

### QB-146

**Paper session ignores working orders when sizing: a resting order is re-ordered on the next tick**

| Field | Value |
|---|---|
| source_refs | raw:J1-14 — src/paper/session.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/paper/session.py:520-530, 555-562, 620-630, 455-478 [M01 verification: quote matched mechanically in src/paper/session.py] |
| failure_scenario | tick T places a market BUY that cannot fill yet (no bar after order_time, or the instrument is not tradeable under freshness), so it rests. At tick T+1 a resting fill is tried first (:331); if it still cannot fill, `_target_quantity` again returns target - held (pending is not subtracted). The idempotency key includes the tick moment (:555-557), so it differs and a second order goes in for the same delta. Both fill once bars arrive, doubling the position. DAY TIF expiry (`expire_stale_orders`, :326) narrows the window but does not remove it (several ticks on the same day). |
| root_cause_id | RC-11 |
| severity | S2 |
| depends_on | paper/backtest comparison metrics. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | subtract the signed remainder of working orders per instrument before ordering. |
| closure_criterion | two ticks with an unfillable resting order -> one order in total. |
| required_tests | temp DB fixture with synthetic bars; FixedClock. |
| work_package | WP-1 |

### QB-147

**Paper `--pause`, `--stop` and `--emergency-stop` are not durable**

| Field | Value |
|---|---|
| source_refs | raw:J1-15 — scripts/run_paper_session.py; src/paper/session.py; src/data_access/paper_repository.py |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/run_paper_session.py:327-328, 351-362, 365-391; src/paper/session.py:666-712; src/data_access/paper_repository.py:255-285 (save_tick saves the session, not the account); src/domain/paper_models.py:503-505 [M01 verification: quote matched mechanically in scripts/run_paper_session.py, src/data_access/paper_repository.py, src/domain/paper_models.py] |
| failure_scenario | (a) `run_paper_session.py --session S --pause`: the session status becomes PAUSED in memory, `accepts_ticks` is False, so no tick runs and `save_tick`/`save_session` is never called after the change (the only save_session, at :328, runs before the control action). The next invocation loads RUNNING and trades. `--stop` behaves the same way. (b) `--emergency-stop`: only the ACCOUNT status changes; the session stays RUNNING, so one tick runs and is blocked in memory, but `save_tick` persists the session and never the account. The next invocation loads the account as ACTIVE (`get_account`) and orders resume, although the CLI printed "EMERGENCY STOP engaged — no new orders will be created." |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | a scheduled paper session (if the owner enables cron) would ignore stops. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | persist session and account (and the control action) right after each control command, whether or not ticks run; restore account status on load. |
| closure_criterion | stop/pause/emergency-stop survives a new process. |
| required_tests | temp DB: apply the control, then build a fresh runner -> status preserved, no orders created. |
| work_package | WP-1 |

### QB-148

**Backtest order timing: fills strictly after the decision; SAME_BAR_CLOSE is opt-in and warned**

| Field | Value |
|---|---|
| source_refs | raw:J1-17 — src/backtest/execution.py; src/backtest/calendar.py; src/backtest/engine.py |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/backtest/execution.py:118-139, 211-213; src/backtest/calendar.py:222-247; src/backtest/engine.py:461, 497-500, 568-574 [M01 verification: quote matched mechanically in src/backtest/calendar.py, src/backtest/engine.py, src/backtest/execution.py] |
| failure_scenario | none for the default timings. The decision is at the day's latest bar stamp, the order at anchor + `signal_to_order_seconds`, and fills only on bars strictly after it, with guards raising otherwise. SAME_BAR_CLOSE fills at the decision bar and carries a SAME_BAR_EXECUTION warning. Residual risk: anchors are bar timestamps. If daily bars are stamped at session START (00:00 UTC), the decision anchor carries that day's close before it happened: valuation is marked about 20h early, though fills still come after the close used. The timestamp convention lives in the data (protected), see Not verifiable. |
| root_cause_id | — |
| severity | S3 |
| depends_on | J1-10 matters more for backtest correctness. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | assert the bar timestamp convention (session close) at calendar load. |
| closure_criterion | convention documented and asserted. |
| required_tests | synthetic calendar with known stamps; fill must be later than order time. |
| work_package | — |

### QB-149

**Backtest costs, corporate actions, survivorship, benchmark: modelled and disclosed as warnings**

| Field | Value |
|---|---|
| source_refs | raw:J1-18 — src/backtest/engine.py; src/backtest/execution.py |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/backtest/execution.py:236-284 (slippage against the trade, commission, cash cap, partials); src/backtest/engine.py:576-598 (ZERO_COSTS, NO_BENCHMARK, SURVIVORSHIP_RISK, RETROACTIVE_ADJUSTMENT warnings), 197-226 (implicit universe), 227-238 (benchmark close at or before anchor) [M01 verification: quote matched mechanically in src/backtest/engine.py, src/backtest/execution.py] |
| failure_scenario | no point-in-time universe, adjusted prices (splits/dividends embedded, no cash dividends), no borrow cost (shorting disabled by default). These are disclosed, not fixed. The volatility passed to the executor is always None (engine.py:509), so volatility-scaled slippage silently degrades. Exits for expired signals skip risk approval by design (reductions only, engine.py:455-477). |
| root_cause_id | — |
| severity | S3 |
| depends_on | backtest results are not evidence (the docs say so too). |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | pass instrument volatility into ExecutionContext, or warn when the slippage model needs it. |
| closure_criterion | warning or wiring present. |
| required_tests | synthetic run with volatility slippage asserting a non-default slippage. - addendum (sub-area 3): src/backtest/accounting.py:1-60, 119-125: single `base_currency` ledger with average-cost accounting; costs go to cash at each fill; no FX conversion and no corporate-action events (adjusted series only). Mixed-currency universes would sum unlike units in the backtest ledger (INFERENCE; the risk engine refuses multi-currency only for HELD snapshots, risk_engine.py:342-349). ### Files read (sub-area… |
| work_package | — |

### QB-150

**Loop P&L agreement compares account-wide broker P&L with our-fills-only local P&L at an absolute $0.01 tolerance, ignoring fees and FX**

| Field | Value |
|---|---|
| source_refs | raw:J1-20 — src/trading/outcomes.py; src/trading/loop.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/trading/outcomes.py:109-121, 154-195; src/trading/loop.py:1015-1039 [M01 verification: quote matched mechanically in src/trading/loop.py, src/trading/outcomes.py] |
| failure_scenario | the local side covers only fills in `orchestrator.fills`, is computed gross of fees (fees are kept separately, :156) and sums across currencies. The broker side is the account snapshot's realized/unrealized P&L for the whole account, including positions adopted via `--accept-broker-positions` and commissions. Any adopted position, commission or FX difference above one cent gives `agreement is False`, which records a RECONCILIATION_UNRESOLVED block on every cycle, and the loop stops trading. This fails closed (no unsafe order), but the loop stays blocked for good and the block stops meaning anything. |
| root_cause_id | RC-11 |
| severity | S2 |
| depends_on | health/readiness pages. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | compare like with like (per instrument, net of fees, single currency), with a relative tolerance that knows the baseline. |
| closure_criterion | a clean mock round trip with commission and an accepted baseline position does not block. |
| required_tests | mock transport with commissions and a pre-existing position. |
| work_package | WP-1 |

### QB-151

**Real-money gates and TradingMode fail closed; the environment is a brake only**

| Field | Value |
|---|---|
| source_refs | raw:J1-21; raw:J2-29 — src/execution/safety.py; src/trading/mode.py; src/domain/trading_loop_models.py \| merged J2-29:  |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/safety.py:136-148, 207-219; src/trading/mode.py:116-161, 221-224; src/domain/trading_loop_models.py:127-139 [M01 verification: quote matched mechanically in src/domain/trading_loop_models.py, src/execution/safety.py, src/trading/mode.py] \| J2-29: src/execution/safety.py:138-167,216-219,280-297; src/execution/service.py:294-299; src/execution/orchestrator.py:308-311; src/domain/broker_models.py:116-117,756-797; src/execution/adapters/ibkr/config.py:127-135,206-212; src/execution/adapters/ibkr/gateway.py:161-165; src/trading/mode.py:116-161; … |
| failure_scenario | none found. `allow_real_orders` is a property with no setter that returns False, and `check` refuses real-money environments first. The mode resolves to OFF when no row is stored, when the env value is anything other than `paper`, and when the kill switch is set; LIVE cannot be stored. No other route was found in this domain. Residual: the environment label is asserted, not observed (J1-06). \| J2-29: none found for configuration values (case/whitespace normalised; "false"/unknown -> off; LIVE refused at write and read). Caveat: all checks act on self-declared labels; none verifies the venue session (J2-06). |
| root_cause_id | — |
| severity | S3 |
| depends_on | J1-06, J1-08 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | none |
| closure_criterion | n/a |
| required_tests | the existing ones (re-run in the hermetic sandbox once the owner unfreezes it). |
| work_package | — |

### QB-152

**Recovery: idempotency restore, in-flight orders marked UNKNOWN, cycle claims; partial fills tracked via remaining quantity**

| Field | Value |
|---|---|
| source_refs | raw:J1-22; raw:J2-30 — src/trading/stack.py; src/trading/repository.py; src/trading/targets.py \| merged J2-30:  |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/trading/stack.py:186-195; src/trading/repository.py:174-220; src/trading/targets.py:157-215 [M01 verification: quote matched mechanically in src/trading/repository.py, src/trading/stack.py, src/trading/targets.py] \| J2-30: src/execution/orchestrator.py:265-273,554-618; src/execution/adapters/ibkr/gateway.py:650-658,682-689; scripts/run_ibkr.py:168-177; src/trading/stack.py:186-195; src/execution/policy.py:96-104 (client order id derived from the idempotency key, sent as cOID, mapper.py:213) |
| failure_scenario | same-anchor re-runs are safe. Gaps: across anchors the idempotency keys change (decision_id includes as_of, risk_engine.py:125-129; the key includes intent_id, orchestrator.py:327-332), so duplicate suppression across cycles rests entirely on the pending/delta logic, which J1-01 bypasses. `reclaim_stale` releases a claim while the original worker may still be running (repository.py:195-220), so two workers can run the same cycle, protected only by each process's own idempotency index (INFERENCE, S2). \| J2-30: residual gaps recorded separately: post-send non-timeout failures -> REJECTED (J2-11); resolution can force FAILED (J2-14); UNKNOWN marking not persisted under --dry-run. |
| root_cause_id | — |
| severity | S2 |
| depends_on | J1-01, J1-07 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | a fencing token checked at save_cycle/submit; an account lease. |
| closure_criterion | a stale worker cannot submit after reclaim. |
| required_tests | temp DB, two loop objects, forced clock. |
| work_package | — |

### QB-153

**Legacy `src/backtest_engine.py` and `src/portfolio_simulator.py` (used by `run_daily.py`) not examined**

| Field | Value |
|---|---|
| source_refs | raw:J1-24 — run_daily.py:57,60; docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md §3 |
| status | ABSENT/NOT-IMPLEMENTED |
| evidence_label | CONFIRMED (code) |
| evidence | run_daily.py:57, 60 [M01 verification: quote matched mechanically in docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md, run_daily.py] |
| failure_scenario | a second, simpler backtest/simulation path feeds the legacy daily run; its cost and timing assumptions are unknown. |
| root_cause_id | — |
| severity | S3 |
| depends_on | dashboard numbers from the legacy path |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION: retire or audit |
| proposed_fix | audit or retire |
| closure_criterion | audited or removed |
| required_tests | n/a |
| work_package | — |

### QB-154

**TD-01 (risk decisions could not reach execution) is marked FIXED: confirmed for the loop, with the binding gaps above**

| Field | Value |
|---|---|
| source_refs | raw:J1-25 — docs/TECHNICAL_DEBT_REGISTER.md:14; src/trading/loop.py:738-762; src/execution/intake.py:200-209 |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | src/trading/loop.py:689-701, 738-762 [M01 verification: quote matched mechanically in docs/TECHNICAL_DEBT_REGISTER.md, src/execution/intake.py, src/trading/loop.py] |
| failure_scenario | no path in the loop builds an IntentRequest without an approved RiskDecision object: the risk stage returns on non-approval and intake raises RiskNotApproved. Risk IS a hard gate on request creation in the loop. It is not a hard gate on side and quantity (J1-01, J1-10), nor in the CLI (J1-19). |
| root_cause_id | — |
| severity | S3 |
| depends_on | J1-01, J1-02, J1-19 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | see J1-01/J1-02 |
| closure_criterion | see J1-01/J1-02 |
| required_tests | see J1-01/J1-02 |
| work_package | — |

### QB-155

**Durable kill switch and trading mode are not consulted by run_ibkr.py / run_execution.py / run_operations.py (order path bypasses two gates)**

| Field | Value |
|---|---|
| source_refs | raw:J2-01 — §C8 / §F Execution CLI row of docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md ("kill switch in-memory") |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/safety.py:85-88,171-199 (SafetySwitches.emergency_stop in-memory, default False); src/trading/mode.py:8-17,294-315 (durable switch, applied only via apply_to_safety); grep: apply_to_safety is called only at src/trading/loop.py:432; scripts/run_ibkr.py:160-163, scripts/run_execution.py:151-153, scripts/run_operations.py:140 construct a fresh `ExecutionSafety(actor=...)` and never read `TradingModeStore`; scripts/run_execution.py:604-609 (`--kill-switch on` acts on the in-process object only and nothing persists it) [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md, scripts/run_execution.py, scripts/run_ibkr.py] |
| failure_scenario | Operator activates the durable kill switch (TradingModeStore.activate_kill_switch, trading_mode.kill_switch=1) or leaves trading mode OFF (the fail-closed default). Then `python scripts/run_ibkr.py --submit --allow-paper-orders --decision-id <approved decision covering X> --instrument X` with IBKR_ENABLED=true: SafetySwitches.emergency_stop is False in the new process, TradingModeStore is never resolved, `ExecutionSafety.check` permits, gateway.submit_order -> transport.place_order reaches the venue. Separately, `run_execution.py --kill-switch on` prints "Emergency stop ACTIVE" but the next process starts with the switch released. |
| root_cause_id | RC-03 |
| severity | S0 |
| depends_on | J2-06 (no paper-account verification) makes this a potential real-money path; J2-02. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION on whether CLIs may submit at all while trading mode is OFF. |
| proposed_fix | Make ExecutionSafety construction go through one factory that loads TradingModeStore (mode must resolve PAPER, kill switch applied) and fail closed when the store is unreadable; route `--kill-switch` in run_execution.py to TradingModeStore; or remove `--submit` from both CLIs and leave the loop as the only order path. |
| closure_criterion | every constructor of ExecutionSafety used on an order-capable path reads durable mode+kill switch; a test proves a CLI submit is refused when trading_mode.kill_switch=1 or mode OFF/absent. |
| required_tests | temp-dir SQLite DB with trading_mode row kill_switch=1; run_ibkr/run_execution main() with MockIBKRTransport / paper gateway; assert zero place_order calls on the fake transport and a refusal reason naming the kill switch; same with no trading_mode row (mode OFF). |
| work_package | WP-1 |

### QB-156

**Risk approval at the CLI boundary binds only the instrument; not side, quantity, price, age, account, strategy, single use; decision_id not recorded on the order**

| Field | Value |
|---|---|
| source_refs | raw:J2-02; raw:J1-19 — §F Execution CLI row ("approval not bound to side/quantity/age/single use") \| merged J1-19: scripts/run_execution.py; docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md §C8 (REPORTED); docs/TECHNICAL_DEBT_REGISTER.md:5236 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/run_ibkr.py:321-385 and 388-411; scripts/run_execution.py:296-356 and 359-385; src/execution/orchestrator.py:111,520 (IntentRequest.decision_id copied to order) and 326-334 (idempotency key excludes decision_id) [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in scripts/run_execution.py, scripts/run_ibkr.py, src/execution/orchestrator.py] \| J1-19: scripts/run_execution.py:326-355, 358-385, 603-608 |
| failure_scenario | Decision D approved months ago "buy 5 X". Operator runs `--submit --decision-id D --instrument X --side sell --quantity 1000 --intent-id a`, then again with `--intent-id b`, `--intent-id c`: each is a new idempotency key, each passes risk_verdict_for (only instrument membership and is_approved are checked), each reaches submit_order. No staleness check on decision.as_of, no check of approved side/target quantity/account/strategy, no consumption marker. `build_request` never sets `decision_id=` (it is absent from the IntentRequest call), so order.decision_id is None and `--trace` cannot show which decision authorised the order. \| J1-19: `--decision-id <any APPROVED decision covering A> --instrument A --side sell --quantity <any> --submit` passes the risk verdict. Side and quantity come from CLI flags and are never compared with the approved change. `decision.as_of` is printed but never compared with `now`. The same decision author… |
| root_cause_id | RC-03 |
| severity | S0 |
| depends_on | J2-01, J2-06; audit trail (trace) incomplete. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION on maximum decision age and single-use semantics. |
| proposed_fix | Bind the request to the matching approved change (instrument, side, quantity <= approved delta, limit price bounds, account, strategy/portfolio), reject decisions older than N minutes, record decision_id on the order, and mark a decision as consumed (unique index on decision_id+instrument in execution_orders). |
| closure_criterion | tests prove refusal for side mismatch, quantity above the approved change, stale decision, wrong account/strategy, and second use; order rows carry decision_id. |
| required_tests | synthetic PortfolioRepository decision in a temp DB; fake gateway counting submit calls; parametrised mismatches; assert decision_id persisted. |
| work_package | WP-1 |

### QB-157

**`--dry-run` does not stop submission; run_ibkr.py `--dry-run --submit --allow-paper-orders` sends the order to IBKR and writes the DB**

| Field | Value |
|---|---|
| source_refs | raw:J2-03 — §F Execution CLI row ("--dry-run still writes") |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/run_ibkr.py:570-571 (help "write nothing to the database"), 421-436 (do_submit never reads args.dry_run), 579 (initialize_execution_schema unconditional), 631-632; scripts/run_execution.py:554-555, 563, 388-392, 630-631; src/execution/service.py:134-141 (_write_ahead wired whenever a repository exists), 301-302 (_persist after every submit), 360-361 (reconcile saves record); src/data_access/execution_repository.py:220-239 (save_execution commits), 363-376 (save_reconciliation commits) [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in scripts/run_execution.py, scripts/run_ibkr.py, src/data_access/execution_repository.py] |
| failure_scenario | Operator believes `--dry-run` makes any invocation harmless and runs `run_ibkr.py --dry-run --submit --allow-paper-orders --decision-id D` with IBKR_ENABLED=true: the order is placed at the venue (transport.place_order, plus auto-confirmation replies), and execution_orders / order_state_history / events / errors / audit rows are committed via _write_ahead and _persist. `--dry-run --reconcile` commits reconciliation_records. Schema DDL runs on every invocation. In run_execution.py the same applies against the in-process paper venue (DB rows written). |
| root_cause_id | RC-02 |
| severity | S0 |
| depends_on | J2-01, J2-06. |
| downstream_effects | see depends_on |
| owner_gate | none (safety fix). |
| proposed_fix | Make `--dry-run` mutually exclusive with `--submit`, `--reconcile`, `--resolve-unknown`, `--kill-switch` (argparse error), and construct ExecutionService with repository=None (or a read-only connection `file:...?mode=ro`) under `--dry-run`. |
| closure_criterion | argparse refuses the combination; under --dry-run the DB file hash and mtime are unchanged and the fake transport records zero write calls. |
| required_tests | temp DB copy; MockIBKRTransport; run main() with --dry-run and each command; assert no place_order/reply/cancel and byte-identical DB. |
| work_package | WP-1 |

### QB-158

**Cancel finalised on acknowledgement**

| Field | Value |
|---|---|
| source_refs | raw:J2-05 — §F Execution CLI row ("cancel finalised on acknowledgement") |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/service.py:305-319; src/execution/adapters/ibkr/gateway.py:722-759 (IBKR returns accepted=True with state CANCEL_REQUESTED, not CANCELLED) [M01 verification: quote matched mechanically in src/execution/adapters/ibkr/gateway.py, src/execution/service.py] |
| failure_scenario | Working limit order partially fills at the venue while the DELETE is in flight; IBKR answers the DELETE with a msg (accepted). ExecutionService.cancel sets CANCELLED (terminal, strict=False bypasses transition rules) although the venue state is "cancel requested" and fills may still arrive; later fills hit a terminal order and are routed to reconciliation or rejected, and portfolio state under-reports the position. |
| root_cause_id | RC-03 |
| severity | S3 |
| depends_on | reconciliation noise; fill attribution. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | apply ack.state (CANCEL_REQUESTED) and let poll_events / reconciliation move to CANCELLED on venue confirmation. |
| closure_criterion | test where the fake venue acks a cancel and then reports a fill; order ends PARTIALLY_FILLED/FILLED, never CANCELLED-then-filled. |
| required_tests | fake gateway with delayed cancel confirmation and an interleaved execution. |
| work_package | WP-1 |

### QB-159

**No paper-account verification on the order path: "paper" is a self-declared label, the gateway session decides the real account**

| Field | Value |
|---|---|
| source_refs | raw:J2-06; raw:J1-06 — owner note ibkr-funding-pending.md (technical options only); TD register IBKR entries (to be cross-checked) \| merged J1-06: src/trading/stack.py; docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md §7 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/adapters/ibkr/config.py:106-108,127-135,161-170 (environment defaults to PAPER and can_submit_orders checks only flags and the label); src/execution/adapters/ibkr/gateway.py:605-649 (submit_order: enabled, can_submit_orders, connection state, conid; then `account_id = order.account_id or self._account()` and place_order -- no account-type check); scripts/run_ibkr.py:244-253 (DU-prefix test only PRINTS a warning in --account-info); scripts/check_gateway_account.py:83-85 (prefix classification, print only); src/trading/stack.py:165-179 (registers whatever IBKR_ACCOUNT_ID says as an ExecutionEnvironment.PAPER account) [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in scripts/check_gateway_account.py, scripts/run_ibkr.py, src/execution/adapters/ibkr/config.py] \| J1-06: src/trading/stack.py:165-179 |
| failure_scenario | The Client Portal Gateway on localhost:5000 is logged into the LIVE (funded) username (Client Portal uses the same port for paper and live; the session, not the port, decides). IBKR_ENABLED=true, IBKR_ACCOUNT_ID=<live account [REDACTED]> (or unset, in which case _account() picks discovered[0]). `run_ibkr.py --submit --allow-paper-orders --decision-id D` -> config.environment==PAPER (default label), can_submit_orders True, ExecutionSafety.check(PAPER) permits, submit_order POSTs /iserver/account/<live>/orders and auto-confirms warnings (gateway.py:698-720). A real-money order is placed while every gate reports "paper". No code compares the account id against the DU prefix, the server-reported account type, or the session's paper flag before place_order. \| J1-06: without `--mock`, if the locally running Client Portal gateway holds a LIVE session, the stack still labels it PAPER; the safety layers refuse LIVE only when the declared environment is LIVE. Real-money refusal then depends on the IBKR adapter/config (other auditor) and on `IBKR_PAPER_ORDERING_ENAB… |
| root_cause_id | RC-03 |
| severity | S0 |
| depends_on | magnifies J2-01, J2-02, J2-03, J2-13. |
| downstream_effects | see depends_on |
| owner_gate | none for the execution-side guard (all B-GUARD options a/b/c keep it); capture-side behaviour = B-GUARD |
| proposed_fix | In IBKRGateway.connect()/submit_order, query the session's accounts, require the target account to be reported as paper by the server AND to match the paper prefix, and refuse (fail closed) on any mismatch, unknown answer or multiple accounts; persist the verified account id and refuse if it changes mid-process. |
| closure_criterion | submit_order cannot reach transport.place_order unless a server-reported paper verification for exactly that account succeeded in the same session; tests cover live-looking id, missing flag, discovery failure. |
| required_tests | MockIBKRTransport variants returning a non-paper account id / isPaper false / error; assert zero place_order calls and a specific reject code. |
| work_package | WP-1 |

### QB-160

**One CLI flag opens two "independent" gates (`--allow-paper-orders` overrides IBKR_PAPER_ORDERING_ENABLED and grants PAPER_EXECUTION)**

| Field | Value |
|---|---|
| source_refs | raw:J2-07 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/run_ibkr.py:105-106 (`overrides["ordering_enabled"] = True`), 195-200 (same flag appends PAPER_EXECUTION), 26-34 (docstring says IBKR_PAPER_ORDERING_ENABLED is "a separate flag, off by default"); src/trading/stack.py:118-119 and 211-224 (same pattern for the loop); src/execution/adapters/ibkr/config.py:197-231 (overrides applied after env) [M01 verification: quote matched mechanically in scripts/run_ibkr.py, src/execution/adapters/ibkr/config.py, src/trading/stack.py] |
| failure_scenario | IBKR_PAPER_ORDERING_ENABLED unset (operator's environment-level "off"), operator passes `--allow-paper-orders`: the env gate is silently replaced and the caller permission is granted in the same step. Only IBKR_ENABLED remains as an env-level gate (and `--mock` forces it True, run_ibkr.py:98-102). |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (env as ceiling vs flag as override). |
| proposed_fix | require BOTH the env flag and the CLI flag (env may restrict, never be overridden upward), mirroring the MARKETLENS_TRADING_MODE rule in src/trading/mode.py:58-71. |
| closure_criterion | test with env unset + flag set -> refused. |
| required_tests | monkeypatched env in a hermetic test; fake transport. |
| work_package | WP-1 |

### QB-161

**Capture read-only guard is incomplete: public `transport.request()` passes through; ContractResolver keeps the unwrapped transport**

| Field | Value |
|---|---|
| source_refs | raw:J2-08 —  |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/adapters/submission_guard.py:92,118-128 (only place_order, cancel_order, reply wrapped; `__getattr__` delegates everything else); src/execution/adapters/ibkr/transport.py:289-349 (public `request(method, endpoint, payload)` can POST/DELETE any endpoint); src/execution/adapters/ibkr/gateway.py:177 (`ContractResolver(transport, ...)` captures the original transport before capture_only swaps `gateway.transport`, submission_guard.py:145-148) [M01 verification: quote matched mechanically in src/execution/adapters/ibkr/gateway.py, src/execution/adapters/ibkr/transport.py, src/execution/adapters/submission_guard.py] |
| failure_scenario | Any future capture-side code calling `gateway.transport.request("POST", "/iserver/account/<id>/orders", ...)` or using `gateway.resolver.transport.place_order(...)` reaches the venue despite `capture_only`; the docstring claims "every path that reaches the venue ... meets a guard". |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | allow-list in ReadOnlyTransport (only GET plus the named POST read endpoints auth/status, tickle, secdef/search, ssodh/init) and refuse request() with any other method/endpoint; rewrap resolver.transport. |
| closure_criterion | test that ReadOnlyTransport.request("POST", ".../orders") and resolver.transport.place_order both raise BrokerSubmissionForbidden. |
| required_tests | fake inner transport recording calls. |
| work_package | WP-1 |

### QB-162

**run_ibkr.py registers the MOCK account id on the real transport when IBKR_ACCOUNT_ID is unset**

| Field | Value |
|---|---|
| source_refs | raw:J2-09 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/run_ibkr.py:146-158 (`account_id = config.account_id or MOCK_ACCOUNT` regardless of --mock); src/execution/adapters/ibkr/mock_transport.py:50 [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | Real gateway, no IBKR_ACCOUNT_ID: orders, positions and reconciliation are addressed to the hard-coded mock account; IBKR refuses (fails closed by accident), but reconciliation/`--account-info` balances query a non-existent account and report misleading results. src/trading/stack.py:165 handles this correctly (empty string, no account registered). |
| root_cause_id | RC-03 |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | mirror trading/stack.py: no account when not mock; refuse --submit without an explicit verified account. - closure_criterion / required_tests: unit test of build() with real transport class stubbed; account list empty. |
| closure_criterion | — |
| required_tests | — |
| work_package | WP-1 |

### QB-163

**Real IBKR account identifiers committed in tracked source and printed to stdout**

| Field | Value |
|---|---|
| source_refs | raw:J2-10 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/check_gateway_account.py:6-11 (docstring names two paper account ids: [REDACTED], [REDACTED]; file is tracked per `git ls-files`), 83-85 (prints every discovered account id); scripts/run_ibkr.py:211-213 (config.describe() prints account_id), 246-249 (prints discovered ids); src/execution/adapters/ibkr/config.py:172-195 (describe() "can be printed, logged and serialised into a dashboard payload without redaction" while containing account_id) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | Account identifiers end up in git history, CI logs and dashboard payloads, contrary to CLAUDE.md reporting standards. |
| root_cause_id | RC-15 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION on history rewrite (do not touch backup-before-redact). |
| proposed_fix | remove ids from the docstring (history needs an owner decision), mask ids in describe()/prints (e.g. last 3 chars). |
| closure_criterion | grep for the account-id pattern in tracked files returns nothing; describe() masks. |
| required_tests | describe() masking test. |
| work_package | WP-1 |

### QB-164

**Ambiguous transport failures after the request was sent are classified as REJECTED, not UNKNOWN**

| Field | Value |
|---|---|
| source_refs | raw:J2-11 —  |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/adapters/ibkr/transport.py:310-323 (only exception class names containing "Timeout" -> TIMEOUT; e.g. requests ConnectionError "Connection aborted"/RemoteDisconnected after the body was sent -> CONNECTION_ERROR), 336-347 (HTTP 5xx -> translated error); src/execution/adapters/ibkr/gateway.py:650-662 (non-TIMEOUT IBKRError -> accepted=False, order.state); src/execution/orchestrator.py:620-635 (not accepted -> REJECTED terminal) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | POST /orders reaches the gateway, IBKR accepts, the connection is reset (or gateway returns 502/503 after forwarding). The order is recorded REJECTED; no reconciliation is triggered; the operator retries with a new intent id and the venue now holds two orders. Within the same intent the idempotency index returns the rejected order (no auto-resubmit). |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | treat every post-send failure on place_order/reply (connection reset, 5xx, unparsable body) as UNKNOWN/timed_out; only pre-send failures (connection refused, local throttle) as REJECTED. |
| closure_criterion | tests for reset-after-send and 502 producing UNKNOWN. |
| required_tests | fake requests session raising ConnectionError after recording the call. |
| work_package | WP-1 |

### QB-165

**IBKR order-confirmation questions are auto-confirmed without inspection**

| Field | Value |
|---|---|
| source_refs | raw:J2-12 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/adapters/ibkr/gateway.py:698-720 (`self.transport.reply(reply_id, confirmed=True)` up to 3 times, message text not checked) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | IBKR asks a precautionary question (price far from market, size limit, outside RTH, "this account is a live account"-style warnings); the adapter answers yes automatically, so venue-side safety prompts never stop an order. Combined with J2-06 this removes the last venue-side brake. |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | allow-list the message ids that may be confirmed; refuse (REJECTED + record) anything else. |
| closure_criterion | test where an unknown confirmation id results in no reply(confirmed=True). |
| required_tests | MockIBKRTransport returning a question payload. |
| work_package | WP-1 |

### QB-166

**Configuration parsing: invalid numeric env values silently fall back to defaults**

| Field | Value |
|---|---|
| source_refs | raw:J2-13 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/adapters/ibkr/config.py:83-90, 219-227 [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | IBKR_PORT="5001 " typo variants (e.g. "5OO1") silently become 5000, which may be a different gateway/session than intended; IBKR_MAX_REQUESTS_PER_MINUTE invalid -> 50. Boolean flags parse fail closed ("false"/unknown -> False, config.py:76-80) -- that part is correct. |
| root_cause_id | RC-15 |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | raise IBKRConfigurationError on an unparsable value. - closure_criterion / required_tests: env with invalid port -> IBKRConfigurationError. |
| closure_criterion | — |
| required_tests | — |
| work_package | WP-1 |

### QB-167

**Unknown-order resolution declares FAILED ("it cannot fill") when the lookup by client id simply misses**

| Field | Value |
|---|---|
| source_refs | raw:J2-14 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/reconciliation.py:343-373 (`view is None` -> machine.force(FAILED)); src/execution/adapters/ibkr/gateway.py:769-804 (get_order: order_status(lookup_id) then fallback scan of `live_orders()` only); src/execution/adapters/ibkr/transport.py:479-489 (404 -> None); src/execution/adapters/ibkr/errors.py:105 (HTTP 404 -> INVALID_CONTRACT); gateway.py:876-890 (executions whose IBKR order id is not in `_broker_ids` are dropped) [M01 verification: quote matched mechanically in src/execution/adapters/ibkr/errors.py, src/execution/adapters/ibkr/gateway.py, src/execution/adapters/ibkr/transport.py] |
| failure_scenario | A submission times out, so the order has only a client order id. Resolution runs the next day (or after IBKR drops the order from /iserver/account/orders, which lists only recent orders). order_status(client id) is a 404 (the endpoint takes IBKR ids) -> None; the live-orders scan misses a filled/aged order -> FAILED (terminal, via force). The venue actually filled it; because the order has no broker_order_id, collect_fills drops its executions as "an order we have no record of", so the position is invisible to the book and the next cycle may buy again. A 404 for any other reason (gateway path/session problem) has the same effect. |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | J2-11 (timeouts), J2-06. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | on a miss keep UNKNOWN and also search /iserver/account/trades (executions) by cOID/order_ref over several days; only mark FAILED after an affirmative reject/cancel from the venue or a configurable quiet period with no executions; attach the discovered IBKR order id so fills are attributed. |
| closure_criterion | tests where the fake venue has a filled order absent from live_orders but present in executions -> resolution adopts FILLED with fills attributed. |
| required_tests | MockIBKRTransport with timed-out submit, filled order present only in executions. |
| work_package | WP-1 |

### QB-168

**Mock (CI) execution history is written into the canonical database under broker_id "ibkr"**

| Field | Value |
|---|---|
| source_refs | raw:J2-15 —  |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/run_trading_loop.yml:108 (downloads data/marketlens.db), 119-140 (`ARGS="--mock ..."` always), 152-161 (publishes the DB when persist=true and dry_run=false); src/trading/stack.py:113-125,169-179 (mock uses broker_id "ibkr"; only the Broker.adapter string says mock); src/execution/service.py:134-141,301-302 (orders persisted on every submit); src/data_access/execution_repository.py:561-583 (restore loads every "ibkr" order, no transport/mock filter) [M01 verification: quote matched mechanically in .github/workflows/run_trading_loop.yml, src/data_access/execution_repository.py, src/execution/service.py] |
| failure_scenario | A dispatched run with persist=true, dry_run=false, allow_paper_orders=true publishes mock orders/fills under broker "ibkr". A later local real run (run_ibkr.py or the loop) restores them as known IBKR orders: in-flight mock orders become UNKNOWN and resolve-unknown queries IBKR with mock ids (-> FAILED per J2-14); reconciliation reports phantom mismatches; dashboards mix mock and paper activity. |
| root_cause_id | RC-02 |
| severity | S2 |
| depends_on | J2-14; dashboard/trading-readiness reports. |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (whether CI may persist mock execution at all). |
| proposed_fix | separate broker_id (e.g. "ibkr-mock") or an `is_mock` column on execution_orders; refuse to publish a DB containing mock execution rows; restore filters by transport. |
| closure_criterion | restore() for a real transport ignores mock rows; publication check fails on mock rows. |
| required_tests | temp DB seeded with mock rows; build_stack(mock=False) with stub transport restores zero of them. |
| work_package | WP-1 |

### QB-169

**Restore loads only the newest 10,000 orders; older idempotency keys and old in-flight orders are lost**

| Field | Value |
|---|---|
| source_refs | raw:J2-17 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/data_access/execution_repository.py:561-571 (`orders_for(..., limit=10_000)`), ~435 (`ORDER BY COALESCE(intent_at, '') DESC LIMIT ?`); src/execution/orchestrator.py:232-253 (index rebuilt only from loaded orders) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | After 10,000 orders, a re-sent old intent is not recognised in memory; the DB unique index on idempotency_key (execution_schema.py:213-215) makes the write-ahead fail, so the order is REJECTED "not sent" (fail closed, but reported as an adapter error instead of a duplicate); an old in-flight order beyond the limit is never marked UNKNOWN. |
| root_cause_id | RC-03 |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | restore all non-terminal orders unconditionally plus all idempotency keys (keys only), independent of the limit. - closure_criterion / required_tests: temp DB with more than `limit` orders including an old in-flight one -> it is restored and marked UNKNOWN. |
| closure_criterion | — |
| required_tests | — |
| work_package | WP-1 |

### QB-170

**Double submission across processes/DB copies; no venue-side duplicate check**

| Field | Value |
|---|---|
| source_refs | raw:J2-18; raw:J1-07 —  \| merged J1-07: src/trading/loop.py; scripts/run_trading_loop.py |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/orchestrator.py:554-578 (write-ahead failure -> REJECTED, order not sent); src/execution/service.py:137-141; src/data_access/execution_schema.py:213-215 (UNIQUE idempotency_key); src/data_access/execution_repository.py:241-266 (upsert conflicts on order_id only, so an idempotency conflict raises); src/execution/orchestrator.py:326-334 (key includes intent_id/intent_version) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] \| J1-07: src/trading/loop.py:328-335; scripts/run_trading_loop.py:193-203 (no lease acquired; `lease_owner` default "") |
| failure_scenario | Same DB file, same intent: the second write-ahead raises IntegrityError and that order is not sent (correct). But run_ibkr.py (default intent id "ibkr-cli-1") and the loop use different intent ids for the same economic order, and a local DB vs the CI-published DB are separate files, so the same position change can be sent twice; nothing checks the venue's open orders for an equivalent working order before submitting, and the loop lease (src/trading/leases.py) is not taken by the CLIs. \| J1-07: two CLI processes with different `--session` ids on the same account each claim their own cycle (claims are per session). With no lease held, neither is blocked. Both read broker open orders; between one submission and the other's read, both can order the same target -> double exposure. Suppression… |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | before submit, compare against venue open orders (instrument/side/qty) and refuse duplicates; single-writer lease covering CLIs as well as the loop. |
| closure_criterion | CLI submit refused while a loop lease is held or an equivalent working order exists at the venue. |
| required_tests | temp DB, two orchestrators on one file, fake venue listing an equivalent working order. |
| work_package | WP-1 |

### QB-171

**A fresh ledger and full capital per process in run_execution.py (paper venue forgets positions and cash)**

| Field | Value |
|---|---|
| source_refs | raw:J2-19 — §F Execution CLI row ("a fresh ledger per process") |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/run_execution.py:115-127 (`PortfolioLedger(args.capital, run_id="execution-cli")`, `set_market_context(available_cash=args.capital)` on every invocation), 183-187 (only WORKING orders restored into the venue book), 433-440 (reconcile compares that fresh ledger); src/execution/adapters/paper_gateway.py:406-435 (restore_orders restores working orders only, no positions, no cash) [M01 verification: quote matched mechanically in scripts/run_execution.py, src/execution/adapters/paper_gateway.py] |
| failure_scenario | Run 1 buys 10 X and fills (`--submit --fill`). Run 2 starts with cash = capital and no position: buying-power checks allow spending the same capital again; a sell of X is validated against an empty position; `--reconcile` compares an empty internal book with an equally empty venue book and reports clean although persisted fills say 10 X are held. What is lost per process: cash, positions, realised P&L, and every terminal order's effect on the book. |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | reconciliation results from this CLI are not evidence. |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | rebuild the ledger from persisted execution_fills (or refuse --submit/--reconcile in this CLI and point to the loop). |
| closure_criterion | second-process reconcile reports the position from the first process's fill. |
| required_tests | temp DB; two sequential main() calls with --submit --fill then --reconcile. |
| work_package | WP-1 |

### QB-172

**Intent expiry (`expires_at`) is carried but never enforced at the execution boundary**

| Field | Value |
|---|---|
| source_refs | raw:J2-20 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/intake.py:285-297 (sets `expires_at=intent.valid_until`, `decision_id`); src/execution/orchestrator.py:102,523 (copied onto the order only); grep of `expires_at` in src/execution/validation.py, orchestrator.py, ibkr/mapper.py, states.py finds no comparison with `now`; src/execution/validation.py:292-303 (risk check is only `risk_approved is None / False`) [M01 verification: quote matched mechanically in src/execution/adapters/ibkr/mapper.py, src/execution/intake.py, src/execution/orchestrator.py] |
| failure_scenario | An intent produced by intake with valid_until T is submitted at T+1h (slow cycle, retry, or a replayed request): validation passes and the order goes to the venue; IBKR receives no GTD/expiry either. |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | PreTradeValidator fails `now > expires_at` with a STALE_DATA/INTENT_EXPIRED code; require expires_at for non-CLI requests. |
| closure_criterion | test of an expired request rejected before submit_order. |
| required_tests | fake gateway; IntentRequest with expires_at in the past. |
| work_package | WP-1 |

### QB-173

**IBKRGateway.quote ignores IBKR's realtime/delayed marker: delayed data is reported AVAILABLE and "fresh enough to trade on"**

| Field | Value |
|---|---|
| source_refs | raw:J2-21 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/adapters/ibkr/mapper.py:417-450 (SNAPSHOT_FIELDS = 31,84,86,88; field 6509 not requested; broker_at = `_updated`); src/execution/adapters/ibkr/gateway.py:432-442 (AVAILABLE whenever last or mid exists), 127-134 (freshness by `_updated` age); contrast src/marketdata/quotes.py:46-61 (operational path reads 6509 and returns DELAYED) [M01 verification: quote matched mechanically in src/execution/adapters/ibkr/gateway.py, src/execution/adapters/ibkr/mapper.py, src/marketdata/quotes.py] |
| failure_scenario | Paper session receives delayed data (the owner note reports this was the case for weeks). `run_ibkr.py --quote` prints "fresh enough to trade on: True"; `build_request` uses the delayed mid as reference/decision price, so a limit policy prices off 15-minute-old data and slippage is measured against it; `_venue_session` (non-US instruments) treats it as an open session. Two classifiers disagree on the same payload. |
| root_cause_id | RC-16 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | request 6509 in SNAPSHOT_FIELDS and reuse src/marketdata/quotes.py classification inside IBKRGateway.quote. |
| closure_criterion | a payload with 6509="D..." yields DELAYED / not tradeable from both paths. |
| required_tests | mapper/gateway unit test with synthetic payloads. |
| work_package | WP-1 |

### QB-174

**Capture records no account identity; whether a LIVE session may block or feed read-only capture is an open owner decision (options a/b/c)**

| Field | Value |
|---|---|
| source_refs | raw:J2-22 — owner note ibkr-funding-pending.md (technical content only; identifiers and personal data not reproduced); scripts/validate_market_data_billing.py:43-47 ("still-open question") |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (code) |
| evidence | grep of "account" in src/capture/*.py, scripts/run_capture.py, scripts/capture_supervisor.py: no account is read or stored (only docstring mentions); src/capture/stack.py:31-45 (capture talks to whatever session the gateway holds); src/execution/adapters/ibkr/gateway.py:231-235 (competing session -> AUTH_FAILED, no retry); src/capture/runner.py:537-560 (non-connected -> WAITING_FOR_AUTH and retry); scripts/check_gateway_account.py:83-85 (manual check only) [M01 verification: quote matched mechanically in scripts/capture_supervisor.py, scripts/check_gateway_account.py, scripts/run_capture.py] |
| failure_scenario | (REPORTED) IBKR lets only one of the linked live/paper usernames hold a market-data session at a time. A browser Client Portal login as the live user makes the gateway session competing -> capture sits in WAITING_FOR_AUTH and loses the session's minutes (recorded only as auth state, not as "competing" or which account). Conversely, if the gateway itself is logged in as the live user, capture runs normally and nothing records that the data (and any billing) came from the live account. |
| root_cause_id | RC-16 |
| severity | S2 |
| depends_on | J2-06 (the execution side needs the guard regardless of the option chosen); J2-27 (billing attribution). |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION among (a) record and flag the account per session, never refuse capture, hard-refuse in the trading layer; (b) capture refuses on a non-paper account; (c) guard execution/config only, capture keeps no account record. All three options include an execution-side guard, so J2-06 is not … |
| proposed_fix | independent of the option: store the session's account id (masked) and a paper/live classification per capture session, and record a distinct COMPETING_SESSION event. |
| closure_criterion | owner decision recorded; capture_sessions carries account classification; test with a fake transport reporting competing=True emits COMPETING_SESSION. |
| required_tests | tests/capture harness with fake transport returning a non-paper id / competing flag. |
| work_package | OG-5 |

### QB-175

**No separation between read-only and order-capable broker sessions; the guard is per process object only**

| Field | Value |
|---|---|
| source_refs | raw:J2-23 —  |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/capture/stack.py:31-45 and src/trading/stack.py:121-125 and scripts/run_ibkr.py:108-112 all build ClientPortalTransport from the same IBKR_HOST/IBKR_PORT (config.py:214-220); src/execution/adapters/submission_guard.py:137-151 (guard wraps the in-process object only) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | The capture task (Windows scheduled task, deploy/windows/capture_task.ps1:79-111, runs as the interactive user with that user's environment) and an order-capable CLI/loop share one authenticated gateway session. Nothing at the session level is read-only; any process on the host that sets IBKR_ENABLED and IBKR_PAPER_ORDERING_ENABLED (or passes --allow-paper-orders) can trade through the session that capture keeps alive with its keepalives (runner.py:452-486). |
| root_cause_id | RC-03 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (separate read-only IBKR user / gateway instance for capture). |
| proposed_fix | run capture against a gateway logged in as a user whose trading permissions are disabled at IBKR, on a different port; make the order path refuse that port. |
| closure_criterion | documented separate session; config test that the order path refuses the capture port. |
| required_tests | config unit tests only. |
| work_package | WP-1 |

### QB-176

**Capture clock-skew detection is one-sided; "venue time" is the gateway's `_updated` cache stamp**

| Field | Value |
|---|---|
| source_refs | raw:J2-24 —  |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/capture/runner.py:756-772 (`if lag is not None and lag < -self.config.clock_skew_seconds` only); 143-145 (comment: venue ahead => local clock wrong); src/execution/adapters/ibkr/mapper.py:144-153,447 (broker_at from `_updated`, epoch ms or s heuristic `raw > 1e11`) [M01 verification: quote matched mechanically in src/capture/runner.py, src/execution/adapters/ibkr/mapper.py] |
| failure_scenario | Local clock FAST by 5 minutes: lag looks like +300 s of latency, ticks are not labelled CLOCK_SKEW, freshness gates computed against local now classify every quote stale (trading path) while capture lifecycle boundaries (in-session, finalisation, feature cutoffs) shift by 5 minutes unlabelled. Exchange trade time is never captured, so "venue time" cannot distinguish a stale cache from a quiet instrument. |
| root_cause_id | RC-16 |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | symmetric bound on \|lag\| with a separate latency budget; record an NTP offset (w32tm) per session; label `_updated` as gateway time in schema docs. |
| closure_criterion | test with a fake clock ahead of venue time -> CLOCK_SKEW label. |
| required_tests | tests/capture harness with a fake clock and synthetic `_updated`. |
| work_package | WP-1 |

### QB-177

**Request pacing is per process; capture, loop and CLIs on one gateway do not share a budget; snapshot subscriptions are never released**

| Field | Value |
|---|---|
| source_refs | raw:J2-25 —  |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/adapters/ibkr/transport.py:240,267-287 (in-memory deque per transport instance); src/capture/runner.py:204 (capture budget from the same per-process max_requests_per_minute); grep "unsubscribe" in src/execution, src/capture, src/marketdata: only gateway.py docstring mention, no call (src/adaptive/entitlement.py mentions it) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | Capture at its budget plus a loop cycle plus an operator CLI exceed the intended 50/min against the same gateway; IBKR pacing errors (429) then hit capture ticks or, worse, an order-status query during UNKNOWN resolution. Market-data lines opened by /iserver/marketdata/snapshot accumulate (gateway line limit) across a long capture day. |
| root_cause_id | RC-16 |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | file-lock/DB-backed shared token bucket keyed by gateway host:port; periodic unsubscribe of conids no longer in the universe. |
| closure_criterion | two transports in one test share one budget. |
| required_tests | hermetic shared-budget unit test. |
| work_package | WP-1 |

### QB-178

**Capture retention: bars pruned only after a research copy exists (correct); market_data_cycles pruned unconditionally after 30 days**

| Field | Value |
|---|---|
| source_refs | raw:J2-26 —  |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/capture/quality.py:375-404; src/capture/runner.py:142,694; scripts/run_capture.py:55 (default DB data/capture/intraday_capture.db -- path only, not opened) [M01 verification: quote matched mechanically in scripts/run_capture.py, src/capture/quality.py, src/capture/runner.py] |
| failure_scenario | Cycle-level audit evidence (request/health per cycle) older than 30 days is deleted with no archive copy, so a later quality dispute about an old session can only rely on capture_ticks. |
| root_cause_id | — |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION on audit retention period. |
| proposed_fix | archive cycles alongside bars or keep them for the research retention period. |
| closure_criterion | cycles older than the window exist in an archive table before deletion. |
| required_tests | temp capture DB with synthetic rows. |
| work_package | — |

### QB-179

**Market-data billing exposure is controlled only in the validation tool; capture has no cost ceiling or account attribution**

| Field | Value |
|---|---|
| source_refs | raw:J2-27 —  |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/validate_market_data_billing.py:1-47 (explicit ceilings, paper-only check), 100-145 (checks only `accounts[0]`; `broker_writes_blocked = not ExecutionSafety().allow_real_orders` is a tautology since the property is hard-coded False, safety.py:138-147); src/capture/runner.py:709-713 (every tick sends snapshot requests, no cost accounting, no account record) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | If the gateway is logged into the live user, every capture tick is a billable snapshot on that account with no ceiling and no record; the billing tool's paper check passes when the paper id is listed first even if a live id is also present. |
| root_cause_id | RC-16 |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (linked to J2-22). |
| proposed_fix | check every discovered account; record account classification per capture session; replace the tautological check with a check that the transport is ReadOnlyTransport. |
| closure_criterion | tests with a multi-account fake transport. |
| required_tests | hermetic fake transport. |
| work_package | OG-5 |

### QB-180

**Production script imports the tests package**

| Field | Value |
|---|---|
| source_refs | raw:J2-28 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/audit_trading_readiness.py:249-275 (`from tests.trading.helpers import ...` inside `_scenario`, mock venue, in-memory connection via helpers.make_connection) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | The readiness audit fails (ImportError) in any deployment that ships without tests/, and test-helper changes silently change an operational audit. No broker leak: the helpers build `build_stack(..., mock=True)` (tests/trading/helpers.py ~150). |
| root_cause_id | RC-15 |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | move the scenario builders into src/trading/ (or a dedicated fixtures module under src) and import them from both. |
| closure_criterion | grep `from tests` in scripts/ and src/ returns nothing. |
| required_tests | none beyond existing. |
| work_package | WP-1 |

### QB-181

**Partial fills, over-fills, broker as authority for fills**

| Field | Value |
|---|---|
| source_refs | raw:J2-31; raw:J1-23 —  \| merged J1-23: src/trading/loop.py; src/trading/targets.py; src/paper/reconciliation.py |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/orchestrator.py:668-777; src/execution/adapters/ibkr/gateway.py:859-900,933-942; src/execution/reconciliation.py:375-386 [M01 verification: cited files and line ranges exist (quote not matched mechanically)] \| J1-23: src/trading/loop.py:940-1012, 1314-1362; src/trading/targets.py:182-215, 315-321; src/paper/reconciliation.py:1-40 |
| failure_scenario | residual: executions for an order with no known IBKR order id are dropped with `continue` (gateway.py:884-890) instead of being reported, which is how J2-14 loses fills. \| J1-23: the expected book is the last baseline plus our fills. Any mismatch blocks unless `resolve_unknown_orders` resolves it, and unreconciled actuals are non-authoritative and do not trade. Cash is not reconciled (`internal_cash=None`). A clean reconciliation during a dry run writes a baseline (J1-03). … |
| root_cause_id | — |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | emit dropped executions as reconciliation findings. |
| closure_criterion | dropped executions appear in reconciliation output. |
| required_tests | fake transport with an execution for an unmapped order id. |
| work_package | — |

### QB-182

**Capture write guard on the named gateway/transport methods**

| Field | Value |
|---|---|
| source_refs | raw:J2-32 —  |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/execution/adapters/submission_guard.py:46-151; src/capture/stack.py:31-45 [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | residual gaps in J2-08. |
| root_cause_id | — |
| severity | S2 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none - proposed_fix / closure_criterion / required_tests: see J2-08. |
| proposed_fix | — |
| closure_criterion | — |
| required_tests | — |
| work_package | — |

### QB-183

**Capture reconnect and session boundaries**

| Field | Value |
|---|---|
| source_refs | raw:J2-33 —  |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/capture/runner.py:452-560 (idle keepalive, heartbeat then connect, WAITING_FOR_AUTH once, retry), 488-533 (pre-open warm-up, active, closing by exchange-calendar window); src/execution/adapters/ibkr/gateway.py:202-254; deploy/windows/capture_task.ps1:79-111 (RunLevel Limited, interactive user, RestartCount 3, STOP file) [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | residual: every reconnect POSTs /iserver/auth/ssodh/init (transport.py:379-411, documented UNVERIFIED against the venue); whether that can take over a competing brokerage session is NOT VERIFIED; boundaries rely on the local clock (J2-24). |
| root_cause_id | — |
| severity | S3 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | record competing state distinctly (J2-22); verify ssodh/init semantics before relying on it. |
| closure_criterion | documented, tested behaviour for a competing session. |
| required_tests | tests/capture harness with competing=True. |
| work_package | — |


## Domain K — Data architecture, schema, migrations, repositories and transactions

### QB-184

**Schema catalogue headline reproduces exactly (227 declarations / 225 names / 44 files)**

| Field | Value |
|---|---|
| source_refs | raw:KM-01 — docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:88-98; src/data_access/*_schema.py; scripts/run_pit_baseline.py:151-158 |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | tmp_km/ddl.py over src/, scripts/, root *.py [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | none; the headline matches. |
| root_cause_id | — |
| severity | S3 |
| depends_on | KM-02, KM-03 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | none |
| closure_criterion | n/a |
| required_tests | optional static test regenerating the counts from source text (AST of string literals) and diffing the doc. |
| work_package | — |

### QB-185

**Catalogue vs code sample (>=20 tables incl. critical): keys match; catalogue hides that version columns are not in the keys**

| Field | Value |
|---|---|
| source_refs | raw:KM-02 — DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md §6; src/data_access/research_schema.py:41-91; pit_schema.py:64-163; outcome_schema.py:71-254; model_schema.py:70-253; signal_schema.py:46-149; fusion_schema.py:49-153; price_cache_schema.py:47-122; portfolio_schema.py:55-253; event_repository.py:51-140; news_schema.py:41-85; canonical_identity_schema.py:262-282; schema.py:52-82 |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (code) |
| evidence | sampled PKs (grep of the schema modules): research_observations(observation_id); research_features(observation_id, qualified_name); research_labels(observation_id, name); pit_event_labels(observation_id, label_definition, window_name); pit_event_baselines(observation_id, study_version); pit_label_revisions(+recomputed_digest); outcome_measurements(subject_kind, subject_id, horizon, method_version); outcome_measurement_revisions(+revision); trained_models(trained_model_id); model_evaluations(evaluation_id); model_baseline_comparisons(evaluation_id, baseline_name, metric_name); predictions(prediction_id); signals(signal_id) with signal_identity_hash NOT NULL, indexed, NOT unique; signal_contributions(signal_id, prediction_id); signal_suppressions(signal_id, reason); canonical_events(canonical_event_id); canonical_event_participants(cid, entity_id, role); canonical_event_reports(cid, repor… [M01 verification: quote matched mechanically in docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md, src/capture/schema.py, src/data_access/canonical_identity_schema.py] |
| failure_scenario | a reader of the catalogue can assume `feature_version` / `label_version` let versions coexist; they cannot (KM-08, KM-09). |
| root_cause_id | — |
| severity | S3 |
| depends_on | KM-08, KM-09 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | add a "version in key?" column for versioned tables. |
| closure_criterion | catalogue states, per versioned table, whether the version participates in the key. |
| required_tests | none (doc). |
| work_package | — |

### QB-186

**Schema drift: `event_evidence` declared twice with different shapes**

| Field | Value |
|---|---|
| source_refs | raw:KM-03 — src/data_access/event_repository.py:86-95; scripts/run_pit_baseline.py:151-160 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | ddl.py: event_repository.py:86 has 7 columns + PK(event_id, article_id); run_pit_baseline.py:158 has 2 columns and no PK/UNIQUE (the only declaration in the tree without any key). `canonical_event_reports` re-declaration is column-identical. [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | EventRepository code run against a pit-baseline-v1 artifact gets a no-op CREATE IF NOT EXISTS, then fails on the missing columns; duplicate (event_id, article_id) rows are possible in the artifact. |
| root_cause_id | — |
| severity | S3 |
| depends_on | none for the production DB |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | rename the artifact table or reuse the canonical DDL; add PK(event_id, article_id). |
| closure_criterion | one DDL per table name, or the copy is renamed. |
| required_tests | temp-dir test building a pit-baseline artifact from a synthetic source and asserting table_info matches or the name differs. |
| work_package | — |

### QB-187

**FK inventory: 7 executable REFERENCES clauses (docs say 9); no production connection enables `PRAGMA foreign_keys`**

| Field | Value |
|---|---|
| source_refs | raw:KM-04 — src/data_access/schema.py:58,68,79,80; canonical_identity_schema.py:273-274; pipeline_consumption_schema.py:46; pipeline_runs_schema.py:73; model_schema.py:133-184; DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:661; DOCUMENTATION_MISSION_REPORT_2026_11_17.md:86,138; TECHNICAL_DEBT_REGISTER.md:2018-2036 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | case-insensitive scan of src/, scripts/, root *.py: 7 REFERENCES in SQL; all other hits are prose (autoresearch_schema.py:17, backtest_schema.py:36, experiment_schema.py:12,19, fusion_schema.py:81, memory_schema.py:22, paper_schema.py:33). Non-test `PRAGMA foreign_keys=ON` occurs once, model_schema.py:184, and only restores a caller that already had it on; canonical_identity_schema.py:321 is a comment. Tests enable it: tests/data_access/test_canonical_identity_schema.py:571, tests/data_access/test_model_evaluations_nullability.py:337. [M01 verification: quote matched mechanically in docs/TECHNICAL_DEBT_REGISTER.md, docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md, docs/quanonic/DOCUMENTATION_MISSION_REPORT_2026_11_17.md] |
| failure_scenario | an `instruments` row with unknown `security_id`, a `pipeline_run_consumption` row with unknown `consumed_run_id`, or a `canonical_event_aliases` row with unknown `transition_id` is accepted on every production connection; the TD-35 gate tables' FKs are decorative while the doc implies partial enforcement. |
| root_cause_id | RC-12 |
| severity | S2 |
| depends_on | KM-05, KM-06 |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION for enabling FKs (TD-27); none for the doc correction |
| proposed_fix | doc: "7 REFERENCES clauses in 4 files; no production connection sets foreign_keys=ON (model_schema.py only restores the caller's state)". |
| closure_criterion | doc numbers equal a reproducible AST count of SQL literals. |
| required_tests | static AST test counting REFERENCES inside SQL string literals; if adopted, hermetic test that an orphan consumed_run_id is rejected. |
| work_package | WP-5 |

### QB-188

**Parent/child relations without FK; orphan checker exists but is unscheduled and non-gating (TD-27)**

| Field | Value |
|---|---|
| source_refs | raw:KM-05 — scripts/audit_research_integrity.py:234-262, 448-466; TECHNICAL_DEBT_REGISTER.md:1265, 1513, 2018-2036; .github/workflows/*.yml |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | no FK on research_observations.event_id, event_studies.event_id, signals.event_id/observation_id -> canonical_events/research_observations; predictions.trained_model_id/observation_id; model_evaluations.trained_model_id; model_baseline_comparisons.evaluation_id; signal_contributions.prediction_id; research_features/research_labels/pit_event_labels.observation_id; outcome_measurements.subject_id; canonical_event_reports.report_id -> events (fusion_schema.py:81 comment); order_intents.decision_id, risk_violations.decision_id -> risk_decisions. The checker covers only 3 canonical consumers, gates only with `--fail-on-dangling-references`, and no workflow calls it (grep "audit_research_integrity" in .github/workflows -> 0 hits). [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | fuse_events retention (fuse_events.py:227-231) prunes canonical rows; observations/studies/signals keep pointing at them (REPORTED 1,166/1,166/421 on 2026-11-04); the pipeline publishes with no orphan check; all other relations listed have no checker at all. |
| root_cause_id | RC-12 |
| severity | S2 |
| depends_on | KM-04; TD-20 |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (TD-27; gate publication on orphans?) |
| proposed_fix | extend the checker to all relations; run it read-only before publish (report-only first). |
| closure_criterion | every relation above has an enforced FK or a scheduled orphan check with a recorded threshold. |
| required_tests | synthetic temp DB with one orphan per relation -> each reported; clean DB -> zero. |
| work_package | WP-5 |

### QB-189

**No WAL / busy_timeout / shared connection factory for the pipeline database**

| Field | Value |
|---|---|
| source_refs | raw:KM-06 — scan of sqlite3.connect (75 non-test files); scripts/run_capture.py:110-119 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | INFERENCE |
| evidence | only run_capture.py sets WAL + busy_timeout; every stage uses `sqlite3.connect(args.db)` with default 5 s timeout, rollback journal, legacy implicit transactions; no retry on `database is locked`. [M01 verification: quote matched mechanically in scripts/run_capture.py] |
| failure_scenario | locally, a dashboard build or a reader that holds a lock >5 s while a stage writes aborts the stage with `database is locked`. On GitHub each runner has its own copy, so the real race is at publication (last publisher wins) — publication domain. |
| root_cause_id | RC-12 |
| severity | S2 |
| depends_on | publication protocol (B-TD35) |
| downstream_effects | see depends_on |
| owner_gate | none for a helper |
| proposed_fix | one `open_pipeline_db(path)` helper (timeout, isolation, optional FK pragma) used by all stages. |
| closure_criterion | static test forbids bare sqlite3.connect in stage scripts. |
| required_tests | AST test; temp-dir two-connection lock test. |
| work_package | WP-2 |

### QB-190

**`model_evaluations` table rebuild: the one non-additive forward migration (contradiction #6) — guarded, but commits the caller's pending work**

| Field | Value |
|---|---|
| source_refs | raw:KM-07; raw:FG-22 — src/data_access/model_schema.py:88-185, 218-221; DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:29-34; DOCUMENTATION_MISSION_REPORT_2026_11_17.md:85; tests/data_access/test_model_evaluations_nullability.py \| merged FG-22: mission check; TD register run #19 nullable fix |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | model_schema.py:136-185 — reads FK state, `conn.commit()` (:138), FK OFF, `BEGIN IMMEDIATE`, drop/recreate temp, copy shared columns, row-count equality check, `DROP TABLE model_evaluations`, RENAME, recreate indexes, scoped `foreign_key_check`, COMMIT/ROLLBACK, restore FK. Committed in HEAD (file unmodified). Doc describes it as the "known exception" — accurate. [M01 verification: quote matched mechanically in docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md, docs/quanonic/DOCUMENTATION_MISSION_REPORT_2026_11_17.md, src/data_access/model_schema.py] \| FG-22: src/data_access/model_schema.py:70-86 (new DDL, no REFERENCES), 106-178 (DROP TABLE + RENAME, copy of SHARED columns only), 205-222 (called from initialize_model_schema on every run); committed at HEAD (8c5ab63), not modified in the working tree |
| failure_scenario | (a) a caller that has uncommitted writes and then calls `initialize_model_schema` on a pre-migration DB gets those writes committed outside its own transaction boundary (partial commit of a multi-step write). In the current callers the schema init runs at start, so this is latent. (b) The rebuild drops any trigger or view defined on model_evaluations (no `CREATE VIEW`/`CREATE TRIGGER` exists anywhere in src/ or scripts/), so currently safe. \| FG-22: runs once per database (only while the column is NOT NULL). It preserves row count and verifies it, but any column the old table had that the new DDL lacks, any FOREIGN KEY clause, trigger or extra index on the old table is dropped silently. Rows written before the fix keep beats_all_baselines = 0 … |
| root_cause_id | — |
| severity | S3 |
| depends_on | none |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | refuse (raise) when `conn.in_transaction` instead of committing silently. |
| closure_criterion | migration raises on an open caller transaction; test covers it. |
| required_tests | temp DB with old NOT NULL schema + an uncommitted insert in another table -> initialize_model_schema raises and the insert is not committed. |
| work_package | WP-4 |

### QB-191

**`research_features` has no version in its key; compute_features deletes and rewrites an observation's features every run with no revision trail**

| Field | Value |
|---|---|
| source_refs | raw:KM-08 — src/data_access/research_schema.py:65-78; scripts/compute_features.py:384-406; scripts/build_research_observations.py:277-303; CLAUDE.md "a change of meaning is a new version beside the old one" |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | PK (observation_id, qualified_name); `feature_version` is a plain column. compute_features.persist: `DELETE ... WHERE observation_id=? AND source=?` then `INSERT OR REPLACE` per feature; the REPLACE also deletes a same-named row written by another source (contradicting its own docstring "Phase 7's rows ... left untouched" when names overlap). Four writers: build_research_observations.py, compute_features.py, run_pit_baseline.py (artifact), td29_td30_remediation.py (artifact). [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | a feature value already used by a stored prediction (predictions carry only `feature_set_version`) is recomputed on a later run from inputs that changed after the fact (archived/backfilled articles, TD-35 "news collected after cutoff"); the old value is deleted, nothing records it, and replaying the prediction from stored features no longer reproduces it. A feature v2 under the same qualified_name cannot coexist with v1. |
| root_cause_id | RC-01 |
| severity | S1 |
| depends_on | predictions reproducibility, KM-12, TD-34 (feature cache key) |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION if features are to become immutable/versioned (schema change) |
| proposed_fix | add `feature_version` to the key (new table beside the old, per the versioning rule) or log differing recomputations to a `research_feature_revisions` table, mirroring pit_label_revisions. |
| closure_criterion | a recomputation that changes a stored feature value leaves the original value retrievable. |
| required_tests | temp DB: compute features, alter a synthetic input, recompute -> original value still retrievable (revision row or versioned row). |
| work_package | WP-2 |

### QB-192

**build_research_observations deletes ALL `research_labels` of an observation, including labels written by other stages**

| Field | Value |
|---|---|
| source_refs | raw:KM-09 — scripts/build_research_observations.py:277-312 (read); scripts/build_anchor_v2_labels.py:1-27, 138; src/research/td29_td30_remediation.py:365 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | features were fixed to delete only this stage's own rows (:277-294, uncommitted working-tree change), but labels still use `DELETE FROM research_labels WHERE observation_id = ?` (:305) followed by re-insert of this stage's labels only. build_anchor_v2_labels.py writes extra labels (`{window}.raw_return.anchor-v2`, `.abnormal_return.anchor-v2`, label_version v2) into the same table "BESIDE the v1 labels". [M01 verification: quote matched mechanically in scripts/build_anchor_v2_labels.py, scripts/build_research_observations.py, src/research/td29_td30_remediation.py] |
| failure_scenario | on any database (a working copy; anchor-v2 refuses data/marketlens.db) where anchor-v2 labels were built, the next `build_research_observations.py --apply` (pipeline stage, pipeline.yml:184) silently deletes every anchor-v2 label of every observation it rebuilds; v1 labels are also rewritten in place from the current event_studies with no revision record (CLAUDE.md: never rewrite historical labels). Exit code 0, nothing reported. |
| root_cause_id | RC-01 |
| severity | S1 |
| depends_on | anchor-v2 / D20 research reproducibility (protected labels themselves were not inspected) |
| downstream_effects | see depends_on |
| owner_gate | none for restricting the delete; OWNER DECISION for label immutability/versioning |
| proposed_fix | delete only labels whose names this stage writes (same pattern as :291-294), and log differing recomputations of an existing label to a revisions table. |
| closure_criterion | a foreign label (different name) survives a stage-7 re-run; a changed v1 recomputation is recorded, not silently replaced. |
| required_tests | temp DB with one observation, one stage-7 label and one `d1.raw_return.anchor-v2` label -> run persist() -> anchor-v2 row still present. |
| work_package | WP-2 |

### QB-193

**`predictions` has no natural-key UNIQUE; `--rescore` creates duplicates; INSERT OR REPLACE there is effectively a plain INSERT**

| Field | Value |
|---|---|
| source_refs | raw:KM-12 — src/modeling/engine.py:311; src/modeling/inference.py:261-275, 445-481; scripts/generate_signals.py:124-173; src/signals/strategy.py:145-190; src/outcomes/pipeline.py:360-364 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | prediction_id = `pr-<uuid4[:16]>`, so REPLACE never conflicts; `candidates(rescore=True)` drops the NOT EXISTS guard, so a second prediction per (trained_model_id, observation_id) is inserted. Signal generation de-duplicates at read time (current_predictions keeps the newest per model_qualified_id). The prediction-outcome query (outcomes/pipeline.py:360-364) has no such de-duplication. [M01 verification: quote matched mechanically in scripts/generate_signals.py, src/attribution/engine.py, src/backtest/engine.py] |
| failure_scenario | after `predict.py --rescore`, each rescored observation carries 2+ predictions from the same model; `measure_outcomes.py --predictions` measures each, so per-model accuracy aggregates weight rescored observations twice. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | outcome aggregates, attribution |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | deterministic id or UNIQUE index on (trained_model_id, observation_id) with explicit supersession; or de-duplicate in the outcome subject query. |
| closure_criterion | one current prediction per (model, observation) in every consumer. |
| required_tests | temp DB: predict, rescore, measure -> one outcome per (model, observation). |
| work_package | WP-2 |

### QB-194

**Pipeline scripts default `--db` to the protected `data/marketlens.db`, and "dry run" is not read-only**

| Field | Value |
|---|---|
| source_refs | raw:KM-13; raw:J1-03; raw:J1-16 — scripts/fuse_events.py:85, 379, 409-412; src/pipeline/fusion_input_gate.py:265-284; scripts/train_models.py:114, 558; run_daily.py:74; run_weekly_backfill.py:35; 36 scripts with DEFAULT_DB = data/marketlens.db (grep); DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:13 (local copy is a protected 2026-09-11 snapshot) \| merged J1-03: scripts/run_trading_loop.py; src/trading/loop.py; src/trading/repository.py; src/trading/stack.py \| merged J1-16: scripts/run_paper_session.py; scripts/run_backtest.py; scripts/evaluate_portfolio_risk.py; .github/workflows/run_paper_session.yml |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | fuse_events.py opens `args.db` (default protected path) read-write, runs initialize_event_schema/initialize_fusion_schema and `conn.commit()` (:410-412) BEFORE the dry-run check; prepare_ledger(apply=False) still runs initialize_pipeline_runs_schema / initialize_consumption_schema and `conn.commit()` (fusion_input_gate.py:275-277). Python's sqlite3 runs DDL in autocommit, so `CREATE TABLE IF NOT EXISTS` in any stage's dry run persists when the table is missing. train_models dry run calls initialize_model_schema, which can rebuild model_evaluations (KM-07) and commit. [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md, run_daily.py, run_weekly_backfill.py] \| J1-03: scripts/run_trading_loop.py:39, 70, 186-191, 346, 386-389, 416-420; src/trading/loop.py:296-318, 650, 708-720, 1081-1102, 365; src/trading/repository.py:165-193 \| J1-16: scripts/run_paper_session.py:263-297, 435-436; scripts/run_backtest.py:248-250, 337; scripts/evaluate_portfolio_risk.py:245-257, 295-296; .github/workflows/run_paper_session.yml:72-76 |
| failure_scenario | an operator follows "dry run first" (OPERATIONS_AND_RUNBOOKS.md R1 step 2) but forgets `--db`: `python scripts\fuse_events.py` adds pipeline_runs / pipeline_run_staging / pipeline_run_consumption (local TD-35 tables, absent from a 2026-09-11 snapshot) to the protected database and commits — protected data modified, mtime changed, by a "dry run". \| J1-03: (a) `python scripts/run_trading_loop.py --cycles 1` (dry run by default, no `--db`) writes schema DDL, sessions, cycles, risk decisions, intents, targets, deltas, reconciliation, baselines, trade_outcomes, lineage and audit rows into `data/marketlens.db`, a protected file. `persist=not dry_run` onl… \| J1-16: `run_paper_session.py --dry-run --session new` on the default DB creates `paper_accounts` and `paper_sessions` rows plus DDL in `data/marketlens.db`, then says nothing was written. The workflow input describes dry run as "Doar afiseaza, nu scrie nimic" (only shows, writes nothing). CI discards the … |
| root_cause_id | RC-02 |
| severity | S0 |
| depends_on | KM-21 (README instructs `python run_daily.py`) |
| downstream_effects | see depends_on |
| owner_gate | none for the guard |
| proposed_fix | no default DB (require --db) or refuse paths resolving to protected files; open read-only (`mode=ro`) in dry runs and skip schema DDL unless --apply. |
| closure_criterion | every stage refuses the protected paths and performs zero writes without --apply. |
| required_tests | temp dir: copy of a synthetic DB, run each stage's main() without --apply -> file bytes unchanged; pass a path named like data/marketlens.db inside a temp dir -> refused. |
| work_package | WP-1 |

### QB-195

**`execution_fills`: INSERT OR REPLACE over a UNIQUE idempotency index, and a fallback fill_id shared by all fills of an order**

| Field | Value |
|---|---|
| source_refs | raw:KM-14 — src/data_access/execution_repository.py:314-328; src/data_access/execution_schema.py:274-277; src/execution/adapters/ibkr/mapper.py:261-299 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | `INSERT OR REPLACE INTO execution_fills` with `CREATE UNIQUE INDEX idx_execution_fills_idem ON execution_fills (idempotency_key) WHERE idempotency_key != ''`. REPLACE resolves a conflict on ANY unique index by deleting the existing row, so a second fill with another fill_id but the same idempotency key deletes the first instead of being rejected. mapper.py:283 `fill_id=execution_id or f"ibkr-fill-{orderId}"`: without an execution id, every partial fill of one order gets the same fill_id, so each REPLACE erases the previous partial fill — the exact loss the docstring (:266-271) says must not happen. [M01 verification: quote matched mechanically in src/data_access/execution_repository.py, src/data_access/execution_schema.py, src/execution/adapters/ibkr/mapper.py] |
| failure_scenario | an IBKR execution report missing `execution_id`/`execid` for an order filled as 2 x 50 stores one 50-share fill; reconciliation against the broker shows a 50-share discrepancy and the first fill's raw payload is gone. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | paper reconciliation, attribution of execution costs |
| downstream_effects | see depends_on |
| owner_gate | B-GUARD / execution audit (owner) |
| proposed_fix | ON CONFLICT(fill_id) DO UPDATE for the commission fields only; reject (or IGNORE + log) idempotency-key conflicts; derive a fallback fill_id from (orderId, trade time, size, price, sequence). |
| closure_criterion | two partial fills without execution ids are both stored; an idempotency conflict never deletes a row. |
| required_tests | in-memory DB: save two fills without execution_id for one order -> 2 rows; save a fill with an existing idempotency key and a new fill_id -> refused, original intact. |
| work_package | WP-2 |

### QB-196

**Other INSERT OR REPLACE sites that overwrite governance/history records**

| Field | Value |
|---|---|
| source_refs | raw:KM-15 — src/autoresearch/governance.py:140-161 (read), 266-282 (read); src/portfolio/risk_engine.py:125-129; src/portfolio/service.py:430-433; src/data_access/portfolio_repository.py:254-287, 371-380; src/data_access/entity_repository.py:190; src/data_access/paper_repository.py:138 and :420 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | (a) `declare_window`: window_id = digest(label, starts, ends) — policy not in the id — and `INSERT OR REPLACE`: re-declaring a `protected` window as `monitored` silently downgrades the data-snooping guard with no history. (b) risk decision_id = sha1(engine_version\|constraint_set\|portfolio\|as_of\|proposal) — inputs (snapshot, prices, signals) not in the id; save_decision REPLACEs and deletes/rewrites risk_violations: re-evaluating the same anchor (historical replay) overwrites the earlier decision; order intents derive from decision_id, so they are replaced too. (c) `entity_identity_changes` (a history table) is written with REPLACE. (d) `paper_control_actions` is written with REPLACE (:138) and IGNORE (:420) — two conflict policies for one audit table. (e) `autoresearch_audit` and `challenger_audit` audit tables use REPLACE. `autoresearch_window_usage` is safe (usage_id includes a timest… [M01 verification: quote matched mechanically in src/autoresearch/governance.py, src/data_access/entity_repository.py, src/data_access/paper_repository.py] |
| failure_scenario | (a) a researcher calls declare_window(label="holdout-2026Q3", same dates, policy="monitored"); the protected window becomes evaluable and the original declaration (reason, created_at) is gone. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | autoresearch governance (§22-23), risk audit trail |
| downstream_effects | see depends_on |
| owner_gate | none (code), subsystems "not audited" |
| proposed_fix | append-only inserts (plain INSERT / ON CONFLICT DO NOTHING) with explicit revision rows; refuse policy downgrade of a protected window. |
| closure_criterion | no audit/history/governance table is written with INSERT OR REPLACE. |
| required_tests | in-memory DB: declare protected then monitored -> refused or both recorded; evaluate the same risk anchor twice with different prices -> both decisions retrievable. |
| work_package | WP-2 |

### QB-197

**Data-access contracts: tables written by several modules with different conflict policies**

| Field | Value |
|---|---|
| source_refs | raw:KM-16 — tmp_km/writers.py output; files cited |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | research_features: build_research_observations.py (DELETE+INSERT), compute_features.py (DELETE+REPLACE), run_pit_baseline.py and td29_td30_remediation.py (artifacts). research_labels: build_research_observations.py (DELETE all + INSERT), build_anchor_v2_labels.py (REPLACE), td29_td30_remediation.py (DELETE all, artifact). price_candle_cache: cache_price_candles.py (IGNORE), src/marketdata/intraday.py:507 (IGNORE), run_pit_baseline.py (INSERT, artifact). companies/securities/instruments: repositories.py (REPLACE) vs capture/universe.py (IGNORE). experiments: engine.py (REPLACE+UPDATE) and validate_d20_reversal.py (REPLACE). predictions: one shared writer (inference.save_predictions) — good. signals: only SignalRepository — good. canonical_events / fusion_*: only fuse_events.py raw SQL (no repository). No repository exists for models/predictions (inference.py:455-458 says so). audit_resea… [M01 verification: quote matched mechanically in scripts/audit_research_integrity.py, scripts/build_anchor_v2_labels.py, scripts/build_research_observations.py] |
| failure_scenario | KM-09 is the concrete instance (two writers, incompatible delete scopes). Reference data: the capture universe keeps the first company/instrument row (IGNORE) while the repository overwrites it (REPLACE) — the same instrument_id can carry different attributes in the two stores. |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | KM-08, KM-09 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | one owning module per table (declared in SYSTEM_ARCHITECTURE §5) and a static test that only the owner writes it. |
| closure_criterion | static writer map has one owner per production table (artifacts excluded explicitly). |
| required_tests | AST/text test asserting the writer set per table. |
| work_package | WP-2 |

### QB-240

**cache_price_candles store_candles/store_vintage report len(rows), not rows inserted (INSERT OR IGNORE overstates writes)**

| Field | Value |
|---|---|
| source_refs | raw:KM-28(a) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | INFERENCE |
| evidence | scripts/cache_price_candles.py:356-395 (per K+M sweep; not mechanically matched) |
| failure_scenario | a refetch of existing bars reports N stored while 0 rows were inserted; coverage statistics overstate writes |
| root_cause_id | RC-12 |
| severity | S3 |
| depends_on | — |
| downstream_effects | monitoring accuracy |
| owner_gate | none |
| proposed_fix | return cursor.rowcount totals |
| closure_criterion | reported count equals inserted rows |
| required_tests | temp DB: insert twice, second call reports 0 |
| work_package | WP-5 |

### QB-241

**signals.signal_identity_hash is indexed but not UNIQUE; idempotency relies on an application check (TOCTOU with two writers)**

| Field | Value |
|---|---|
| source_refs | raw:KM-28(b) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | INFERENCE |
| evidence | src/data_access/signal_schema.py:67, 143; src/data_access/signal_repository.py:111-116 (per K+M sweep) |
| failure_scenario | two concurrent generate_signals runs both miss find_by_identity and insert the same signal twice |
| root_cause_id | RC-01 |
| severity | S2 |
| depends_on | — |
| downstream_effects | duplicate active signals |
| owner_gate | none |
| proposed_fix | additive UNIQUE index (after a duplicate audit on a disposable copy) and INSERT … ON CONFLICT DO NOTHING |
| closure_criterion | schema has a UNIQUE index; concurrent-insert test yields one row |
| required_tests | temp DB, two connections interleaved |
| work_package | WP-2 |

### QB-242

**Status rows: price_candle_cache first-writer-wins within tolerance is by design (price-basis-v1); canonical identity ROLLBACK_STATEMENTS drop tables only as a documented rollback helper**

| Field | Value |
|---|---|
| source_refs | raw:KM-28(d), KM-28(e) |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/cache_price_candles.py:301-329, 383-395; src/data_access/canonical_identity_schema.py:318-325; tests/data_access/test_canonical_identity_schema.py |
| failure_scenario | n/a |
| root_cause_id | — |
| severity | n/a |
| depends_on | — |
| downstream_effects | — |
| owner_gate | none |
| proposed_fix | none |
| closure_criterion | n/a |
| required_tests | existing source |
| work_package | — |

### QB-251

**TD-09 six unused feature tables remain declared**

| Field | Value |
|---|---|
| source_refs | TD-09 (register L243, re-verified L437) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | REPORTED |
| evidence | tables event_instruments, event_sectors, fusion_contradictions(?), event_corrections, ingestion_checkpoints, allocation_* (register list; not re-verified in M01) |
| failure_scenario | schema noise; readers assume tables are populated |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | — |
| downstream_effects | schema catalogue |
| owner_gate | none |
| proposed_fix | document as unused in the catalogue; no DROP (additive rule) |
| closure_criterion | catalogue marks each as unused |
| required_tests | none |
| work_package | WP-5 |


## Domain L — TD-35 publication, release and CI governance

### QB-198

**GitHub runner pushes to the ledger branch use the job token; protection of `db-publication-ledger` is a manual prerequisite that is not verifiable here**

| Field | Value |
|---|---|
| source_refs | raw:AL-06 — TD-35 B-1 (docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md:31, 310, 381-391: "a valid truncation is accepted"); bootstrap_db_publication.yml:24-27 |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (code) |
| evidence | src/pipeline/db_publication.py:379-424 (non-force push), 552-561 (resolve validates internal chain only); bootstrap_db_publication.yml:24-27 [M01 verification: quote matched mechanically in .github/workflows/bootstrap_db_publication.yml, docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md, src/pipeline/db_publication.py] |
| failure_scenario | CAS correctness relies on Git refusing non-fast-forward updates. The code never force-pushes, but any of the ~20 workflows holding `contents: write` (or any collaborator) can force-push or delete the branch if it is unprotected. `resolve()` validates only the internal hash chain, so a force-pushed, internally consistent alternative chain (or a truncated chain) is accepted as authoritative; deletion makes every workflow fail closed. Whether protection is configured cannot be checked offline. |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | AL-05 |
| downstream_effects | see depends_on |
| owner_gate | owner must configure branch protection (CLAUDE.md forbids the auditor changing branch protection) |
| proposed_fix | owner configures rule (no force push, no deletion) before bootstrap; optionally record the last known ledger head in the publication state / dashboard so a chain rewrite (head not descendant of last known head) is detected. |
| closure_criterion | owner-confirmed protection evidence recorded in the TD register; optional code check that a fetched head is a descendant of the previously recorded head. |
| required_tests | hermetic temp bare-repo test: force-rewritten ledger with valid chain but non-descendant head is refused (only if the optional check is adopted). |
| work_package | OG-3 |

### QB-199

**Publication protocol core (content-addressed asset, SHA-256 verify, hash-chained ledger, CAS non-force push)**

| Field | Value |
|---|---|
| source_refs | raw:AL-12 — TD-35 Stage 2 scope B, D10 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/pipeline/db_publication.py:200-298 (chain validation), 379-424 (push classification), 564-617 (verified download / ensure_asset), 629-666 (publish), scripts/db_publication.py:1-107 [M01 verification: quote matched mechanically in scripts/db_publication.py, src/pipeline/db_publication.py] |
| failure_scenario | n/a (protocol verified by reading). Exit codes 0/2/3/4/1 are distinct; `push_refused` (head == parent) is distinguished from a lost race; transport failures re-send the identical push and finally consult the remote via `contains()`. Transport commands are stdlib-only (src/__init__.py and src/pipeline/__init__.py empty; run_ledger import deferred, line 736), which matters because download runs on the runner's system `python3` before setup-python. |
| root_cause_id | — |
| severity | n/a |
| depends_on | AL-13..AL-16 |
| downstream_effects | see depends_on |
| owner_gate | deployment authorization |
| proposed_fix | none |
| closure_criterion | tests executed in an approved sandbox (owner-frozen C1–C4, not done here) |
| required_tests | existing sources listed above (not run). |
| work_package | — |

### QB-200

**Unbounded growth of immutable release assets; no retention policy; GitHub per-release asset limits**

| Field | Value |
|---|---|
| source_refs | raw:AL-13 — TD-35 B-6 (readiness doc:40, 315, 412-421: ~8-11 months to 1,000 assets, owner deadline 90 days after adoption or 600 assets); D10; TD-21 |
| status | BLOCKED-BY-DECISION |
| evidence_label | INFERENCE |
| evidence | src/pipeline/db_publication.py:7-12, 429-431, 599-617; daily.yml:19-24 (3 runs/day); pipeline.yml:52-55 [M01 verification: quote matched mechanically in .github/workflows/daily.yml, .github/workflows/pipeline.yml, src/pipeline/db_publication.py] |
| failure_scenario | Every successful daily run with any change publishes a new ~139 MB asset (pipeline.yml:21 states 139 MB): ≥21 daily + 2 pipeline publications/week, plus CAS losers leave unreferenced assets. Nothing ever deletes. GitHub limits the number of assets per release (commonly documented as 1000) — at ~23+/week that is reached in under a year, after which `gh release upload` fails, `ensure_asset` raises `upload_failed`, and every writer fails closed (daily news collection still runs but its DB is never published). `GhReleaseStore.exists` relies on `gh release view --json assets` returning all asset names; truncation at large counts is not verified. |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | AL-09 (CAS losers add orphans) |
| downstream_effects | see depends_on |
| owner_gate | BLOCKED-BY-DECISION for any deletion policy (must not conflict with D10; an owner-approved retention rule e.g. keep all ledger-referenced assets, prune unreferenced orphans after N days, or rotate release tags) |
| proposed_fix | owner decision on retention; implement an operator-only, ledger-aware pruning of UNREFERENCED assets or per-period release tags recorded in the ledger (`release_tag` is currently pinned to `db-latest` by validation, line 232 — a rotation would be a new ledger schema version). |
| closure_criterion | documented retention decision + monitoring of asset count in the Report step. |
| required_tests | LocalDirStore-based test that pruning never removes an asset referenced by any ledger publication entry. |
| work_package | OG-3 |

### QB-201

**Ledger timestamps must be non-decreasing across different runners' clocks**

| Field | Value |
|---|---|
| source_refs | raw:AL-14 — new |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/pipeline/db_publication.py:221-224, 136-137, 641-645, 782-783 [M01 verification: quote matched mechanically in src/pipeline/db_publication.py] |
| failure_scenario | `recorded_at` comes from each runner's local clock (`now_utc()`), and `verified_run` entries reuse `durable_at` captured at job start. If runner A (clock ahead) publishes and runner B (clock slightly behind) publishes next with a now()/durable_at earlier than A's entry, `new_entry` raises `ledger_corrupt` inside `publish` AFTER the asset was uploaded (line 638 before 641-644): the job fails with a misleading "ledger corrupt" refusal (exit 3), not a CAS loss. Likelihood low (NTP-synced runners, but verified_run's durable_at may be minutes-hours older than the publish moment of a concurrent publisher between download and verify — download precedes verify so the base head is older; risk is skew only). |
| root_cause_id | RC-06 |
| severity | S3 |
| depends_on | AL-12 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | on publish, if the new entry's time is earlier than the head's, fail with a distinct reason (`clock_skew`) before uploading, or clamp recorded_at to max(now, head) while keeping verified_at semantics (needs design: verified_at == recorded_at rule). |
| closure_criterion | a test with a base ledger whose head is in the future yields a distinct, documented refusal before any upload. |
| required_tests | LocalDirStore + temp bare git repo test with injected future head timestamp. |
| work_package | OG-3 |

### QB-202

**CI test suite (tests.yml) reads the protected ledger on every push to main and every pull request**

| Field | Value |
|---|---|
| source_refs | raw:AL-18; raw:NT-06; raw:KM-22 — 12Nov §F ("61 CI tests read the protected ledger"); CLAUDE.md protected data \| merged NT-06: CLAUDE.md protected data; docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md:16 (ledger "git-tracked"); docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:17; M01 AC-10.2 \| merged KM-22: .github/workflows/tests.yml:6-9, 28; tests/research/test_protected_ledger.py:8, 26, 177; tests/research/test_research_integrity_25_9d.py:50, 617; src/research/protected_ledger.py:39-41 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/tests.yml:6-9, 27-28; src/research/protected_ledger.py:39-41, 58; tests/research/test_protected_ledger.py:29-41, 175-182; tests/research/test_research_integrity_25_9d.py:49-60; `git ls-files` lists research/protected_tests/ledger.jsonl (tracked, so present in every CI checkout) [M01 verification: re-verified by the M01 main agent (cited lines read); quote matched mechanically in .github/workflows/tests.yml, CLAUDE.md, src/research/protected_ledger.py] \| NT-06: .github/workflows/tests.yml:6-9 (on push main, pull_request) and :28 (`PYTHONPATH=src python -m unittest discover -s tests -t . -v`; committed at HEAD, last commit cf3d046); tests/research/test_protected_ledger.py:26-40 (setUp/tearDown open REAL_LEDGER = L.DEFAULT_LEDGER, no skip) and 175-181 (L.st… \| KM-22: tests.yml runs `PYTHONPATH=src python -m unittest discover -s tests -t . -v` on push/pull_request to main; test_protected_ledger.py binds `REAL_LEDGER = L.DEFAULT_LEDGER` (= research/protected_tests/ledger.jsonl); test_research_integrity_25_9d.py:50 opens `L.DEFAULT_LEDGER` in binary mode. (Ledger … |
| failure_scenario | tests.yml (ubuntu-latest; triggers `push: [main]` and every `pull_request`; no `permissions:`) runs the unrestricted suite. Static identification (AST count of test methods; tests not run): tests/research/test_protected_ledger.py 13 tests (12 via `LedgerCase` setUp/tearDown byte-reads of the real ledger, 1 `TestTheRealLedger` parsing it via `L.status()` default path); tests/research/test_research_integrity_25_9d.py 35 tests in `LedgerSafeCase` subclasses (setUp/tearDown byte-reads), incl. `TestIntegrityCommand` (4) calling `audit.ledger_state(L.DEFAULT_LEDGER)`. Total statically identified: 48. The figure 61 is REPORTED, not reproduced; the gap may be tests calling scripts whose default path is DEFAULT_LEDGER (validate_d20_reversal, audit_research_integrity), not traced to the end. Reads are byte comparisons/parses, but the project rule is that protected data is never opened by tests or… \| NT-06: The checkout contains the git-tracked ledger. On every push and PR, the 61 ledger tests open, read, parse and hash-chain-verify research/protected_tests/ledger.jsonl on the GitHub runner, with `-v` output in the run logs. A failure message (for example the status dict at test_protected_ledger.py:17… \| KM-22: every push to main reads (and hashes) the protected ledger on a GitHub runner, contrary to "never open/hash"; a test defect in a writing path would modify the protected record in CI. |
| root_cause_id | RC-02 |
| severity | S0 |
| depends_on | AL-19, AL-16 |
| downstream_effects | see depends_on |
| owner_gate | B-TEST (how CI obtains a ledger fixture); D-NEW-HISTORY (ledger stays in git history) |
| proposed_fix | move real-ledger checks to an owner-run, explicitly named audit command; in tests, inject a synthetic temp ledger and make `DEFAULT_LEDGER` resolution fail closed under a test-only env flag set in tests.yml; add `permissions: contents: read`. |
| closure_criterion | static scan: no test module opens `DEFAULT_LEDGER`/`research/protected_tests/`; CI guard raises on any open of that path. |
| required_tests | hermetic guard test (temp dir, patched path resolver) asserting the suite never resolves the protected path. |
| work_package | WP-1 |

### QB-203

**Ledger provenance: `workflow` holds the display name (ambiguous for duplicated names) and no code commit is recorded**

| Field | Value |
|---|---|
| source_refs | raw:AL-20 — new (runner identity / provenance check) |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/pipeline/db_publication.py:157-171, 301-309, 642-649; daily.yml:1; archive_articles.yml:1; monthly_backfill.yml:1 (= migrate_phase1.yml) [M01 verification: quote matched mechanically in .github/workflows/archive_articles.yml, .github/workflows/daily.yml, .github/workflows/migrate_phase1.yml] |
| failure_scenario | daily.yml and archive_articles.yml publications are both recorded as "MarketLens Daily Pipeline"; monthly_backfill.yml and migrate_phase1.yml share one name too. The ledger cannot say which file or code version wrote a database (no `GITHUB_SHA`/`GITHUB_WORKFLOW_REF`). `workflow_run` allows lookup only through the GitHub API (TD-24 credentials). |
| root_cause_id | RC-06 |
| severity | S3 |
| depends_on | AL-07, AL-08 |
| downstream_effects | see depends_on |
| owner_gate | new fields mean a new schema version (`db-publication-ledger-v2`); existing entries are never rewritten |
| proposed_fix | record `GITHUB_WORKFLOW_REF` and `GITHUB_SHA` in v2 entries; make workflow names unique now. |
| closure_criterion | unique `name:` across workflows; v2 schema (if approved) carries the code commit per publication. |
| required_tests | parse test accepting a mixed v1/v2 chain and rejecting v2 entries without commit fields. |
| work_package | WP-5 |

### QB-204

**TD-35 authorization layers are conflated across reports: architecture approved, implementation exists locally, deployment not authorized**

| Field | Value |
|---|---|
| source_refs | raw:AL-21 — TD-35 Stage 0 §7; Stage 1 §1/§7; Scope B line 526; readiness doc line 18 |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (doc) |
| evidence | docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:3-5, 143-151; docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md:5-6, 210-211; docs/QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md:5-6, 526; docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md:18 [M01 verification: quote matched mechanically in docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md, docs/QUANONIC_TD35_STAGE1_TIMESTAMP_PRESERVATION_2026_11_10.md, docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md] |
| failure_scenario | Three layers. (1) Architectural approval: D1-D10 approved, constraints frozen (Stage 0, CONFIRMED doc). (2) Local implementation: Stage 1, Stage 2 scopes A/B/C, manifest-v2 and B-4/B-5 exist as uncommitted code and workflows (CONFIRMED by git status). Stage 0 §7 says Stage 1 and Stages 2-8 are NOT authorized and was never superseded by a recorded owner decision; later reports state "Scope B is now authorized", so implementation authorization is REPORTED only. (3) Deployment: explicitly not authorized (readiness doc line 18, Stage 1 doc line 211), with hard blockers B-1..B-3 open. Reading the reports' "authorized/ready" wording as deployment approval would breach CLAUDE.md. |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | AL-04, AL-05 |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION: record or deny implementation authorization per stage/scope; decide deployment separately after B-1..B-3 |
| proposed_fix | owner adds a NEW authorization record (Stage 0 is historical and stays unedited) listing D1-D10 approval, per-stage implementation authorizations with dates, and deployment status (none). |
| closure_criterion | an owner authorization record exists that references each stage/scope and states deployment status. |
| required_tests | none (governance). |
| work_package | OG-3 |

### QB-205

**B-1, B-2, B-3, B-6 (TD-35 adoption blockers) still open**

| Field | Value |
|---|---|
| source_refs | raw:AL-22 — readiness doc lines 29-40, 282-315, 381-425 |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (doc) |
| evidence | docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md:31-32, 40, 381-421; bootstrap_db_publication.yml:24-27 [M01 verification: quote matched mechanically in .github/workflows/bootstrap_db_publication.yml, docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md] |
| failure_scenario | B-1 (branch protection; without it a force-pushed valid truncation is accepted, AL-06): OPEN. B-2 (runner push/rejection behaviour verified on a disposable repo): OPEN; local bare-repo CAS demos do not prove GitHub behaviour, e.g. whether GITHUB_TOKEN can push the branch under rulesets. B-3 (adoption order, runbook §15): prepared, never executed (AL-05). B-6 (asset retention): owner decision with a deadline (AL-13). None can be closed from code, and no remote setting was checked (no network). |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | AL-05, AL-06, AL-13 |
| downstream_effects | see depends_on |
| owner_gate | B-1, B-2, B-3, B-6 |
| proposed_fix | owner runs the B-2 runbook on a disposable repo, applies B-1, executes B-3, chooses the B-6 retention rule. |
| closure_criterion | evidence per blocker (log excerpts without secrets) appended to the TD register. |
| required_tests | B-2 runbook (remote, owner-run). |
| work_package | OG-3 |

### QB-206

**B-4 (durability evidence before state) and B-5 (legacy bootstrap retired): closure confirmed from code and test source**

| Field | Value |
|---|---|
| source_refs | raw:AL-23 — docs/QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md; readiness doc 221-272 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/pipeline/db_publication.py:736-810 (transaction held; evidence admitted and saved before `conn.commit()`; state withdrawn if the commit fails), 813-852 (publish-time check both ways), 636 (check before upload/push); pipeline.yml:357; src/pipeline/fusion_input_gate.py:120-130 (`AdmittedInput.__post_init__` refuses bootstrap/unattributed), 314-320 (`no_populate_run`) [M01 verification: quote matched mechanically in .github/workflows/pipeline.yml, docs/QUANONIC_TD35_STAGE2_B4_B5_REMEDIATION_2026_11_11.md, src/pipeline/db_publication.py] |
| failure_scenario | none; both closures hold as described. Notes: (a) populate_events.yml:245-250 has no `id:`/guard on verify-durability, but a failure there stops the job before publish, so the effect is the same. (b) Because of B-5, stage 3 fuse_events exits 3 on any DB without a populate run, and pipeline.yml downstream stages still proceed (AL-01). (c) Readiness L-7 (pre-adoption durable rows without evidence would be republished) is a runbook check only, not code. |
| root_cause_id | — |
| severity | n/a |
| depends_on | AL-01, AL-12 |
| downstream_effects | see depends_on |
| owner_gate | deployment authorization |
| proposed_fix | none |
| closure_criterion | tests executed in an owner-approved sandbox. |
| required_tests | existing test source (not run). |
| work_package | — |

### QB-207

**Proposed TD-37 / TD-38 / TD-39 are not registered**

| Field | Value |
|---|---|
| source_refs | raw:AL-24 — Stage 0 §7; TD register |
| status | ABSENT/NOT-IMPLEMENTED |
| evidence_label | CONFIRMED (doc) |
| evidence | docs/TECHNICAL_DEBT_REGISTER.md:4482-4484, 4554-4555, 4606, 4662, 4690-4691, 4774 (all "proposed"/"reserved"); highest registered heading is TD-36; docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:151 [M01 verification: quote matched mechanically in docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md, docs/TECHNICAL_DEBT_REGISTER.md] |
| failure_scenario | none; reports must not cite TD-37/38/39 as registered debt. |
| root_cause_id | RC-06 |
| severity | S3 |
| depends_on | none |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (registration) |
| proposed_fix | none until the owner decides. |
| closure_criterion | n/a |
| required_tests | none. |
| work_package | OG-3 |

### QB-248

**TD-23 dashboard publishes non-strict JSON (NaN/Infinity allowed)**

| Field | Value |
|---|---|
| source_refs | TD-23 (register L568) |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/dashboard.py:2650 `json.dumps(data, ensure_ascii=False, default=str)` (allow_nan defaults to True) — re-verified by the M01 main agent |
| failure_scenario | a NaN volatility is serialised as NaN; strict JSON parsers in the browser reject the blob and the dashboard renders nothing or a wrong value |
| root_cause_id | RC-12 |
| severity | S3 |
| depends_on | — |
| downstream_effects | AC-8.1 |
| owner_gate | none |
| proposed_fix | allow_nan=False with an explicit NaN→null mapping before serialisation |
| closure_criterion | blob parses with a strict parser; NaN shown as absent |
| required_tests | unit test with NaN and inf inputs |
| work_package | WP-5 |


## Domain M — Documentation alignment

### QB-208

**Catalogue §5 "Immutable and append-only records" presents working-tree-only guards as enforced, without deployment status**

| Field | Value |
|---|---|
| source_refs | raw:KM-17 — DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:75-86; SIGNALS_OUTCOMES_AND_ATTRIBUTION.md:53-58, 86, 95-96; git HEAD vs working tree |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | `git show HEAD:` grep counts: src/outcomes/pipeline.py SETTLED_STATUSES HEAD=0 / WT=2 (` M`); src/data_access/outcome_schema.py outcome_measurement_revisions HEAD=0 / WT=1; src/data_access/signal_repository.py SignalHistoryConflict HEAD=0 / WT=3; src/impact/pit_study.py is untracked (`??`); scripts/build_research_observations.py "Replace ONLY this stage" HEAD=0; scripts/cache_price_candles.py price_candle_vintages HEAD=0. The §5 table lists "Settled outcomes — Never overwritten", "Resolved PIT labels — Immutable", "Signals — ..." with "Enforced by" columns and no deployed/not-deployed marker. SIGNALS §1.3 states the S5 conflict rule as a fact, tagged REPORTED/TESTED, with no "local" note. [M01 verification: quote matched mechanically in docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md, docs/quanonic/SIGNALS_OUTCOMES_AND_ATTRIBUTION.md, scripts/build_research_observations.py] |
| failure_scenario | a reader concludes that the scheduled (committed) pipeline cannot overwrite settled outcomes; in fact the deployed code (HEAD) still writes outcome_measurements with plain INSERT OR REPLACE for every row, and the revisions table does not exist in the deployed schema. |
| root_cause_id | RC-14 |
| severity | S2 |
| depends_on | KM-10, B-COMMIT |
| downstream_effects | see depends_on |
| owner_gate | none for the doc |
| proposed_fix | add a "Deployed?" column to §5 (as SYSTEM_ARCHITECTURE §7 already does) and mark these rows "No (local, uncommitted)". |
| closure_criterion | every enforcement claim in §5 and SIGNALS §1.3 carries deployment status. |
| required_tests | doc lint: each row of the §5 table has a Deployed column value. |
| work_package | WP-5 |

### QB-209

**Contradiction #10 re-verified, plus concrete wrong claims in the root README**

| Field | Value |
|---|---|
| source_refs | raw:KM-23 — README.md:1-31, 96-109, 517-621; .github/workflows/ (listing); daily.yml:21-23; tests.yml:6-9; run_daily.py:74 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | README sections stop at "Faza 17" (:517); wrong today: (1) `daily.yml` "runs every day at 07:00 UTC" (:16-18) — actual crons 13:00, 16:30, 21:15 UTC; (2) `.github/workflows/weekly_backfill.yml` (:19) does not exist; (3) `data/marketlens.db` "updated and saved automatically ... in this very repository" (:26-28) — the DB is gitignored and published as a release asset; the local copy is a protected snapshot; (4) tests.yml runs "at every change" (:23-25) — only push/PR to main; (5) BUY/SELL/HOLD daily report "fără intervenție manuală" — the research pipeline/predictions are experimental; (6) no mention of phases 18-25, TD-35, the PIT path or protected data in the Romanian body (only the inserted pointer line :3). [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | a newcomer follows the README as the operating truth (see KM-24). |
| root_cause_id | RC-14 |
| severity | S2 |
| depends_on | KM-24 |
| downstream_effects | see depends_on |
| owner_gate | none (doc edit by owner instruction) |
| proposed_fix | replace the body with a short pointer to docs/quanonic and a corrected "how it runs" section. |
| closure_criterion | every workflow/file named in README exists and every schedule matches the crons. |
| required_tests | doc lint: backticked paths in README exist. |
| work_package | WP-5 |

### QB-210

**Root README "local run" section instructs unsafe steps**

| Field | Value |
|---|---|
| source_refs | raw:KM-24 — README.md:96-109; run_daily.py:74; run_weekly_backfill.py:35; CLAUDE.md (protected data; "Do not run the unrestricted test suite on a machine holding these files"); TESTING_AND_QUALITY_ASSURANCE.md:13 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | README tells the reader to run `python run_daily.py`, `python run_weekly_backfill.py` (both hard-code `data/marketlens.db` and have no argparse/--db option) and the full suite `PYTHONPATH=src python -m pytest tests/ -q` (the project uses unittest; TESTING doc says the full suite is NOT safe here, 144 tests touch protected databases). [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | on the owner's laptop (which holds the protected snapshot), following the README writes news/recommendations into the protected `data/marketlens.db` and runs tests that open protected databases. |
| root_cause_id | RC-02 |
| severity | S0 |
| depends_on | KM-13 |
| downstream_effects | see depends_on |
| owner_gate | none for a warning; content change by owner instruction |
| proposed_fix | remove the section or replace with the R1 runbook (copy DB, `--db`, no full suite). |
| closure_criterion | no doc instructs a command that touches a protected path or runs the unrestricted suite. |
| required_tests | doc lint: forbid `run_daily.py` / `unittest discover` / `pytest tests` in runbook sections without a protected-data warning. |
| work_package | WP-1 |

### QB-211

**docs/quanonic runbooks: no unsafe step found; one fail-open gap**

| Field | Value |
|---|---|
| source_refs | raw:KM-25 — docs/quanonic/OPERATIONS_AND_RUNBOOKS.md:1-115 (read in full); DEVELOPER_SETUP_AND_ENVIRONMENT.md:62, 84; README.md (quanonic):94-101 |
| status | RESOLVED-SINCE-REPORT |
| evidence_label | CONFIRMED (doc) |
| evidence | R1 requires a non-protected copy and `--db`; R4 marks publish/bootstrap REMOTE-WRITE workflows-only; R6 metadata only; R11 forbids the unrestricted suite, QUANT_PIT_PATH, real-order variables, dispatch. DEVELOPER_SETUP:84 labels the full suite "NOT safe". Gap: R1 says "Dry run first (default)" implying dry runs are harmless; KM-13 shows dry runs write schema and the default target is the protected DB. R3 lists `capture_status.py` / `capture_report.py`, which read the capture store (protected in this mission's boundary) — classed READ-ONLY, acceptable for the owner only. [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | see KM-13 (dry run without --db). |
| root_cause_id | — |
| severity | S3 |
| depends_on | KM-13 |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | add "a dry run still writes schema; never omit --db". |
| closure_criterion | R1 states the dry-run write behaviour until KM-13 is fixed. |
| required_tests | none. |
| work_package | — |

### QB-212

**Contradiction #14 (T6B/T7/run #19 artifacts not on this laptop; hard-coded source-profile paths)**

| Field | Value |
|---|---|
| source_refs | raw:KM-26 — DOCUMENTATION_MISSION_REPORT_2026_11_17.md:93; scripts/run_v4_baseline.py (DEFAULT_DB = r"C... absolute path, grep) |
| status | PROTECTED/INACCESSIBLE |
| evidence_label | REPORTED |
| evidence | artifacts are protected; their presence was not checked (not needed for K/M and forbidden to open). The absolute default path exists in code (value not reproduced: it contains a user-profile path). [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | scripts fail or, worse, write to an unexpected absolute path on another machine. |
| root_cause_id | — |
| severity | S3 |
| depends_on | none |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION (artifact transfer) |
| proposed_fix | require explicit paths. |
| closure_criterion | no absolute user-profile defaults in scripts/. |
| required_tests | static grep test for drive-letter defaults. |
| work_package | — |

### QB-213

**Catalogue additive-migration count ("10 such statements under src/data_access/") does not match code**

| Field | Value |
|---|---|
| source_refs | raw:KM-27 — DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md:29-31; src/data_access/autoresearch_schema.py:61; experiment_schema.py:65, 72; challenger_schema.py:70; outcome_schema.py:221; trading_loop_schema.py:74 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | 6 `ALTER TABLE ... ADD COLUMN` statement sites under src/data_access (some loop over several columns, e.g. outcome_schema.py:221 adds 12); 2 more outside (src/capture/schema.py:221, src/recommendation_log.py:117). No count of 10 is reproducible by sites; by executed columns it is larger. [M01 verification: quote matched mechanically in docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md, src/capture/schema.py, src/data_access/autoresearch_schema.py] |
| failure_scenario | minor; a verifier cannot reproduce the number. |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | none |
| downstream_effects | see depends_on |
| owner_gate | none |
| proposed_fix | list the sites. |
| closure_criterion | number reproducible by a stated grep. |
| required_tests | none. |
| work_package | WP-5 |

### QB-243

**Open-decision register is counted as 13 decisions; it contains 12 B-* sections plus an 'other open items' block**

| Field | Value |
|---|---|
| source_refs | DOCS sweep conflict #4; docs/quanonic mission report (17 Nov) |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (doc) |
| evidence | docs/quanonic/ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md:29-140 (12 '###' sections + 'Other open items'); docs/quanonic/DOCUMENTATION_MISSION_REPORT_2026_11_17.md (states 13). The 17 Nov validator split Part B on '### ' and counted the last block. |
| failure_scenario | a reader trusts the count and looks for a 13th decision; decision tracking is off by one |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | — |
| downstream_effects | 04 register uses the corrected count |
| owner_gate | none |
| proposed_fix | state '12 decisions plus other open items' (historical report itself is not edited; add a correction note in the docs suite) |
| closure_criterion | count in docs equals the number of B-* sections |
| required_tests | static doc check |
| work_package | WP-5 |

### QB-244

**Register entry of 2026-11-13 is titled opt-in, but walk-forward, price-basis-v1 and the signal fixes become the scheduled default on merge**

| Field | Value |
|---|---|
| source_refs | DOCS sweep conflict #2; register L5260, L5280 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (doc) |
| evidence | docs/TECHNICAL_DEBT_REGISTER.md:5260, 5280; scripts/train_models.py:570 (--validation default walk-forward) |
| failure_scenario | an owner approving the merge believes nothing changes by default; three behaviours change on merge |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | QB-215 |
| downstream_effects | B-COMMIT |
| owner_gate | none |
| proposed_fix | append a correcting register note (append-only) listing what becomes default on merge |
| closure_criterion | register note appended |
| required_tests | none |
| work_package | WP-5 |

### QB-245

**TD-29/TD-30/TD-31 were never updated by reference after the 12 and 13 Nov fixes**

| Field | Value |
|---|---|
| source_refs | DOCS sweep conflict #3; register L3942-4255 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (doc) |
| evidence | docs/TECHNICAL_DEBT_REGISTER.md:4092, 4118, 4199, 4255 (latest statements predate 12 Nov C2 and 13 Nov pit-study-v1) |
| failure_scenario | the register shows production paths OPEN for items partly fixed locally (and still open for the scheduled default), so readers cannot tell which half is fixed |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | — |
| downstream_effects | reconciliation appendix |
| owner_gate | none |
| proposed_fix | append by-reference updates: TD-29 → C2 (scheduled features) + QB-066 (legacy consumers); TD-30 → opt-in pit-study-v1; TD-31 → C2 for the scheduled stage |
| closure_criterion | register note appended |
| required_tests | none |
| work_package | WP-5 |

### QB-246

**TD-20 still lists a production switch to fingerprint as an owner option, which D3 now excludes**

| Field | Value |
|---|---|
| source_refs | DOCS sweep conflict #5; register L2370; D3 |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (doc) |
| evidence | docs/TECHNICAL_DEBT_REGISTER.md:2370; docs/QUANONIC_TD35_OWNER_DECISIONS_2026_11_10.md:26 |
| failure_scenario | an owner is offered an option that an approved decision already rules out |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | — |
| downstream_effects | 04 register |
| owner_gate | none |
| proposed_fix | append a note that D3 supersedes the fingerprint switch option |
| closure_criterion | register note appended |
| required_tests | none |
| work_package | WP-5 |

### QB-247

**Mission brief cites handover §5.14, which does not exist (master handover has sections 1–10); §8–§9 used instead**

| Field | Value |
|---|---|
| source_refs | DOCS sweep; QUANONIC_MASTER_HANDOVER.md (outside the repository) |
| status | ABSENT/NOT-IMPLEMENTED |
| evidence_label | CONFIRMED (doc) |
| evidence | QUANONIC_MASTER_HANDOVER.md sections 1–10 (grep for 5.14: none) — file outside the repository |
| failure_scenario | reconciliation against a non-existent section; M01 reconciles §8 and §9 instead |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | — |
| downstream_effects | reconciliation appendix |
| owner_gate | OWNER DECISION: confirm the intended handover version |
| proposed_fix | owner confirms which handover version holds §5.14 |
| closure_criterion | owner confirmation |
| required_tests | none |
| work_package | — |

### QB-252

**TD-28 historical recovery procedure exists and is unused/undocumented for operators**

| Field | Value |
|---|---|
| source_refs | TD-28 (register L1534) |
| status | PLAUSIBLE-DEFECT |
| evidence_label | REPORTED |
| evidence | scripts/recover_historical_corpus.py (register); not re-verified |
| failure_scenario | an operator facing data loss does not find the procedure |
| root_cause_id | RC-14 |
| severity | S3 |
| depends_on | — |
| downstream_effects | runbooks |
| owner_gate | none |
| proposed_fix | runbook entry with --db to a disposable copy |
| closure_criterion | runbook entry exists |
| required_tests | none |
| work_package | WP-5 |


## Domain N — Previously claimed fixes

### QB-214

**Publication retry can report a landed push as a lost CAS race (exit 4)**

| Field | Value |
|---|---|
| source_refs | raw:NT-03 — 2026-11-12 §C10 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | INFERENCE |
| evidence | src/pipeline/db_publication.py:402-424 [M01 verification: cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | Attempt 1's push lands but its response is lost (transport error, so the loop continues). Before attempt 2, another writer pushes a commit on top of ours. Attempt 2 re-pushes `commit`, which is now an ancestor of the remote head, and git rejects it as non-fast-forward. The rejection branch then runs: head != parent, so CasRejected (exit 4) is raised without checking `self.contains(commit)`. The publication happened, but the job fails and reports "not published", and no state file is written for the dashboard commit or the durability check. The lost-response path at 418-420 only consults `contains` when every attempt failed by transport. |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | pipeline.yml:370 dashboard commit skipped; next-run verify-durability. |
| downstream_effects | see depends_on |
| owner_gate | none (code change), but no commit or deploy without the owner. |
| proposed_fix | in the rejection branch, if `self.contains(commit)` return (accepted) before the head==parent / CAS classification. |
| closure_criterion | a local bare-repo test where attempt 1 lands with a lost response, a second writer builds on it, attempt 2 is rejected, and the result is "published". |
| required_tests | add to tests/scripts/test_publication_hardening.py::TestPushOutcomeFromTheRemote. |
| work_package | OG-3 |

### QB-215

**Every claimed fix is uncommitted; workflows depend on untracked files**

| Field | Value |
|---|---|
| source_refs | raw:NT-04; raw:AL-05; raw:KM-18 — both reports ("local and uncommitted"); CLAUDE.md "deployed" definition \| merged AL-05: TD-35 Stage 2 scope B doc; B-1..B-6 \| merged KM-18: `git ls-tree --name-only HEAD .github/workflows/` = 26; `ls .github/workflows` = 27; status `?? .github/workflows/bootstrap_db_publication.yml` |
| status | BLOCKED-BY-DECISION |
| evidence_label | CONFIRMED (code) |
| evidence | modified workflows daily.yml:74,158; archive_articles.yml:81,151; pipeline.yml:123,139,366 call `scripts/db_publication.py`, which (with `src/pipeline/`) is untracked (`??`) [M01 verification: quote matched mechanically in .github/workflows/archive_articles.yml, .github/workflows/daily.yml, .github/workflows/pipeline.yml] \| AL-05: git status: `?? scripts/db_publication.py`, `?? src/pipeline/`, `?? .github/workflows/bootstrap_db_publication.yml`; src/pipeline/db_publication.py:552-561 (resolve fails closed `ledger_missing`); daily.yml:66-74 \| KM-18: counts above; 24 committed workflows also carry uncommitted modifications. |
| failure_scenario | A partial commit or PR that includes the modified workflows (or scripts importing new untracked modules: compute_features -> candle_availability, train_models -> modeling/dataset, walk_forward, outcomes/pipeline -> measurement_v2, price_basis) without the untracked files breaks every scheduled workflow at import or at the download step. The opposite partial commit leaves the fixes undeployed. The GitHub main branch today runs none of C1-C10 or the PIT work. \| AL-05: (a) If the 24 modified workflows are committed without scripts/db_publication.py + src/pipeline/, every job fails at the download step (file not found). (b) If everything is committed before the operator runs bootstrap_db_publication.yml, every job fails closed with `ledger_missing` (exit 3). daily… \| KM-18: docs that say "27 workflows" describe a state GitHub does not have. |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | all items above; TD-35 B-1..B-3 prerequisites. |
| downstream_effects | see depends_on |
| owner_gate | B-COMMIT; B-TD35 |
| proposed_fix | (options) a dependency-closed commit set; or a pre-commit static import check that every imported `src.`/`scripts.` module is tracked. |
| closure_criterion | `git status` shows the dependency closure of each workflow tracked at one commit. |
| required_tests | static import-closure check (AST) over workflow-invoked scripts. |
| work_package | OG-3 |

### QB-216

**Protected-DB guards are "skip if absent", so the full suite reads protected DBs on any machine that holds them**

| Field | Value |
|---|---|
| source_refs | raw:NT-07 —  |
| status | CONFIRMED-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | tests/adaptive/test_corpus_recovery.py:32-33, 53-58 (`skipUnless(os.path.exists(SOURCE_DB))`, then `sqlite3.connect(f"file:{SOURCE_DB}?mode=ro")`); tests/adaptive/test_recovery_boundary.py:262-265 (`prepare_target(SOURCE_DB, SOURCE_DB)`, no guard); tests/adaptive/test_thesis_boundary.py:258-264 (opens data/marketlens.db and the capture DB when present, no skip decorator) [M01 verification: re-verified by the M01 main agent (cited lines read); cited files and line ranges exist (quote not matched mechanically)] |
| failure_scenario | The protected files are present on this laptop (metadata only: data/marketlens.db 195,997,696 B, mtime 2026-09-11T08:21:56Z; marketlens_corpus_v2.db 205,807,616 B, 2026-10-04T16:55:40Z; ledger 633 B, 2026-09-14T09:08:36Z). Here, `unittest discover -s tests -t .` opens both DBs read-only (144 tests) and the ledger (61 tests). test_recovery_boundary passes the real path to code that could open it writable before it raises. |
| root_cause_id | RC-02 |
| severity | S0 |
| depends_on | — |
| downstream_effects | see depends_on |
| owner_gate | OWNER DECISION |
| proposed_fix | (options) invert the guards to an explicit opt-in (env flag) instead of file existence. |
| closure_criterion | a full-suite static model shows 0 protected touches without the opt-in flag. |
| required_tests | the same static check as NT-06. |
| work_package | WP-1 |

### QB-217

**C1 archive durability (verified atomic hand-off, idempotent, chunked delete; archives pushed before publication)**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C1; raw:N_T C1; see QB-017 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/archive_old_articles.py:141-161, 174-228, 302-314; tests/scripts/test_archive_durability.py (12). Uncommitted, test file untracked. |
| failure_scenario | n/a (claimed fix present). Residual: none regressed. Not deployed. |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 (commit strategy) |
| downstream_effects | QB-017 |
| owner_gate | B-COMMIT for deployment |
| proposed_fix | none (keep); deploy with the commit strategy |
| closure_criterion | committed, scheduled, first GitHub run log shows archive push before publication |
| required_tests | existing source; run in an approved environment |
| work_package | — |

### QB-218

**C2 scheduled feature stage applies pit-availability-v1; event history excludes the event itself**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C2; raw:N_T C2; see QB-086 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/compute_features.py (candles_known_at, prior_events); tests/scripts/test_feature_point_in_time.py (9). Only the phase-8 candle features were cleaned: legacy phase-6 statistics still enter training (QB-075, QB-084). |
| failure_scenario | n/a for the fix itself; see QB-075 for the remaining look-ahead |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-084 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed and scheduled |
| required_tests | existing source |
| work_package | — |

### QB-219

**C3 outcome measurement per subject, horizon must elapse, PENDING when no candle, per-instrument clock**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C3; raw:N_T C3; see QB-136 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/outcomes/pipeline.py:599-611, 635, 646-647, 192-227; tests/outcomes (13 new tests named in the report) |
| failure_scenario | n/a |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-116 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed and scheduled |
| required_tests | existing source |
| work_package | — |

### QB-220

**C4 fusion fails closed on engine errors (exit 1, no canonical write)**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C4; raw:N_T C4; see QB-052 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/fuse_events.py:465-481; tests/scripts/test_pipeline_fail_closed.py:38-75 |
| failure_scenario | n/a (later stages still run on the previous canonical state: QB-001) |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-001 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed and scheduled |
| required_tests | existing source |
| work_package | — |

### QB-221

**C5 stage 6 deletes only its own feature rows; training only if stage 7 succeeded**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C5; raw:N_T C5 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/build_research_observations.py (FEATURE_SOURCE, scoped DELETE); .github/workflows/pipeline.yml:215; tests/scripts/test_build_research_observations.py. Labels did NOT get the same scoping (QB-192 / raw KM-09). |
| failure_scenario | n/a for features; labels: see the QB-192 |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-192 |
| owner_gate | B-COMMIT |
| proposed_fix | none for C5; extend to labels under WP-2 |
| closure_criterion | committed and scheduled |
| required_tests | existing source |
| work_package | — |

### QB-222

**C6 training-label purge exists but only on the --validation single path**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C6; raw:N_T C6, NT-02; see QB-088 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/train_models.py:238-291, 597-601, 635-650; tests/scripts/test_training_label_purge.py (7). Default walk-forward has its own purge (QB-087). |
| failure_scenario | n/a (superseded on the default path, not regressed); single-split residual in QB-088 |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-088 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | documented as single-split only |
| required_tests | existing source |
| work_package | — |

### QB-223

**C7 one active signal per strategy and instrument; late arrival stored superseded**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C7; raw:N_T C7; see QB-110 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/engine.py (_find_newer_active, one transaction); tests/signals (supersession order, 4) |
| failure_scenario | n/a; equal-cutoff residual in QB-110 |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-110 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed and scheduled |
| required_tests | existing source |
| work_package | — |

### QB-224

**C8 run_execution.py refuses an approved decision that approved no change**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C8; raw:N_T C8; see QB-156 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/run_execution.py:296; tests/scripts/test_run_execution_risk_verdict.py, test_run_ibkr_risk_verdict.py. Closes one hole only: approval still binds only the instrument (QB-156, S0). |
| failure_scenario | n/a for the claimed hole; see QB-156 |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-156 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing source |
| work_package | — |

### QB-225

**C9 EventRepository._hydrate orders child rows by key**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C9; raw:N_T C9; see QB-041 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/data_access/event_repository.py:301-329; tests/data_access/test_event_hydration_order.py (4) |
| failure_scenario | n/a |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | — |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing source |
| work_package | — |

### QB-226

**C10 publication push-outcome classification (contains, push_refused, lost response, durability run selection)**

| Field | Value |
|---|---|
| source_refs | 12 Nov §C10; raw:N_T C10; see QB-199, QB-214 |
| status | PLAUSIBLE-DEFECT |
| evidence_label | CONFIRMED (code) |
| evidence | src/pipeline/db_publication.py:369-424, 98, 701+; tests/scripts/test_publication_hardening.py (12). Edge case QB-214: a landed push whose response was lost and which another writer then built on is reported as exit 4. |
| failure_scenario | see QB-214 (narrow race, fails loud) |
| root_cause_id | RC-06 |
| severity | S2 |
| depends_on | QB-215 |
| downstream_effects | QB-214 |
| owner_gate | B-TD35 |
| proposed_fix | see QB-214 |
| closure_criterion | see QB-214 |
| required_tests | local bare repository with a second writer and a dropped response |
| work_package | OG-3 |

### QB-227

**Q1 pit-availability-v1 candle availability rule**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q1; see QB-064 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/marketdata/candle_availability.py:67, 97-157; tests/marketdata/test_candle_availability.py (24) |
| failure_scenario | n/a; legacy consumers bypass it (QB-066 / raw DE-24) |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-066 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing source |
| work_package | — |

### QB-228

**Q2 pit-session-v1 label definition reused unchanged; d20 never produced**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q2 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/session_labels.py:63; tests/impact/test_session_labels.py (20), tests/impact/test_pit_study.py |
| failure_scenario | n/a (opt-in via 6b/8b) |
| root_cause_id | — |
| severity | n/a |
| depends_on | B-PIT |
| downstream_effects | OG-1 |
| owner_gate | B-PIT; B-LABEL |
| proposed_fix | none |
| closure_criterion | owner decision recorded |
| required_tests | existing source |
| work_package | OG-1 |

### QB-229

**Q3 pit-study-v1 + build_pit_labels; resolved labels immutable; differences to pit_label_revisions**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q3; see QB-080, QB-081 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/impact/pit_study.py:87, 238-272, 334-405, 519-558; scripts/build_pit_labels.py:54; tests/impact/test_pit_study.py |
| failure_scenario | n/a; baselines rewritten without revision (QB-082) |
| root_cause_id | — |
| severity | n/a |
| depends_on | B-PIT |
| downstream_effects | OG-1 |
| owner_gate | B-PIT |
| proposed_fix | none |
| closure_criterion | owner decision recorded |
| required_tests | existing source |
| work_package | OG-1 |

### QB-230

**Q4 price-basis-v1 / price_candle_vintages (break kept aside, benchmark checked, read guard)**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q4; see QB-059 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/cache_price_candles.py:96-130, 301, 359-423; src/marketdata/price_basis.py; tests/marketdata. Gap: non-incremental fetch skips the check (QB-060). |
| failure_scenario | n/a for incremental fetches; see QB-060 |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-060 |
| owner_gate | B-COMMIT; B-REBASE for resolution |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing source |
| work_package | — |

### QB-231

**Q5 pit-features-v1 / all-numeric-v1 feature policies shared by training and scoring**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q5; see QB-085 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/dataset.py:57-58, 108-124, 183-186, 243-249; tests/scripts/test_train_walk_forward.py. pit-features-v1 only with PIT labels (8b); default = all-numeric-v1. |
| failure_scenario | n/a (opt-in) |
| root_cause_id | — |
| severity | n/a |
| depends_on | B-PIT |
| downstream_effects | QB-084 |
| owner_gate | B-PIT |
| proposed_fix | none |
| closure_criterion | owner decision recorded |
| required_tests | existing source |
| work_package | OG-1 |

### QB-232

**Q6 outcome method v2 + outcome_measurement_revisions; settled rows immutable**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q6; see QB-115, QB-117 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | src/outcomes/measurement_v2.py:240-284; src/outcomes/pipeline.py:492-561, 617-698; src/data_access/outcome_schema.py:230; tests/outcomes. Immutability guard compares 4 fields only (QB-118). |
| failure_scenario | n/a (opt-in); see QB-118 |
| root_cause_id | — |
| severity | n/a |
| depends_on | B-OUT |
| downstream_effects | OG-2 |
| owner_gate | B-OUT |
| proposed_fix | none |
| closure_criterion | owner decision recorded |
| required_tests | existing source |
| work_package | OG-2 |

### QB-233

**Q7 walk-forward-v1 is the scheduled default; no fold means unjudged**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q7; see QB-087 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/walk_forward.py:86, 283-293, 348-373, 468+, 665-675; scripts/train_models.py:452-555, 570, 597-601; tests/modeling/test_walk_forward.py. Default but trains on legacy labels (QB-084). |
| failure_scenario | n/a; evidence remains on look-ahead labels (QB-084) |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-084 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing source |
| work_package | — |

### QB-234

**Q8 eval-contract-v1 (separate metrics, seeded cluster bootstrap, Bonferroni, cost-aware diagnostic)**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q8; see QB-098 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/evaluation.py:52; tests/modeling/test_walk_forward.py (TestMetrics, TestHonestVerdicts, TestUsefulness, TestOnePopulation). Formulas not re-derived. |
| failure_scenario | n/a |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | — |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing source |
| work_package | — |

### QB-235

**Q9 M2–M5: one scoring population, regression baselines, predict skips in-sample rows**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q9; see QB-089, QB-090 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/modeling/engine.py; src/modeling/inference.py:233-293; scripts/predict.py. Single-split cluster_count residual (QB-089). |
| failure_scenario | n/a on walk-forward; see QB-089 |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-089 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing source |
| work_package | — |

### QB-236

**Q10 pit-baseline-v1 isolated research baseline (refuses without authorization and protected window)**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q10 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | scripts/run_pit_baseline.py:80, 361-370 (no default DB); tests/scripts/test_run_pit_baseline.py (16) |
| failure_scenario | n/a (manual only) |
| root_cause_id | — |
| severity | n/a |
| depends_on | B-BASELINE |
| downstream_effects | first honest baseline |
| owner_gate | B-BASELINE |
| proposed_fix | none |
| closure_criterion | owner authorizes a non-protected source |
| required_tests | existing source |
| work_package | — |

### QB-237

**Q11 signal changes S1–S6 (one prediction per spec, classifier direction, caveat kept, born-expired suppression, history conflict, one transaction)**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q11; see QB-102..QB-109 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | CONFIRMED (code) |
| evidence | src/signals/strategy.py:129, 145; src/signals/validator.py:91, 193-201, 228; src/data_access/signal_repository.py:44, 125-158; scripts/generate_signals.py:306; tests/signals |
| failure_scenario | n/a; F12 confidence ceiling vs floor not addressed (QB-106) |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | QB-106 |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing source |
| work_package | — |

### QB-238

**Q12 opt-in steps 6b/8b/11b gated on vars.QUANT_PIT_PATH == 'enabled'**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q12; see QB-008 |
| status | IMPLEMENTED-OPT-IN |
| evidence_label | CONFIRMED (code) |
| evidence | .github/workflows/pipeline.yml:199-203, 224-228, 270-274. A specific parsing test for these gates was not identified (NOT VERIFIED). Failures of these steps are not counted in the verdict (QB-002). |
| failure_scenario | n/a (never run on GitHub) |
| root_cause_id | — |
| severity | n/a |
| depends_on | B-PIT |
| downstream_effects | QB-002 |
| owner_gate | B-PIT |
| proposed_fix | none |
| closure_criterion | first GitHub run log after owner enables the variable |
| required_tests | workflow-parsing test asserting the three gates |
| work_package | OG-1 |

### QB-239

**Q13 NYSE holiday table cached per year**

| Field | Value |
|---|---|
| source_refs | 13 Nov report; raw:N_T Q13 |
| status | IMPLEMENTED-TESTED-STATIC |
| evidence_label | REPORTED |
| evidence | src/marketdata/calendar.py (diff +22/-3); not re-read; test not identified |
| failure_scenario | n/a |
| root_cause_id | — |
| severity | n/a |
| depends_on | QB-215 |
| downstream_effects | — |
| owner_gate | B-COMMIT |
| proposed_fix | none |
| closure_criterion | committed |
| required_tests | existing marketdata tests |
| work_package | — |


## Appendix R1 — Technical debt register reconciliation (TD-01 … TD-39)

Every registered TD id maps to a backlog id or to "closed — evidence: …". "Register" evidence is the register's own latest statement (CONFIRMED (doc)); M01 did not re-verify closed items unless a backlog id is given. Line numbers refer to `docs/TECHNICAL_DEBT_REGISTER.md`.

| TD | Register status (latest) | M01 mapping |
|---|---|---|
| TD-01 | FIXED (L14) | closed — evidence: QB-154 (loop path confirmed); residual CLI approval binding is QB-156 (S0) |
| TD-02 | MIGRATED (L46) | closed — evidence: register L46; legacy path still the production ingestion: QB-016 |
| TD-02b | PARTIALLY FIXED (L87) | QB-016 |
| TD-03 | RESOLVED Phase 18 (L108) | closed — evidence: register L108 (not re-verified) |
| TD-04 | ACCEPTED, re-scoped (L123, L437) | closed — accepted by the owner (register L123); see QB-151 |
| TD-05 | FIXED (L166) | closed — evidence: `.github/workflows/pipeline.yml` exists (VERIFIED); orchestration defects QB-001, QB-002 |
| TD-06 | HALF WITHDRAWN (L211) | closed — accepted remainder (register L211, L388) |
| TD-07 | REVIEWED, DOCUMENTED (L225, L435) | closed — documented (register L435) |
| TD-08 | DEPRECATED IN PLACE (L234) | QB-016 |
| TD-09 | OPEN (L243, L437) | QB-251 |
| TD-10 | ACCEPTED (L257) | closed — accepted (register L257) |
| TD-11 | FIXED (L293) | closed — evidence: register L293 |
| TD-12 | FIXED (L301) | closed — evidence: register L301 (commit f1c0868) |
| TD-13 | FIXED (L316) | closed — evidence: register L316; workflows use Python 3.12 (`tests.yml:19`, VERIFIED) |
| TD-14 | FIXED (L327) | closed — evidence: register L327 |
| TD-15 | FIXED (L272) | closed — evidence: register L272; archiver rewritten by C1 (QB-017) |
| TD-16 | FIXED (L355) | closed — evidence: QB-090 (unjudged semantics and quality gate, test source present) |
| TD-17 | correction entry (L382) | closed — correction only |
| TD-18 | OPEN (L400) | QB-040 |
| TD-19 | OPEN · HIGH (L449, L1126) | QB-007 |
| TD-20 | OPEN residual (L3625, L3904) | QB-049 (identity retention), OG-4 |
| TD-21 | OPEN · HIGH (L1495, L3617) | QB-199 (content-addressed assets, local only), QB-200 (retention), QB-004 (deployed `--clobber`) |
| TD-22 | OPEN (L3619) | QB-015, QB-188, QB-097 |
| TD-23 | OPEN · LOW (L568) | QB-248 |
| TD-24 | RESOLVED (L851) | closed — evidence: register L851 (GitHub side not verifiable without network) |
| TD-25 | OPEN · MEDIUM (L882) | QB-061 |
| TD-26 | closed for the artifact, open for production (L3627) | QB-099 |
| TD-27 | OPEN (L3622) | QB-188, QB-187 |
| TD-28 | OPEN · documentation (L1534) | QB-252 |
| TD-29 | production paths OPEN (L4092) | QB-066, QB-092; scheduled features fixed by C2 (QB-218); register not updated: QB-245 |
| TD-30 | OPEN for production (L4118) | QB-073, QB-071; opt-in fix QB-229; register not updated: QB-245 |
| TD-31 | OPEN (L4199, L4255) | scheduled stage fixed by C2 (QB-218); register not updated: QB-245 |
| TD-32 | OPEN (L4199, L4255) | QB-056 |
| TD-33 | OPEN · LOW (L4151) | QB-250 |
| TD-34 | OPEN · MEDIUM (L4226) | QB-249 |
| TD-35 | OPEN · HIGH (L4300, L4614) | QB-199, QB-204, QB-205, QB-206, QB-215, QB-214, QB-043, QB-028; OG-3, OG-4 |
| TD-36 | repaired for new extraction, OPEN for data (L4369) | QB-032 |
| TD-37 | proposal only (L4481, L4606) | QB-207 (not a registered id) |
| TD-38 | proposal only | QB-207 |
| TD-39 | proposal only | QB-207 |

## Appendix R2 — 12 Nov report §F unresolved defects (F1–F33)

Source: `docs/QUANONIC_FULL_PROJECT_TRANSFORMATION_2026_11_12.md` §F, split into one row per defect by the M01 document sweep.

| Row | Defect (short) | M01 mapping |
|---|---|---|
| F1 | legacy price_before = event-day close | QB-071 |
| F2 | baselines include the event day | QB-072 |
| F3 | dN covers N+1 sessions | QB-073 |
| F4 | baselines on all rows, model on answered rows | QB-089 (fixed on walk-forward by M2, residual on single split) |
| F5 | majority-class baseline for regression | closed — evidence: QB-235 (M3 regression baselines, test source present) |
| F6 | single 70/30 split; walk-forward unused | closed — evidence: QB-087 / QB-233 (walk-forward default, local) |
| F7 | split after first fetch mixes bases | QB-059 (incremental guard), QB-060 (non-incremental gap), QB-069 (re-basing decision) |
| F8 | canonical id change orphans/duplicates downstream | QB-049 |
| F9 | predictions averaged across historical models | closed — evidence: QB-100 (RESOLVED-SINCE-REPORT) |
| F10 | signal_id vs identity hash version fields | QB-105 |
| F11 | signals born stale | closed — evidence: QB-107 |
| F12 | confidence ceiling below downstream floor | QB-106 |
| F13 | --allow-small-sample removes caveat | closed — evidence: QB-108 |
| F14 | save and supersede separate commits | closed — evidence: QB-109 |
| F15 | forecast error against every horizon | QB-116 (v1 default), OG-2 |
| F16 | attribution reads contributions unordered | closed — evidence: QB-119 |
| F17 | --rescore overwrites in place | closed — evidence: QB-117; residual QB-118 |
| F18 | stored v1 rows may be mis-measured | QB-116, OG-2 (B-OUT) |
| F19 | fusion_contradictions duplicated each run | QB-044 |
| F20 | review cases reset | QB-045 |
| F21 | fusion_timeline restamps | QB-048 (D5) |
| F22 | resolved contradictions force contradicted | QB-046 |
| F23 | denial markers are substrings | QB-047 |
| F24 | duplicate links reset after archiving | QB-019 |
| F25 | cross-source coverage stored as duplicates | QB-020 |
| F26 | kill switch in-memory | QB-155 |
| F27 | approval not bound | QB-156 |
| F28 | fresh ledger per process | QB-171 |
| F29 | cancel final on acknowledgement | QB-158 |
| F30 | --dry-run still writes | QB-157 (venue order), QB-194 (pipeline scripts) |
| F31 | dashboard push failure swallowed | QB-003 |
| F32 | N+1 loops in populate/fuse/studies | QB-036, QB-057, QB-078 |
| F33 | stage 6 rebuilds every study | QB-078 |

## Appendix R3 — Handover open items (master handover §8 and §9; §5.14 does not exist)

The mission brief cites handover §5.14. The master handover has sections 1–10 and no §5.14 (QB-247). Its open-item tables §8 and §9 are reconciled instead. Outcome per row: confirmed / resolved / not reproducible.

| Row | Issue (short) | Outcome | M01 mapping |
|---|---|---|---|
| H8.1 | TD-35 B-1/B-2/B-3/B-6 open | confirmed | QB-205 |
| H8.2 | default label path legacy; d1 excludes regular-hours events | confirmed | QB-084; decision B-LABEL |
| H8.3 | stored v1 outcomes may be mis-measured | confirmed | QB-116 |
| H8.4 | split-break instruments stop advancing | confirmed | QB-069 |
| H8.5 | fusion contradictions/review cases/timeline | confirmed | QB-044, QB-045, QB-048 |
| H8.6 | canonical id change orphans/duplicates | confirmed | QB-049 |
| H8.7 | duplicate links reset; src/news unused | confirmed | QB-019, QB-016 |
| H8.8 | kill switch in memory; approval unbound; dry-run writes | confirmed (and widened: S0) | QB-155, QB-156, QB-157, QB-159 |
| H8.9 | portfolio/backtest/risk/IBKR/loop/paper/entities/extraction not audited | now audited statically | domains C and J: QB-030…QB-043, QB-137…QB-186 |
| H8.10 | 0 of 20 qualifying realtime sessions; capture task disabled | not reproducible here (runtime/host state) | QB-174; decisions B-MDATA, B-CAPTURE |
| H9.1 | enable QUANT_PIT_PATH; choose label | open decision | 04: B-PIT, B-LABEL |
| H9.2 | re-measure or accept v1; promote v2 | open decision | 04: B-OUT |
| H9.3 | re-base split-affected instruments | open decision | 04: B-REBASE |
| H9.4 | TD-35 B-1/B-2/B-3/B-6 | open decision | 04: B-TD35 |
| H9.5 | paper-account guard options a/b/c | open decision (execution-side guard decision-independent) | 04: B-GUARD; QB-159 |
| H9.6 | non-protected real-data baseline source | open decision | 04: B-BASELINE |
| H9.7 | realtime market-data plan; capture re-enablement | open decision | 04: B-MDATA, B-CAPTURE |
| H9.8 | commit strategy; backup-before-redact | open decision | 04: B-COMMIT, B-BRANCH |

## Appendix R4 — Register findings without a TD id (U1–U42)

Identified by the M01 document sweep. "Recorded" means the register itself classifies the item as not debt, permanent or historical.

| U | Finding (short) | M01 mapping |
|---|---|---|
| U1 | not debt (Phase 17) | closed — not debt (register L334-348) |
| U2 | not new debt: unwired subsystems | closed — recorded as not debt (register); unwired news path is QB-016 |
| U3 | historical stage 8 TypeError | closed — fixed by PR #2 (register L916-968) |
| U4 | cluster-count mislabelling | QB-089 |
| U5 | run #18 blanket sweep | closed — retention repair (register L983-991, REPORTED) |
| U6 | scope correction | closed — doc correction recorded |
| U7 | not new debt (missingness) | closed — recorded |
| U8 | fingerprint unknown-time bucket | QB-049 / OG-4 (fingerprint is opt-in under D3) |
| U9 | fusion_decisions outside cascade | QB-049 (made explicit in T4, REPORTED) |
| U10 | archive never a scan source (T5 opt-in) | QB-256 (bounds); T5 opt-in default off (REPORTED) |
| U11 | fusion_decisions INSERT OR REPLACE | QB-051 |
| U12 | manifests protect identity, not values | closed — permanent limitation (recorded) |
| U13 | persist() resets unnamed columns | QB-054 |
| U14 | environment notes | closed — environment, not a code defect |
| U15 | PRAGMA foreign_keys no-op inside a transaction | QB-187 |
| U16 | no_evidence_found narrower than irrecoverable | QB-049 |
| U17 | experiments.duplicate_comparisons: 18 | QB-253 |
| U18 | test runtime tripled | not reproducible (no test execution authorized) |
| U19 | T4 limitations 1–10 | QB-049, OG-4 |
| U20 | T5 --limit/--since bounds | QB-256 |
| U21 | archive duplicate incident | closed — evidence: C1 rewrite QB-017 / QB-217 |
| U22 | 159 reports in two recovered events | closed — permanent data property (recorded); PROTECTED/INACCESSIBLE artifact |
| U23 | snapshots not byte-identical | closed — permanent (recorded) |
| U24 | coverage gaps (studies without candles, peer features) | QB-061; market-data decision B-MDATA |
| U25 | archive resolved relative to --db | QB-254 |
| U26 | clustering by instrument only | not reproduced in M01 — limitation recorded (register L3503) |
| U27 | rsi_14 doc/code mismatch | QB-255 |
| U28 | T9 own-code defects | closed — fixed in T9 (REPORTED) |
| U29 | T9 path never run end to end | PROTECTED/INACCESSIBLE (T7/T9 artifacts); owner decision |
| U30 | re-runs overwrite detection_time/decided_at | QB-043, QB-048, QB-051 |
| U31 | failed upload drops outputs; ingested_at meaning | QB-004, QB-028 (Q3) |
| U32 | per-report commits; migration crash | QB-030 |
| U33 | Stage 2 review F1–F4 | QB-030, QB-043 |
| U34 | dashboard push `\|\| true` | QB-003 |
| U35 | Scope C unresolved items | closed — evidence: QB-053 (manifest v2, test source present) |
| U36 | manifest v2 fixed latent defect | closed — fixed locally (REPORTED) |
| U37 | manifest v2 limitations | QB-053 |
| U38 | Scope B retention K; runner behaviour | QB-200, QB-205 |
| U39 | B-4/B-5 | closed — evidence: QB-206 |
| U40 | L-1…L-7 low findings | L-1/L-3/L-4 closed by C9/C10 (QB-225, QB-226); L-2/L-5/L-7 open per register, not re-verified |
| U41 | 12 Nov unnumbered defects | Appendix R2 |
| U42 | 13 Nov supersessions | domain N rows QB-217…QB-239 |
