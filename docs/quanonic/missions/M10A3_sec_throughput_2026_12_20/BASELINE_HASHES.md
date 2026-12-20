# M10A3 A0: baseline record (metadata only)

Evidence tag: VERIFIED. Recorded 2026-12-20 with `_m10a_helpers\baseline_m10a.py` (outside the repository, reused unchanged).
Protected paths are read through `os.stat` and `os.scandir` names only. No protected file is opened, read or hashed (§2.1).

## Refs

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` | `0a9bc7ed8cf3ef597f4f6efbedcaa1ba87e6bb49` | `1876e6ed9dd38cc695f3490ffb0d8abe241fbe28` |
| `HEAD` (`quanonic-m10a3-sec-throughput`, after the A0 records commit) | `23f8ad873b1cf649ac0d846caaed83ac27c8165b` | `d8aa69f98a956810914d77a1d80fa0ed4fd5da37` |

## Protected paths

| Path | Exists | Kind | Size (bytes) | Direct entries | mtime (UTC) |
|---|---|---|---:|---:|---|
| `data/marketlens.db` | yes | file | 195,997,696 | | 2026-09-11 08:21:56 |
| `data/marketlens.db-wal` | no | | | | |
| `data/marketlens.db-shm` | no | | | | |
| `data/marketlens_corpus_v2.db` | yes | file | 205,807,616 | | 2026-10-04 16:55:40 |
| `data/marketlens_corpus_v2.db-wal` | no | | | | |
| `data/marketlens_corpus_v2.db-shm` | no | | | | |
| `research/protected_tests` | yes | dir | | 1 | 2026-12-17 17:17:33 |
| `research/protected_tests/ledger.jsonl` | yes | file | 633 | | 2026-12-17 17:17:33 |
| `data/capture` | yes | dir | | 6 | 2026-10-30 08:03:40 |
| `docs/recovery` | yes | dir | | 2 | 2026-11-10 10:51:40 |
| `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` | yes | file | 1,124,132 | | 2026-11-09 18:16:38 |
| `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json` | yes | file | 5,307 | | 2026-11-10 10:51:40 |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md` | yes | file | 20,995 | | 2026-11-10 18:20:04 |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json` | yes | file | 242,172 | | 2026-11-10 17:35:02 |
| `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json` | yes | file | 12,048 | | 2026-11-10 17:36:12 |

## Notes

- `research/protected_tests/ledger.jsonl` is a **tracked** file. Its mtime is the moment of the owner-instructed fast-forward of local `main` from `3a664d7` to `49c911f` on 2026-12-17: git rewrote it during that checkout, because the file differs between those two commits. That was before this mission. It does not change between `49c911f` and this branch's `HEAD` (checked by name with `git diff --name-only`, without reading the file). M10A3 does not touch it.
- The 5 protected untracked files (`docs/QUANT_MODELS_V4_*` ×3 and the 2 files in `docs/recovery/`) stay untracked. They are ignored through the local `.git/info/exclude`; `git status --ignored` lists them as `!!`.
- `POSTFLIGHT_HASHES.md` compares the same 15 entries at the close of the mission.
