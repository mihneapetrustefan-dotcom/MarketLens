# Deployment and release governance

> Canonical page for: GitHub Actions architecture, branch protection, database publication, the
> TD-35 prerequisites, controlled adoption, CI versus local execution, release checks, approval
> boundaries, rollback and recovery.
> Primary sources: `docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md`,
> `docs/QUANONIC_TD35_STAGE2_SCOPE_B_PUBLICATION_IMPLEMENTATION_2026_11_11.md` (both local, uncommitted).

## 1. What "deployed" means here

Code is deployed when it is **committed and pushed to the branch the workflows run from**. Today:

* **Nothing from the last missions is deployed.** Branch `fix-historical-retention` is level with
  its upstream at `f224abc`; all later work (TD-35 Stage 2, 2026-11-12 defect fixes, the 2026-11-13
  point-in-time transformation, this documentation) is uncommitted working-tree state.
* Scheduled workflows on GitHub run the committed versions (26 files; legacy mutable-asset
  publication; no PIT steps). [VERIFIED: `git ls-tree HEAD`, `git show HEAD:.github/workflows/…`]
* Which branch GitHub schedules from (the default branch) is a repository setting not visible in
  the working tree. [NOT VERIFIED]

## 2. GitHub Actions architecture

* **Two concurrency groups for database writers:** `marketlens-data-write` (research pipeline and
  per-stage workflows) and `marketlens-daily-pipeline` (`daily.yml`). They are not serialised against
  each other, which is why `--clobber` publication could lose updates (TD-19). A single shared group
  was rejected because cancelling pending runs was measured to skip the daily pipeline for ~20 hours.
* **One download, one upload per run** for the research pipeline.
* **CI** (`tests.yml`) runs the full suite on pushes to `main` and on pull requests, on Ubuntu with
  Python 3.12, plus the registry collision check.
* Permissions: most writers `contents: write`; `verify_phases.yml`, `run_backtest.yml`,
  `evaluate_portfolio_risk.yml`, `migrate_db_to_release.yml` are `contents: read`.

The full workflow catalogue: [DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md §4](DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md#4-workflow-catalogue-all-27-files).

## 3. Database publication protocol (TD-35 Stage 2, local)

```mermaid
sequenceDiagram
  participant W as Workflow job
  participant L as branch db-publication-ledger
  participant R as Release db-latest
  W->>L: download: read ledger, validate whole hash chain
  W->>R: fetch asset marketlens-<sha256>.db, verify SHA-256
  W->>W: verify-durability (latest populate run, v2 manifest)
  W->>W: stages run on the local file
  W->>R: publish: upload marketlens-<new sha256>.db (never overwrite), read back, verify
  W->>L: commit entry onto the ledger commit seen at download; push WITHOUT force
  alt someone published first
    L-->>W: non-fast-forward rejected → exit 4, NOT published (asset stays unreferenced)
  end
```

Components (`src/pipeline/db_publication.py`, `scripts/db_publication.py`): ledger schema
`db-publication-ledger-v1`; canonical-JSON lines; `entry_hash` = SHA-256 of the entry without that
field; validation of version, fields, hashes, links, order, parent/pointer, duplicates, asset names
and no backdating; readers fail closed with no legacy fallback; durability events `verified_run` /
`durability_revoked` recorded in the same CAS commit as the job's publication; B-4 (no durable state
published without evidence) and B-5 (legacy bootstrap permanently retired) closed in code.
[VERIFIED in source; REPORTED results of local tests]

## 4. Open prerequisites — none is complete

| ID | Prerequisite | Type | Status | Effect if absent |
|---|---|---|---|---|
| **B-1** | Branch protection on `db-publication-ledger` (no force push, no deletion; token pushes still allowed) | hard blocker before merge; owner-configured | **OPEN** | a force-pushed, valid but truncated ledger would be accepted by readers |
| **B-2** | Runner verification on a **disposable** repository: `gh` behaviour on runners, pushing a new branch with `GITHUB_TOKEN`, rejection behaviour | hard blocker before merge | **OPEN** | local CAS demonstrations do not prove GitHub behaviour |
| **B-3** | Controlled adoption order (runbook §15 of the readiness review) | hard blocker for bootstrap and resume | **OPEN — never executed** | merging before bootstrap makes every DB workflow fail closed (`ledger_missing`); an old-definition writer after the snapshot = lost update |
| **B-6** | Asset retention (keep K; current pointer and every asset referenced by `verified_run`/`durability_revoked` must be kept) | owner decision with a deadline | **OPEN** | ~133–311 MB per publication; the 1,000-assets-per-release limit is reached in ~8–11 months; at the limit, publish fails closed |

Also open: a first GitHub run of the opt-in steps 6b/8b/11b (checked by parsing only), and
committing the work at all. **No item may be marked complete without evidence from GitHub itself.**

## 5. Controlled adoption (summary of the prepared sequence)

1. Owner configures B-1 on the ledger branch (after it exists) and completes B-2 on a disposable repo.
2. Choose a window; pause database workflows.
3. Commit and merge the Stage 2 code (owner-approved commit strategy).
4. Run `bootstrap_db_publication.yml` **once**, with the operator-verified SHA-256 of the current
   legacy asset.
5. Resume workflows; watch the first publications and durability verifications.
6. Decide B-6 before the asset count approaches the limit.

The authoritative step list is §15 of
`docs/QUANONIC_TD35_STAGE2_FINAL_ADOPTION_READINESS_2026_11_11.md`. **Every step is an OWNER action.**

## 6. CI versus local execution

| | CI (`tests.yml`, workflows) | Local |
|---|---|---|
| Databases | none (tests' DB-gated cases skip); pipelines download the published DB | protected snapshot, corpus and capture store present |
| Ledger | git-tracked, readable | git-tracked, readable — and protected |
| Network | providers via secrets | must be explicit |
| Test suite | runs on every push to `main` / PR | **not safe** to run unrestricted ([TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md)) |
| Writes | release asset, ledger (when adopted), dashboard commits | local files only |

## 7. Release checks (before any merge of the local work)

1. Owner-approved commit plan for the 190 entries (and this documentation), on a branch.
2. Full test evidence from a **safe** environment (CI or an approved guarded runner), reported as run.
3. B-1 and B-2 complete; B-3 scheduled; B-6 decided or explicitly deferred with a date.
4. Line-ending review (`core.autocrlf` on the committing machine; `.gitattributes` pins).
5. Technical debt register appended with the adoption record.

## 8. Approval boundaries

No deployment, publication, workflow run or dispatch, branch-protection change, secret change or
permission change is made without the owner's explicit instruction. Claude Code sessions prepare
and document; the owner decides and executes.

## 9. Rollback and recovery

| Situation | Path |
|---|---|
| Bad publication under the local protocol | Assets are immutable; recovery = publishing a corrected database as a new asset through the same CAS. A pointer must never be force-moved (B-1 forbids it). |
| Bad publication under the committed `--clobber` flow | The previous asset is overwritten; recovery relies on preserved copies (e.g. the run #19 backup on the source machine) — TD-21. |
| Adoption failure (workflows fail closed with `ledger_missing`) | Expected if merged before bootstrap; follow B-3, do not weaken the gate. |
| Code regression | Revert by an owner-approved commit; never by rewriting history. |

## 10. M04: what an owner-authorized push would change (2026-11-30 / 12-01)

**Status of everything below: implemented and TESTED in disposable copies; committed locally on `quanonic-local-m01-m03` (second local commit, never pushed); NOT deployed.** A workflow change takes effect only after an owner-authorized push.

* **Workflows.** Everything in [DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md §8](DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md):
  stage gating, the verdict, the dashboard commit, failure e-mails (existing SMTP secrets), two report-only
  steps, timeouts, permissions, requirements, the A1 working copy and the new manual `version_comparison.yml`.
  `on:`, schedules and `concurrency` groups are unchanged (OG-3 territory).
* **Action pinning (QB-010).** DEFERRED (needs network; OG-3): no commit SHA can be established offline, none is
  invented. `actions/upload-artifact@v4` is newly used, tag-pinned like the others.
* **Publication ledger (QB-203).** New entries record `workflow` as `<display name> (<.github/workflows/file>@<ref>,
  code <40-hex sha>)` when the runner provides them; the schema and field set are unchanged, so every existing
  entry and reader stays valid.
* **Release check additions.** Before the push: the owner confirms the SMTP secrets exist (alerts log "not
  configured" otherwise) and reads the first runs' summaries (skips by dependency, data-health and monitoring
  reports). Rollback is an owner-approved revert commit.
