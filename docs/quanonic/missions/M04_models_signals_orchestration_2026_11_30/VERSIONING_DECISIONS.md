# M04 — Versioning decisions

Rule 6.0 of the brief: an **evaluation-strictness fix** applies by default to NEW runs under a new, recorded
evaluation-contract version; a **change of research meaning** becomes a new opt-in version beside the old one.
Nothing stored is rewritten in either case.

## 1. Classes used

| Class | Meaning in M04 |
|---|---|
| **Default, new contract** | Stricter accounting for NEW training/evaluation runs, recorded as `evaluation-contract-v2` on every new `trained_models` / `model_evaluations` row (NULL = `evaluation-contract-v1`). No research population or stored value changes. |
| **Default, new identity/provenance version** | New rows are written under a named version recorded on the row (`signal-identity-v2`, `pit-v1` model identity, `event-study-inputs-v1`, `signal-provenance-v1`); old rows keep their version and stay readable. |
| **Default (writer/reader rule)** | Fail-closed refusals, counted exclusions, true counts, batched reads with identical output, additive logs. |
| **Opt-in version** | A different research meaning, selectable explicitly, never the scheduled default. |
| **Unchanged by owner decision** | Kept as is (Section 8 of the brief). |

## 2. Registry

| Version / rule | Items | What changes | Storage beside the old | Selection | Default? |
|---|---|---|---|---|---|
| `evaluation-contract-v2` | QB-077, 083, 088, 089, 091, 093, 094, 101 | label-availability purge, PIT cutoff mismatch excluded, answered clusters, untrainable families refused, linear family, per-row random baseline, deployed-vs-fold columns noted | column `evaluation_contract_version` | always, new runs | **Default** (new runs) |
| label-version selection | QB-095 | selection/scoring/promotion pinned to one label definition | — | `predict.py --label-version` (default `v1`) | **Default** (`v1` = what was scored before) |
| model identity `pit-v1` | QB-096 | PIT specifications get their own `model_version` | new rows only | always | **Default** (legacy stays `v1`) |
| prediction status columns | QB-111 | status and policy at prediction time | additive columns | always | **Default** (additive) |
| `signal-identity-v2` | QB-105 | one tuple derives id and hash; validation config kept separately; a same-cutoff variant is recorded, never active (saved superseded) | columns `validation_config_version`, `identity_version`; v1 rows untouched | always, new signals | **Default** (v1 duplicates recognised: no population change from the version switch itself; a LATER owner bump of a configuration version records variants for already-signalled cutoffs, which outcome/attribution/memory then read) |
| status log | QB-112 | status-as-of from `signal_status_transitions` | new table | always | **Default** (additive; pre-M04 signals keep their stored status) |
| fail-closed selection | QB-113 | unknown horizon/specification excluded and counted | — | always | **Default** |
| outcome-version pinning | QB-121 | dashboard/analytics read one outcome version; subject kinds apart | — | always (readers) | **Default** (identity key change DEFERRED) |
| `memory-v3` | QB-122 | memory-v2 + "unexpected" judged on prior outcomes only | `trading_experiences_v2`, rows keyed `memory-v3` beside `memory-v2` | `build_memory.py --memory-version memory-v3` | **opt-in** (new version; memory-v2 unchanged) |
| code version | QB-126, 127 | dirty marker (digest of CODE paths only); cache keyed on it | `code_version` columns (existing) | always | **Default** |
| origin window | QB-129 | challenger refused on its origin's window | — | always | **Default** |
| `window-overlap-v1` | QB-130 | reuse counted by overlap | — | `window_use_count(method=)`; `exact-key-v1` selectable | **Default** (stricter) |
| missing bound | QB-131 | refused when protected windows exist | — | always | **Default** (D20 mirroring DEFERRED) |
| later-state fields | QB-132 | `model_status`, `quality` and unclassified fields refused | — | always | **Default** |
| rebuild in transaction | QB-190 | refuses instead of committing | — | always | **Default** |
| feature cache key | QB-249 | the three metadata-reading features are cache-keyed on their own context | — (definitions unchanged, `v1`) | always | **Default (misrecording fix)** — stage 7 corrects affected stored values in place on its next run, previous values in `research_feature_revisions`; **OWNER DECISION O-M04-9** (keep, or require a version beside v1) |
| RSI text | QB-255 | docstring/formula text only | — | — | computation unchanged (`v1`) |
| `event-study-inputs-v1` | QB-078 | incremental build skips identical-input studies (keyed on the study code's committed trees) | `event_study_inputs` | `build_event_studies.py --incremental` (passed by `pipeline.yml`) | opt-in flag, wired in the pipeline (identical values; tested) |
| `signal-provenance-v1` | P2 | append-only lineage | `signal_provenance` | always | **Default** (additive) |
| ledger identity | QB-203 | `workflow` string gains file, ref and commit | same field, same schema | always (CI) | **Default** (old entries valid) |
| `model-monitoring-v1`, `version-comparison-v1` | QB-097, P1 | read-only reports (D20 excluded in the SQL) | files only | explicit | report-only |
| price-cache counts | QB-240 | reported counts = rows inserted; stored `row_count` keeps "rows fetched" | — | always | **Default** (no stored meaning changed) |

## 3. Not changed (owner decisions and freezes)

Scheduled attribution `v1` (QB-120); Outcome `v2` not promoted; no M03 opt-in version promoted; `QUANT_PIT_PATH` not
enabled; no re-basing; `fusion_timeline` (D5); canonical identity, fingerprints and recipes (D3); D6 report versions
(OG-4); raw pruning unwired (O-M03-5); data-health report-only (O-M03-8); unique-index readiness only (O-M03-4);
O-M03-2 unchanged.
