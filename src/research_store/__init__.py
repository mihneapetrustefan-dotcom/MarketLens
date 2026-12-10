"""
src/research_store
------------------
Mission M09 (D2): the local research store and its ingestion code.

The research store is a SQLite file OUTSIDE the repository
(`$env:USERPROFILE\\Documents\\marketlens\\_research_store\\research.db`, samples in
`sample\\research_sample.db`). It is never published, never committed and never read
by the production pipeline, the public dashboard or the owner view (an optional
local-only owner-view section may show counts only).

Modules:

* `schema`      -- `research-store-v1`: tables, append-only triggers, the marker;
* `location`    -- where a store may live, and the publication/commit guards;
* `timeutil`    -- fixed-format UTC timestamps and the session calendar overlay;
* `writer`      -- the ONLY module that writes `rs_*` tables (append-only, idempotent);
* `reader`      -- read-only, point-in-time `as_of(T)` queries;
* `local_secrets` -- runtime loading of the owner's secret files (never logged);
* `rate_limit`  -- token buckets shared by every call to one vendor;
* `sec_items`, `sec_edgar`, `sec_current` -- SEC EDGAR (D8);
* `alpaca`, `alpaca_stream`, `price_source` -- Alpaca news, bars, assets, actions (D7);
* `universe`    -- `universe-v1` (D5);
* `quality`     -- `research-data-quality-v1` (A6);
* `sizing`      -- request, time and storage estimates; free-disk check by metadata.

The resumable orchestrator is `scripts/research_backfill.py` (A5) and the report runner
`scripts/research_data_quality.py` (A6); both are owner-run and never run by a workflow.

Nothing here is imported by a production stage (A7; tested).
"""
