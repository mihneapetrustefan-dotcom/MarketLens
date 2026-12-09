# M09 — Postflight hashes (Part A)

Recorded 2026-12-09 10:14 UTC, just before the Part A commit, by the mission helpers `baseline_m09.py` and
`changeset_blobs_m09.py` (stdlib only, `python -I`, outside the repository). Protected paths are checked with `os.stat`
only: no protected file was opened, read or hashed (mission prompt §2.1). Part B repeats this record at its end.

## 1. Code

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` | `8ba69b9ed6e7ed76a77fa51e5df92d8cddeb26c8` | `a67ccff7fc33d3b58beddbe6e40520b0bd3448a3` |
| `HEAD` before the Part A commit (`387026f`) | `387026fb86631ea3adbb7e66c698787bb0243f92` | `c909ef4acc0acaa4b8d2ae5d695939d02f3d687d` |
| CI-parity snapshot of the staged index (run 2, dangling, see `evidence/A11_CI_PARITY.md`) | `b5f675d4ee2b06d45408a3a543b89f27a3c64094` | merged with `origin/main`: `7a686a3a98dc61d7fbdc5f34cac560f9e05fa85d` |

The remote `main` was read with `git ls-remote origin refs/heads/main`: `8ba69b9` (VERIFIED). It moved from the branch base
`3887c45` by 6 bot commits that change only `data/archives/articles_2026-10.jsonl.gz` and `docs/index.html`; no Part A
path. The branch is not merged with it in Part A (the sync is B5).

## 2. Protected paths — metadata only

**Identical to `BASELINE_HASHES.md` §2** (VERIFIED, entry by entry, on 2026-12-08 and again on 2026-12-09): the same existence, kind, size or direct-entry
count, and mtime for all 15 entries. `data/marketlens.db` 195,997,696 B and `data/marketlens_corpus_v2.db`
205,807,616 B, with mtimes 2026-09-11 08:21:56 and 2026-10-04 16:55:40 UTC; no `-wal` or `-shm` file; the 5 untracked
protected files unchanged and never staged.

## 3. The Part A change set

The git blob id of every path in the Part A commit, as git stores it (`git hash-object`, with the repository's clean
filters). This file is the one path not listed, because it cannot hold its own id. Anyone can check a row with
`git rev-parse <commit>:<path>`; the check after the commit is recorded in `COMMIT_RECORD.md`.

137 paths:

| Path | Git blob id |
|---|---|
| `.github/workflows/alert-selftest.yml` | `c38a5aab288f770a924f010f32acc9a2e815b3d5` |
| `.github/workflows/archive_articles.yml` | `ccd9694ebc46216c4dac3464edcac69070eb1654` |
| `.github/workflows/backfill_article_entities.yml` | `0e10b446df8589ebeafe212e70699b435c61f584` |
| `.github/workflows/bootstrap_db_publication.yml` | `2f5dc666039f98abd523f8cb39d14bb54b1c7eb6` |
| `.github/workflows/build_event_studies.yml` | `b3e6b38fffe712dbd5a16b9a6f0142a6da286c01` |
| `.github/workflows/build_research_observations.yml` | `ff8ee5af9fd5fda9bffb12aee26f7b1c521c4673` |
| `.github/workflows/cache_price_candles.yml` | `cb9a3e851ffee2ec00fb42c76b953cd858aa2b9d` |
| `.github/workflows/compute_features.yml` | `8d3d06df1f80b2ad759d39b75bf324c7160eabb5` |
| `.github/workflows/daily.yml` | `e33bde82d9f4230a46ecb58dc389aff7a7b8611f` |
| `.github/workflows/evaluate_portfolio_risk.yml` | `6ea9df32e7b683673502bc70d517b011b31a7700` |
| `.github/workflows/evaluate_signals.yml` | `911c2bc74d2468450d75c0c7489b01592a5220ff` |
| `.github/workflows/fuse_events.yml` | `b45be56315dd255db4c11364272ff001606c2003` |
| `.github/workflows/generate_signals.yml` | `3cb8cc8910fad4a5d98f226506231195aad01224` |
| `.github/workflows/migrate_phase1.yml` | `64fa3ff1b08982a6735b24adde56a223af9188c0` |
| `.github/workflows/monthly_backfill.yml` | `64fa3ff1b08982a6735b24adde56a223af9188c0` |
| `.github/workflows/pipeline.yml` | `e6dbb174fb9253364c2697642bd1e9e835c6f617` |
| `.github/workflows/populate_events.yml` | `8298da29008e98468ffd1789c68db6ef0a8f4c39` |
| `.github/workflows/predict.yml` | `671785e4bf6b665486059aded4d9a91b64d3e879` |
| `.github/workflows/rebuild_dashboard.yml` | `e63d5badc8b8bd6bc667dfd6340ded5bdbb5fb8a` |
| `.github/workflows/reduce_db_size.yml` | `b6a3193375c606b04e5590df4d8043b4d1643464` |
| `.github/workflows/run_backtest.yml` | `d3d0a373a8f3783840ec42ad717852dd12cd78aa` |
| `.github/workflows/run_paper_session.yml` | `865e23277224cd69413302bf9ba3f75261fbe00a` |
| `.github/workflows/run_trading_loop.yml` | `fe7b2afb6d32394c196314a530b1fd49b9c9bc94` |
| `.github/workflows/test_email.yml` | `b46599d4bb6725e3254504fb24ff5651a01e2b89` |
| `.github/workflows/tests.yml` | `d53d4a4c466808bd0d7314bf2c1af7bc1590d743` |
| `.github/workflows/train_models.yml` | `ac645fb67387c05ea1f6f631c78ce64f22c52b0c` |
| `.github/workflows/verify_phases.yml` | `f6e4400e677205c4fbe454aca4c289884a613c5a` |
| `.github/workflows/version_comparison.yml` | `ce9687680e6883f2831a8633c8d6a2e15cfea313` |
| `.gitignore` | `043d401460b03554d301325c1ef53f8b47e9a037` |
| `constraints.txt` | `50d8072ed2f7d8ac4152a7632a5a18cb084607ae` |
| `docs/TECHNICAL_DEBT_REGISTER.md` | `221f02950627662b5c95525fe655b34bea4ceada` |
| `docs/quanonic/DATA_ARCHITECTURE_AND_SCHEMA_CATALOG.md` | `32d8a5fef05435e976ab33ecc708ced810369c70` |
| `docs/quanonic/DATA_FLOW_AND_PIPELINE_ARCHITECTURE.md` | `a7e3b32a04dd9d6305c37ab4e3dbb261300503d5` |
| `docs/quanonic/DEVELOPER_SETUP_AND_ENVIRONMENT.md` | `2cb3a826a9d3b49467a5ddb4237275530fd8287a` |
| `docs/quanonic/README.md` | `32ea1ab74bd144841fbca5853a7616d796932c34` |
| `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | `b08230d87de9e2f0158e20aac2efd5577f94ecc6` |
| `docs/quanonic/missions/M03_writers_and_data_correctness_2026_11_20/REGRESSION_REPORT.md` | `54d0c19635560e9bf7adb0b78aea54a2db9fe793` |
| `docs/quanonic/missions/M04_models_signals_orchestration_2026_11_30/REGRESSION_REPORT.md` | `b48606709af6e9deae276c5623191387f35a4162` |
| `docs/quanonic/missions/M05_real_data_and_release_preparation_2026_12_01/CHANGE_MANIFEST.md` | `979496d11ec9aa130e11ae04d693630e4c0f2f26` |
| `docs/quanonic/missions/M05_real_data_and_release_preparation_2026_12_01/CHECKPOINT.md` | `7c5709efdab2553d809230495a76c929ea4a579b` |
| `docs/quanonic/missions/M05_real_data_and_release_preparation_2026_12_01/REGRESSION_REPORT.md` | `1d45be72b4dd7392d33fe13ed50e4c22ef65d670` |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/RUNBOOK_UNIQUE_INDEXES.md` | `1c8647df8e20cb725344ca47e2538a9eb215a7f1` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/BASELINE_HASHES.md` | `bf7aa86031f8b0a37812b6b89559a796c08325dd` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/CHANGE_MANIFEST.md` | `d752d3a8dbfb0e93e93b41482255e22c4d587f85` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/CHECKPOINT.md` | `a997bc9b1a54605cfac70f29ee6f996ebf5dde2f` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/COMMIT_RECORD.md` | `2c8bd0d8c2fca4fcf6f868d93b3ed05b6e60a432` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/LEGACY_HEALTH.md` | `77b4a6186c49f52c6c1200d3307be3a062922640` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/MISSION_PROMPT.md` | `8a4a4a22805840a2b83e3ab8ab925afaf7cfe72b` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/OWNER_QUESTIONS.md` | `a8f1e46d12b9f77273e4405e3b245b8a0182d532` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/PROPOSAL_PLAINTEXT_ASSET_DELETION.md` | `afe29836d5f9ff68f32580270c0eed26dcad7704` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/RUNBOOK_DB_ENCRYPTION_KEY.md` | `3ac157e2c5f784de5721616785e9f50277087b31` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/RUNBOOK_RESEARCH_BACKFILL.md` | `9f424a6842997b82a1d32038688340e1ffc52edc` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/evidence/A0_BASELINE_CI_PARITY.md` | `d4af3792cb383fc8196d85a2f37b84f195522b0d` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/evidence/A11_CI_PARITY.md` | `267f78bfc1856a25f4088bd14d5624a912f3af74` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/evidence/A11_PRECOMMIT_SCAN.md` | `2077711e217c4daa40e11991a9530b745de99fba` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/evidence/A1_SIZING.md` | `fc7798abbd29d26c7b471da766597d06e19a68a7` |
| `docs/quanonic/research/RESEARCH_STORE_DESIGN.md` | `ee808aaa578e3094e314c73ff8a88051a49149ff` |
| `requirements.txt` | `59cf80dff922c3cea6759aab601c32d310f7a7bf` |
| `run_daily.py` | `f74bb1dae00c3a214958243fd7551a8363d07fe5` |
| `scripts/alert_selftest.py` | `f6263803b78b83f06f20b356b76e7a23c724c3a3` |
| `scripts/archive_old_articles.py` | `1a4218abe6f412bdb78eb9539f60b25612d75a2f` |
| `scripts/audit_live_safety.py` | `02b690da9d5bb36e03d7435db12f28510dcb31c1` |
| `scripts/build_research_observations.py` | `b778e1a272f51e4d2a74745cdbf0e8e571ae32e8` |
| `scripts/compute_features.py` | `f7dc34a19fad483d22a62f8a004edc5a51904459` |
| `scripts/data_health_report.py` | `50e0994a752239f32b9ceb8ecefcb14dc9815f06` |
| `scripts/db_publication.py` | `d164e162e750dde51f797f2c27a92a38734da6ab` |
| `scripts/evaluate_portfolio_risk.py` | `3cda283de8643765de0dd7d5c5c0ba688cbfd11f` |
| `scripts/evaluate_signals.py` | `903c33acbadba4e111817ea343759564521ef7a8` |
| `scripts/generate_signals.py` | `aa9f0d3e09796db1ebbfc489847c969645847f60` |
| `scripts/migrate_news_to_canonical.py` | `581f93709493556f80c419cc7826b9fe7df61c5f` |
| `scripts/migrate_registries_to_canonical.py` | `a79af6981f711be2891ea436ec33b76ab4259500` |
| `scripts/model_monitoring_report.py` | `fd003f3edd20efcdc638a61f5228cbe85ae0fa7c` |
| `scripts/notify_workflow_failure.py` | `46fc745a5f706ac8ef9999d97d7e3551c59c4535` |
| `scripts/populate_events.py` | `d202a0d1665d9c9838ec4892e43f44b395c9a9b8` |
| `scripts/predict.py` | `a98c401546db4eac4c1b333001cde04b26138708` |
| `scripts/reduce_database_size.py` | `246b08fceb246396ca42b84683ac7930ec6ed18e` |
| `scripts/research_backfill.py` | `50285fd2f1f9309ccf744a75850ffb107c0c65c9` |
| `scripts/research_data_quality.py` | `ecd1f8a1479c2c607403008351e873c67d3e1c8f` |
| `scripts/run_backtest.py` | `eab21187694b685f7442e2cccdbe093fd50fd211` |
| `scripts/run_health_summary.py` | `1f0e278bc010f2a237746405ff607bdec8f3550c` |
| `scripts/run_paper_session.py` | `5466438aba389c6dd3da0ccef736d4fc0a3ed264` |
| `scripts/run_trading_loop.py` | `78ddba7823ff71663c0aa41ada41587a8b0658c0` |
| `scripts/verify_phases.py` | `b449f4a44570d7dd56122147f0318183229bd9e9` |
| `scripts/version_comparison_report.py` | `34db1d5e04a7a3d0173201409966d63aba00a96a` |
| `src/check_registry_collisions.py` | `1cfa97edd515808f92e14dc74603102f6054459d` |
| `src/dashboard.py` | `162c8f94dd7a47360680a0278c40fc346b2c35de` |
| `src/data_access/signal_outcome_schema.py` | `4c459edd746f229ce79944ba4029a396a5d1bd8c` |
| `src/data_access/table_owners.py` | `a086c1c2bc777b466a518a3d88689c9d56eaefbb` |
| `src/pipeline/db_encryption.py` | `89acdc3522969ee4ffd182dfe12e40c09e2b0a03` |
| `src/pipeline/db_publication.py` | `3912425a61482f2fbf592266cb67e935470ebe64` |
| `src/pipeline/run_metrics.py` | `2abfc6167c57c44d8649416abba80f287bad05d8` |
| `src/research_store/__init__.py` | `c090dfe7a59188dd9a3bbf9a5f43432eb1ca757b` |
| `src/research_store/alpaca.py` | `1361f14f7a6e1fbb94227fd0c58b5d8ad3a093d0` |
| `src/research_store/alpaca_stream.py` | `31aba13079cd9c075423173578bfc079b428235a` |
| `src/research_store/http.py` | `65e5bb01afe8abf55ad5fc851d1f9b85c4832e01` |
| `src/research_store/local_secrets.py` | `76d4ec09e93d693b26c90d9dc96b773de6598316` |
| `src/research_store/location.py` | `ca18f83f20d80e0a913601162f0e0ec226e6b9d5` |
| `src/research_store/price_source.py` | `1df2c2c91337d607a06009e5e79e9ac54fca3b72` |
| `src/research_store/quality.py` | `09ad243d4ae5ced05919e8d05e9e12e0b0fe87f3` |
| `src/research_store/rate_limit.py` | `eb660e1b4a2160041beb12a6f5e248d9a61d9cb8` |
| `src/research_store/reader.py` | `da0fec9b14d8d1292564d3259debef6e93463f2c` |
| `src/research_store/schema.py` | `4876f061c402afb34878442c969d16df926ffbe1` |
| `src/research_store/sec_current.py` | `f4896d3e136d35694348ece316fd9ed0783b0934` |
| `src/research_store/sec_edgar.py` | `dae265034e84cbe3191f696e60b196eed5c5f788` |
| `src/research_store/sec_items.py` | `7b94e9644a00f60216104ea7bf74471fae73038e` |
| `src/research_store/sizing.py` | `d8ef2df59566114157a4e4260312410ac5675067` |
| `src/research_store/timeutil.py` | `517db4ba4d2720c1d2394bcea010c66a9eddfb8b` |
| `src/research_store/universe.py` | `84cb1d6f61c21b80ea907b0be46941d8a6886ab3` |
| `src/research_store/writer.py` | `317dd87cbc79ebc305fc7ad411377dcdea087ef6` |
| `src/safety/public_report.py` | `3d85ff80fc3ac2f6780cd190f364fc94b2239ee6` |
| `test_email_setup.py` | `23bc4ab85ed059b3ca9f8b8c36c62c1dc50598b0` |
| `tests/research_store/__init__.py` | `e69de29bb2d1d6434b8b29ae775ad8c2e48c5391` |
| `tests/research_store/_helpers.py` | `51c29e8001bfc40cb068baf0d74f16b531b1408e` |
| `tests/research_store/test_m09_alpaca.py` | `e4eafdea38dcbcee52875d0749e7869946519abe` |
| `tests/research_store/test_m09_backfill_cli.py` | `e60fc8628cfc5c17e47901112b7e34f0edef94d9` |
| `tests/research_store/test_m09_quality.py` | `ece7f1c22365e51f403e4a0e2e168cd8d32f7a42` |
| `tests/research_store/test_m09_sec.py` | `696fc712899cc139c894b8f25a831e4c2a333905` |
| `tests/research_store/test_m09_sizing.py` | `54f3d71347508769cedc665021011fd66d9dd697` |
| `tests/research_store/test_m09_store.py` | `769702a084e46d0cc619516d219ecf251753e007` |
| `tests/research_store/test_m09_universe.py` | `9984d827c39495ac3456fe24349c28fbf1b6d72f` |
| `tests/safety/test_data_health_report.py` | `7cdaae1a118f010f94e2c469d58a4ddc8821c688` |
| `tests/safety/test_m04_orchestration.py` | `880a92e88b514ee975f6f2e244d09b0baf8f0c49` |
| `tests/safety/test_m08_dashboard_exposure.py` | `899c9b8823ec0f7cb730ff9e85e6c31d6019b34f` |
| `tests/safety/test_m08_public_view.py` | `39f1d0359128cef6a898a5872731dd8f8539e55b` |
| `tests/safety/test_m08_run_health_summary.py` | `e1fe12b2f754131e30f0cd00d65eeb00cac3e6d0` |
| `tests/safety/test_m09_constraints.py` | `64eca255b286b0fca706666dab1a6730753cfba0` |
| `tests/safety/test_m09_feature_source_owner.py` | `2fd06fb98d7da3f5b4f1ec5ef9b8a41831b688fa` |
| `tests/safety/test_m09_public_safe_reports.py` | `fdbc318b11dcc3ed19ee6b4a807dcf0b6403bd8f` |
| `tests/safety/test_m09_reduce_step.py` | `9cf055c1bd9a2c0e7549a7b7355ac45bdc5048b2` |
| `tests/safety/test_m09_render_page_guard.py` | `e714e4b0ad409c07bec4fe00f716b00b00138294` |
| `tests/safety/test_m09_research_store_guards.py` | `1f53620adee4b3b44afc09b2383a41f11aa8c903` |
| `tests/safety/test_m09_run_metrics.py` | `ed6f3eac75ebe77cc77590fea86b41b659c228ac` |
| `tests/safety/test_m09_signal_eval_v2.py` | `6a8779a51d6fbc7cdddb363dc58bd7b1f147316d` |
| `tests/scripts/test_m09_db_encryption.py` | `3ff267bfdfe2435a1f9fa17100046be9e2d72c0a` |
| `tests/scripts/test_publication_hardening.py` | `1fd27db96cc7ad32a522a1f328e5b4de0130ffd4` |
| `tests/scripts/test_td35_b4_b5_remediation.py` | `bd416181bcb670c9f4169b0916d605c700b3f779` |
| `tests/scripts/test_td35_scope_b_publication.py` | `e0a086bb94ae9ad314f431515520f44f39c7206b` |

# Part B (B5, recorded 2026-12-09 19:20 UTC)

Recorded just before the B5 records commit with the same helpers (`baseline_m09.py`, `changeset_blobs_m09.py`; stdlib
only, `python -I`, outside the repository). Protected paths: `os.stat` only, as in Part A.

## B.1 Code

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` (`git ls-remote` after CI-parity run 2: the same) | `dd629540ead61a8e81708f6102c0c73ff8b2923c` | `cecd4311e3bb5a488087abd30e4d9e85e05b61f2` |
| `HEAD` before the records commit (the review fixes) | `d7f1f1ed8ba7b7bfdbe077557f1ca0b1772b6244` | `2ef9cbdfad8fa05c36a066dd23b66c2b0396233a` (= the CI-parity run 2 tree) |
| The B5 merge | `e3195237bc745277d28f51ba532f26c33005acda` | `312a70bf59077c9ed09aeadb271e9d9499b5f6d1` (= the CI-parity run 1 tree) |

## B.2 Protected paths — metadata only

**Identical to `BASELINE_HASHES.md` §2** (VERIFIED, entry by entry, at 18:21 UTC and again at 19:20 UTC): the same existence,
kind, size or direct-entry count, and mtime for all 15 entries. The 5 untracked protected files unchanged and never
staged.

## B.3 The Part B change set

The git blob id of every path changed from `f462a73` (Part A) to the records commit, as git stores it, except the two
files the B5 merge brought from `origin/main` (`docs/index.html`, `data/archives/articles_2026-10.jsonl.gz`) and this
file. The check after the commit is in `COMMIT_RECORD.md`.

53 paths:

| Path | Git blob id |
|---|---|
| `.github/workflows/archive_articles.yml` | `f4aa04ba903c49d73a3dc676285ef120ebbd3859` |
| `.github/workflows/backfill_article_entities.yml` | `eb89406ad1b7b2fd7f44073325f23fa8feaf7fb1` |
| `.github/workflows/bootstrap_db_publication.yml` | `f504c5d7967969eb183d44db77cc2401754c29fe` |
| `.github/workflows/build_event_studies.yml` | `afd9a14c52bf5eff77723591fa8036393e548fe3` |
| `.github/workflows/build_research_observations.yml` | `d1bafd9904a337ec9cde79a5dc550e49d0667400` |
| `.github/workflows/cache_price_candles.yml` | `59237135acde3d9a72e5db0c04da1336528d3cd9` |
| `.github/workflows/compute_features.yml` | `055acacfcc92c54a5194e636ebb694d8d323addf` |
| `.github/workflows/daily.yml` | `55261c23dddac3e2326206c741aac2f088774a81` |
| `.github/workflows/evaluate_portfolio_risk.yml` | `f977b2c345aec2e84535acc07a11ff084cb7aee7` |
| `.github/workflows/evaluate_signals.yml` | `a3ade1638e4091f6b0e095f0724562a652ce7cda` |
| `.github/workflows/fuse_events.yml` | `dcf91337772fc10aafebd951ed5999f9a991769b` |
| `.github/workflows/generate_signals.yml` | `99ffabd6f2a95667a8f742b1568f0ae1b2a2d577` |
| `.github/workflows/migrate_phase1.yml` | `bd5e9febfdca3a1d861a9e9082967b87d97c23e0` |
| `.github/workflows/monthly_backfill.yml` | `bd5e9febfdca3a1d861a9e9082967b87d97c23e0` |
| `.github/workflows/pipeline.yml` | `d457c7902f86836e7036db796a0ebbc0d88b93ab` |
| `.github/workflows/populate_events.yml` | `9b6e344f5c1df3947b4a1d1d6694b848919ce512` |
| `.github/workflows/predict.yml` | `049b4ddc3fb48a4af8c7fe6da34f71f5a171afb5` |
| `.github/workflows/rebuild_dashboard.yml` | `3f7faf8213f50824280d4fe548a43584fcdc3b59` |
| `.github/workflows/reduce_db_size.yml` | `eeef73fbf4fa419786de1fda51115a662479802b` |
| `.github/workflows/run_backtest.yml` | `1d671c84ae6e4c8f7208fa3ba9091593e254af2a` |
| `.github/workflows/run_paper_session.yml` | `866f2e7d79565bb0d08544666c70efca03a8b090` |
| `.github/workflows/run_trading_loop.yml` | `9aa48f69dad134fc023f91e4611579d22d1586a4` |
| `.github/workflows/train_models.yml` | `4171b3fc33e0844567b94218ae4f1d5f31fd165c` |
| `.github/workflows/verify_phases.yml` | `1cf480ab00d055db42c59cd8e1c189aeb563f4e9` |
| `.github/workflows/version_comparison.yml` | `509f13908e70ae113a6d950fec1cffaab00e244f` |
| `docs/TECHNICAL_DEBT_REGISTER.md` | `3e1498db4e3b8deb41b1e605f62cb8aef6dcacab` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/00_MISSION_REPORT.md` | `17f0212501b7d746618f745470a050786be0de89` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/CHANGE_MANIFEST.md` | `6d752f882294cf0ea110de29bcc3e4a69635f7fb` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/CHECKPOINT.md` | `193fade3523a0d3db6de027657c03975417d2ea9` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/COMMIT_RECORD.md` | `4f3f578a29980c5035d05d9332c64d47bb403fae` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/OWNER_QUESTIONS.md` | `1237a20b6f7b4e427ff2222646f4a481fda95c51` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/PART_A_REPORT.md` | `65a869445656a388e1673ea7c5d8328ef096a0cc` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/RUNBOOK_RESEARCH_BACKFILL.md` | `a6ba488d248457f01e5af6d9fcb8c5f3f38c704a` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/evidence/A1_SIZING.md` | `db2666b4b4d84c44ec8a3400ca06e71b8fb79161` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/evidence/B1_LIVE_SAMPLE.md` | `f9bed1763eb943756485df3c3ff332669eb74a75` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/evidence/B2_VERDICTS.md` | `2fc01af9816008793ae53366116257c4adff7cef` |
| `docs/quanonic/missions/M09_data_expansion_2026_12_08/evidence/B5_VERIFICATION.md` | `7a0686f4d6344fa660ee0ba12e92ea7ace13d94a` |
| `docs/quanonic/research/RESEARCH_STORE_DESIGN.md` | `a0c6d5a8e83c886b8d0ddb811ee7732b8c423ef9` |
| `scripts/research_backfill.py` | `ea97e1b9b0f9e61e3bf318c455de679e606a9527` |
| `scripts/version_comparison_report.py` | `cb790364d732947b06ab6ab1a52ddcc77c01de72` |
| `src/research_store/alpaca.py` | `587d7151405c4e041658a8dc714451c86d6f0d6f` |
| `src/research_store/sizing.py` | `dd9f5902d20d7d7d7e815625f6cc1904f88aa69a` |
| `src/research_store/universe.py` | `809801de490a31a9562b3451226365bc79fa0c24` |
| `src/safety/public_report.py` | `f37b855da4a6823e04931ef54f0cd63c8bb5151b` |
| `tests/research_store/test_m09_alpaca.py` | `60472fbd911ec8efd58cf42b1b5bb9a6adb483f7` |
| `tests/research_store/test_m09_backfill_cli.py` | `7da0c44584325ef163d66dbf44cf13f22d49a4f5` |
| `tests/research_store/test_m09_sizing.py` | `2ce0a06ad059e670771775840465e4d31e4d28f2` |
| `tests/research_store/test_m09_universe.py` | `95779ec1edcd40133a4c9c22ee05d1702c1b4c4f` |
| `tests/safety/test_m04_provenance_and_versions.py` | `5c3c62aad2f36115690f8561bb6989ad4a5acdcb` |
| `tests/safety/test_m09_reduce_step.py` | `113b41ecb78172b8feec159e318db32831a3f16b` |
| `tests/safety/test_m09_version_comparison_public.py` | `de56f1a940a52380627af5486537da9762681155` |
| `tests/scripts/test_m09_db_encryption.py` | `d6d72c7dd5f5623a51376810a82d72b603d1dd44` |
| `tests/scripts/test_td35_scope_b_publication.py` | `493034c33e4568813e12d7b0166a89d12f86d1ae` |
