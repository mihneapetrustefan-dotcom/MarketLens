# A11.1: CI parity on the merged tree (VERIFIED, 2026-12-09)

Two runs. **Run 2 is the evidence for the Part A commit.** Run 1 was complete and passing, but `main` moved before the
commit, so the run was repeated on the new merged tree (§2.8: the copy must be `origin/main` merged with the branch).

## Run 2 (2026-12-09): the evidence for the commit

| Item | Value |
|---|---|
| Base | `origin/main` = `8ba69b9ed6e7ed76a77fa51e5df92d8cddeb26c8` (checked with `git ls-remote` before and after the run). It differs from `3887c45` by 6 bot commits (3 × `Actualizare automata`, 3 × `Arhiva articole`, 2026-12-09) that change only `data/archives/articles_2026-10.jsonl.gz` and `docs/index.html`, neither of which is in the Part A change set. The local remote-tracking ref was moved by a background fetch at 2026-12-09 09:51 UTC, not by a mission command; a fetch changes no working file |
| Head | `b5f675d4ee2b06d45408a3a543b89f27a3c64094`: a dangling snapshot commit built from the **staged index** of the Part A commit (138 paths on top of `HEAD` `387026f`), with a temporary index file. `git diff --cached b5f675d` was empty (VERIFIED), so the snapshot holds exactly the staged content. Not a branch commit |
| Merged tree | `git merge-tree --write-tree origin/main b5f675d` = `7a686a3a98dc61d7fbdc5f34cac560f9e05fa85d` (exit 0, no conflict). Against run 1's tree `308ada09` it differs only in the 2 bot files and the 5 A11 records; no code differs |
| Copy | data-free raw-blob copy outside the repository: `$env:USERPROFILE\Documents\marketlens\_m09_ci_parity\partA_r2\copy`. 1,147 of 1,197 tree entries written; 50 filtered (`data/`, `research/`, `docs/recovery`, V4 names, database and ledger files, the pinned T7/T8 files); 0 problems. The helper's 18 notes are documentation files outside the code folders that match its generic absolute-user-path pattern (a drive letter followed by the `Users` folder). In run 1's copy, the real user name occurred in 0 of the 960 files in the searched folders |
| Environment | fresh venv, Python 3.12.10, `pip install -r requirements.txt -c constraints.txt` (exit 0; `constraints.txt` is in the tree). Test environment with every `IBKR_*`, `MARKETLENS_*`, `QUANT_*`, `GITHUB_*`, `SMTP_*`, `ALERT_*`, `ALPACA_*`, `QUANONIC_*`, `DB_ENCRYPTION*`, `EODHD*` and key/token/secret/password variable removed |
| Command | `PYTHONPATH=src python -m unittest discover -s tests -t . -v` (the `tests.yml` command), then `python src/check_registry_collisions.py` |
| Result | **Ran 7,454 tests in 1,196 s: FAILED (failures=1, skipped=155)** |
| The one non-ok | `tests.capture.test_supervisor_25_9g.TestLaunchGuards.test_second_supervisor_is_refused`: the known Windows capture-lock test (§2.8), the only accepted non-ok result. No error, no other failure, no unexpected success |
| Registry collisions | exit 0 (389 companies; the known non-blocking shared-ticker warning) |
| Per-module counts | identical to run 1 (VERIFIED from the two logs) |
| Pages build-risk check | `tests.safety.test_m08_pages_guard`: 5 OK on the final records (see `COMMIT_RECORD.md`) |
| Tool | `_m09_helpers\ci_parity_m09.py prepare` / `run` (outside the repository); logs in `_m09_ci_parity\partA_r2\logs\` |

## Run 1 (2026-12-08, historical)

`origin/main` `3887c45` merged with snapshot `17ae90f` (the 135 code and record paths before the A11 records), merged
tree `308ada09f93bb6e6911e75e3d94f93cd795dc51a`, 1,144 files written, 0 problems: **Ran 7,454 tests in 1,621 s:
FAILED (failures=1, skipped=155)**, the same single non-ok, registry collisions exit 0. Logs in
`_m09_ci_parity\partA\logs\`.

## Difference from the A0 baseline (7,233 tests, the same 1 non-ok, 155 skipped)

+221 tests, all accounted for by module (VERIFIED from the logs):

| Module | Tests |
|---|---|
| `tests.research_store.test_m09_store` | 29 |
| `tests.research_store.test_m09_sec` | 20 |
| `tests.research_store.test_m09_quality` | 17 |
| `tests.research_store.test_m09_backfill_cli` | 15 |
| `tests.research_store.test_m09_universe` | 12 |
| `tests.research_store.test_m09_alpaca` | 10 |
| `tests.research_store.test_m09_sizing` | 5 |
| `tests.scripts.test_m09_db_encryption` | 37 |
| `tests.safety.test_m09_public_safe_reports` | 17 |
| `tests.safety.test_m09_research_store_guards` | 13 |
| `tests.safety.test_m09_run_metrics` | 11 |
| `tests.safety.test_m09_signal_eval_v2` | 10 |
| `tests.safety.test_m09_constraints` | 7 |
| `tests.safety.test_m09_render_page_guard` | 7 |
| `tests.safety.test_m09_feature_source_owner` | 6 |
| `tests.safety.test_m09_reduce_step` | 4 |
| `tests.safety.test_m08_run_health_summary` | +1 (14 → 15, the `.db.enc` asset name) |
| **Total** | **+221** |

The skip count is unchanged (155). As in A0, the difference from the Linux runner's count is the 3 pinned T7/T8 test
files, which the copy excludes by name (REPORTED, M08 records).
