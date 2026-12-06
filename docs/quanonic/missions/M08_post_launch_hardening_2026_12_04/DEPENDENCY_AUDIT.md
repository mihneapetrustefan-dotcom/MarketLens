# M08 A4 — Dependency audit (O-M07b-1)

## 1. The numpy pin

| Item | Value | Evidence |
|---|---|---|
| Owner decision | O-M07b-1: pin `numpy` explicitly — APPROVED (supersedes the M07b answer "keep it transitive") | OWNER DECISION |
| Latest green `tests.yml` on `main` | run `47186928085` (push of `c85f2f8b74`, 2026-12-03T19:36:50Z), job `144541371356` | REPORTED (public run listing, read without a token) |
| numpy in that run's log | **not read**: `gh` is missing (blocker B-1) and the log endpoint returns 403 without a token | **NOT VERIFIED** |
| numpy in the owner's saved CI log (`job-logs.txt`, outside the repository; the PR run of 2026-12-03 17:17Z, same `requirements.txt` minus PyYAML) | `numpy-2.5.5` ("Successfully installed …") | REPORTED |
| numpy in a fresh install of `requirements.txt` (M08 CI-parity venv, Python 3.12, 2026-12-04) | `numpy==2.5.5` | TESTED |
| numpy in the development `.venv` | 2.5.2 (stale; not what CI installs) | VERIFIED (metadata) |
| **Pinned** | `numpy==2.5.5` (appended to `requirements.txt`, CRLF like the rest of the file, with a dated comment) | — |

The pin changes nothing that CI installs today (both observed resolutions are 2.5.5). When `gh` is available (B-1),
Part B confirms the version from the latest green run's log; if it differs, that is reported, not silently changed.

Guards: the M07b import-coverage guard (`tests/safety/test_m07b_requirements_cover_imports.py`) is **unchanged** and
still passes; numpy now resolves to a listed distribution directly, and its `PROVIDED_BY = {"numpy": "pandas"}`
mapping stays accurate (pandas still declares numpy as a hard dependency). New: `tests/safety/test_m08_dependency_pins.py`
(numpy pinned exactly; every requirement line an exact `==` pin; the M07b guard still covers numpy with and without
the numpy line). TESTED: M07b guard + the new module + M08 tests, 47 tests OK in the dev copy.

## 2. Audit of every other dependency (nothing else pinned — brief A4.4)

Top-level requirements: all six lines are exact `==` pins. The table therefore covers the **transitive** packages that
`pip install -r requirements.txt` installs without a pin (from `pip show` in the fresh venv; CI column from the owner's
saved CI log, 2026-12-03).

| Package | Current spec | Pulled in by | Fresh venv 2026-12-04 | CI 2026-12-03 | Risk | Recommendation |
|---|---|---|---|---|---|---|
| feedparser, pandas, yfinance, requests, PyYAML, numpy | `==` (top level) | — | 6.0.14 / 3.0.5 / 1.7.0 / 2.34.2 / 6.0.3 / 2.5.5 | same (PyYAML absent then) | low | keep |
| python-dateutil | unpinned | pandas | 4.0.0 | 4.0.0 | medium: date parsing feeds point-in-time logic | owner question O-M08-3: pin with a constraints file |
| tzdata | unpinned | pandas, python-dateutil | 2026.6 | 2026.6 | low–medium: time-zone rules change with releases (expected) | keep unpinned (needs to track real tz changes) |
| pytz | unpinned | yfinance | 2026.6 | 2026.6 | low | keep unpinned |
| certifi | unpinned | requests, curl_cffi | 2026.11.20 | 2026.11.20 | low (CA bundle should stay current) | keep unpinned |
| charset-normalizer | unpinned | requests | 3.5.3 | 3.5.3 | low | O-M08-3 (constraints) |
| idna | unpinned | requests | **3.21** | **3.20** | low; **already drifted between two days** | O-M08-3 (constraints) |
| urllib3 | unpinned | requests | 2.8.0 | 2.8.0 | medium (HTTP behaviour, security fixes) | O-M08-3 (constraints; review on each security release) |
| feedparser-sgmllib | unpinned | feedparser | 2.1.0 | 2.1.0 | low | O-M08-3 |
| beautifulsoup4, soupsieve, typing_extensions | unpinned | yfinance (→ bs4) | 4.15.0 / 4.1.4 / 4.16.0 | same | low (yfinance is reached only by manual `run_backtest.yml`) | O-M08-3 |
| curl_cffi, cffi, pycparser | unpinned | yfinance | 0.17.0 / 2.1.1 / 3.12 | same | low–medium (native wheels) | O-M08-3 |
| lxml, multitasking, peewee, platformdirs, protobuf, websockets | unpinned | yfinance | 6.2.1 / 0.0.13 / 4.5.3 / 4.14.9 / 7.36.2 / 17.4 | same | low | O-M08-3 |

Development `.venv` drift (information): numpy 2.5.2 and idna 3.19 there, vs 2.5.5 and 3.21 in a fresh install.
