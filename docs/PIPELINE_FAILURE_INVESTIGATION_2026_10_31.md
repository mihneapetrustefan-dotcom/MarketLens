# Investigation — Six Consecutive Scheduled `pipeline.yml` Failures

**Repository** MarketLens · `mihneapetrustefan-dotcom/MarketLens`
**Runs investigated** #11 – #16 (all `schedule`, all `failure`), against the
green runs #8, #9, #10 and the green manual run #17
**Date** 2026-10-31
**Mode** Strictly read-only. No workflow was run or dispatched, no pipeline
script was executed, no provider was contacted, no production database was
opened, no release asset was downloaded or modified, no source or workflow
file was edited, nothing was committed or pushed, no software was installed,
and no authentication flow was started. No credential value was read,
printed, copied or inspected. This report is the only file written.

**Method** Run and step data came from the unauthenticated GitHub REST API;
the **check-run annotations** endpoint was found to be readable
unauthenticated and supplied the decisive evidence; the run and job pages
were read anonymously in the in-app browser; and the repository's own
history was used to bracket the failure window. Statements are **VERIFIED**
when a command in section 9 produced them, **INFERRED** when they follow
necessarily from verified facts plus the workflow's own logic, and
**ASSUMPTION** otherwise. No root cause is asserted beyond what the
evidence supports.

---

## 1. Objective and scope

Find which pipeline stage actually failed in the six consecutive scheduled
runs, what the error was, and whether the six share one cause.

**Starting state — VERIFIED.** Repository root
`C:/Users/GeorgetaS/Documents/marketlens/claude code`, remote
`https://github.com/mihneapetrustefan-dotcom/MarketLens.git`, branch
`ibkr-paper-validation-fixes` at `3eb8436`. Working tree: four untracked
files, all of them reports written earlier today, and no modified or staged
file.

**Access available — VERIFIED, and this bounds the whole investigation.**

| Access route | Result |
|---|---|
| `gh` CLI | **not installed** (`Get-Command gh` → nothing) |
| `GH_TOKEN` / `GITHUB_TOKEN` env | **not set** |
| `gh` config directory | **absent** |
| `~/.git-credentials`, `~/.netrc` | **absent** |
| `credential.helper` | `manager` — Windows Credential Manager. Reading it would mean inspecting a credential value, which this task forbids, so it was **not** used |

**There is therefore no configured authenticated GitHub access on this
machine that could be used within the restrictions.** Everything below was
obtained anonymously.

---

## 2. Runs and dates investigated

| Run | Date (UTC) | Run id | Job id | Head SHA | Cadence | Conclusion |
|---|---|---|---|---|---|---|
| #8 | 2026-09-30 | 36685676903 | 109790857860 | `bca46aa` | — | success |
| #9 | 2026-10-04 | 37186268185 | 111388717365 | `31b28f4` | — | success |
| #10 | 2026-10-07 | 37590806005 | 112691568288 | `412c0b4` | Wednesday | **success (last green schedule)** |
| **#11** | **2026-10-11** | 38123444094 | 114422751896 | `0e5670e` | Sunday | **failure** |
| **#12** | **2026-10-14** | 38525204988 | 115723832144 | `65cbeea` | Wednesday | **failure** |
| **#13** | **2026-10-18** | 39105383900 | 117609975239 | `19e93e0` | Sunday | **failure** |
| **#14** | **2026-10-21** | 39557991225 | 119082206043 | `6dbd8c6` | Wednesday | **failure** |
| **#15** | **2026-10-25** | 40171605885 | 121103418741 | `07a9d83` | Sunday | **failure** |
| **#16** | **2026-10-28** | 40652302363 | 122694994653 | `1547c6a` | Wednesday | **failure** |
| #17 | 2026-10-31 | 41194640420 | 124518241595 | `23e1f1f` | manual dispatch | success |

Run #16: https://github.com/mihneapetrustefan-dotcom/MarketLens/actions/runs/40652302363

---

## 3. Available evidence for each run

### 3.1 Step conclusions — identical shape in all six — VERIFIED

In every one of the six runs the **only** step whose conclusion is
`failure` is step 25, **"Report what actually ran"**. The only other
non-success steps are expected:

| Run | Non-success steps |
|---|---|
| #11 | step 25 `failure`; `Post Set up Python` skipped |
| #12 | step 10 `4/16 Cache price candles` **skipped (Wednesday, expected)**; step 25 `failure`; `Post Set up Python` skipped |
| #13 | step 25 `failure`; `Post Set up Python` skipped |
| #14 | step 10 skipped (Wednesday); step 25 `failure`; `Post Set up Python` skipped |
| #15 | step 25 `failure`; `Post Set up Python` skipped |
| #16 | step 10 skipped (Wednesday); step 25 `failure`; `Post Set up Python` skipped |

Stage 4 ran on the Sunday runs (#11 538 s, #13 976 s, #15 301 s) and was
skipped on the Wednesday runs (#12, #14, #16) — the `prices` gate working
as designed.

### 3.2 Check-run annotations — the decisive evidence — VERIFIED

The previous audit stopped at the REST log endpoints. The **annotations**
endpoint, `GET /repos/{owner}/{repo}/check-runs/{job_id}/annotations`, is
readable **unauthenticated** (HTTP 200). All six failed runs return an
identical set of four annotations:

| Level | Message |
|---|---|
| `warning` | Node.js 20 is deprecated … `actions/checkout@v4`, `actions/setup-python@v5` forced onto Node.js 24 |
| **`failure`** | **`Process completed with exit code 1.`** |
| **`failure`** | **`Process completed with exit code 1.`** |
| `notice` | `ubuntu-latest` will migrate to Ubuntu 26 beginning 2026-10-19 |

And the four green runs return **zero** failure annotations:

| Run | Total annotations | Failure annotations |
|---|---|---|
| #8 success | 2 | **0** |
| #9 success | 2 | **0** |
| #10 success | 2 | **0** |
| #17 success | 2 | **0** |
| #11 – #16 failure | 4 each | **2 each** |

### 3.3 What two failure annotations mean — INFERRED

Each `Process completed with exit code 1.` annotation is one `run:` step
whose process exited non-zero. One of the two is step 25. The other cannot
be any step whose conclusion is `failure`, because step 25 is the only such
step; it cannot be a skipped step, because skipped steps never run; and it
cannot be `Upload updated database` or `Commit the rebuilt dashboard`,
which both report `success`.

**It must therefore be one of the sixteen stages, whose
`continue-on-error: true` rewrites a failed step's reported conclusion to
`success`.** This is exactly consistent with step 25's own logic: it sums
the pre-override `steps.sNN.outcome` values and `exit 1`s when any equals
`failure`. Two annotations, one failing summary step, and zero failure
annotations on every green run all agree on one reading:

> **In each of the six runs, exactly one pipeline stage exited non-zero,
> and step 25 correctly reported it. The failing stage is invisible in both
> the API and the web UI.**

### 3.4 Annotation line numbers carry no location information — VERIFIED by calibration

The failure annotations report `path: ".github"` with `start_line` 59 and
51. These are **not** workflow-file line numbers: at run #16's commit
`1547c6a`, line 51 of `pipeline.yml` is blank and line 59 is a
`description:` string inside `workflow_dispatch.inputs`, neither of which
is a step.

Calibration against a failure whose location is already known settles it:
the `Tests` run #369 (`41019766430`, SHA `0746464`) failed at step 5 "Run
full test suite", and its single failure annotation reports
`start_line 8229` — in a workflow file of about 30 lines. The field
appears to be an offset within the step's own log, not a position in the
workflow. **It cannot be used to identify the failing step.**

### 3.5 Web UI adds nothing — VERIFIED

The run page and the job page are both readable anonymously. The job page
labels each step: every stage reads **"This step passed"**, stage 4 reads
"This step was skipped", and only **"Report what actually ran"** reads
**"This step failed"**. The UI reflects the same post-`continue-on-error`
conclusion as the API, so it does not expose the hidden stage either. Step
log bodies render as `Error: This step has been truncated due to its large
size.` placeholders, with the actual log fetched from an endpoint that
returns 404 to an anonymous session.

### 3.6 Step durations rule out a crash-on-start — VERIFIED

Per-step durations across the green and red runs:

| Step | #10 ✅ | #11 ❌ | #13 ❌ | #15 ❌ | #12 ❌ | #14 ❌ | #16 ❌ | #17 ✅ |
|---|---|---|---|---|---|---|---|---|
| Download database | 6 s | 12 s | 7 s | 6 s | 7 s | 8 s | 9 s | 4 s |
| Install dependencies | 13 s | 11 s | 8 s | 8 s | 12 s | 11 s | 12 s | 10 s |
| 1/16 Backfill entities | 1 s | 2 s | 2 s | 2 s | 2 s | 0 s | 1 s | 1 s |
| 2/16 Populate events | 3 s | 2 s | 4 s | 0 s | 5 s | 1 s | 1 s | 1 s |
| 3/16 Fuse events | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s |
| 4/16 Cache price candles | skip | 538 s | 976 s | 301 s | skip | skip | skip | skip |
| 5/16 Build event studies | 26 s | 19 s | 10 s | 5 s | 14 s | 10 s | 8 s | 4 s |
| 6/16 Research observations | 1 s | 1 s | 0 s | 1 s | 1 s | 1 s | 1 s | 1 s |
| 7/16 Compute features | 17 s | 13 s | 11 s | 10 s | 13 s | 16 s | 19 s | 10 s |
| 8/16 Train models | 0 s | 0 s | 0 s | 1 s | 0 s | 1 s | 0 s | skip |
| 9/16 Predict | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s |
| 10/16 Generate signals | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s | 1 s | 0 s |
| 11/16 Measure outcomes | 30 s | 24 s | 16 s | 17 s | 20 s | 26 s | 28 s | 16 s |
| 12/16 Attribute errors | 1 s | 0 s | 1 s | 1 s | 1 s | 1 s | 1 s | 0 s |
| 13/16 Build memory | 6 s | 6 s | 4 s | 4 s | 4 s | 5 s | 6 s | 4 s |
| 14/16 Propose experiments | 0 s | 0 s | 0 s | 1 s | 0 s | 0 s | 0 s | 0 s |
| 15/16 Triage questions | 0 s | 0 s | 0 s | 0 s | 1 s | 0 s | 1 s | 0 s |
| 16/16 Rebuild dashboard | 9 s | 8 s | 9 s | 11 s | 10 s | 15 s | 17 s | 10 s |
| Upload database | 13 s | 12 s | 10 s | 10 s | 9 s | 10 s | 17 s | 9 s |
| Commit dashboard | 1 s | 2 s | 1 s | 3 s | 2 s | 2 s | 2 s | 2 s |
| Report what actually ran | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s | 0 s |

**No stage collapsed.** Every stage in the failing runs took a duration
comparable to the same stage in the green runs. Nothing shows the signature
of an import-time crash or an immediate abort. **INFERRED:** the failing
stage most likely ran its work to completion and then returned a non-zero
exit code — a gate or verification reporting a problem — rather than
crashing. Which stage that is still cannot be read off these numbers,
because eight of the fifteen stages that ran complete in under two seconds
in both green and red runs.

---

## 4. Detailed failure analysis for run #16

**Logs are not accessible, so no error message can be quoted.** What run
#16 establishes concretely:

| Question | Answer | Basis |
|---|---|---|
| Which step reported the failure? | Step 25, "Report what actually ran" | VERIFIED (API + UI) |
| How many processes exited non-zero? | **Two** | VERIFIED (two `failure` annotations) |
| Which stage was the other one? | **Unknown** — not exposed by any anonymous source | VERIFIED limitation |
| Exact failing command and error text | **Unavailable** | logs 403/404 anonymously |
| Did the error occur before or after the database upload? | The **stage** failed before the upload (stages 1–16 all precede it); the **run-level** failure, step 25, came after it | VERIFIED from step order and timestamps |
| Was the `db-latest` asset replaced? | **Yes.** "Upload updated database to release" concluded `success` in all six runs, and it carries `if: always()` | VERIFIED |
| Transient, data-related, configuration-related or code-related? | **Not code and not configuration** (section 5.2). Data-related or environment-related, and **not transient** — it recurred six times over 17 days across both cadences | VERIFIED for the code/config exclusion; the data-vs-environment split is **ASSUMPTION** |

---

## 5. Cross-run comparison

### 5.1 One shared cause, not six independent ones — INFERRED, strongly supported

All six runs are identical in every respect the evidence exposes: the same
single failing step reported (#25), the same count of failure annotations
(two), the same generic message, the same absence of any other failure, and
the same green/red boundary on both cadences. The two Sunday runs that
spent 9–16 minutes in stage 4 failed exactly like the Wednesday runs that
skipped stage 4 entirely.

**Stage 4 is positively excluded**: it was `skipped` in #12, #14 and #16,
and a skipped step cannot exit non-zero. So whatever fails is among the
fifteen stages that ran in all six.

**ASSUMPTION** — that the failing stage is the *same* stage in all six runs.
The evidence shows the same *shape* six times, which makes one shared cause
far more likely than six coincidences, but the annotations do not name the
stage, so sameness is not proven.

### 5.2 The failure window contains no code change — VERIFIED, and this is the most useful finding

The last green scheduled run is #10 at `412c0b4` (2026-10-07); the first
red one is #11 at `0e5670e` (2026-10-11). Everything `main` received in
between:

```
0e5670e marketlens-bot 2026-10-11 00:17 Actualizare automata
a96b847 marketlens-bot 2026-10-10 20:14 Actualizare automata
8b3ada5 marketlens-bot 2026-10-10 17:45 Actualizare automata
e0b2857 marketlens-bot 2026-10-10 00:58 Actualizare automata
4266801 marketlens-bot 2026-10-09 21:08 Actualizare automata
fe66cac marketlens-bot 2026-10-09 18:46 Actualizare automata
13f5321 marketlens-bot 2026-10-09 01:18 Actualizare automata
9a62206 marketlens-bot 2026-10-08 21:29 Actualizare automata
2a033d7 marketlens-bot 2026-10-08 19:17 Actualizare automata
1762f2e marketlens-bot 2026-10-08 01:06 Actualizare automata
30da90b marketlens-bot 2026-10-07 21:29 Actualizare automata
b52b047 marketlens-bot 2026-10-07 19:21 Actualizare automata
b22fde0 marketlens-bot 2026-10-07 08:01 Pipeline run 2026-10-07 08:01 UTC
```

Thirteen commits, every one by `marketlens-bot`, and the complete file
delta across the window is:

```
M  docs/index.html
M  data/archives/articles_2026-08.jsonl.gz
M  data/archives/articles_2026-01.jsonl.gz
M  data/archives/articles_2025-12.jsonl.gz
```

`git diff --name-status 412c0b4 0e5670e -- scripts src .github requirements.txt`
returns **nothing**.

> **No code, no workflow and no dependency changed between the last green
> scheduled run and the first red one.** The pipeline began failing while
> running byte-identical code against a database and an article archive
> that had moved on. That excludes a code regression and a configuration
> change as the cause, and points at the data the pipeline read — or at the
> runner environment — without identifying which.

Supporting but inconclusive: the window's only data changes are three
monthly **article archive** files, and the `Node.js 20 deprecation` warning
and `ubuntu-latest → Ubuntu 26` notice show the runner image was in flux
during the same period. The Ubuntu notice dates the migration from
2026-10-19, which is *after* the first failure on 10-11, so it cannot be
the trigger for #11. **ASSUMPTION**, offered as a lead and not as a
finding.

### 5.3 Which stages could exit non-zero after completing their work

A census of non-zero return paths in the fifteen stages that ran shows most
of them can return 1 or 2 — so this does **not** narrow the field to one
candidate. It does confirm the shape inferred in 3.6 is possible: several
scripts deliberately exit non-zero as a gate rather than crashing. Two
examples, chosen because they are explicit gates rather than argument
checks: `scripts/predict.py` returns 1 on `NoValidatedModel`,
`NoUsableModel` or `FeatureContractBroken`, and `scripts/run_experiment.py`
ends one of its paths with `return 1 if any(problems.values()) else 0`
after an "every count must be zero" integrity report. **Neither is accused
here** — both stages also ran, in the same sub-second time, in the green
runs #10 and #17.

---

## 6. Relationship to the successful manual run #17

| | #11 – #16 | #17 |
|---|---|---|
| Trigger | `schedule` | `workflow_dispatch` |
| Stage 4 (price cache) | ran (Sun) / skipped (Wed) | **skipped** |
| Stage 8 (train models) | **ran** (0–1 s) | **skipped** |
| Failure annotations | 2 | **0** |
| Step 25 | `failure` | `success` |
| Head SHA | pre-merge `main` | post-merge `23e1f1f` |

#17 differs from the failed runs in three ways at once — a different code
base (the PR #1 merge), a different trigger, and two skipped stages — so it
cannot be read as "the problem is fixed".

Two specific cautions:

1. **#17 skipped stage 8**, which *ran* in all six failed runs. If the
   hidden failure is in `train_models.py`, #17 could not have reproduced it.
   This is the single most important gap, because stage 8's code was also
   modified by PR #1.
2. #17 also skipped stage 4, but stage 4 is already excluded (5.1).

What #17 *does* prove: the thirteen stages it ran, plus the upload, the
dashboard commit and step 25, all succeed on the merged code against the
current database — and that whatever failed six times is not failing in
those thirteen stages today. **INFERRED**, since #17's green step 25 means
zero stage outcomes were `failure`.

---

## 7. Root cause — why it remains unknown

**The failing stage is not identified, and no root cause is asserted.**

What is established, with evidence:

1. Exactly one pipeline stage exited non-zero in each of the six runs, and
   step 25 reported it correctly. (VERIFIED annotation counts; INFERRED
   attribution to a stage.)
2. The failure is **masked by design**: `continue-on-error: true` rewrites
   the stage's conclusion to `success` in the API *and* in the web UI, and
   the annotation payload carries only `Process completed with exit code 1.`
   with a line number that does not locate the step.
3. Stage 4 is excluded. Fourteen or fifteen candidates remain.
4. No stage crashed on start; every one took its usual time.
5. **No code, workflow or dependency changed** between the last green and
   first red scheduled run — only `marketlens-bot` data commits.
6. The `db-latest` asset was replaced on every failed run, because the
   upload step runs `if: always()` and succeeded each time.

**Exactly what access is missing:** permission to read Actions logs for
this repository — the `actions:read` scope. Measured responses from this
machine:

| Endpoint | Response |
|---|---|
| `GET /repos/{owner}/{repo}/actions/jobs/122694994653/logs` | **403** |
| `GET /repos/{owner}/{repo}/actions/runs/40652302363/logs` | **403** |
| `github.com/{owner}/{repo}/actions/runs/{run}/job/{job}/logs` (in-page fetch, anonymous) | **404** |
| `github.com/{owner}/{repo}/actions/runs/{run}/jobs/{job}/logs` | **404** |
| `github.com/{owner}/{repo}/commit/{sha}/checks/{job}/logs` | **404** |
| `…/checks/{job}/live_logs` | **404** |

GitHub serves Actions logs only to a session with repository read access.
The in-app browser is not signed in to GitHub, `gh` is absent, no token is
configured, and the only credential store is Windows Credential Manager,
which this task forbids inspecting. **Within the stated restrictions there
is no route to the logs.** Rather than guess which of fourteen stages
failed, this report stops here.

---

## 8. Risks and unresolved questions

| # | Item | Severity | Note |
|---|---|---|---|
| R1 | **A failed stage reads as green at step level.** `continue-on-error: true` hides it in the API and the UI; only step 25's exit status and the annotation *count* reveal it | **High** | This is why six failures went three weeks without a cause. It is a monitoring defect, not a pipeline defect |
| R2 | **Six failed runs each published their database anyway** | **High** | Upload is `if: always()` and succeeded each time, so `db-latest` has been overwritten by partial runs since 2026-10-11. Whatever the failing stage was, its output has been missing from the published database for 17 days |
| R3 | Stage 8 ran in all six failures and was **skipped** in #17 | Medium | If the fault is there, it is still unexercised — and PR #1 modified that script |
| R4 | The cause is data- or environment-dependent, so it may recur on Sunday | Medium | Nothing in the merge addressed it, because nothing in the code caused it |
| R5 | Sameness across the six runs | Open | Same shape six times; identical cause is inference, not proof |
| R6 | Transient network during this investigation | Low | Three annotation requests failed with `Connection was reset` / `Could not resolve host` and succeeded on retry. Unrelated to the runs, recorded for completeness |

**Unresolved questions**, all answerable only from the logs: which stage
exited non-zero; its stdout and the error text; whether the same stage
failed in all six; and whether the condition still holds today.

---

## 9. Commands, sources and evidence

All read-only; `GET` requests only; no credential read, printed or used.

```
# identity and available access
git rev-parse --show-toplevel ; git remote get-url origin
git branch --show-current ; git rev-parse HEAD ; git status --porcelain
Get-Command gh                                  # not installed
$env:GH_TOKEN / $env:GITHUB_TOKEN               # not set
Test-Path "$env:APPDATA\GitHub CLI"             # False
git config --get-all credential.helper          # manager  (NOT read)
Test-Path ~/.git-credentials ; Test-Path ~/.netrc   # False ; False

# run and step data for #8-#17
curl .../actions/workflows/pipeline.yml/runs?per_page=10
curl .../actions/runs/{38123444094,38525204988,39105383900,
                       39557991225,40171605885,40652302363}/jobs
curl .../actions/runs/{36685676903,37186268185,37590806005,41194640420}/jobs

# the decisive source: check-run annotations (HTTP 200 unauthenticated)
curl .../check-runs/{114422751896,115723832144,117609975239,
                     119082206043,121103418741,122694994653}/annotations
curl .../check-runs/{109790857860,111388717365,112691568288,124518241595}/annotations

# calibration that the annotation line number is not a workflow line
curl .../actions/workflows/tests.yml/runs?per_page=4     # #369 = 41019766430, failure
curl .../actions/runs/41019766430/jobs                   # step 5 failed
curl .../check-runs/123944175053/annotations             # one failure, start_line 8229
git show 1547c6a:.github/workflows/pipeline.yml | sed -n '45,65p'   # lines 51/59 are not steps

# log endpoints, all refused
curl .../actions/jobs/122694994653/logs                  # 403
curl .../actions/runs/40652302363/logs                   # 403
in-page fetch of four github.com UI log routes           # 404 each

# anonymous web UI (in-app browser), run and job pages
navigate .../actions/runs/40652302363
navigate .../actions/runs/40652302363/job/122694994653
DOM query of each step's status tooltip
  -> every stage "This step passed"; stage 4 "skipped";
     only "Report what actually ran" = "This step failed"

# bracketing the failure window in the repository's own history
git log --format='%h %an %ad %s' 412c0b4..0e5670e
git diff --name-status 412c0b4 0e5670e
git diff --name-status 412c0b4 0e5670e -- scripts src .github requirements.txt   # EMPTY

# non-zero exit census across the 15 stages that ran
grep -nE 'return 1|return 2|sys.exit\(1|exit\(1' scripts/<each stage>.py
sed -n '390,417p' scripts/run_experiment.py ; sed -n '105,165p' scripts/predict.py
```

---

## 10. Final status

### PARTIAL

The investigation did not identify the failing stage, and does not pretend
to. It did establish, from evidence that was not available to the previous
audit:

- **Exactly one stage failed per run**, six times, and step 25 reported it
  faithfully — the count of failure annotations (2 in every red run, 0 in
  every green run) is the measurement that shows this.
- **Stage 4 is excluded**, since it was skipped in three of the six.
- **Nothing crashed**; every stage took its normal time, so the failure has
  the shape of a gate returning non-zero after doing its work.
- **No code, workflow or dependency changed** in the window between the last
  green and the first red scheduled run — only bot data commits — so this is
  not a code regression and not a configuration change.
- **The database was published on every failed run**, so `db-latest` has
  carried partial output since 2026-10-11.
- **The missing access is precisely `actions:read`** for this repository:
  every log route returns 403 (REST) or 404 (anonymous UI), and no
  authenticated access exists on this machine that the restrictions allow
  using.

---

## 11. Recommended next action

**Read run #16's log for the one job, from a session that is already signed
in to GitHub as the repository owner** — open
https://github.com/mihneapetrustefan-dotcom/MarketLens/actions/runs/40652302363/job/122694994653
in your own browser, expand the stages, and look for the one stage whose
log ends in a non-zero exit while its header still shows a tick. The step
summary table that step 25 wrote names every stage's true outcome and will
point straight at it. That is a single page view, needs no new software, no
token and no workflow run, and it converts this report from PARTIAL to a
named root cause.

Everything else should wait on that. In particular, the smallest safe
corrective action cannot be chosen yet: the two candidate fixes — making
the stage's failure visible, or fixing the stage — are different changes,
and which one is right depends on what the log says. The one change that is
already justified by the evidence, independent of the cause, is to stop a
failed stage from reading as green: today only the exit status of step 25
distinguishes a clean run from a broken one, which is how six failures went
unexplained for 17 days. **That is a recommendation to consider after the
log is read, not a change to make now.**
