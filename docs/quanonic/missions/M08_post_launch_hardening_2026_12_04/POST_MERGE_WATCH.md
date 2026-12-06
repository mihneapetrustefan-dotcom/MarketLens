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
| 6 | **Publish database …** | ✓ and `PUBLISHED marketlens-<sha>.db parent <sha> …` or `NOTHING TO PUBLISH`. This is the first proof that the ledger push (`git -C <workspace> push`) still authenticates with checkout v7's credential file. | ✗ with `REFUSED (push_failed)` or `REFUSED (push_refused)` and an authentication line (`could not read Username`, `Authentication failed`, `Permission … denied`, `403`) means the checkout v6+ credential change affects the push. **Stop. Do not re-run.** Follow *If the ledger push fails* below. `NOT PUBLISHED - COMPARE-AND-SWAP REJECTED` (exit 4) is different: another workflow published first. That is the existing CAS behaviour, not a credential problem. |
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

---

## 5. If the ledger push fails (owner decision P19)

**Order of operations in `publish`** (`src/pipeline/db_publication.py`, read in M08 Part B; VERIFIED from the code):

1. Read the state file written at download, and hash the database.
2. Rebuild the ledger as of the commit the database was downloaded at (`_base_ledger`), and check the durability
   evidence (`_check_durability_evidence`).
3. **Upload the asset first** (`ensure_asset`): `gh release upload db-latest marketlens-<sha>.db`, without
   `--clobber`. The step then downloads it again and checks the SHA-256. This uses `GH_TOKEN` through `gh`, **not**
   git's credentials.
4. Build the new ledger entry and commit it locally with git plumbing. The work tree is never touched.
5. **Push the ledger commit last** (`GitLedger.push`): a non-force push of `<commit>:refs/heads/db-publication-ledger`.
   This is the only step that uses the credential that checkout v6+ keeps in its separate file.
6. Only after an accepted push is the state file updated and `PUBLISHED …` printed. Then *Commit the rebuilt dashboard*
   runs. It runs only if `publish` succeeded.

**How an authentication failure is classified.** An authentication error is not a "rejected" push, so `GitLedger.push`
treats it as a transport failure:

- it re-sends the identical push 3 times;
- it asks the remote whether the commit landed (`git ls-remote`; a public repository answers without credentials);
- it ends with `REFUSED (push_failed)`, exit 3.

If the remote answers with a rejection while the branch has not moved, the result is `REFUSED (push_refused)`, also
exit 3. Neither is ever reported as success.

### State left behind

| Item | State after a failed ledger push |
|---|---|
| Release `db-latest` | **One orphan asset** `marketlens-<new sha>.db`: uploaded and verified, but no ledger entry points to it. Nothing reads an unreferenced asset |
| Ledger branch `db-publication-ledger` | **Unchanged.** Its head is still the commit printed in this run's `DOWNLOADED … at ledger <commit>` line |
| Published pointer | Unchanged: still the parent this run downloaded |
| This run's database changes | **Not published**, so they are lost with the runner: new events, features, predictions, signals and outcomes, plus the pending `verified_run` ledger events. The next run recomputes from the unchanged parent |
| Dashboard on `main` | Not committed (that step needs a successful `publish`). If the same credential problem exists, that push would fail too |
| Failure alert | `Alert on failure` runs (after the Gmail secrets are set) |

### Is the next run's compare-and-swap safe in this state?

**Yes** (VERIFIED from the code). The next run downloads the pointer from the unchanged ledger head and publishes with
that head as its parent. No step reads, links or reuses the orphan asset.

- The next database has a different SHA-256, so its asset name differs.
- If its bytes were identical, `ensure_asset` would find the existing asset, download it and accept it only if the
  SHA-256 matches. Either way the push is a plain fast-forward of the head it downloaded.

What is **not** safe is re-running the failed run while the credential problem still exists. It would leave another
orphan and fail the same way. Orphans also count toward GitHub's per-release asset limit.

### Owner recovery steps

Run these in PowerShell **inside the repository folder**, so `gh` knows the repository. Steps 1–4 are read-only.

1. Find the failing line (read-only). The repository name is taken from the checkout and never typed.

   ```powershell
   $repo = gh repo view --json nameWithOwner --jq .nameWithOwner
   gh run list --repo $repo --workflow pipeline.yml --limit 3
   gh run view <run id> --repo $repo --log-failed
   ```

   Write down the `Publish database` step's `REFUSED (…)` line and the `DOWNLOADED … at ledger <commit>` line of the
   same run. Do not copy secrets.
2. Confirm that nothing was published (read-only):

   ```powershell
   gh api "repos/$repo/commits/db-publication-ledger" --jq .sha
   ```

   Expected: the same commit as in the `DOWNLOADED … at ledger <commit>` line. If it differs, **stop** and send both
   values to the architect: then something else published.
3. Find the orphan asset (read-only):

   ```powershell
   gh release view db-latest --repo $repo --json assets --jq '.assets[] | [.name, .size, .createdAt] | @tsv'
   gh api -H "Accept: application/vnd.github.raw" "repos/$repo/contents/ledger/db-publications.jsonl?ref=db-publication-ledger" | Select-Object -Last 1
   ```

   The orphan is the asset created during the failed run whose name is not the `asset` in the last ledger line.
   **Leave it.** It is harmless, and deleting a release asset cannot be undone. Removing it is a separate owner
   decision.
4. Confirm that the pause is safe (read-only): the next scheduled run downloads the unchanged pointer. Nothing needs
   repairing in the ledger.
5. **Repair the cause: roll back the action pins**, as a new commit and never a history rewrite. On a new branch from
   `main`, put back the previous pins from `docs/quanonic/ci/ACTIONS_PINS.md` § *Previous pins* in every workflow:
   - `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` → `actions/checkout@11d5960a326750d5838078e36cf38b85af677262`
     (comment `# v4`);
   - `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` → `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065`
     (comment `# v5`);
   - `actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9` → `actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02`
     (comment `# v4`).

   Move the same rows back in `ACTIONS_PINS.md`, so that `test_m08_actions_manifest` and `test_m05_action_pinning`
   pass. Open a pull request; `tests.yml` must be green. Merge it.

   The Node-20 deprecation warning comes back. That is the known pre-M08 state.
6. After the rollback is merged, run *Actions → Research Pipeline → Run workflow* once (branch `main`). Watch rows 5,
   6 and P3. A `PUBLISHED …` line closes the incident.
7. Record the incident in the technical-debt register (append only): run ids, the `REFUSED` reason and the orphan
   asset's name.

**The alternative to rolling back** is a fix that keeps checkout v7. For example, pass the token explicitly to the
ledger push. That is a code and workflow change and needs its own mission; it is not to be improvised during the
incident.
