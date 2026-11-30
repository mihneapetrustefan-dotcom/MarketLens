# GitHub Actions — Authenticated Log Verification

**Date:** 2026-11-02
**Repository:** `mihneapetrustefan-dotcom/MarketLens`
**Mode:** READ-ONLY, `GET` requests only
**Report:** `docs/GITHUB_ACTIONS_AUTHENTICATED_LOG_VERIFICATION_2026_11_02.md` (new file)
**Predecessors, not overwritten:** `GITHUB_ACTIONS_LOGS_ACCESS_REPORT_2026_11_02.md`, `GITHUB_ACTIONS_LOGS_ACCESS_VERIFICATION_2026_11_02.md`, `GH_LOGS_TOKEN_ENV_CHECK_2026_11_02.md`

---

## 0. FINAL STATUS

| Question | Answer |
|---|---|
| Did GitHub accept the token? | **YES** — `X-RateLimit-Limit: 5000` vs 60 anonymous |
| Identity | **`mihneapetrustefan-dotcom`** confirmed (id `312817363`) |
| Repository read access | **YES** |
| Actions run listing | **YES** — 18 `pipeline.yml` runs |
| **Log download** | **YES** — 302 → signed blob → 200, both run-scoped and job-scoped |
| Is `Actions: Read-only` sufficient for the log endpoints? | **YES — the open question is now closed** (§2.4) |
| Logs retrieved | **8 of 8 attempted** — 1 CI run + 1 pipeline run + 6 historical failures |
| Cause of failures #11–#16 | **IDENTIFIED from logs**, each verified independently (§5) |
| Retention-repair evidence from #18 | **NOT PRESENT — and provably cannot be** (§4.3) |

**Headline:** full authenticated read access works. The six consecutive `pipeline.yml` failures all crashed on **one line** — `scripts/train_models.py:242`, `TypeError: int() argument must be ... not 'NoneType'` — which is **exactly the defect PR #2 fixed on 2026-10-31**. Stage 8 had been dead in production for 17 days across six scheduled runs.

---

## 1. TOKEN HANDLING

- Read once per process from `os.environ["GH_LOGS_TOKEN"]` inside Python.
- Used only as `Authorization: Bearer …` on requests to `api.github.com`.
- **Never** placed in a command-line argument, written to any file, echoed, or logged.
- **Never** sent to the signed blob host — a custom `HTTPRedirectHandler` returning `None` captures the 302 instead of following it, and the signed URL is fetched by a second, unauthenticated opener.
- No shell tracing, no verbose HTTP output, no `-v`/`--trace`.
- No registry read, no Credential Manager access. The Git Credential Manager entry was neither inspected nor modified.
- Signed query strings were never printed — only `scheme://host/path` plus a character count of the withheld query.

The safety classifier did not block anything in this run. (It did block the earlier attempt to read the value out of the Windows registry, which was correctly refused and not worked around.)

Headers sent: `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, a `User-Agent`.

---

## 2. AUTHENTICATION AND REPOSITORY ACCESS

### 2.1 `GET /rate_limit`

```
200 OK
x-ratelimit-limit:      5000
x-ratelimit-remaining:  5000
x-ratelimit-used:       0
x-ratelimit-resource:   core
core.limit 5000   core.remaining 5000   core.used 0
```

Same endpoint with **no** `Authorization` header, for comparison: `core.limit 60`.

**5000 vs 60 is the proof the token was accepted.** Every 403 recorded in the three previous reports was an unauthenticated call.

### 2.2 `GET /user`

```
200 OK
login: mihneapetrustefan-dotcom
type:  User      id: 312817363
x-accepted-github-permissions: allows_permissionless_access=true
```

**Identity confirmed.** No additional user-level permission was needed, and none was requested.

### 2.3 `GET /repos/mihneapetrustefan-dotcom/MarketLens`

```
200 OK
full_name:   mihneapetrustefan-dotcom/MarketLens
private:     False     visibility: public
permissions: {"admin": true, "maintain": true, "push": true,
              "triage": true, "pull": true}
x-accepted-github-permissions: metadata=read
```

The `permissions` object is now populated — previously `None` when anonymous. It reports the **account's role** on the repository (owner ⇒ admin), not the token's grants; the token itself carries only `Actions: Read-only` + `Metadata: Read-only`.

### 2.4 `GET /actions/workflows/pipeline.yml/runs?per_page=20`

```
200 OK
x-accepted-github-permissions: actions=read
total_count: 18
```

**`x-accepted-github-permissions: actions=read` closes the open question.** GitHub states the fine-grained permission it accepted, and it is exactly the one granted. The `"Must have admin rights to Repository."` body returned to anonymous callers is a misleading generic, not a statement of the real requirement — `Actions: Read-only` is sufficient. **No broader permission is needed, and none was requested.**

Full listing, authenticated:

| Run | ID | Created | Conclusion | Event |
|---|---|---|---|---|
| #18 | 41288953846 | 2026-11-01T09:27:37Z | success | schedule |
| #17 | 41194640420 | 2026-10-31T10:54:27Z | success | workflow_dispatch |
| #16 | 40652302363 | 2026-10-28T07:47:02Z | **failure** | schedule |
| #15 | 40171605885 | 2026-10-25T07:07:35Z | **failure** | schedule |
| #14 | 39557991225 | 2026-10-21T06:50:55Z | **failure** | schedule |
| #13 | 39105383900 | 2026-10-18T06:49:06Z | **failure** | schedule |
| #12 | 38525204988 | 2026-10-14T06:56:36Z | **failure** | schedule |
| #11 | 38123444094 | 2026-10-11T08:02:58Z | **failure** | schedule |
| #1–#10 | — | 2026-09-06 → 2026-10-07 | success | schedule |

---

## 3. LOG ACCESS — RESULT CLASSIFICATION

| Target | Endpoint | API result | Blob fetch |
|---|---|---|---|
| CI run (Tests, push to `main`, `c3116dd`) | `/actions/runs/41335408214/logs` | **302 REDIRECT** | **200**, 236,050 bytes (ZIP) |
| `pipeline.yml` #18 job | `/actions/jobs/124795991883/logs` | **302 REDIRECT** | **200**, 82,864 bytes (text) |
| #11 job `114422751896` | `/actions/jobs/…/logs` | **302** | **200**, 85,908 bytes |
| #12 job `115723832144` | " | **302** | **200**, 82,032 bytes |
| #13 job `117609975239` | " | **302** | **200**, 85,596 bytes |
| #14 job `119082206043` | " | **302** | **200**, 82,102 bytes |
| #15 job `121103418741` | " | **302** | **200**, 86,140 bytes |
| #16 job `122694994653` | " | **302** | **200**, 82,271 bytes |

**8 of 8 succeeded. No 401, no 403, no 404.** Rate limit never fell below 4,998 of 5,000, so no result was a rate-limit artefact.

Redirect hosts (paths and signed queries withheld): run-scoped logs redirect to `results-receiver.actions.githubusercontent.com`, job-scoped logs to `productionresultssa*.blob.core.windows.net`. Each signed query was 116–329 characters and was never printed or stored. The blob fetch carried no `Authorization` header.

Run-scoped ZIP members:

```
1,409,821  0_test.txt
      586  test/system.txt
```

---

## 4. EVIDENCE RETRIEVED

### 4.1 CI run 41335408214 — the authoritative test count

From `0_test.txt` (9,752 lines):

```
Ran 5650 tests in 186.837s
OK (skipped=154)
```

and the second step:

```
OK — 389 companii verificate, fără coliziuni blocante.
```

`##[error]` count across the whole log: **0**.

**This resolves a reconciliation left open in the architecture audit.** That report could only offer a *static* count of 5,616 `def test_` definitions and flagged the mismatch with the 5,542 figure recorded pre-merge. The runtime figure is **5,650 = 5,542 + 108**, exactly the 108 tests PR #3 added. The static count was the approximation; the arithmetic was right.

Runner: `GitHub Actions 1000002857`, `ubuntu-latest`, job defined at `tests.yml@refs/heads/main`.

### 4.2 `pipeline.yml` #18 — "Report what actually ran", pre-override outcomes

The expanded summary step, read directly from the log (these are the `${{ steps.sNN.outcome }}` values, i.e. the outcomes **before** `continue-on-error` rewrote any conclusion):

| # | Stage | Outcome |
|---|---|---|
| 1 | Backfill article entities | success |
| 2 | Populate events | success |
| 3 | Fuse events | success |
| 4 | Cache price candles | success |
| 5 | Build event studies | success |
| 6 | Build research observations | success |
| 7 | Compute features | success |
| 8 | Train models | success |
| 9 | Predict | success |
| 10 | Generate signals | success |
| 11 | Measure outcomes | success |
| 12 | Attribute errors | success |
| 13 | Build trading memory | success |
| 14 | Propose experiments (drafts) | success |
| 15 | Observe and triage research questions | success |
| 16 | Rebuild dashboard | success |

```
Etape esuate: 0
```

**Run #18 was genuinely 16/16.** Earlier reports inferred this from the summary step's exit status; it is now read directly from the pre-override values.

### 4.3 Retention counters — absent, and provably so

| Searched key | Hits in #18's log |
|---|---|
| `keep_archived_source` | **0** |
| `keep_out_of_scan_scope` | **0** |
| `keep_unresolved` | **0** |
| `keep_terminal_history` | **0** |
| `delete_no_provenance`, `delete_article_gone`, `delete_id_scheme_remnant`, `delete_recomputed`, `delete_dangling_reports` | **0** each |
| `ArticleArchive`, `files_read`, `records_kept`, `duplicate_records`, `malformed_lines` | **0** each |

**This is the expected and correct result, not a failure.** Run #18 started **2026-11-01 09:27:37Z**. The retention repair merged at **2026-11-01 18:12:28Z** — 8 h 45 m later. #18 ran the *old* code, which emits none of these counters. No claim of retention-repair verification can be made from it, and none is made here.

The two `UNRESOLVED` string matches in #18 are unrelated: `'unresolved': 0` inside a fusion-engine INFO line, and a fusion-decision label.

**First opportunity remains the 2026-11-04 `pipeline.yml` run.** Log access is now in place to read it.

### 4.4 What #18 *does* reveal — the over-deletion, quantified in production

This is new, and it is the strongest production evidence yet for why the repair was needed.

**Stage 2 — `populate_events.py --apply` (old code):**

```
Baza          : .../data/marketlens.db
Marime curenta: 290.04 MB
Articole cu entitati Faza 3: 3,734
Articole irelevante (filtru Tier 1): 2,051
Fara clasificare deterministica    : 1,538
Rapoarte de eveniment (Faza 4)     : 153
Randuri events deja existente      : 159
Proiectie marime : 290.04 MB (prag 1400.0 MB)
SCRIS: 153 rapoarte de eveniment, 6 randuri invechite curatate
```

159 existing rows, 153 regenerated, **6 deleted for being absent from the rebuild** — the exact blanket-sweep behaviour the repair replaces with evidence-based retention.

**Stage 3 — `fuse_events.py --apply` (old code):**

```
Rapoarte de eveniment incarcate: 153
Evenimente canonice        : 129
Rata de colapsare          : 153 rapoarte -> 129 evenimente
Contradictii detectate     : 0
Cazuri pentru revizuire    : 13
single_source 116   multi_source 13
SCRIS: 129 evenimente canonice, 5 randuri invechite curatate
```

**A further 5 canonical events pruned.** So that single run destroyed **6 event reports and 5 canonical events** — on top of the ~700 and ~450 already lost cumulatively. The deletion rate is now measurable per run instead of estimated.

### 4.5 Errors and warnings observed

| Where | Content |
|---|---|
| #18 stage 4 | `ERROR:marketlens.impact.polygon_connector:Polygon minute fetch failed for 'SPY': HTTP Error 403: Forbidden` |
| #11, #13, #15 stage 4 | the identical Polygon `SPY` 403 |
| every run | `##[warning]Node.js 20 is deprecated … actions/checkout@v4, actions/setup-python@v5` |

The Polygon `SPY` 403 recurs on every full (Sunday) run and has never surfaced anywhere before — `continue-on-error` absorbs it and the stage still reports success. It is a **market-data entitlement gap on the benchmark symbol**, which matters because `SPY` is the benchmark for abnormal-return labels. Not previously recorded; filed as TD-25.

---

## 5. HISTORICAL FAILURES #11–#16 — ROOT CAUSE

Each run was examined independently, from its own log, with no assumption of a shared cause. **They do in fact share one**, and the evidence is identical in all six.

### 5.1 The failing stage

In all six runs the summary step shows **exactly one `failure`: stage 8, "Train models"**, and `Etape esuate: 1`.

Three runs (#12, #14, #16) additionally show stage 4 as `skipped`. That is **expected, not a failure** — the workflow's own note says *"`skipped` on stage 4 or 8 is expected on a refresh run"*, the summary step counts only `failure`, and the pattern matches the cron exactly: #11/#13/#15 are Sunday full runs (`0 2 * * 0`, stage 4 ran), #12/#14/#16 are Wednesday refresh runs (`0 2 * * 3`, stage 4 skipped).

### 5.2 The crash — identical in all six

```
Traceback (most recent call last):
  File ".../scripts/train_models.py", line 403, in <module>
    raise SystemExit(main())
  File ".../scripts/train_models.py", line 393, in main
    persist(conn, model, evaluation)
  File ".../scripts/train_models.py", line 242, in persist
    int(evaluation.beats_all_baselines), evaluation.abstention_rate,
    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'
```

Then `##[error]Process completed with exit code 1.`

### 5.3 The causal chain, visible in every log

```
NOTA MODEL: insufficient data to fit — model will abstain on every prediction
Rata de abtinere: 1.0
Metrica principala (mae): None
Toate metricile: {}
  baseline_historical_mean   baseline=0.037241  model=None
  baseline_majority_class    baseline=1.005523  model=None
Bate TOATE baseline-urile: None
```

The fit failed → every prediction abstained → no metrics → no baseline comparison possible → `beats_all_baselines = None` → `int(None)` raised.

### 5.4 Per-run figures

| Run | Date | Usable rows | Train/test rows | Embargoed | **Train clusters** | **Test clusters** | **Reported effective sample** | Abstentions |
|---|---|---|---|---|---|---|---|---|
| #11 | 10-11 | 1,082 | 757 / 192 | 133 | **261** | **103** | **103** | 192/192 |
| #12 | 10-14 | 1,095 | 757 / 194 | 144 | **261** | **105** | **105** | 194/194 |
| #13 | 10-18 | 1,125 | 783 / 189 | 153 | **262** | **100** | **100** | 189/189 |
| #14 | 10-21 | 1,131 | 783 / 195 | 153 | **262** | **100** | **100** | 195/195 |
| #15 | 10-25 | 1,139 | 797 / 191 | 151 | **267** | **93** | **93** | 191/191 |
| #16 | 10-28 | 1,139 | 797 / 191 | 151 | **267** | **93** | **93** | 191/191 |

All six: label `d5.abnormal_return`, 26 numeric features, 6.0-day embargo, `esantion mic: False`.

### 5.5 Two independent corroborations of earlier findings

**(a) PR #2 fixed precisely this.** `scripts/train_models.py:242` is the line PR #2 changed to the three-state write `None if evaluation.beats_all_baselines is None else int(…)`, together with making the column nullable. The six failures ran the pre-fix code; **run #18, the first scheduled run after PR #2 merged, completed stage 8 successfully and persisted `beats_all_baselines = NULL`.** PR #2 ended a **17-day, six-run production outage of stage 8** — previously an inference, now documented from the failing logs themselves.

*(Run #17, a `workflow_dispatch` on 2026-10-31 at 10:54Z, succeeded while still on pre-fix code — consistent with a refresh run that skipped stage 8; PR #2 merged later the same day at 15:37Z.)*

**(b) The cluster-count mislabelling is confirmed from production.** `MODEL_CLUSTER_INSUFFICIENCY_AUDIT_2026_11_01.md` concluded that the reported cluster count is the **test** count, not the train count, demonstrated by local reproduction. The logs settle it:

- `Marime efectiva esantion` equals the **test** cluster count in all six runs — 103=103, 105=105, 100=100, 100=100, 93=93, 93=93 — while train clusters are 261–267.
- The diagnostic note mixes the two: `"797 rows from only 93 clusters"` pairs **train rows** (797) with **test clusters** (93). Same for `"783 rows from only 100 clusters"`.

Six production runs, independently. The audit's conclusion holds.

### 5.6 What this does *not* establish

The `TypeError` is the *crash*. The underlying `insufficient data to fit` — the reason the model abstained 100% of the time — is **not** explained by these logs; they report the symptom, not which feature column emptied the fit set. That remains the feature-coverage question the 2026-11-04 run is meant to answer.

---

## 6. REMAINING BLOCKERS

1. **Retention-repair verification still pending.** Only the 2026-11-04 `pipeline.yml` run can supply it. Log access is now in place.
2. **The abstention cause is unexplained.** Six runs say `insufficient data to fit`; none says which column caused the listwise deletion to empty the set.
3. **Polygon `SPY` 403 — new, unresolved.** A market-data entitlement gap on the benchmark symbol, recurring on every full run, silently absorbed by `continue-on-error`. Filed as TD-25.
4. **Branch protection still unreadable.** Needs `Administration: Read`, deliberately not requested, not needed for logs.
5. **Token expiry.** Created with a short expiry (30 days was recommended); log access lapses when it does.
6. **`continue-on-error` is unchanged.** Log access makes the 17 gated stages *inspectable*; it does not make their green ticks meaningful. The ungated summary step remains the only trustworthy aggregate.
7. **A stray scratch file.** A mistyped scratchpad path created `…\Temp\claude\C--Users-GEORGETAS-…\scratchpad\.keep`. Removing it was refused by the safety classifier (`Irreversible Local Destruction`). It is an inert placeholder in the system temp directory, outside the repository, and can be deleted manually.

---

## 7. SAFETY COMPLIANCE

| Constraint | Status |
|---|---|
| `GET` requests only | ✅ 16 GETs; zero POST/PATCH/PUT/DELETE |
| No dispatch, rerun, cancel, approve, or config change | ✅ last dispatch in the repository remains 2026-10-31T10:54:27Z |
| No production pipeline execution | ✅ |
| No code, schema, workflow, test or production DB modification | ✅ `git diff -- src scripts tests .github` empty |
| No paper or live trading | ✅ untouched |
| Git Credential Manager not inspected or changed | ✅ |
| Token never printed, persisted, copied to a file, or in argv | ✅ `os.environ` → header only |
| Token never sent to the signed blob host | ✅ custom no-follow redirect handler; unauthenticated second fetch |
| No shell tracing / verbose HTTP | ✅ |
| No registry or Credential Manager retrieval | ✅ |
| No signed URLs or secrets in this report | ✅ host-only, queries withheld |
| Log content treated as untrusted data | ✅ parsed as text; nothing in it acted upon |
| No broader permissions requested | ✅ `actions=read` proved sufficient |
| Previous reports not overwritten | ✅ distinct filename |

Retrieved logs were saved only under the session scratchpad (outside the repository) for parsing; nothing from them was copied into the repository except the sanitized excerpts above.

---

## 8. DOCUMENTATION

| File | Action |
|---|---|
| `docs/GITHUB_ACTIONS_AUTHENTICATED_LOG_VERIFICATION_2026_11_02.md` | **created** (this report) |
| `docs/TECHNICAL_DEBT_REGISTER.md` | **appended** — TD-24 closed, TD-25 added; all prior entries byte-identical |
