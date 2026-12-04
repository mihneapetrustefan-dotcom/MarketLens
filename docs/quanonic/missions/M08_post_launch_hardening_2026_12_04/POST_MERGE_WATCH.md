# Post-merge watch — the first `daily.yml` and `pipeline.yml` runs after M08 is merged

**Why:** some M08 changes can only be proven on GitHub's runners, not locally:

- the Node-24 action upgrade, including checkout v6+ keeping credentials in a separate file (A6);
- the new run summary step (A8);
- the cleaned dashboard (A9).

Everything below was TESTED locally on synthetic data or by reading the code. None of it is VERIFIED on GitHub until these runs are green.

**When:**

- the first `daily.yml` run after the merge (scheduled 13:00, 16:30 and 21:15 UTC);
- the first `pipeline.yml` run after the merge (scheduled Sunday 02:00 UTC, the full run, and Wednesday 02:00 UTC, the refresh).

Check both workflows, in the order they happen.

**How:** GitHub → *Actions* → the workflow → the run → the job. The left column lists the steps with a ✓ or ✗; the **Summary** page shows the tables; the yellow **Annotations** box lists warnings.

Do not re-run a failed run before writing down the failed step's name and its last error line. Never copy a secret, an account id or data values into a message.

---

## 1. Both workflows

| # | Where | What you should see | If not |
|---|---|---|---|
| 1 | Job → **Set up job** (expand) | The *Download action repository* lines name the three actions at the M08 SHAs: `actions/checkout@3d3c42e5…` and `actions/setup-python@6d4fd22b…`, plus `actions/upload-artifact@cf430e03…` (pipeline only). | Stop: the merge did not bring the pins. Compare with `docs/quanonic/ci/ACTIONS_PINS.md`. |
| 2 | Run page → **Annotations** | **No** warning that Node.js 20 actions are deprecated or forced to run on Node 24. Before M08, every run showed one. | Write down the exact text. The pins may not have reached this workflow. |
| 3 | **Set up Python** | Python **3.12.x** installed, ✓. setup-python v7 removed only the `pip-install` input, which is not used. | Write down the error. |
| 4 | **Install dependencies** | ✓, and the log mentions `numpy-2.5.5` (either "Successfully installed … numpy-2.5.5" or "Requirement already satisfied: numpy==2.5.5"). | A resolver error naming numpy means the pin conflicts with pandas on the runner. Stop and send the line to the architect. |
| 5 | **Download database (verified publication pointer)** | ✓ and `DOWNLOADED verified marketlens-<sha>.db`. | As before M08: stop, nothing was published. |
| 6 | **Publish database …** | ✓ and `PUBLISHED marketlens-<sha>.db parent <sha> …` or `NOTHING TO PUBLISH`. This is the first proof that the ledger push (`git -C <workspace> push`) still authenticates with checkout v7's credential file. | ✗ with an authentication error (`could not read Username`, `Authentication failed`, `403`) means the checkout v6+ credential change affects the push. Stop. Do not re-run. Send the step's error line to the architect. Rollback option, an owner decision: revert the `uses:` pins in a new commit. |
| 7 | **Run health summary (public-safe, report-only)** (A8) | ✓, and the **Summary** page ends with *Run health summary (run-health-summary-v1)*: stage outcomes, ledger prefixes, model verdicts and counts. | ✗ never fails the run (`continue-on-error: true`). Write down the error. |
| 8 | Summary page, that section | **No** ticker, price, return, e-mail address, account id or file path. Hash values are 12-character prefixes, except the published asset name. The lines *Events deleted / preserved*, *Feature revisions*, *Signal candidates …* and *Predictions written this run* show `n/a (printed only in the stage … log …)`. That is expected (owner question O-M08-5). | A forbidden item appears: stop and report it (step name and line number only). |
| 9 | **Alert on failure** | Runs **only** if the run failed. If it ran, an e-mail with subject `[MarketLens] workflow FAILED: …` reaches the alerts inbox (after the Gmail secrets of `RUNBOOK_ALERTS_GMAIL.md`). | No e-mail after a failed run: run *Actions → alert-selftest → Run workflow* and follow the runbook's table. |

## 2. `daily.yml` only

| # | Step | What you should see | If not |
|---|---|---|---|
| D1 | **Commit and push article archives …** | ✓; either "No new archive content." or a push. This is the first authenticated `git push` with checkout v7. | An authentication error: as in row 6. |
| D2 | **Commit and push the report …** | ✓ and a push to `main` (commit `Actualizare automata …`). | As in row 6. |
| D3 | Summary → *Run health summary* | Run type `scheduled run (cron …)`, stage rows *Sync canonical news table* and *Publish database*. There is no data-health block: `no data-health report in this run (pipeline.yml only)`, which is expected. | — |

## 3. `pipeline.yml` only

| # | Step | What you should see | If not |
|---|---|---|---|
| P1 | Steps 1–16 | The same outcomes as the run reviewed at gate G1. Stage 4 and 8 skips are expected on a Wednesday refresh. 6b, 8b and 11b stay skipped while `QUANT_PIT_PATH` is not enabled. | A stage that was green before M08 and is red now: stop. Send the step name and the last error line. |
| P2 | **Upload the read-only reports** | ✓. The run page lists an artifact `pipeline-reports-<run id>`. Downloading it gives a **zip**, as before: upload-artifact v7's `archive` input defaults to `true`. | Write down the error. Report-only: the run is unaffected. |
| P3 | **Commit the rebuilt dashboard** | ✓ (pushed, or "Dashboard unchanged"). | As in row 6. |
| P4 | Summary → *Run health summary* | Run type `scheduled full run (with the price cache)` (Sunday) or `scheduled refresh (no price cache)` (Wednesday). Plan `prices: …, train: …`. A child pointer prefix and the published asset name when published. The data-health block shows counts. | — |
| P5 | The public page (A9, after the first rebuild) | The dashboard renders. Then, locally after `git pull`: `python scripts/public_exposure_audit.py` reports **0 NEVER hits** on `docs/index.html` (owner question O-M08-1 recommends running *Rebuild Dashboard (All Phases)* once right after the merge). | Any NEVER hit: stop and report the counts only. |

## 4. After both are green

1. Record in the technical-debt register (append only): the run ids and "Node-24 pins, checkout v7 credentials, A8 summary verified on GitHub".
2. Continue with the decisions that depend on two green runs. For example, release step 10, the unique indexes: `RUNBOOK_UNIQUE_INDEXES.md` and owner question O-M08-4.
