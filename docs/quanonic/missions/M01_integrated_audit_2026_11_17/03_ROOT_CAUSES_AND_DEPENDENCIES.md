# 03 — Root causes and dependencies

> Mission M01, static read-only audit. Every impact statement below is **reasoned from code logic only**. No database
> (protected or otherwise) was opened, so no row count or coverage figure is given; where a magnitude matters, the
> item says what would have to be measured, on which non-protected source, to know it.
> Ids: backlog [`01_MASTER_BACKLOG.md`](01_MASTER_BACKLOG.md); decisions [`04_OWNER_DECISION_REGISTER.md`](04_OWNER_DECISION_REGISTER.md);
> packages [`06_REMEDIATION_BLUEPRINT.md`](06_REMEDIATION_BLUEPRINT.md).

## 1. Root-cause clusters

Seventeen causes account for every open defect in the backlog. Each cause is stated once, and the affected items are
linked to it. Severity counts include `CONFIRMED-DEFECT`, `PLAUSIBLE-DEFECT` and `BLOCKED-BY-DECISION` rows.

| RC | Root cause | Mechanism (one sentence) | Items |
|---|---|---|---|
| **RC-01** | **History-destroying writers** | A re-run or recompute writes with `INSERT OR REPLACE`, delete-then-insert or an unconditional reset, so the earlier state (first-seen times, resolutions, versions, other stages' rows) is lost or duplicated instead of appended | QB-024 QB-025 QB-030 QB-042 QB-043 QB-044 QB-045 QB-046 QB-048 QB-051 QB-054 QB-076 QB-079 QB-082 QB-114 QB-118 QB-120 QB-123 QB-191 QB-192 QB-193 QB-195 QB-196 QB-197 QB-241 |
| **RC-02** | **Fail-open data-access defaults** | The safe behaviour depends on the caller remembering something: scripts default `--db` to the protected database, `--dry-run` still writes, tests touch protected files whenever they exist, and CI reads the git-tracked ledger | **QB-013 (S0)**, **QB-157 (S0)**, QB-168, **QB-194 (S0)**, **QB-202 (S0)**, **QB-210 (S0)**, **QB-216 (S0)**, QB-254 |
| **RC-03** | **Execution authority is per-process and self-declared** | Gates live in the process (in-memory kill switch, fresh ledger), approvals are not bound to the order they authorise, and "paper" is a label rather than a fact checked with the broker | **QB-155 (S0)**, **QB-156 (S0)**, **QB-159 (S0)**, QB-138 QB-140 QB-141 QB-144 QB-147 QB-158 QB-160 QB-161 QB-162 QB-164 QB-165 QB-167 QB-169 QB-170 QB-171 QB-172 QB-175 |
| **RC-04** | **The legacy look-ahead research path is still the scheduled default** | PIT contracts exist beside the legacy path (correctly, as new versions), but every scheduled consumer still reads the legacy labels, legacy baselines and v1 outcomes | QB-028 QB-032 QB-035 QB-056 QB-066 QB-071 QB-072 QB-073 QB-074 QB-075 QB-077 QB-084 QB-088 QB-092 QB-115 QB-116 |
| **RC-05** | **Orchestration does not propagate failure** | Stages are `continue-on-error`, only stage 8 checks its input, opt-in steps are left out of the verdict, the dashboard push is `|| true`, and nothing alerts | QB-001 QB-002 QB-003 QB-015 QB-018 QB-026 |
| **RC-06** | **Deployed state ≠ local state, and authorization was not recorded** | All fixes since 10 Nov are uncommitted; committed workflows still `--clobber`; Stage 1/2 were implemented without a recorded approval; the safe publication path depends on untracked files | QB-004 QB-007 QB-198 QB-200 QB-201 QB-203 QB-204 QB-205 QB-207 QB-214 QB-215 QB-226 |
| **RC-07** | **Unstable identity and dedup semantics** | Identity is derived from mutable sets, row order or weak keys (report_set ids kept active, primary participant by row order, empty URLs, provider vs publisher), so the same thing gets two ids or two things share one | QB-016 QB-019 QB-020 QB-021 QB-022 QB-023 QB-027 QB-033 QB-037 QB-049 QB-050 QB-055 |
| **RC-08** | **Raw substring text heuristics** | Event types, denials, retractions and entity context are matched by `in` on lowered text, so "issues" contains "sues" and "market correction:" is a retraction | QB-034 QB-038 QB-039 QB-040 QB-047 |
| **RC-09** | **Version dimension missing from downstream identities** | Signals, models, attribution and memory identities omit the label/outcome/strategy version, so versions are pooled or overwrite each other | QB-095 QB-096 QB-105 QB-111 QB-112 QB-113 QB-121 QB-126 QB-127 |
| **RC-10** | **Price-input completeness and basis provenance** | Failed fetches count as coverage, partial-day bars are final, minute bars have no basis check and non-incremental fetches skip the vintage check | QB-060 QB-061 QB-062 QB-063 QB-067 QB-068 QB-069 QB-070 QB-250 |
| **RC-11** | **Sign, unit and threshold inconsistencies along signal → order** | Short signals are sized as positive weights, risk is measured pre-trade, confidence ceilings sit below floors, and intake falls back to target quantity | **QB-137 (S0)**, QB-103 QB-106 QB-142 QB-143 QB-145 QB-146 QB-150 |
| **RC-12** | **Integrity checks exist but are not enforced or scheduled** | FK enforcement is off in every production connection, the orphan audit and calibration/drift monitors have no scheduled caller, and counters overstate | QB-058 QB-097 QB-187 QB-188 QB-189 QB-240 QB-248 |
| **RC-13** | **Evaluation-design and research-guard gaps** | Sample accounting, cache keys, window reuse and leakage guards fail open, so evaluation can be contaminated without anything flagging it | QB-083 QB-089 QB-091 QB-093 QB-094 QB-101 QB-122 QB-129 QB-130 QB-131 QB-132 QB-249 QB-253 |
| **RC-14** | **Documentation drift** | Documents state counts, defaults or guards that the code or the deployed state does not have | QB-005 QB-006 QB-208 QB-209 QB-213 QB-243 QB-244 QB-245 QB-246 QB-247 QB-251 QB-252 QB-255 |
| **RC-15** | **Workflow and source hygiene** | Dispatch inputs reach `eval`, actions are unpinned, timeouts and permission blocks are missing, account identifiers sit in tracked source, and production code imports tests | QB-009 QB-010 QB-011 QB-014 QB-163 QB-166 QB-180 |
| **RC-16** | **Broker/capture session and data-quality semantics** | Delayed data is reported fresh, clock skew is one-sided, pacing is per process, and no session records its account | QB-029 QB-173 QB-174 QB-176 QB-177 QB-179 |
| **RC-17** | **Full rebuilds and N+1 data access** | Stages rebuild everything and query per row, so cost grows with history | QB-036 QB-057 QB-078 QB-256 |

The six S0 causes in RC-02 and RC-03, plus QB-137 in RC-11, share one property: **safety depends on an operator
remembering a flag or an environment fact**. The design principle for their fix is the same everywhere: fail closed
by default, and make the dangerous path need an explicit, verifiable argument.

## 2. Data lineage (scheduled path) and where the causes act

```mermaid
flowchart LR
  subgraph Ingest["daily.yml (13:00/16:30/21:15 UTC)"]
    RD["run_daily.py → articles (legacy)"] --> MIG["migrate_news_to_canonical → news_articles"]
    MIG --> ARC["archive_old_articles → data/archives/*.jsonl.gz"]
  end
  subgraph Pipe["pipeline.yml (Sun/Wed 02:00 UTC)"]
    S1["1 article_entities"] --> S2["2 populate_events → events (INSERT OR REPLACE)"]
    S2 --> S3["3 fuse_events → canonical_events, fusion_*"]
    S4["4 cache_price_candles → price_candle_cache (+ vintages)"]
    S3 --> S5["5 build_event_studies (legacy anchor)"]
    S4 --> S5
    S5 --> S6["6 research_observations + research_labels (delete/rewrite)"]
    S6 -. opt-in .-> S6b["6b pit labels (pit-study-v1)"]
    S6 --> S7["7 compute_features (pit-availability-v1)"]
    S4 --> S7
    S7 --> S8["8 train (walk-forward, legacy labels v1)"]
    S6b -. opt-in .-> S8b["8b train on pit labels"]
    S8 --> S9["9 predict (--experimental)"] --> S10["10 signals"]
    S10 --> S11["11 outcomes v1"]
    S11 -. opt-in .-> S11b["11b outcomes v2"]
    S11 --> S12["12 attribution"] --> S13["13 memory"] --> S14["14 experiments (drafts)"] --> S15["15 research triage"]
    S11 --> S16["16 dashboard"]
  end
  S16 --> PUB["publish DB (local: CAS; HEAD: --clobber)"]
  S10 -. manual CLIs .-> EXE["run_execution / run_ibkr / trading loop → broker adapter"]
  RC01(["RC-01"]) -.-> S2 & S3 & S6 & S12 & S13
  RC04(["RC-04"]) -.-> S5 & S6 & S8 & S11
  RC05(["RC-05"]) -.-> S9 & S10 & PUB
  RC10(["RC-10"]) -.-> S4
  RC02(["RC-02 / RC-03 (S0)"]) -.-> EXE
  RC07(["RC-07 / RC-08"]) -.-> S1 & S2 & S3
```

## 3. Dependencies between items

Only real code-level dependencies are listed: B depends on A when B's fix is wrong or untestable before A's.

| Dependent item(s) | Depends on | Reason |
|---|---|---|
| every implementation package's closure | B-TEST (owner) | closure criteria require tests to run somewhere safe |
| QB-202 fix (CI ledger) | D-NEW-CI-LEDGER (owner) | the fixture strategy decides the change |
| QB-156 approval binding | QB-155 durable gates | binding is checked in the same pre-submission gate |
| QB-157 dry-run, QB-194 | one shared "read-only connection" helper (new, WP-1) | both need a connection factory that refuses writes |
| QB-216 test guards | QB-194 helper (paths refused by default) | tests then cannot reach protected paths by default |
| QB-159 paper-account verification | QB-173 (gateway data/session semantics) for capture only | execution-side check is independent |
| QB-137 intake fallback | QB-142 sign convention | both change the target→order arithmetic |
| QB-121, QB-123 (attribution/memory versioning) | QB-118 (immutability guard) | version-aware identities must be stable first |
| QB-122 memory PIT leak | QB-121 | the cohort bands must be per version and as-of |
| OG-2 (outcome v2 promotion) | WP-4 (QB-121, QB-123) | promoting v2 before consumers are version-aware pools versions |
| OG-1 (PIT adoption) | WP-5 QB-002 (opt-in failures counted) | otherwise a failed 8b is invisible |
| OG-1 | QB-192 (labels of other sources not deleted) | the legacy stage would delete PIT/anchor labels written beside it |
| QB-049 identity retirement | D-NEW-IDENTITY-PRUNE, D3 | changes which ids are active |
| QB-043 changed-content versions | D6, Q1 (TD-35 Stage 3) | needs the frozen recipe |
| QB-048 timeline key collision | D5 | the table is frozen |
| QB-060…QB-063 price inputs | none (decision-free) | QB-069 resolution depends on B-REBASE |
| OG-3 publication adoption | QB-215 commit plan (B-COMMIT), B-1/B-2/B-3/B-6 | a partial commit halts every workflow |

## 4. Dependencies between work packages

```mermaid
flowchart TD
  BT["B-TEST decision (verification environment)"] -.-> WP1 & WP2 & WP3 & WP4 & WP5
  WP1["WP-1 Safety perimeter (S0)"] --> WP2["WP-2 Append-only & idempotent writers"]
  WP1 --> WP3["WP-3 Data, identity & price-input correctness"]
  WP2 --> WP4["WP-4 Model, signal & outcome correctness"]
  WP3 --> WP4
  WP1 --> WP5["WP-5 Orchestration, integrity & docs"]
  WP4 --> OG2["OG-2 Outcome v2 promotion (B-OUT)"]
  WP5 --> OG1["OG-1 PIT adoption (B-PIT, B-LABEL)"]
  WP2 --> OG1
  WP5 --> OG3["OG-3 Commit & TD-35 Stage 2 adoption (B-COMMIT, B-TD35, D-TD35-AUTH)"]
  WP1 --> OG3
  OG3 --> OG4["OG-4 TD-35 Stage 3–4 report & canonical versioning (D3/D5/D6, Q1–Q3)"]
  WP3 --> OG6["OG-6 Re-basing (B-REBASE)"]
  WP1 --> OG5["OG-5 Broker, capture & market data (B-GUARD, B-MDATA, B-CAPTURE)"]
  WP4 --> OG7["OG-7 Policy decisions (thresholds, cash, workflow dedup, licensing)"]
```

WP-1 comes first because it removes every S0, and because its shared helpers (read-only connections, protected-path
refusal) are what makes the hermetic tests of the later packages safe to write. WP-2 and WP-3 can run in either order
after WP-1. WP-4 needs both. WP-5 can run in parallel with WP-2/WP-3, but its "opt-in failures are counted" change
must land before OG-1.

## 5. Downstream consumers affected by the three pending transitions

### 5.1 PIT adoption (OG-1: B-PIT, B-LABEL)

What changes when stage 8 trains on `pit-session-v1` labels with `pit-features-v1`, reasoned from code:

| Consumer | Today (legacy) | After adoption | Coverage / population impact (logic only) |
|---|---|---|---|
| Stage 8 training (`scripts/train_models.py`) | `research_labels` (v1) + `all-numeric-v1` | pit labels + `pit-features-v1` (8b) | **Smaller population:** regular-hours and close-margin events are excluded by definition, pending labels are not resolved, and legacy phase-6 statistics and fused final-state features are dropped. Venues without a verified close rule already have no candle features (C2). The size of each exclusion must be measured on a non-protected source (B-BASELINE). |
| Stage 9 prediction (`predict.py --experimental`) | newest model by label name (QB-095) | must pick by label version | legacy and PIT models share one `qualified_id` (QB-096); without WP-4 the newest model of *either* version is scored |
| Stage 10 signals | predictions of whichever model was picked | same | signals inherit the model's label version, which they do not record (QB-105) |
| `evaluate_signals` (QB-114) | scores against legacy labels | must score against the label version of the model | otherwise PIT models are judged on legacy labels |
| Dashboards | v1 metrics | must state the label version | AC-3.7, AC-8.2 |
| Legacy stages 5–6 | keep running | keep running as the legacy version | QB-192: stage 6 deletes every label of an observation; it must be limited to its own label source **before** adoption, or it deletes labels written beside it |

### 5.2 Outcome method `v2` promotion (OG-2: B-OUT)

| Consumer | Version-aware today? | Effect of promoting v2 without WP-4 |
|---|---|---|
| `outcome_aggregates` (cohort bands) | keyed by `method_version` | safe, if readers pass the version |
| Attribution (`src/attribution`) | **no**: identity omits the outcome method version (QB-121) | v1 and v2 diagnoses of the same subject collide; the dashboard pools them |
| Memory (`src/memory`) | **no** (QB-123); "unexpected" uses whole-history bands (QB-122) | rows rewritten across versions; as-of retrieval leaks later outcomes |
| Challengers / experiments | evaluate on stored outcomes | mixed versions inside one comparison unless filtered |
| Dashboard | pools versions and subject kinds (QB-121) | misleading aggregate |

Training population: unaffected (outcomes are not training labels). Evaluation-of-signals population: v2 settles
**fewer** subjects early (exactly N sessions, published-close reference), so more rows stay `PENDING` for longer; the
attribution stage currently freezes `PENDING` as `UNKNOWN` forever (QB-120), which would permanently mis-file those rows.
Fix QB-120 before promotion.

### 5.3 Re-basing split-affected instruments (OG-6: B-REBASE)

`price_candle_cache` (+ `price_candle_vintages`) is read by: legacy event studies (stage 5), PIT studies (6b),
feature computation (stage 7), outcome measurement (stages 11/11b), the backtest engine, portfolio valuation and the
paper session. A re-base changes historical prices, so:
- every label, feature and outcome computed from the affected instrument's bars changes value;
- under the project rules this must be a **new price vintage** beside the old one, and every dependent label or outcome
  must be recomputed as a **new version or a revision row**, never in place (AC-2.5);
- until it is resolved, the instrument's series stops advancing (QB-069), so new events on it get no labels or features:
  the training population shrinks by those instruments' events. Mixed bases from the non-incremental path (QB-060) can
  meanwhile create fabricated returns, which WP-3 must stop first.
