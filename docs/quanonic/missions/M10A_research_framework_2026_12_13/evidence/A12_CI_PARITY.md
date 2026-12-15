# A12 — CI parity on the merged tree (2026-12-13)

**Run by** the mission helper `ci_parity_m10a.py` (stdlib only, `python -I`, outside the repository), §2.7 of the
mission prompt. Each run:
- builds the merged tree with `git merge-tree --write-tree <origin/main> <candidate>`;
- writes a data-free copy of that tree (data, protected, database, ledger and archive paths filtered out by path);
- creates a disposable git repository with no remote;
- installs a fresh Python 3.12.10 venv from `requirements.txt` with `-c constraints.txt`;
- runs the exact `tests.yml` command, hermetic and with the network black-holed;
- runs the registry-collision check.

**The candidate.** `add243d` is a dangling commit object made from a **temporary index file**
(`GIT_INDEX_FILE` outside the repository). It holds the 59 Part A paths on top of `babd5b4`. HEAD, the branch and
the real index were not touched. The Part A commit equals this tree plus three close-out records (this file,
`A12_PRECOMMIT_SCAN.md`, `../POSTFLIGHT_HASHES.md`), checked in `../COMMIT_RECORD.md`.

| Item | Run 1 | Run 2 (re-verification: `origin/main` moved) |
|---|---|---|
| Workspace | `_m10a_ci_parity\partA\` | `_m10a_ci_parity\partA_r2\` |
| Base (`origin/main`) | `f7fae485c3da1f352035836eb74d3bbbc1f382a6` | `12c2f790c4792a156b2f658668817c9785f79a42` (one bot commit, one line of `docs/index.html`) |
| Head | `add243dba34c209bb03e93f664a92e80cdbd9eda` | the same |
| Merged tree | `490910295f43a048287b1bcb256e18cc0471f022` (no conflict) | `92c79e04fe24d5fe3c89053d273b63c35ab88558` (no conflict) |
| Copy | 1,252 entries, 1,202 written, 50 filtered, pre-run problems: none | the same |
| pip install | exit 0, with constraints | exit 0, with constraints |
| **Result** | **Ran 7,602 tests in 1,684 s: FAILED (failures=1, skipped=155)** (TESTED) | **Ran 7,602 tests in 1,413 s: FAILED (failures=1, skipped=155)** (TESTED) |
| The one non-ok | `test_second_supervisor_is_refused` (`tests.capture.test_supervisor_25_9g`), the known Windows capture-lock test, the only accepted non-ok | the same, and only it |
| M10A tests | 126 of 126 `ok` | 126 of 126 `ok` |
| Registry-collision check | exit 0 | exit 0 |

**Against the A0 baseline** (7,476 tests, the same single non-ok, 155 skipped): there are 126 more tests, which are
exactly the new M10A tests. There are no new failures and no new skips.

**`origin/main` after run 2.** A `git fetch origin` after run 2 left `origin/main` at `12c2f79`. Only the bot's
`db-publication-ledger` branch moved; it was not read.
