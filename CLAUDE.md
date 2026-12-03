# CLAUDE.md — project instructions

**Identity.** Quanonic is the product brand; **MarketLens** is the technical repository. Never rename
directories, modules, packages or database names.

**Read first:** [`docs/quanonic/README.md`](docs/quanonic/README.md). Essential references:
[architecture](docs/quanonic/SYSTEM_ARCHITECTURE.md),
[data flow and workflows](docs/quanonic/DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md),
[point-in-time methodology](docs/quanonic/POINT_IN_TIME_METHODOLOGY.md),
[governance and protected data](docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md),
[testing status](docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md),
[open decisions](docs/quanonic/ARCHITECTURAL_DECISIONS_AND_OPEN_DECISIONS.md),
and the append-only [`docs/TECHNICAL_DEBT_REGISTER.md`](docs/TECHNICAL_DEBT_REGISTER.md).

## Research correctness
- Point-in-time always: features use only what was knowable at the cutoff; labels and outcomes only evaluate.
- Never impute; exclude with a named reason. Fail closed.
- A change of meaning is a new version beside the old one (`pit-session-v1`, outcome `v2`, …); never
  rewrite historical labels, outcomes, canonical identities or fingerprints.
- Mandatory baselines; synthetic-fixture success is not evidence of real-market value.

## Protected data — never open, query, parse, hash, copy into fixtures or modify
`data/marketlens.db`, `data/marketlens_corpus_v2.db`, `research/protected_tests/ledger.jsonl`,
D20 predictors/labels/windows (`market.return_60d`, d20), and the T6B, T7, V4 and run #19 artifacts or
any historical/recovery database. Metadata (size, mtime) only. Always pass `--db` to a disposable
copy when running scripts. **Do not run the unrestricted test suite on a machine holding these files.**

## Git and production
- Preserve all uncommitted work. No commit, push, pull, merge, rebase, reset, stash, checkout, branch
  switch, discard or clean without the owner's explicit instruction. Use `git --no-optional-locks` to inspect.
- Never push `backup-before-redact`.
- No deployment, publication, workflow run or dispatch; never enable `QUANT_PIT_PATH` yourself; never
  change secrets, permissions or branch protection.

## Execution
- No broker connection, orders, or paper/live sessions. Never set `MARKETLENS_ALLOW_REAL_ORDERS`,
  `IBKR_PAPER_ORDERING_ENABLED` or `IBKR_ENVIRONMENT=live`. Never change execution or risk permissions.

## Reporting standards
- No secrets, credentials, account identifiers or personal data in outputs, files or commits.
- Report only tests that actually ran here (command, count, skips); label older results as historical.
- Always distinguish **implemented**, **experimental/opt-in**, **deployed** (committed and running on
  GitHub) and **not audited**. Nothing is deployed until it is committed and scheduled.
- Use the evidence tags VERIFIED / TESTED / REPORTED / FIXTURE / NOT VERIFIED / OWNER DECISION.
- Record findings by appending to the technical debt register; never edit historical reports.
- Never decide on the owner's behalf; list the decision instead.
