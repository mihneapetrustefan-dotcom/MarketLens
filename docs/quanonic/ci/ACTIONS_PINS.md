# GitHub Actions pins (manifest)

Every `uses:` in `.github/workflows/*.yml` is pinned to a full 40-hex commit SHA with its major tag as a comment.
This file lists every pinned SHA; `tests/safety/test_m08_actions_manifest.py` fails if a workflow uses a SHA that is
not listed here (or a listed SHA has no row), and `tests/safety/test_m05_action_pinning.py` fails if any `uses:` is not
pinned to the SHA of its action.

**How a SHA is resolved** (read-only, no token): `git ls-remote https://github.com/<action>.git refs/tags/<tag>
refs/tags/<tag>^{}` — if a peeled (`^{}`) line is returned the tag is annotated and the peeled SHA is the commit;
otherwise the tag is lightweight and names the commit directly. Then the action's `action.yml` at that SHA is read
(`https://raw.githubusercontent.com/<action>/<sha>/action.yml`) for `runs.using`, and the SHA is confirmed to be a
commit object (`GET https://api.github.com/repos/<action>/git/commits/<sha>` → 200).

## Current pins (M08, 2026-12-04; owner decision D-M08-10)

| Action | Version | Commit SHA | `runs.using` at that SHA | Tag type | Uses | Release notes |
|---|---|---|---|---|---|---|
| `actions/checkout` | v7.0.1 (`# v7`) | `3d3c42e5aac5ba805825da76410c181273ba90b1` | `node24` | lightweight | every workflow except the retired `migrate_db_to_release.yml` (no steps that use actions) | https://github.com/actions/checkout/releases/tag/v7.0.1 |
| `actions/setup-python` | v7.1.0 (`# v7`) | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | `node24` | lightweight | the same workflows | https://github.com/actions/setup-python/releases/tag/v7.1.0 |
| `actions/upload-artifact` | v7.0.2 (`# v7`) | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | `node24` | lightweight | `pipeline.yml`, `version_comparison.yml` | https://github.com/actions/upload-artifact/releases/tag/v7.0.2 |

`actions/download-artifact` is not used.

## Previous pins (M05, 2026-12-01; replaced in M08)

| Action | Version | Commit SHA | `runs.using` |
|---|---|---|---|
| `actions/checkout` | v4.4.0 (`# v4`) | `11d5960a326750d5838078e36cf38b85af677262` | `node20` |
| `actions/setup-python` | v5.6.0 (`# v5`) | `a26af69be951a213d495a4c3e4e4022e16d87065` | `node20` |
| `actions/upload-artifact` | v4.6.2 (`# v4`) | `ea165f8d65b6e75b540449e92b4886f43607fa02` | `node20` |

## Breaking changes between the previous and current versions, and why they do not affect these workflows

Read from each project's release notes (GitHub releases, 2026-12-04) and from a diff of `action.yml` at both SHAs.

| Action | Change | Effect here |
|---|---|---|
| checkout v5.0.0 | runtime `node24`; runners must be ≥ v2.327.1 | GitHub-hosted runners only; none self-hosted |
| checkout v6.0.0 | **credentials are persisted to a separate file** (under `$RUNNER_TEMP`, wired in through an `includeIf` entry in the repository's git config) instead of `.git/config` itself | every authenticated git command in these workflows runs in the checked-out workspace: the dashboard / archive commits (`git push` in `daily.yml`, `pipeline.yml`, `rebuild_dashboard.yml`, …) and the ledger push (`src/pipeline/db_publication.py` `GitLedger` runs `git -C <workspace>`). No step reads the token from `.git/config` (`extraheader`: no occurrence), clones a second copy, uses a container or a worktree. `persist-credentials` is not set in any existing workflow (default `true`, unchanged); only the new, manual `alert-selftest.yml` (A7) sets it to `false`, because it runs no git command. **Expected to work unchanged; provable only on GitHub** (`POST_MERGE_WATCH.md`) |
| checkout v6.0.1 / v6.0.2 / v6.0.3 | worktree support for the credential file; tag handling; SHA-256 repositories | none used |
| checkout v7.0.0 (and the v5.1.0 / v6.1.0 backports, marked BREAKING) | refuses to check out a **fork's pull-request code** under `pull_request_target` and `workflow_run` unless explicitly allowed | no workflow uses `pull_request_target` or `workflow_run` (`tests.yml` uses `pull_request`) |
| checkout v7.0.0 / v7.0.1 | ESM module; input validation fixes | `action.yml` inputs identical to v4.4.0 (diff: only `using`); no `with:` is passed to checkout in any existing workflow (the new `alert-selftest.yml` passes only `persist-credentials: false`) |
| setup-python v6.0.0 | runtime `node24` (runner ≥ v2.327.1) | as above |
| setup-python v7.0.0 | removed the `pip-install` input; removed end-of-life Python versions | the only input used is `python-version: '3.12'` (supported) |
| setup-python v7.1.0 | new optional inputs `mirror`, `mirror-token` (defaults = the previous source) | not used |
| upload-artifact v5.0.0 / v6.0.0 | `node24` (v6 makes it the default runtime) | as above |
| upload-artifact v7.0.0 | ESM; new optional input `archive` (default `true` = zipped, as before) | inputs used: `name`, `path` (directories), `retention-days`; behaviour unchanged |

No `with:` input or step had to change. Validation: `actionlint` 1.7.12 (`actionlint-py` 1.7.12.25, installed in a
tool venv outside the repository; shellcheck and pyflakes integrations not enabled) reports exactly one finding, the
same one at the baseline `a7a5cc7`: `pipeline.yml:75:19: string should not be empty [syntax-check]` (an empty choice
in a `workflow_dispatch` input, inside the frozen `on:` block; not changed by M08, recorded in the register).
