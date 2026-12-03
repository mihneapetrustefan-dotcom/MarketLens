# 02 — Current state matrix

> Mission M01, static read-only audit (2026-11-17/18). Nothing was run.
>
> Column meanings:
> - **Implemented:** code exists in the working tree.
> - **Committed:** the code is at HEAD `f224abc`. Nothing that is uncommitted is deployed.
> - **Scheduled:** a committed or working-tree workflow calls it by default.
> - **Opt-in:** reachable only through a flag or `vars.QUANT_PIT_PATH`.
> - **Test source:** matching tests exist in `tests/`. They were **not run** here.
> - **Documented:** described in `docs/quanonic/`.
> - **Owner-gated:** the decision ids from [`04`](04_OWNER_DECISION_REGISTER.md).
> - **Unverified:** what static reading cannot establish.
>
> Values: ✔ yes · ✘ no · ◐ partly · WT = working tree only (uncommitted).

## Subsystems

| Subsystem | Implemented | Committed | Scheduled | Opt-in | Test source | Documented | Owner-gated | Open defects (S0/S1) | Unverified |
|---|---|---|---|---|---|---|---|---|---|
| Legacy news ingestion (`run_daily.py` → `articles`) | ✔ | ✔ | ✔ daily.yml | — | ◐ | ✔ | — | QB-019, QB-020 | provider behaviour |
| Canonical news (`src/news/*`) | ✔ | ✔ | ✘ never runs in production (QB-016) | — | ✔ | ✔ | D-NEW-NEWS-PATH | — | — |
| Canonical sync (`migrate_news_to_canonical.py`) | ✔ | ◐ WT changes | ✔ daily | — | ✔ | ✔ | Q3 | QB-019, QB-028 (S1) | — |
| Article archive (C1) | ✔ | WT | ✔ (WT workflows) | — | ✔ untracked | ✔ | B-COMMIT | QB-042 | first GitHub run |
| Entity linking / resolution | ✔ | ✔ | ✔ stage 1 | — | ◐ | ◐ | — | QB-037 (S1) | real link accuracy |
| Event extraction | ✔ | ◐ WT | ✔ stage 2 | — | ✔ | ✔ | — | QB-033, QB-034 (S1) | — |
| Events repository | ✔ | ◐ WT | ✔ | — | ✔ | ✔ | D6/Q1 (changed content) | QB-030, QB-043 | — |
| D8 first-seen preservation | ✔ | WT | ✔ (WT) | — | ✔ | ✔ | B-COMMIT | — | — |
| Fusion engine | ✔ | ✔ | ✔ stage 3 | — | ✔ | ✔ | D5, Q2 | QB-046, QB-047 (S1) | — |
| Fusion fail-closed (C4) + Scope C gate | ✔ | WT | ✔ (WT) | — | ✔ | ✔ | B-COMMIT | — | first GitHub run |
| Canonical identity (TD-20 T2–T5) | ✔ | ◐ | ✔ report_set | fingerprint opt-in | ✔ | ✔ | D3, D-NEW-IDENTITY-PRUNE | QB-049 (S1) | effect on real data |
| Price cache (`cache_price_candles.py`) | ✔ | ◐ WT | ✔ stage 4 | — | ✔ | ✔ | B-REBASE | QB-060, QB-061 (S1) | provider partial bars |
| Legacy event studies / labels (stages 5–6) | ✔ | ✔ | ✔ | — | ✔ | ✔ | B-PIT | QB-071…QB-075 (S1) | — |
| PIT study / labels (6b) | ✔ | WT | ✘ | ✔ 6b | ✔ | ✔ | B-PIT, B-LABEL | QB-083 (S1) | never run on GitHub |
| Feature computation (stage 7) | ✔ | WT (C2) | ✔ | — | ✔ | ✔ | — | QB-249 (S1) | — |
| Training (stage 8) | ✔ | WT (walk-forward) | ✔ legacy labels | 8b PIT | ✔ | ✔ | B-PIT | QB-084, QB-088, QB-089 (S1) | real-data performance |
| Model types | ◐ (decision-stump untrainable, QB-091) | ✔ | ✔ | — | ◐ | ✔ | — | — | — |
| Calibration / drift monitoring | ✔ | ✔ | ✘ no caller (QB-097) | — | ✔ | ✔ | — | — | — |
| Promotion | ✔ human-only | ✔ | manual | — | ✔ | ✔ | — | — | — |
| Prediction (stage 9) | ✔ | WT | ✔ `--experimental` | — | ✔ | ✔ | — | QB-095, QB-096 | — |
| Signals (stage 10) | ✔ | WT (S1–S6) | ✔ | — | ✔ | ✔ | D-NEW-THRESHOLDS | QB-106 | — |
| Outcomes v1 (stage 11) | ✔ | WT (C3) | ✔ | — | ✔ | ✔ | B-OUT | QB-116 (S1) | stored-row error rate |
| Outcomes v2 (11b) | ✔ | WT | ✘ | ✔ 11b | ✔ | ✔ | B-OUT | QB-118 | never run on GitHub |
| Attribution (stage 12) | ✔ | ✔ | ✔ | — | ✔ | ✔ | — | QB-120, QB-121 (S1) | — |
| Memory (stage 13) | ✔ | ✔ | ✔ | — | ✔ | ✔ | — | QB-122 (S1) | — |
| Experiments / research triage (14–15) | ✔ drafts only | ✔ | ✔ | — | ✔ | ✔ | — | QB-253 | — |
| Challengers | ✔ human gate | ✔ | manual | — | ✔ | ✔ | — | QB-129 (S1) | — |
| Adaptive layer | ✔ shadow only | ✔ | — | — | ✔ | ✔ | — | — | — |
| Dashboard (stage 16) | ✔ | ✔ | ✔ | — | ◐ | ✔ | — | QB-003, QB-248 | GitHub Pages state |
| Portfolio sizing / risk | ✔ | ✔ | manual / dispatch | — | ✔ | ◐ docstrings | D-NEW-CASH-POLICY | QB-142 (S1) | — |
| Backtest | ✔ | ✔ | dispatch | same-bar close opt-in | ✔ | ◐ | — | — | survivorship on real data |
| Paper session (simulated) | ✔ | ✔ | dispatch, mock | — | ✔ | ◐ | — | QB-146 | — |
| Trading loop | ✔ | ✔ | dispatch, mock transport | — | ✔ | ◐ | B-GUARD | **QB-137 (S0)** | live gateway behaviour |
| Execution CLIs (`run_execution.py`, `run_ibkr.py`) | ✔ | ◐ (C8 WT) | manual | — | ✔ | ◐ | — | **QB-155, QB-156, QB-157 (S0)** | — |
| IBKR adapter | ✔ | ✔ | manual | — | ✔ | ◐ | B-GUARD | **QB-159 (S0)** | real IBKR responses |
| Real-money refusal (`ExecutionSafety`) | ✔ | ✔ | always | — | ✔ | ✔ | — | label-level only, see QB-159 | — |
| Market-data capture | ✔ | ✔ | ✘ task disabled | — | ✔ | ✔ | B-GUARD, B-MDATA, B-CAPTURE | QB-173, QB-174 | runtime, billing |
| Publication (TD-35 Scope B, CAS) | ✔ | ✘ untracked | WT workflows only | — | ✔ | ✔ | B-TD35, B-COMMIT, D-TD35-AUTH | QB-214 | runner behaviour (B-2) |
| Publication at HEAD (`--clobber`) | ✔ | ✔ | ✔ **deployed** | — | — | ✔ | B-TD35 | QB-004 | — |
| CI tests (`tests.yml`) | ✔ | ✔ | push/PR | — | — | ✔ | D-NEW-CI-LEDGER | **QB-202 (S0)** | — |
| `verify_phases.yml` | ✔ | ✔ (WT changes) | manual | — | — | ✔ | D-NEW-VERIFY-PHASES | **QB-013 (S0)** | — |
| Integrity audits (orphans, FKs) | ✔ | ✔ | ✘ unscheduled | — | ✔ | ✔ | — | QB-187, QB-188 | real orphan counts |

## Methodology contracts

| Contract | Implemented | Default or opt-in | Test source | Wired where | Owner-gated | Notes |
|---|---|---|---|---|---|---|
| `pit-availability-v1` | ✔ | default in stage 7; opt-in elsewhere | ✔ (24) | compute_features, pit_study, outcomes v2 | — | legacy stages 5–6 bypass it (QB-066) |
| `pit-session-v1` | ✔ | opt-in | ✔ | 6b, 8b | B-PIT, B-LABEL | d20 never produced |
| `pit-study-v1` + `pit_label_revisions` | ✔ | opt-in | ✔ | 6b | B-PIT | baselines rewritten without revision (QB-082) |
| `price-basis-v1` / vintages | ✔ | default for incremental fetches | ✔ | stage 4 | B-REBASE | non-incremental gap (QB-060) |
| `pit-features-v1` | ✔ | opt-in (with PIT labels) | ✔ | 8b | B-PIT | default is `all-numeric-v1` |
| outcome `v1` | ✔ | **default** | ✔ | stage 11 | B-OUT | known errors QB-116 |
| outcome `v2` + revisions | ✔ | opt-in | ✔ | 11b | B-OUT | guard compares 4 fields (QB-118) |
| `walk-forward-v1` | ✔ | **default** (WT) | ✔ | stage 8 | — | on legacy labels until B-PIT |
| `eval-contract-v1` | ✔ | default via walk-forward | ✔ | stage 8 | — | formulas not re-derived |
| `pit-baseline-v1` | ✔ | manual only | ✔ (16) | none | B-BASELINE | refuses without authorization |
| `report-content-v1` (D8) | ✔ | default (WT) | ✔ | stage 2 | Q1 ratification | changed content still overwrites (QB-043) |
| `db-publication-ledger-v1` | ✔ | WT workflows | ✔ | every DB workflow (WT) | B-TD35 | not deployed |

## Deployment summary

**Deployed** means committed and running on GitHub. Only the HEAD `f224abc` state can be deployed. Every fix and contract
dated 10–17 Nov is **implemented in the working tree, uncommitted, not deployed** (QB-215). The committed workflows
still publish with `--clobber` (QB-004). Nothing in this matrix was verified at runtime on this laptop.
