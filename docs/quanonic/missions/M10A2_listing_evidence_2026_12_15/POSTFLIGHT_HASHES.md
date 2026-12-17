# M10A2 — Postflight hashes (close-out, 2026-12-16)

Recorded **2026-12-16 21:47:10 UTC**, before the close-out records commit, by the M10A helper `baseline_m10a.py`
(stdlib only, `python -I`, outside the repository). Protected paths are checked with `os.stat` only: no protected file
was opened, read or hashed (mission prompt §2.1).

## 1. Code

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` at the branch base (the PR #8 merge) | `a0b676ef62f2159dcda8e1b2d9d242512127f603` | `01d48451c85689df4222658976befd9f560953b0` |
| `origin/main` at close-out (moved twice by bot commits: articles archive and `docs/index.html` only) | `0c1ef12ca371fa5a1417db7e9c6bd8ee8de6dea1` | `473fbd19a1a8d189399c3ca58cfac7c90e4e0c50` |
| `HEAD` = the CI-parity head (merge of `origin/main` `0c1ef12` into the branch) | `758435ce6a5c96c41cf8078fb45d3a05aaae60fb` | `ed25d48b8e42c6cf5add9ec03633eee6aa3bdf91` |

The close-out records commit that follows changes mission-folder documents only (`COMMIT_RECORD.md`).

## 2. Protected paths — metadata only

**Identical to `BASELINE_HASHES.md` §2** (VERIFIED, all 15 entries: existence, kind, size or direct-entry count,
mtime; 11 exist, 4 do not, as at A0). In particular `data/marketlens.db` and `data/marketlens_corpus_v2.db` are
unchanged in size and mtime (last modified 2026-09-11 and 2026-10-04 UTC), there is no `-wal` or `-shm` file, and
the 5 untracked protected files (`docs/QUANT_MODELS_V4_*` ×3, `docs/recovery/` with 2 entries) are unchanged, never
opened or staged, and listed in the local `.git/info/exclude` (G1-8; never committed).

## 3. Local secret files — metadata only

`alpaca.env`, `sec_contact.env` and `db_encryption.key` exist in `$env:USERPROFILE\Documents\marketlens\_secrets\`
and are non-empty (checked with `os.path.isfile` / `os.stat` only; never opened, printed or copied).

## 4. Files that must not change (§4.3, §2.6)

`git diff origin/main...HEAD` is empty for `schema.py`, `schema_v2.py`, `sec_listing.py`, `sec_edgar.py`,
`sec_items.py`, `sec_current.py`, `actions_v2.py`, `alpaca.py`, `backfill_v2.py`, `reader_v2.py`, `bars_v2.py`
(`src/research_store/`) and for `.github/` (VERIFIED). `writer.py` changes are additive (the v3 tables and writers).
