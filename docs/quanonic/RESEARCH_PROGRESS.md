# Research progress — roadmap stages M09–M13

**Purpose.** The research-progress section of the local owner view (`scripts/build_owner_dashboard.py`, M08 A9.5)
reads this file. The owner view shows one row per stage from the table below. Only rows whose *Stage* cell is
`M` followed by two digits are read.

**Status of this file.** M08 Part A created the structure. On 2026-12-06 the cells were filled with the architect's roadmap, approved by the owner (M08 Part B, owner decision P18; `OWNER_QUESTIONS.md`). A stage's scope is decided when its own mission brief is approved; the notes below are the planned scope.

**How to update.** Edit the table cells in place, for example *planned*, *in progress (since YYYY-MM-DD)*, *done
(commit `abc1234`)* or *blocked (reason)*. Keep one row per stage and keep the column order. A change here does not
change any code, workflow or published page.

| Stage | Title | Status | Updated | Notes |
|---|---|---|---|---|
| M09 | Data expansion (research stage A) | planned | 2026-12-06 | SEC EDGAR 8-K connector (official item codes as event types); Benzinga news via Alpaca; point-in-time, survivorship-free history backfill from 2015; earnings calendar; split/dividend adjustment; data-quality report; `constraints.txt` (P14); per-stage counts JSON (P15) |
| M10 | Event-type research (research stage B) | planned | 2026-12-06 | 3–5 event types (earnings, M&A, management change, bankruptcy/restructuring) against direction (abnormal return 1/3/5/10d) and volatility (move size); a stop gate per type; owner-approved backtest realism rules; a new sealed 12-month holdout (D20 treated as potentially seen) |
| M11 | Models for passing event types (research stage C) | planned | 2026-12-06 | models only for the types that pass the M10 stop gate, then a combination |
| M12 | Model promotion and capital rules | planned | 2026-12-06 | owner gates OG-1/OG-2; capital-management rules re-discussed before introduction |
| M13 | Broker connection and paper trading | planned | 2026-12-06 | IBKR via IB Gateway on a small VPS; live data plan (free Cboe One/IEX, dynamic subscriptions); paper trading including shorts; security (VPS, keys, 2FA) |
