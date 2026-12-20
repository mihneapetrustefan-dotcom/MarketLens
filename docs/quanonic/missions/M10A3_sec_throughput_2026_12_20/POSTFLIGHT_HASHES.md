# M10A3: postflight record (metadata only)

Evidence tag: VERIFIED. Recorded 2026-12-20 16:08:04 UTC with `_m10a_helpers\baseline_m10a.py` (outside the repository, reused
unchanged), after the last code commit and before the records commit. Protected paths are read through `os.stat`
and `os.scandir` names only. No protected file is opened, read or hashed (§2.1).

**Result: identical to the A0 baseline (`BASELINE_HASHES.md`): 15 of 15 entries, 0 differences** (existence, kind,
size, direct-entry count, mtime).

## Refs

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` (unchanged since A0) | `0a9bc7ed8cf3ef597f4f6efbedcaa1ba87e6bb49` | `1876e6ed9dd38cc695f3490ffb0d8abe241fbe28` |
| `HEAD` (`quanonic-m10a3-sec-throughput`, the review-fix commit; the CI-parity head) | `a15c3dc02a854681eafffb59886584bee4e1fdc9` | `97ce4131108127fd24b6dcac50a68dbd0c329387` |

The records commit that carries this file follows `HEAD`; it changes only the mission folder.

## Protected paths

| Path | Exists | Kind | Size (bytes) | Direct entries | mtime (UTC) | vs A0 |
|---|---|---|---:|---:|---|---|
| `data/marketlens.db` | yes | file | 195,997,696 |  | 2026-09-11 08:21:56 | same |
| `data/marketlens.db-wal` | no | | | | | same |
| `data/marketlens.db-shm` | no | | | | | same |
| `data/marketlens_corpus_v2.db` | yes | file | 205,807,616 |  | 2026-10-04 16:55:40 | same |
| `data/marketlens_corpus_v2.db-wal` | no | | | | | same |
| `data/marketlens_corpus_v2.db-shm` | no | | | | | same |
| `research/protected_tests` | yes | dir |  | 1 | 2026-12-17 17:17:33 | same |
| `research/protected_tests/ledger.jsonl` | yes | file | 633 |  | 2026-12-17 17:17:33 | same |
| `data/capture` | yes | dir |  | 6 | 2026-10-30 08:03:40 | same |
| `docs/recovery` | yes | dir |  | 2 | 2026-11-10 10:51:40 | same |
| `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` | yes | file | 1,124,132 |  | 2026-11-09 18:16:38 | same |
| `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json` | yes | file | 5,307 |  | 2026-11-10 10:51:40 | same |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md` | yes | file | 20,995 |  | 2026-11-10 18:20:04 | same |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json` | yes | file | 242,172 |  | 2026-11-10 17:35:02 | same |
| `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json` | yes | file | 12,048 |  | 2026-11-10 17:36:12 | same |

## Research stores (metadata only; never opened by this check)

Size and mtime of every store under `<user>\Documents\marketlens\_research_store\` and its `sample\` folder,
compared with the record taken right after the live runs (2026-12-20 15:29 UTC): **all 8 unchanged**. The main
store `research.db` (941,887,488 bytes, last modified 2026-12-18) was never opened, and no request or write reached it
during the mission. The earlier sample stores (`research_sample.db`, `research_sample_m10a.db`, `m10a2_sample.db`,
`m10a2_sample_before.db`) are unchanged since before Part B. The three M10A3 stores (`m10a3_serial.db`,
`m10a3_parallel.db`, `m10a3_rate.db`) were created by the Part B runs and are unchanged since.

## Notes

- The 5 protected untracked files stay untracked, ignored through the local `.git/info/exclude`.
- `research/protected_tests/ledger.jsonl` (tracked) is not in any M10A3 commit (`git diff --name-only origin/main..HEAD`
  lists only the paths in `CHANGE_MANIFEST.md`).
