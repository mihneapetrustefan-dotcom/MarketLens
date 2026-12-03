# M07 — What changed on `main` since the merge base (Phase 1)

Read-only analysis (git object store only; no protected file opened; no archive opened). Evidence: VERIFIED
(git, on this laptop, 2026-12-02).

## 1. The fetch

| Item | Value |
|---|---|
| Command | `git fetch origin main` — **once**, with no other ref and no `--all`, `--tags`, `--prune` or `--force` (environment `GIT_TERMINAL_PROMPT=0`, `GCM_INTERACTIVE=never`; no configuration changed) |
| Result | exit 0; `85489e3..cc5bbcf  main -> origin/main`; `FETCH_HEAD` = `cc5bbcf…` |
| `origin/main` | **`cc5bbcf150805db86d92dc3bf28958913a6e8377`** (= `git ls-remote` at pre-flight) |
| Tags | 1 before, 1 after, identical (`db-latest`, unchanged): **no tag was auto-followed** |
| Other remote-tracking refs | unchanged |
| Merge base with HEAD (`d14de76`) | **`f224abc5689ae8b99680c19d16064ca80726d767`** (as expected) |

## 2. The range `f224abc..origin/main`

| Item | Value |
|---|---|
| Commits | **100** (1 merge) |
| Date range | 2026-11-01T18:20:06Z → 2026-12-02T11:40:59Z |
| Authors by type (no address printed) | **99 by the workflow bot identity `marketlens-bot`** (91 "Actualizare automata …" from `daily.yml`, 8 "Pipeline run …" from `pipeline.yml`); **1 by the owner**: the merge of pull request #3 from `<owner>/fix-historical-retention` (`c3116dd`, committed by GitHub's web merge), which brought `f224abc` into `main` — hence the merge base |
| Net paths changed | **5** |

| Group | Paths | Detail |
|---|---|---|
| (a) generated / bot outputs | 1 | `docs/index.html` (M, 1 line: the dashboard page the daily bot regenerates) |
| (b) `data/archives/` | 4 | M `articles_2025-12.jsonl.gz`, M `articles_2026-01.jsonl.gz`, M `articles_2026-09.jsonl.gz`, **A `articles_2026-10.jsonl.gz`** |
| (c) workflows | **0** | `.github/` is byte-identical between `f224abc` and `origin/main` |
| (d) `src/`, `scripts/`, `tests/` | **0** | no code or test change on `main` |
| (e) docs | 0 | (besides the generated `docs/index.html`) |
| (f) protected paths | **0** | none (names checked against the §3.1 list) |
| (g) other | 0 | — |

The 99 bot commits each rewrite the same few files; the net effect over the range is only the five paths above.
`main`'s code, workflows and documentation are therefore exactly those of `f224abc`, the commit this branch started
from. **No `main` change touches anything M02–M06 changed**: this branch never modified `docs/index.html` or
`data/archives/` (`git diff --stat f224abc HEAD -- docs/index.html data/archives` is empty).

### 2.1 Archives (names and sizes only; content never opened)

| File | On this branch (`d15421e` = `f224abc`) | On `origin/main` |
|---|---|---|
| `articles_2025-12.jsonl.gz` | 86,594 B | 89,704 B (different blob) |
| `articles_2026-01.jsonl.gz` | 591,440 B | 614,631 B (different blob) |
| `articles_2026-09.jsonl.gz` | 85,748 B | **1,865,294 B** (different blob) |
| `articles_2026-10.jsonl.gz` | — | **117,241 B (only on `main`)** |
| all files | 35, 24,532,677 B | 36, 26,455,765 B; every name matches `data/archives/articles_YYYY-MM.jsonl.gz` |

The sources of the 93 events M06's rehearsal saw deleted were published 2026-09-03 → 2026-10-02; `main` holds a much
larger 2026-09 archive and a 2026-10 archive. Whether they contain those sources is what H2 measures
(`ARCHIVE_REHEARSAL_MAIN.md`).

### 2.2 Workflows, schedules and the owner's observation

`f224abc` vs `origin/main`: all 26 workflows have identical `on:` and `concurrency:` blocks (text comparison,
comments removed). `origin/main` vs this branch (`d14de76`): **25 of 26 shared workflows identical**; the 26th,
`migrate_db_to_release.yml`, differs only inside its `workflow_dispatch.inputs` (the branch retired the workflow:
input description "Retired. This workflow no longer writes anything…" and `required: false`); its trigger (manual
dispatch only) and schedule (none) are the same, and neither side has a `concurrency:` key. Two workflows exist only on this branch
(`bootstrap_db_publication.yml`, `version_comparison.yml`, both dispatch-only).

Schedules on `main` (= this branch): `daily.yml` `0 13 * * *`, `30 16 * * *`, `15 21 * * *` (UTC);
`pipeline.yml` `0 2 * * 0` and `0 2 * * 3` (UTC); every other cron commented out; `tests.yml` on `push` to `main`
and on pull requests.

**Observed production cadence** (from the bot commits' UTC timestamps; GitHub itself was not queried):
`daily.yml` commits land **about 5–15 hours after their cron time** (e.g. 2026-11-18: 21:12, 23:01, then 02:39 the
next day for the 13:00, 16:30 and 21:15 crons; 2026-12-01 03:42, 07:07, 09:58 for the 2026-11-30 crons), and some
scheduled runs leave no commit at all (no daily commit between 2026-12-01T09:58Z and 2026-12-02T11:40Z; the owner's
screenshot shows the same gap in GMT+2). `pipeline.yml` commits land on Sundays and Wednesdays at 08:25–10:46 UTC,
6.5–9 hours after their 02:00 cron (2026-11-04 … 2026-11-29); none yet for Wednesday 2026-12-02 at the fetch time. **The run times differ from the crons because GitHub starts scheduled runs late (and
may drop some), not because `main` has different crons** — the cron lines are identical on both sides. Cause of the
delays and drops: NOT VERIFIED (consistent with GitHub's documented best-effort scheduling). This also explains
M06's observation that the published asset was not re-uploaded between 2026-12-01 09:58 and the next run.

### 2.3 Database transfer and stages

Unchanged on `main` since `f224abc`: the legacy workflows still download and re-upload `db-latest/marketlens.db`
with `gh release` (`--clobber`), and `pipeline.yml`'s stages are those of `f224abc`. The M02–M06 changes (A1
database path, TD-35 ledger publication, gating, report-only steps, pinned actions, `feature-policy-v2`) are all on
this branch only; `main` made no change that overlaps them.

## 3. Conflict prediction

`git merge-tree --write-tree --name-only --messages HEAD origin/main` (writes objects only): **exit 0, no
conflicted path, no message**; result tree `4781f1749f361f5cc2a99a861af645b06d78e0f4`. No protected path is involved.

| Path | Predicted | Resolution rule (§7.2) |
|---|---|---|
| `docs/index.html` | clean (only `main` changed it) | `main`'s version (generated) |
| `data/archives/*` (4) | clean (only `main` changed them) | `main`'s version (production archives) |
| everything else | clean (only this branch changed it) | this branch's version |

Consequence for the owner: once this merge is on the branch, a pull request into `main` contains no conflict
**as long as `main` only moves by its bots' usual paths** (`docs/index.html`, `data/archives/`); a later bot commit to
those paths would again merge cleanly unless this branch touches them (it does not). O-M06-9 is answered by this.
