# M10A4: baseline record (metadata only)

Evidence tag: VERIFIED. Recorded 2026-12-23 with `_m10a_helpers\baseline_m10a.py` (outside the repository, reused unchanged).
Protected paths are read through `os.stat` and `os.scandir` names only. No protected file is opened, read or hashed.

## Refs

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` | `87d55cc128a7664d3cb34e0ce6512b28530983cc` | `e513671614fe912f72fd87571c70718f6345a2b4` |
| `HEAD` (`quanonic-m10a4-sec-header-skip`, after the M10A3 record commit) | `eead894cf33172add276ef8cc7b0f26b37e1a787` | `9cd935f66c892cba25a8712ab32d65258dbfb576` |

## Protected paths

| Path | Exists | Kind | Size (bytes) | Direct entries | mtime (UTC) |
|---|---|---|---:|---:|---|
| `data/marketlens.db` | yes | file | 195,997,696 |  | 2026-09-11 08:21:56 |
| `data/marketlens.db-wal` | no |  |  |  |  |
| `data/marketlens.db-shm` | no |  |  |  |  |
| `data/marketlens_corpus_v2.db` | yes | file | 205,807,616 |  | 2026-10-04 16:55:40 |
| `data/marketlens_corpus_v2.db-wal` | no |  |  |  |  |
| `data/marketlens_corpus_v2.db-shm` | no |  |  |  |  |
| `research/protected_tests` | yes | dir |  | 1 | 2026-12-17 17:17:33 |
| `research/protected_tests/ledger.jsonl` | yes | file | 633 |  | 2026-12-17 17:17:33 |
| `data/capture` | yes | dir |  | 6 | 2026-10-30 08:03:40 |
| `docs/recovery` | yes | dir |  | 2 | 2026-11-10 10:51:40 |
| `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` | yes | file | 1,124,132 |  | 2026-11-09 18:16:38 |
| `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json` | yes | file | 5,307 |  | 2026-11-10 10:51:40 |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md` | yes | file | 20,995 |  | 2026-11-10 18:20:04 |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json` | yes | file | 242,172 |  | 2026-11-10 17:35:02 |
| `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json` | yes | file | 12,048 |  | 2026-11-10 17:36:12 |

`POSTFLIGHT_HASHES.md` compares the same entries at the close of the mission.
