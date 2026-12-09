# Developer setup and environment

> Canonical page for: supported environment, virtual environment, dependency installation,
> configuration basics, local conventions, repository layout and common commands.
> Paths use placeholders: `<project>` is the repository root (the folder that contains `src/`,
> `scripts/`, `tests/`). No personal paths or credentials appear here.

## 1. Supported environment

| Component | Version / note | Evidence |
|---|---|---|
| OS | Windows 11 (development); `ubuntu-latest` in CI | VERIFIED (`tests.yml`) |
| Python | **3.12.x** (3.12.10 locally; CI `python-version: '3.12'`) | VERIFIED |
| Git | Git for Windows; note that its installer sets `core.autocrlf=true` at system scope | VERIFIED on this laptop |
| Shells | PowerShell (primary) and Git Bash | REPORTED |
| Editor | VS Code (no project `.vscode/` folder) | VERIFIED |
| Claude Code | desktop app; project instructions in `CLAUDE.md` | VERIFIED |
| GitHub CLI | optional, used by workflows (`gh release …`) | VERIFIED |

## 2. Repository layout

| Path | Contents |
|---|---|
| `src/` | library code (28 packages + 45 legacy top-level modules) |
| `scripts/` | 73 stage, research, audit and operations CLIs |
| `tests/` | `unittest` suite, 228 test modules (6,639 tests by static count) |
| `.github/workflows/` | 27 workflow files (26 committed) |
| `docs/` | 149 legacy reports + `docs/quanonic/` (this suite) + `docs/index.html`, `docs/signals.html` |
| `config/` | `capture_universe_v1.json` (byte-pinned, LF), `parent_universe_v1.json` |
| `deploy/windows/capture_task.ps1` | Windows scheduled task for capture |
| `research/protected_tests/ledger.jsonl` | protected D20 ledger — never open |
| `data/` | gitignored databases and capture store; git-tracked `data/archives/` |
| `run_daily.py`, `run_weekly_backfill.py`, `test_email_setup.py` | root entry points |

## 3. Virtual environment

A venv contains absolute paths; never copy one between machines — rebuild it.

```powershell
cd "<project>"
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -c constraints.txt
```

`requirements.txt` pins the packages the code imports. Since M09 (P14), `constraints.txt` pins the whole
resolved set (transitive packages included, `certifi` and `tzdata` deliberately left current), and every
workflow installs with `-c constraints.txt`. Earlier text, kept for history: `requirements.txt` pinned the
top-level packages only: `feedparser==6.0.14`, `pandas==3.0.5`, `yfinance==1.7.0`, `requests==2.34.2`. The full transitive set of the reference environment (33
packages) was recorded in the migration handover's `environment_pip_freeze.txt`. Installing packages
contacts PyPI; do it only when intended. `src/modeling` and the point-in-time modules use only the
standard library. [VERIFIED: `requirements.txt`]

## 4. Configuration basics

* Local runs read variables from the process environment; there is no `.env` loader requirement and
  no `.env` file exists. `.env.example` lists names with placeholders.
* API keys are optional for local development; collectors no-op without them.
* **Never** set the execution permission variables. Full catalogue:
  [CONFIGURATION_AND_INTEGRATIONS.md](CONFIGURATION_AND_INTEGRATIONS.md).

## 5. Local development conventions

1. **Dry run by default.** Stage scripts write only with `--apply`.
2. **Always pass `--db`** to a disposable copy; never point a script at `data/marketlens.db`,
   `data/marketlens_corpus_v2.db` or the capture store (see
   [SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md](SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md)).
3. **Never impute; version every change of meaning;** never rewrite historical labels or outcomes.
4. **Append-only register.** Record findings in `docs/TECHNICAL_DEBT_REGISTER.md` by appending.
5. **Two import conventions** (TD-10): quantitative code uses `from src.x import …` from the
   repository root; legacy modules need `PYTHONPATH=src`.
6. **No Git state changes** (commit, push, branch switch, stash, reset, clean) without the owner.
7. Use `git --no-optional-locks status` for read-only inspection.

## 6. Common commands

Verified against current CLIs. They are listed for orientation; read
[OPERATIONS_AND_RUNBOOKS.md](OPERATIONS_AND_RUNBOOKS.md) for the classification of each before use.

| Purpose | Command | Class |
|---|---|---|
| Repository state | `git --no-optional-locks status --porcelain` | read-only |
| Dry run of a stage on a copy | `.\.venv\Scripts\python.exe scripts\fuse_events.py --db <copy.db>` | read-only on the copy |
| Model eligibility listing | `.\.venv\Scripts\python.exe scripts\promote_model.py --db <copy.db> --list` | read-only on the copy |
| Capture status | `.\.venv\Scripts\python.exe scripts\capture_status.py --json` | read-only (reads the capture store) |
| Adaptive layer status | `.\.venv\Scripts\python.exe scripts\adaptive_status.py --json` | read-only |
| Full test suite | `python -m unittest discover -s tests -t .` | **NOT safe on a machine holding protected data** — see [TESTING_AND_QUALITY_ASSURANCE.md](TESTING_AND_QUALITY_ASSURANCE.md) |

## 7. Claude Code continuity

Future sessions start from `CLAUDE.md` and [README.md](README.md). Project memory notes, if any, are
private and live outside the repository; they must not be copied into it.
