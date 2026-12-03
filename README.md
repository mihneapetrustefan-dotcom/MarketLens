# MarketLens (Quanonic)

**Start here: [`docs/quanonic/README.md`](docs/quanonic/README.md)** — architecture, data flow, point-in-time
methodology, governance and protected data, testing status, operations, current status and open decisions.
Documentația completă a proiectului (Quanonic / MarketLens) se află în `docs/quanonic/`.

MarketLens collects financial news and market data, turns them into point-in-time research observations,
features, models, signals, outcomes, attribution and memory, and publishes a dashboard. The scheduled stages run
as GitHub Actions workflows; the database is published as a release asset, never committed to git.

## Safety rules (read before running anything)

* Never open, query or modify `data/marketlens.db`, `data/marketlens_corpus_v2.db`, `research/protected_tests/`
  or any historical/recovery database. Every script requires `--db <path>`: pass a **disposable copy**.
* No broker connection, no orders, no paper or live session from this repository.
* The canonical rules are in [`CLAUDE.md`](CLAUDE.md) and
  [`docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md`](docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md).

## Where things are

| Topic | Page |
|---|---|
| Workflows and schedules (all of them, with their real times) | [`docs/quanonic/DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md`](docs/quanonic/DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md) |
| How the database is stored and published | [`docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md`](docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md) |
| Running a stage on a copy | [`docs/quanonic/OPERATIONS_AND_RUNBOOKS.md`](docs/quanonic/OPERATIONS_AND_RUNBOOKS.md) |
| Tests (hermetic only) | [`docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md`](docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md) |
| Known defects and their history (append-only) | [`docs/TECHNICAL_DEBT_REGISTER.md`](docs/TECHNICAL_DEBT_REGISTER.md) |

The previous body of this file (the original Romanian setup guide, last updated at "Faza 17") described a system
that no longer exists in several places (schedules, a `weekly_backfill.yml` workflow, a database stored in the
repository). It is preserved verbatim in git history (commit `3ef3be8`, `README.md`). See
[`docs/quanonic/M04_DOCUMENTATION_CORRECTIONS.md`](docs/quanonic/M04_DOCUMENTATION_CORRECTIONS.md) (QB-209).
