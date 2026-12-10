# M09 — Baseline hashes

Recorded 2026-12-08 13:35 UTC by the mission helper `baseline_m09.py` (stdlib only, `python -I`, outside the
repository). Protected paths are checked with `os.stat` only: no protected file was opened, read or hashed
(mission prompt §2.1). POSTFLIGHT_HASHES.md repeats the same record at the end of each part.

## 1. Code baseline

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` (branch base) | `3887c45c75f6b32948206de7257de24c53f2e7c8` | `dac57268c8c5708f0f81f756d4a19a298f04ff63` |
| `HEAD` after A0.6 (`387026f`, the carried M08 rows) | `387026fb86631ea3adbb7e66c698787bb0243f92` | `c909ef4acc0acaa4b8d2ae5d695939d02f3d687d` |

The tree id covers every tracked file: the blob of any path at the baseline is `git rev-parse <tree>:<path>`.

## 2. Protected paths — metadata only (existence, size, mtime; content never opened)

| Path | Exists | Kind | Size (B) / direct entries | mtime (UTC) |
|---|---|---|---|---|
| `data/marketlens.db` | yes | file | 195,997,696 | 2026-09-11 08:21:56 |
| `data/marketlens.db-wal`, `-shm` | no | — | — | — |
| `data/marketlens_corpus_v2.db` | yes | file | 205,807,616 | 2026-10-04 16:55:40 |
| `data/marketlens_corpus_v2.db-wal`, `-shm` | no | — | — | — |
| `research/protected_tests/` | yes | dir | 1 entry | 2026-09-14 09:08:36 |
| `research/protected_tests/ledger.jsonl` | yes | file | 633 | 2026-09-14 09:08:36 |
| `data/capture/` | yes | dir | 6 entries | 2026-10-30 08:03:40 |
| `docs/recovery/` | yes | dir | 2 entries | 2026-11-10 10:51:40 |
| `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` | yes | file | 1,124,132 | 2026-11-09 18:16:38 |
| `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json` | yes | file | 5,307 | 2026-11-10 10:51:40 |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md` | yes | file | 20,995 | 2026-11-10 18:20:04 |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json` | yes | file | 242,172 | 2026-11-10 17:35:02 |
| `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json` | yes | file | 12,048 | 2026-11-10 17:36:12 |

## 3. A0 carry-over

The two M08 records were copied to `$env:USERPROFILE\Documents\marketlens\_snapshots\M09_preflight_20261208T132954Z\`
before the branch switch (VERIFIED, SHA-256 equal):

| File | SHA-256 |
|---|---|
| M08 `CHECKPOINT.md` | `6d3ca88347c825a2b5e6141f5cc404973858879791c90b27b6474dc5de0b258d` |
| M08 `COMMIT_RECORD.md` | `564d0e691094da190f1c57e75874c05f2a1c5bd77261bd41c2bb73dd3a324f9c` |

After `git switch -c quanonic-m09-data-expansion origin/main` both working copies still had these digests
(VERIFIED); they were committed alone as `387026f`.
