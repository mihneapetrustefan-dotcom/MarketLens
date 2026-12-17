# M10A2 — Baseline hashes (A0, 2026-12-15)

Recorded **2026-12-15 19:39:51 UTC** by the M10A helper `baseline_m10a.py` (stdlib only, `python -I`, outside the
repository). Protected paths are checked with `os.stat` only: no protected file was opened, read or hashed.

## 1. Code

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` (= the PR #8 merge) | `a0b676ef62f2159dcda8e1b2d9d242512127f603` | `01d48451c85689df4222658976befd9f560953b0` |
| `HEAD` after A0.4 (`M10A: post-merge mission records`) | `b614ff1d24b5a2a77c728f478617fa0c6229d96f` | `3dfc85edb46dda213217a9a726268888a1d1751a` |

## 2. Protected paths — metadata only

**Identical to the M10A final postflight** (VERIFIED, all 15 entries: existence, kind, size or direct-entry count,
mtime). In particular, `data/marketlens.db` and `data/marketlens_corpus_v2.db` are unchanged in size and mtime, there
is no `-wal` or `-shm` file, and the 5 untracked protected files (`docs/QUANT_MODELS_V4_*` ×3, `docs/recovery/`) are
unchanged; they are known exclusions (owner decision at A0, 2026-12-15), never opened or staged.

## 3. Local secret files — metadata only

`alpaca.env`, `sec_contact.env` and `db_encryption.key` exist in `$env:USERPROFILE\Documents\marketlens\_secrets\`
(checked with `os.path.isfile` / `os.stat` only; never opened).

## 4. Source files this mission expects to touch (at `b614ff1`)

Git blob id and SHA-256 of the working-tree file (line endings as checked out). Files created by the mission are not
listed here; `CHANGE_MANIFEST.md` lists every file actually changed.

| Path | Git blob id | SHA-256 (working tree) |
|---|---|---|
| `src/research_store/sec_listing.py` | `de9de218bc5b8c0923dda9e53844d712545015da` | `9f5941925995df6edd0558b6e8cd6fd62c46e2e04fea6da4372f111cb16a59c1` |
| `src/research_store/security_master.py` | `a8e6d6e526d9c4a81c425930ae666d222436a89b` | `88b7bb29882620c3ee798945ec54c16471b4b2df67b3c624b2d891abf47d1c23` |
| `src/research_store/universe_v2.py` | `ffec016c8d3b6cf5653bfebe9d0b4124475125f5` | `de2651c5c4fb4b5c8b8a2a3130fe1489a2ca458831d867e0b0bd37294fc7e504` |
| `src/research_store/bars_v2.py` | `330d6c065902fb342b1996610d4fc92e153f7f6e` | `9ef52f51170f30d7480b692d760ef32156f6e33da718d5358919493d9db7d129` |
| `src/research_store/quality_v2.py` | `017a9bc9ac9f312b05be6d1be1ad8137d7a67052` | `6ef1c7a9d9f2fa4e36fb2155bc333730283d0146d395bd9ae65b7005c11ad4e5` |
| `src/research_store/schema_v2.py` | `cb82b2b3651a122f557c97cd3471e65922c2e26f` | `95f9752f0034efc52252043ad418d973c9aaa0561ade06a4d5ef9310dbc24917` |
| `src/research_store/reader_v2.py` | `cd1b9bcec144baa7a4367e4ca8beac58e1ff2837` | `a7cdd94a7d22702686af5aeeab190f4fbb7344cf1800afc4a6e2b7c3890893bf` |
| `src/research_store/backfill_v2.py` | `e7c435e0b7f8cf01232e30ded51bb83af8163280` | `f5f513422217124a2888ff04beed1d6109e2891ba09024101e5e886d4a879d07` |
| `src/research_store/stage_gate.py` | `2d21bc11e473fd4ebff6df7f60c1eac548bdee8a` | `4871486e53d1d9836a68d7ceb4cc1fa1baf02d39608fdd066f0989dd6e95ea00` |
| `src/research_store/engine_runner.py` | `10c430312a9243769b637feb2d946e87e1d8db26` | `42fd04c8478baca48919eed4917270d252ea458958c4e56a1e5b01f490776eb1` |
| `src/research_store/writer.py` | `d97222c8c1bcdc304f11d6fc386620f03c9c5f76` | `f58b2786e312f8a87ab1fd28b481bd230a97f6f71df2e8c4ead80044a664df0c` |
| `src/research_store/owner_section.py` | `bb836fb51b4cb37f980089cd6f628f17c02f8b9a` | `b0e4a9950f0fa50cfe2d2f986ab083b1329ac009da656de6589620437e73477d` |
| `src/research_store/costs.py` | `08318b6053849c063cf3d9f2265d0196263844dc` | `d1f9ce602f41248942369b7c9a66b2c13343b5c0e1a09e7552ea70cb77f46692` |
| `src/research_store/alpaca.py` | `587d7151405c4e041658a8dc714451c86d6f0d6f` | `3946c554f15dc2af948573ae1a4ac9c7d5dd4e46e9cdadf151b4ee39bd779fb5` |
| `scripts/research_backfill.py` | `358f32bf9e4d68eb53cd7e98eb074f7d800b974e` | `2f89f8261ee3f6e95a2d320251615cecda95b06818590d8c293d7cbdb62bf6b0` |
| `scripts/research_engines.py` | `ca21d6306ebc74cf5f49a129eb553b21db4f9874` | `56b62731cbfa1d53efb6ae64260d65b823e9aaf5524ff3226a3a5456d4c7d2c9` |
| `scripts/research_data_quality.py` | `03429a331c9a85bdf0b21992c30af85a350ae9fd` | `0fa7135d10de59ee0d00980ea21dd71ae9ef5c9eea18be44ef0f821efca7a768` |
| `scripts/research_stage_gate.py` | `294fd6b308ca3c6d2965982676ac1ee5c9c34412` | `39515f4550d4445f183c799fe60dee103b6f223b6fd98640f601b491ea8034f3` |
| `docs/quanonic/research/SECURITY_MASTER_V2_DESIGN.md` | `79e8954e3c326db4e250a064b1dad29c8a7d00fc` | `9cdb20ef7a4c6470771f2caf0c71d4f5fc6a6afe88424aca2bfba4563a435d76` |
| `docs/quanonic/research/RESEARCH_STORE_DESIGN.md` | `00e3dcb6051641959ddc756da77414ec2ef3de3c` | `e6654b27eb7689f1390c99ea4b3d3cf7b6b1de2bffc354fa4c4c2eccdca2655e` |
| `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` | `b9293992ef1124882127ea56891dd1694e0dac8d` | `8826cb94a51826b33adddda4c21f874a8fe26bead34de885f520ad2c7a51fd95` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/RUNBOOK_RESEARCH_BACKFILL.md` | `61d61a7151e953c466b49202999eb3ebfb8db773` | `ab16fea9dfba279c3f6873c0c0a39ce86d5c9198e727c39a80fe7f35ee5196c1` |
| `docs/TECHNICAL_DEBT_REGISTER.md` | `df6cdebdd6563fc3b63876dcc09560ba9dc0fc43` | `d4a3e937d61bc5c6a3a23e3c15fe575c6d2afa9d86b07e61082cf0697fe29a44` |
