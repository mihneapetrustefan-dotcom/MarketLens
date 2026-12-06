# M08 — Baseline hashes (A0.7)

Baseline commit: `origin/main` = `a7a5cc75bdcb68909c1ccb563af3fd35efad1c2a` (the branch point of `quanonic-m08-hardening`).
Method: `hashes.py baseline` (helper outside the repository): SHA-256 of the **committed** content (`git show a7a5cc7:<path>`, i.e. LF-normalised where git stores LF) and the git blob id, for every tracked file M08 touches or plans to touch. The table is completed at A10 from the same commit (a commit does not change, so a later completion is still the baseline). Compare with `POSTFLIGHT_HASHES.md` through the blob id (`git hash-object` applies the same normalisation).

## 1. Files

| Path | git blob at `a7a5cc7` | SHA-256 of committed content |
|---|---|---|
| `docs/quanonic/missions/M07b_ci_parity_fix_2026_12_03/COMMIT_RECORD.md` | `4c3664e9d25bb05892e0090121407c02bfc13f08` | `965edadedc86ccb533bc076a41de63302c152ef83ee839f5e2cd8960a6609640` |
| `docs/quanonic/missions/M07_pre_merge_finalisation_2026_12_02/COMMIT_RECORD.md` | `c870d6dc4ac981d611c1709a5cdd84c9ed6abd8e` | `7850e1852fd69df0b3385ec4e4d54e869ee36c80b6a7f21408aa93d593621465` |
| `requirements.txt` | `ffcbc0df523a11e75548abc59be236d6327e379d` | `0568dc579b97f58d652372b1524d38cf22f9d28583d3dc823d5875745395ae46` |
| `scripts/version_comparison_report.py` | `eaaf1f4eb8c4c6e3e7956f2a186dadb8f49906c7` | `d90754839c68a0005ed25ebf0c8e6deeb7771fa391f68d8de694dc5a67e8b0fe` |
| `src/dashboard.py` | `9f313d522e1b7967fe289cfed67a18f7edb94a4b` | `8efef872a1dc9d37cc85a24d3ccb2c115843a2884017ea1bd551809c7bd46665` |
| `src/data_access/trading_loop_schema.py` | `7bb7d22e1d2ca0afce55793a0909f4423dcdfef6` | `087aa4aff664303bf167e941932efa540919688e350bd45dc89a1d499502284d` |
| `src/domain/trading_loop_models.py` | `6bac927ea0450c149ceb8ea9c3a2a750334c573c` | `64360a92a598cd728c3814d67295646fc6f9e51e7af6bd9e0992941184d70672` |
| `src/trading/eligibility.py` | `b7cb13bd360c15d66e5632d8428c1cbdbc129a58` | `692d5aba04121ef323e0b445457632b4506ac75571ba738d04b92851bfde1945` |
| `src/trading/repository.py` | `242c0af490c9e92a034e1ab1c1df8ac58b325988` | `7b052d9614f6068485745da6f615d30044d0ba1fc282b0bc02de781fa33b1b10` |
| `tests/safety/test_m05_protected_content.py` | `d9159af757bef77123266a66e03f166077e01652` | `1f406dcb546f234a58d3af7cbd72eb75aaa4e3d76c2f3ca9defe058feb619dce` |
| `tests/safety/test_m06_protection_v2.py` | `45f443a7c2083ca6fc336d3a1a79d8d5206869c0` | `0f33db4f22de90fa35a6d6d1fa16a12e3ef9a1ba81390928eef7e759b49b8dce` |
| `tests/safety/test_m07_loop_protected_gate.py` | `2d4ac3943dfed34ce491182181392ae2ee5e399f` | `90388b0db9aefb6d5118974efcfaccb8e3078d72ea4aa577f544efc15adf862e` |
| `scripts/migrate_unique_indexes.py` | `3b12a796d224f456b7ac24b2d68461e1271661e3` | `8585b1360aeb25cd9035c63d791dcc19ea2e56d0d9d15a3513f94e775ccab492` |
| `src/data_access/unique_index_migrations.py` | `85c4abe4696ee834e7b6b9fdf36e0799055555a5` | `088435c1d184a0037c827e403b1df21dbb30b4213ac7fa442c4298d0429d9f87` |
| `src/email_notifier.py` | `f9df54f26dbcae325edd8fef65ccbc58b2b9eb6a` | `47f8e9a62096cfb145591e9aacb83e41d3c7792583598da9dad8b80c27bcf487` |
| `.github/workflows/daily.yml` | `968d42b290a1341df5fbd78a3bdd1ed625027411` | `79a1ec12fec6610674a47a8b624c62aad7ba0b56f858ec75feb821f866b811bd` |
| `.github/workflows/pipeline.yml` | `7c4d282b502568f6b6e5789a21ccabb2b74e57ca` | `9425612a657d27e04b2bc4080a94619fed50e87476a23e6941162cf6af36690a` |
| `.github/workflows/tests.yml` | `3263d7f77874f29f2c9f15071fc0e95c55e7cd07` | `9cb0f65e9f8aef2df2d865a9a9fb187c43e47b97cb1d81769d7774eeea066b67` |
| `docs/TECHNICAL_DEBT_REGISTER.md` | `ac88860367149648a92fbf2f0550e7c958207dbb` | `f3681544a283b813ea6002dd611bbe75c113eccb09fb972987aa7f7af9cdc05a` |
| `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | `b0ca6c425881aa0301ff371c8bc967aac41becee` | `730b70e0105b8bac016853128bb109b85350f5415cddaf4a3a48a6b8a4eae138` |

The carried M07b `COMMIT_RECORD.md` append: working tree at A0 = snapshot = `837faab345b07128a218249219a5497330b5e6708b5bcd041167ee46bf2788ea` (CRLF working-tree bytes).

## 2. Protected paths — metadata only (existence, size, mtime; content never opened)

| Path | Exists | Size (B) | mtime (UTC) |
|---|---|---|---|
| `data/marketlens.db` | yes | 195,997,696 | 2026-09-11T08:21:56Z |
| `data/marketlens_corpus_v2.db` | yes | 205,807,616 | 2026-10-04T16:55:40Z |
| `research/protected_tests/ledger.jsonl` | yes | 633 | 2026-09-14T09:08:36Z |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md` | yes | 20,995 | 2026-11-10T18:20:04Z |
| `docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10_results.json` | yes | 242,172 | 2026-11-10T17:35:02Z |
| `docs/QUANT_MODELS_V4_FEATURE_ELIGIBILITY_MANIFEST_2026_11_10.json` | yes | 12,048 | 2026-11-10T17:36:12Z |
| `docs/recovery` | yes | (directory) | 2026-11-10T10:51:40Z |
| `data/capture` | yes | (directory) | 2026-10-30T08:03:40Z |
| `research/protected_tests` | yes | (directory) | 2026-09-14T09:08:36Z |
