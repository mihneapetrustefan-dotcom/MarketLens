# M10A — Baseline hashes

Recorded by the mission helper `baseline_m10a.py` (stdlib only, `python -I`, outside the repository, in
`$env:USERPROFILE\Documents\marketlens\_m10a_helpers\`). Protected paths are checked with `os.stat` only: no protected
file was opened, read or hashed (mission prompt §2.1).

**Timing (stated plainly).** The A0 preflight on 2026-12-13 recorded the refs, the status and the snapshot below. The
protected-path metadata in §3 was recorded later, on **2026-12-13 15:06:47 UTC**, before the Part A commit. It is
**identical, entry by entry, to the M09 postflight record** (`../M09_data_expansion_2026_12_08/POSTFLIGHT_HASHES.md` §2;
VERIFIED), so the protected paths are unchanged since M09.

## 1. Preflight (A0, VERIFIED)

| Item | Value |
|---|---|
| Branch at A0 | `quanonic-m09-data-expansion` at `c46da3d72bdcc704faf6399807d0b153ce92d9f9` (author and committer `…@users.noreply.github.com`) |
| Uncommitted at A0 | only `M09/CHECKPOINT.md` and `M09/COMMIT_RECORD.md`, plus the 5 never-staged protected untracked files (3 `docs/QUANT_MODELS_V4_*`, 2 under `docs/recovery/`) |
| Snapshot | `$env:USERPROFILE\Documents\marketlens\_snapshots\M10A_preflight_20261213T093046Z\` |
| Snapshot `CHECKPOINT.md` | SHA-256 `3f0b3e780f8a7fc34b7b8088a06013639ecd370e7358c84fce89a0842f646d56`, 14,042 B (equal to the working copy) |
| Snapshot `COMMIT_RECORD.md` | SHA-256 `8d04b26f09006e7a49706b8ac9cece1f1be451ce7a3c6f905a894e153d5a29c3`, 10,105 B (equal to the working copy) |
| `git fetch origin` | `origin/main` = `f7fae48` |
| Branch creation | `git switch -c quanonic-m10a-research-framework origin/main`: exit 0, the two M09 files carried over, **no stash needed** |
| Carried rows (E15) | commit `babd5b4` `M09 records: post-merge rows (carried into M10A)`, 2 files, noreply author and committer |

## 2. Code

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` (branch base) | `f7fae485c3da1f352035836eb74d3bbbc1f382a6` | `1166ba05be7dcdf2f7530440849602dcc43a2cdb` |
| `HEAD` after A0 (`babd5b4`) | `babd5b4406547ea5c839677dfe7865d55b2e697f` | `43d17fb64ab81d56e2ded895947764ee5a17857b` |

## 3. Protected paths — metadata only (`os.stat`)

| Path | Exists | Kind | Size (B) / direct entries | mtime (UTC) |
|---|---|---|---:|---|
| `data/marketlens.db` | yes | file | 195,997,696 | 2026-09-11 08:21:56 |
| `data/marketlens.db-wal` | no | | | |
| `data/marketlens.db-shm` | no | | | |
| `data/marketlens_corpus_v2.db` | yes | file | 205,807,616 | 2026-10-04 16:55:40 |
| `data/marketlens_corpus_v2.db-wal` | no | | | |
| `data/marketlens_corpus_v2.db-shm` | no | | | |
| `research/protected_tests` | yes | dir | 1 | 2026-09-14 09:08:36 |
| `research/protected_tests/ledger.jsonl` | yes | file | 633 | 2026-09-14 09:08:36 |
| `data/capture` | yes | dir | 6 | 2026-10-30 08:03:40 |
| `docs/recovery` | yes | dir | 2 | 2026-11-10 10:51:40 |
| `docs/recovery/TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json` | yes | file | 1,124,132 | 2026-11-09 18:16:38 |
| `docs/recovery/TD29_TD30_BUILD_REPORT_2026_11_10.json` | yes | file | 5,307 | 2026-11-10 10:51:40 |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md` | yes | file | 20,995 | 2026-11-10 18:20:04 |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json` | yes | file | 242,172 | 2026-11-10 17:35:02 |
| `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json` | yes | file | 12,048 | 2026-11-10 17:36:12 |
