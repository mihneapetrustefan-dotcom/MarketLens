# M02 — Change manifest

Every file this mission changed or created, outside the mission directory itself. Old hash: SHA-256
from `baseline_hashes.txt` for files that were already modified or untracked before M02; the HEAD
blob id for files that were clean at HEAD; `-` for new files. New hash: SHA-256 now. Every other
baseline-hashed file is byte-identical (proved in `postflight_hashes.txt`).

| Pre-state | Files |
|---|---|
| clean at HEAD | 98 |
| new (created by M02) | 19 |
| pre-modified (tracked) | 39 |
| untracked before M02 | 21 |
| **total** | **177** |

| File | Pre-state | Old | New |
|---|---|---|---|
| `.github/workflows/archive_articles.yml` | pre-modified (tracked) | `2e064699c6cafed3` | `74bc5fdf3a56ee54` |
| `.github/workflows/backfill_article_entities.yml` | pre-modified (tracked) | `49bd607a40c584dc` | `e3c6cabc14dd9810` |
| `.github/workflows/build_event_studies.yml` | pre-modified (tracked) | `b48e1e03939674be` | `65e71d17a6ec0a7e` |
| `.github/workflows/build_research_observations.yml` | pre-modified (tracked) | `14ff6a3ce86d2e75` | `4daa2d0d42ab7d9f` |
| `.github/workflows/cache_price_candles.yml` | pre-modified (tracked) | `51dde9c2441003f7` | `2630d1369c1e245d` |
| `.github/workflows/compute_features.yml` | pre-modified (tracked) | `0ba1c0a0aac0d0f7` | `b2864e22a57157f4` |
| `.github/workflows/daily.yml` | pre-modified (tracked) | `1232be3fb6cd31dc` | `f77e9494e93eb139` |
| `.github/workflows/evaluate_portfolio_risk.yml` | pre-modified (tracked) | `5b95c179433e6aac` | `a13cfcf3fe3f660d` |
| `.github/workflows/evaluate_signals.yml` | pre-modified (tracked) | `e9e1ad31946c0a3c` | `15dac23ad9ba4455` |
| `.github/workflows/fuse_events.yml` | pre-modified (tracked) | `8bfa643040281690` | `b235e2a7cfcd0ac5` |
| `.github/workflows/generate_signals.yml` | pre-modified (tracked) | `17b81f8836152a3b` | `a4cf0b6e44656752` |
| `.github/workflows/migrate_phase1.yml` | pre-modified (tracked) | `0e4872913a2db53e` | `83ba7d96c99d1b1c` |
| `.github/workflows/monthly_backfill.yml` | pre-modified (tracked) | `0e4872913a2db53e` | `83ba7d96c99d1b1c` |
| `.github/workflows/pipeline.yml` | pre-modified (tracked) | `be6d95b9a3124816` | `0e9b05e690139382` |
| `.github/workflows/populate_events.yml` | pre-modified (tracked) | `95e9cb407ce89c76` | `165c14d28215e8d4` |
| `.github/workflows/predict.yml` | pre-modified (tracked) | `510f1a02c45c10b4` | `78d73be987964e60` |
| `.github/workflows/rebuild_dashboard.yml` | pre-modified (tracked) | `e365986ab6b79733` | `987a998c99141c5b` |
| `.github/workflows/reduce_db_size.yml` | pre-modified (tracked) | `c9d4a87b9f423246` | `72936c70072f128c` |
| `.github/workflows/run_backtest.yml` | pre-modified (tracked) | `66f94c635ed70170` | `8ee5e444e35a5587` |
| `.github/workflows/run_paper_session.yml` | pre-modified (tracked) | `b01a150ede43374b` | `306e8959a89bb4f7` |
| `.github/workflows/run_trading_loop.yml` | pre-modified (tracked) | `0eb08b9c3a43b0ad` | `8baba9eca1119253` |
| `.github/workflows/tests.yml` | clean at HEAD | `HEAD blob f19d16` | `e54ce4ebb1550e1e` |
| `.github/workflows/train_models.yml` | pre-modified (tracked) | `2a1c4e2ff4ec8faa` | `dc57bad2d492b15d` |
| `.github/workflows/verify_phases.yml` | pre-modified (tracked) | `6fbcb08f9c799f05` | `ac35f5c67f989840` |
| `README.md` | pre-modified (tracked) | `85f5a9902cee29c8` | `5fae739984fbd183` |
| `deploy/windows/capture_task.ps1` | clean at HEAD | `HEAD blob 9c7c3f` | `bb2285760e914569` |
| `docs/TECHNICAL_DEBT_REGISTER.md` | pre-modified (tracked) | `48cf7cbdb9accd58` | `21cb00d232aece32` |
| `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | untracked before M02 | `4b21b5809dfde2fb` | `840884fb32430150` |
| `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` | untracked before M02 | `84d5d27daf267e87` | `e398f8bc57a8be9e` |
| `docs/quanonic/SECURITY_GOVERNANCE_AND_DATA_PROTECTION.md` | untracked before M02 | `f88e60da863e11c8` | `fb830bef50125d3f` |
| `docs/quanonic/TESTING_AND_QUALITY_ASSURANCE.md` | untracked before M02 | `2c2881f60f480f7a` | `413f8a3da33dc7ea` |
| `run_daily.py` | clean at HEAD | `HEAD blob 139a77` | `6de5b00deab45047` |
| `run_weekly_backfill.py` | clean at HEAD | `HEAD blob 177e9c` | `0082b423e0507453` |
| `scripts/adaptive_allocation.py` | clean at HEAD | `HEAD blob e42019` | `02df7d73c5809ab4` |
| `scripts/adaptive_event_reassessment.py` | clean at HEAD | `HEAD blob 1b215c` | `3e0f5a8f0aff83a5` |
| `scripts/adaptive_market_data.py` | clean at HEAD | `HEAD blob 52adb5` | `21c5bcfa1a1b251e` |
| `scripts/adaptive_thesis.py` | clean at HEAD | `HEAD blob 7537b1` | `763774cf1605bc11` |
| `scripts/adaptive_universe.py` | clean at HEAD | `HEAD blob d5e411` | `cf6939439d89c037` |
| `scripts/archive_old_articles.py` | pre-modified (tracked) | `768d9123818f0d1a` | `452df9001bfde0b4` |
| `scripts/attribute_errors.py` | clean at HEAD | `HEAD blob 7b0d02` | `a58152070a33fdc7` |
| `scripts/audit_historical_corpus.py` | clean at HEAD | `HEAD blob 0f7a6a` | `4980dfbdb703263a` |
| `scripts/audit_intraday_data.py` | clean at HEAD | `HEAD blob 277a8b` | `77a6a03d850c3e2d` |
| `scripts/audit_protected_ledger.py` | new (created by M02) | `-` | `da54b48c9440b5a6` |
| `scripts/audit_research_integrity.py` | pre-modified (tracked) | `46ec20862ce629d5` | `ea7473855053e79e` |
| `scripts/audit_t7_research_database.py` | untracked before M02 | `2648bc15276b0ae7` | `df08c74d74dd0eca` |
| `scripts/audit_trading_readiness.py` | clean at HEAD | `HEAD blob cc6390` | `9267a3371c794d6e` |
| `scripts/backfill_article_entities.py` | clean at HEAD | `HEAD blob 13947a` | `6617e738ead7a7e9` |
| `scripts/build_dashboard.py` | clean at HEAD | `HEAD blob 30e265` | `f3fb897c80b40d14` |
| `scripts/build_event_studies.py` | clean at HEAD | `HEAD blob c6c4fd` | `21151082b2a3d56b` |
| `scripts/build_memory.py` | clean at HEAD | `HEAD blob 95e543` | `f5ecea5e3bde23eb` |
| `scripts/build_pit_labels.py` | untracked before M02 | `19ad0b23283eea22` | `e69b6d97c8b1a8b3` |
| `scripts/build_research_observations.py` | pre-modified (tracked) | `9f230708b062eabf` | `720c6c878b045eec` |
| `scripts/build_td29_td30_research_database.py` | untracked before M02 | `24f909c8f4535e15` | `d40f5a241dd1bb21` |
| `scripts/cache_price_candles.py` | pre-modified (tracked) | `5d50cfb15656a2d0` | `6afa5be0379b0add` |
| `scripts/capture_report.py` | clean at HEAD | `HEAD blob 33e545` | `8578911b47ec1d54` |
| `scripts/capture_status.py` | clean at HEAD | `HEAD blob 2c4b6a` | `8f4183f2a22d1e57` |
| `scripts/capture_supervisor.py` | clean at HEAD | `HEAD blob acc7e3` | `236bf9fddab9c82f` |
| `scripts/check_d20_readiness.py` | clean at HEAD | `HEAD blob 60b77b` | `564dc28303ed533b` |
| `scripts/check_gateway_account.py` | clean at HEAD | `HEAD blob 0b1282` | `43fbb6466489659a` |
| `scripts/compute_features.py` | pre-modified (tracked) | `bf9075caf5c61952` | `89541c797721ceb1` |
| `scripts/db_publication.py` | untracked before M02 | `502871d3c340cfb1` | `ce3c5b938beb5809` |
| `scripts/evaluate_portfolio_risk.py` | clean at HEAD | `HEAD blob 6ef294` | `06c1e3ea6c3fe998` |
| `scripts/evaluate_signals.py` | clean at HEAD | `HEAD blob 62df92` | `1944c6051cba2511` |
| `scripts/freeze_research_handoff.py` | clean at HEAD | `HEAD blob 05dee1` | `291f56eb2d9c50e7` |
| `scripts/fuse_events.py` | pre-modified (tracked) | `530d7b81b63b4825` | `5915307feaec6192` |
| `scripts/generate_signals.py` | pre-modified (tracked) | `14d856502102354f` | `3598cb10a3ae3829` |
| `scripts/measure_outcomes.py` | pre-modified (tracked) | `f8a1cfd9cf3c1424` | `d783d5b355c4fe75` |
| `scripts/migrate_news_to_canonical.py` | pre-modified (tracked) | `39b6b54adccf0ef1` | `e4ac543397ad868f` |
| `scripts/migrate_registries_to_canonical.py` | clean at HEAD | `HEAD blob 654d36` | `6f085c50530ef2eb` |
| `scripts/populate_events.py` | pre-modified (tracked) | `35b2c13af6a2ca08` | `ac9852a5419a6dc9` |
| `scripts/predict.py` | pre-modified (tracked) | `60fbbcfad17f5b98` | `07c359fc15c8577f` |
| `scripts/promote_model.py` | clean at HEAD | `HEAD blob 032b4a` | `39a159490e06a902` |
| `scripts/rebuild_t7_research_database.py` | untracked before M02 | `d85eb6d58196d642` | `ac35233b94e4c4e2` |
| `scripts/recover_historical_corpus.py` | clean at HEAD | `HEAD blob aa88e5` | `cba096daca3a4448` |
| `scripts/reduce_database_size.py` | clean at HEAD | `HEAD blob 79ca41` | `a80d43a31e55d779` |
| `scripts/research_edge_diagnostic.py` | clean at HEAD | `HEAD blob da2a01` | `a5e0a5580db19d25` |
| `scripts/research_f6b.py` | clean at HEAD | `HEAD blob ac37c1` | `60e07d384c1daec8` |
| `scripts/research_f6c.py` | clean at HEAD | `HEAD blob c75e2c` | `aed0cd28406724e6` |
| `scripts/research_f6d.py` | clean at HEAD | `HEAD blob fc3cad` | `67f6e31fc5ea8abb` |
| `scripts/research_model_quality.py` | clean at HEAD | `HEAD blob abd210` | `e3cb5fb838588336` |
| `scripts/research_multi_horizon.py` | clean at HEAD | `HEAD blob 7c133e` | `93b6b6bb867e9c37` |
| `scripts/run_backtest.py` | clean at HEAD | `HEAD blob 302c10` | `760b6fd471ae956f` |
| `scripts/run_capture.py` | clean at HEAD | `HEAD blob 44d0b1` | `3ee81efa1adcc136` |
| `scripts/run_challenger.py` | clean at HEAD | `HEAD blob 6307ac` | `c59b08d3d79b680d` |
| `scripts/run_execution.py` | pre-modified (tracked) | `3933da9a7a2794c1` | `2ed47803fb37fe58` |
| `scripts/run_experiment.py` | clean at HEAD | `HEAD blob 8a0cf1` | `ff4564549ce4cde1` |
| `scripts/run_first_baseline.py` | untracked before M02 | `caed155b6903f95a` | `e59494eaefaaacc5` |
| `scripts/run_ibkr.py` | clean at HEAD | `HEAD blob f5bb7e` | `c06ef828803cd559` |
| `scripts/run_market_data.py` | clean at HEAD | `HEAD blob c54c56` | `1896f866252b3c18` |
| `scripts/run_operations.py` | clean at HEAD | `HEAD blob c4e86b` | `1ff47be83fd5b684` |
| `scripts/run_paper_session.py` | clean at HEAD | `HEAD blob 133478` | `e63d61d939accdb1` |
| `scripts/run_research.py` | clean at HEAD | `HEAD blob 9b02e3` | `485d1526d46dc1ce` |
| `scripts/run_session.py` | clean at HEAD | `HEAD blob 250f14` | `782095b1e5ca4125` |
| `scripts/run_trading_loop.py` | clean at HEAD | `HEAD blob 7dfd36` | `9bb74077d5038f5d` |
| `scripts/run_v4_baseline.py` | untracked before M02 | `a9512b39c0cd9314` | `6909082ed708ee37` |
| `scripts/signal_horizon_status.py` | clean at HEAD | `HEAD blob 4d2718` | `fd9a762afe61e111` |
| `scripts/train_models.py` | pre-modified (tracked) | `15ddb6f15b5ec01a` | `2f2bcede1ee7202c` |
| `scripts/validate_market_data_billing.py` | clean at HEAD | `HEAD blob 93b28a` | `faf62e43725e02ec` |
| `scripts/verify_td29_td30_research_database.py` | untracked before M02 | `31934d4056dca4af` | `d335ca4d0f189cb0` |
| `src/backtest/engine.py` | clean at HEAD | `HEAD blob 26a25d` | `866f1abaa13c856a` |
| `src/capture/runner.py` | clean at HEAD | `HEAD blob 51817f` | `a3e7be04ef0e4a55` |
| `src/capture/stack.py` | clean at HEAD | `HEAD blob 11e9c0` | `63b551017471c837` |
| `src/data_access/execution_repository.py` | clean at HEAD | `HEAD blob 961320` | `770075ae5adb249b` |
| `src/data_access/execution_safety_schema.py` | new (created by M02) | `-` | `084ddd1e9ca4400f` |
| `src/data_access/paper_repository.py` | clean at HEAD | `HEAD blob f31e97` | `d8a18d9d94d7a7c0` |
| `src/domain/backtest_models.py` | clean at HEAD | `HEAD blob d2bb87` | `6b08098198a51a88` |
| `src/domain/paper_models.py` | clean at HEAD | `HEAD blob 0c59ba` | `3b8af600fb06fd53` |
| `src/domain/portfolio_models.py` | clean at HEAD | `HEAD blob f3788e` | `39ee9bd3549cf2f9` |
| `src/execution/adapters/ibkr/config.py` | clean at HEAD | `HEAD blob 960efb` | `b062a501890b53b7` |
| `src/execution/adapters/ibkr/gateway.py` | clean at HEAD | `HEAD blob d3a367` | `28806b1c2461160a` |
| `src/execution/adapters/ibkr/mapper.py` | clean at HEAD | `HEAD blob 730177` | `50df96b9ffe03d3a` |
| `src/execution/adapters/ibkr/mock_transport.py` | clean at HEAD | `HEAD blob 781608` | `a342aafa6bfeb195` |
| `src/execution/adapters/ibkr/pacing.py` | new (created by M02) | `-` | `e4c4514cc4dc028b` |
| `src/execution/adapters/ibkr/paper_verification.py` | new (created by M02) | `-` | `ba08cde806c8322e` |
| `src/execution/adapters/ibkr/transport.py` | clean at HEAD | `HEAD blob fff85c` | `150bb1afd0396d9b` |
| `src/execution/adapters/submission_guard.py` | clean at HEAD | `HEAD blob 89dae4` | `e5ca77542920fb0d` |
| `src/execution/approval_binding.py` | new (created by M02) | `-` | `f08cdfc50b7c9771` |
| `src/execution/intake.py` | clean at HEAD | `HEAD blob ac37e1` | `de8626bf490008c6` |
| `src/execution/loss_limit.py` | new (created by M02) | `-` | `6d3761197b72e01f` |
| `src/execution/orchestrator.py` | clean at HEAD | `HEAD blob 84370e` | `64ab94f49d567301` |
| `src/execution/order_guards.py` | new (created by M02) | `-` | `2ad5d0c37380a001` |
| `src/execution/reconciliation.py` | clean at HEAD | `HEAD blob 3fe3e9` | `0743a90cdfcc185a` |
| `src/execution/safety_factory.py` | new (created by M02) | `-` | `16962f4484c37a6d` |
| `src/execution/service.py` | clean at HEAD | `HEAD blob 4fba1a` | `fdbbc56a52b8adb0` |
| `src/execution/validation.py` | clean at HEAD | `HEAD blob d24a20` | `31bc38d7437d37db` |
| `src/paper/session.py` | clean at HEAD | `HEAD blob 102a38` | `c542ff035d2ae3e7` |
| `src/pipeline/fusion_input_gate.py` | untracked before M02 | `0407ab4b3d97c070` | `7da9656d2062cb3b` |
| `src/portfolio/risk_engine.py` | clean at HEAD | `HEAD blob 809688` | `d68d8a0a555a01db` |
| `src/portfolio/service.py` | clean at HEAD | `HEAD blob 7b2069` | `2eb46aed544cccce` |
| `src/portfolio/sizing.py` | clean at HEAD | `HEAD blob d080b4` | `232601ee6a9ed1cd` |
| `src/research/protected_ledger.py` | clean at HEAD | `HEAD blob bd4e00` | `fcea4f22f6abc50a` |
| `src/research/td29_td30_remediation.py` | untracked before M02 | `a5c89dea97adb08c` | `0cad3dcde41b40e7` |
| `src/research/td29_td30_verifier.py` | untracked before M02 | `eecf1f7ac7abed4d` | `2664ba783c66c240` |
| `src/safety/__init__.py` | new (created by M02) | `-` | `3c798871643e0c98` |
| `src/safety/protected_paths.py` | new (created by M02) | `-` | `aa266a106f24bd5c` |
| `src/trading/accounts.py` | clean at HEAD | `HEAD blob 3d688a` | `d73abe05e79c673d` |
| `src/trading/loop.py` | clean at HEAD | `HEAD blob 79eb2f` | `7705c14d85fae53a` |
| `src/trading/outcomes.py` | clean at HEAD | `HEAD blob a5cc2d` | `4e35231b04ed9d6d` |
| `src/trading/scenarios.py` | new (created by M02) | `-` | `40ff22a8705eed7f` |
| `src/trading/stack.py` | clean at HEAD | `HEAD blob e7ac83` | `d63d62bbbbb63ae8` |
| `tests/__init__.py` | clean at HEAD | `HEAD blob 8b1378` | `060df52d841f2f8b` |
| `tests/adaptive/test_corpus_recovery.py` | clean at HEAD | `HEAD blob 2d8179` | `bfb7fda1102c5f3b` |
| `tests/adaptive/test_dynamic_universe.py` | clean at HEAD | `HEAD blob afc0ae` | `717aca653ed13062` |
| `tests/adaptive/test_event_boundary.py` | clean at HEAD | `HEAD blob a59916` | `35e9dd769f0c9f9a` |
| `tests/adaptive/test_f6b_frozen_experiment.py` | clean at HEAD | `HEAD blob 1361b0` | `ecf3b679fd88d70a` |
| `tests/adaptive/test_f6c_calibration.py` | clean at HEAD | `HEAD blob ffe7cc` | `34962f7deeb6909e` |
| `tests/adaptive/test_f6d_feature_information.py` | clean at HEAD | `HEAD blob da28de` | `69ba18aec36e03ae` |
| `tests/adaptive/test_freshness_and_legacy.py` | clean at HEAD | `HEAD blob 4416bb` | `60a5446eecfa7001` |
| `tests/adaptive/test_market_data_boundary.py` | clean at HEAD | `HEAD blob 568ba1` | `aaf8699acf88c113` |
| `tests/adaptive/test_recovery_boundary.py` | clean at HEAD | `HEAD blob 56bc58` | `b7754922245586d5` |
| `tests/adaptive/test_research_discipline.py` | clean at HEAD | `HEAD blob ae38a6` | `f2f2f671f5184dfd` |
| `tests/adaptive/test_research_snapshot_integrity.py` | clean at HEAD | `HEAD blob 35d506` | `16417ac67228f292` |
| `tests/adaptive/test_sample_adequacy.py` | clean at HEAD | `HEAD blob 70cc32` | `1432ca365f1ce389` |
| `tests/adaptive/test_signal_boundary.py` | clean at HEAD | `HEAD blob 20cf46` | `3ee96fd760f2db04` |
| `tests/adaptive/test_thesis_boundary.py` | clean at HEAD | `HEAD blob 72924d` | `a2245a3410c2d6c4` |
| `tests/execution/test_phase17_intake.py` | clean at HEAD | `HEAD blob e6e75c` | `d77e920ea23d2d55` |
| `tests/portfolio/test_sizing.py` | clean at HEAD | `HEAD blob 2ed32f` | `80b41f231789f98c` |
| `tests/research/synthetic_ledger.py` | new (created by M02) | `-` | `b5f907457784dc1c` |
| `tests/research/test_canonical_reference_integrity.py` | untracked before M02 | `0c4fbc06c069d768` | `f1358cb2e11201bd` |
| `tests/research/test_protected_ledger.py` | clean at HEAD | `HEAD blob 3115bc` | `47d2e57a1efafd1e` |
| `tests/research/test_research_integrity_25_9d.py` | clean at HEAD | `HEAD blob 68d1e8` | `6441015bd016fac2` |
| `tests/research/test_t7_rebuild_orchestration.py` | untracked before M02 | `fb2d069d581db0c1` | `841b5bdc0c7c36b5` |
| `tests/research/test_t7_research_rebuild.py` | untracked before M02 | `16274d1400d6e7b7` | `8a4c42e1b89f2c21` |
| `tests/research/test_t8_independent_verification.py` | untracked before M02 | `b09c9859a7060c10` | `3605b10ca38e28ad` |
| `tests/safety/__init__.py` | new (created by M02) | `-` | `e3b0c44298fc1c14` |
| `tests/safety/test_execution_perimeter.py` | new (created by M02) | `-` | `19867d257ddd3ab1` |
| `tests/safety/test_loss_limit.py` | new (created by M02) | `-` | `bc30dec09df13ff9` |
| `tests/safety/test_portfolio_and_capture.py` | new (created by M02) | `-` | `c117d366bcab5bdf` |
| `tests/safety/test_protected_paths.py` | new (created by M02) | `-` | `52e1bf0dbe9d54d0` |
| `tests/safety/test_stage_scripts_db.py` | new (created by M02) | `-` | `960cebf34de16361` |
| `tests/safety/test_workflow_safety.py` | new (created by M02) | `-` | `0e61938aad86dcf8` |
| `tests/scripts/test_compute_features.py` | pre-modified (tracked) | `edcb987e05a4c80d` | `5564f28fa1b54f21` |
| `tests/scripts/test_compute_features_archive.py` | clean at HEAD | `HEAD blob 658dbb` | `71fa92b9930a3461` |
| `tests/scripts/test_feature_point_in_time.py` | untracked before M02 | `c70ebdeec28e5077` | `cd904e3f2a5cdfea` |
| `tests/scripts/test_fuse_events.py` | clean at HEAD | `HEAD blob 6be433` | `1892fad8cf3e4f4d` |
| `tests/scripts/test_td35_scope_c_fusion_gate.py` | untracked before M02 | `a8fb0b33e477a772` | `097dbd5c0a7be079` |
| `tests/trading/helpers.py` | clean at HEAD | `HEAD blob e0f7c9` | `45ff2f0485ba7b79` |

Mission files (new, in this directory): `00_MISSION_REPORT.md`, `CLOSURE_MATRIX.md`,
`CHANGE_MANIFEST.md`, `STATIC_CHECKS.md`, `OWNER_DECISIONS_TOUCHED.md`, `CHECKPOINT.md`,
`baseline_hashes.txt`, `postflight_hashes.txt`.
