# M08 — Postflight hashes (interim, Part A)

Interim record for the Part A commit (brief A10.3). Part B writes the final one. Taken immediately before the commit,
for every path of the commit except this file (a file cannot hold its own hash). Paths and counts are the same as
`CHANGE_MANIFEST.md`: 82 here, plus this file.

Produced by the mission helper `hashes.py` (stdlib only, `python -I`, outside the repository). It refuses any
protected-looking path and reads protected paths with `os.stat` only.

## 1. Baseline: committed content at `a7a5cc7` (`origin/main`)

| Path | git blob at `a7a5cc7` | SHA-256 of committed content |
|---|---|---|
| `.github/workflows/alert-selftest.yml` | (absent: new in M08) | — |
| `.github/workflows/archive_articles.yml` | `48be9a7ba9e93ff9625683202bc4b9d0703a5046` | `902a0e6b7f2dba8db05042020a25c4b2fe64606fe99e956239c55c4789184fed` |
| `.github/workflows/backfill_article_entities.yml` | `51b7a42748dc91420bc3e7ae8e9d8675b113efb4` | `8ccc93d286e9919b1f03a4e7fd382dbde48ffe89ff07b4c3f2e433435b56482f` |
| `.github/workflows/bootstrap_db_publication.yml` | `40deea69bf09a9cd99831976217e923456489076` | `8be7ff25e87f27508cc0fdab54fcaeeac0bea8057eec3eaf6cdc5f53a69066e2` |
| `.github/workflows/build_event_studies.yml` | `1505990b4df7f03cf59a0d324cacf4ebc1a6cc9f` | `ec51eaa2ebe56d37ccc5bf02ba700cbfba892a9ed8d412e61eb006ab932521d1` |
| `.github/workflows/build_research_observations.yml` | `809a5af75d88858672528a2cab149f9bdbae960c` | `20fc67b90a3a9ee58db8819fa0ee3b25aa6d18166b21080d39b1f03192dac180` |
| `.github/workflows/cache_price_candles.yml` | `023a1b5c6d46a54c20a6f0594005a189503f0eb4` | `d2b83392736402e512a247b7cce54182e22002836ff9416ae1599e93be9fe8c6` |
| `.github/workflows/compute_features.yml` | `4e874556cd8f70a1528f5bf9b4f9e4b767c96837` | `1219c086cea2c38b637aa3f9a4ba3d073b616a1508e41e124351155adc599d41` |
| `.github/workflows/daily.yml` | `968d42b290a1341df5fbd78a3bdd1ed625027411` | `79a1ec12fec6610674a47a8b624c62aad7ba0b56f858ec75feb821f866b811bd` |
| `.github/workflows/evaluate_portfolio_risk.yml` | `a33842f6e9eb7e18e2d72951af4ef6b2fb5ba33b` | `3bd4da457b0a002a907f8ed6c4193b56a13ff377760a65fc5b86925c0a46a707` |
| `.github/workflows/evaluate_signals.yml` | `13dff65705c5232779ee57924961b85564534d4d` | `c8c83f3405358eb1a7b6b0a7aff1125c04024d938d8ccb42618c04bf92fd9673` |
| `.github/workflows/fuse_events.yml` | `245a6882e5b6a71f180ea476f162ec31d8d16ff4` | `99f494132dbae01c18149745170422ccb3611b98375759e6b772543c8a4c5c4f` |
| `.github/workflows/generate_signals.yml` | `c4df2e68dcfbb922874ce75327e84410fe36b59a` | `1990ab50387f61248421a932a59216da6a6f3b9ab8e1a5cd1cfe059751a24c6a` |
| `.github/workflows/migrate_phase1.yml` | `ba649d32512769e51af820c9055760bea1568f16` | `b6c967bab61d593b5204d5b7f0a61806c977c224d350c9348e66faedb38eaa6a` |
| `.github/workflows/monthly_backfill.yml` | `ba649d32512769e51af820c9055760bea1568f16` | `b6c967bab61d593b5204d5b7f0a61806c977c224d350c9348e66faedb38eaa6a` |
| `.github/workflows/pipeline.yml` | `7c4d282b502568f6b6e5789a21ccabb2b74e57ca` | `9425612a657d27e04b2bc4080a94619fed50e87476a23e6941162cf6af36690a` |
| `.github/workflows/populate_events.yml` | `1c2230e1e49f9624e25fe3a50db9fcc9d9c2a7a8` | `45064a4d4cf0950a6b957f6645f1b12aea00a38ec754bcc1b795b826da138397` |
| `.github/workflows/predict.yml` | `0502be74b434b2b1ae5ab01381fb5d20d59685d5` | `c27dad17819cc625ba92a218093e425d01ac9f4a9f52fca7493c521d4f60f212` |
| `.github/workflows/rebuild_dashboard.yml` | `2173fa0d54f3976fea06e43723c1f439a6b0f1b0` | `15f8c08aeb1561c566448eb88eab949ad7621223ff09a9476ad978c7bd30b773` |
| `.github/workflows/reduce_db_size.yml` | `dc1619e5d804a2c0e0ab986e468e6b1b2c32340c` | `673650fe423fa0cff73ec69cc1bf10d204b7389daf5b08979e248e0580a28b28` |
| `.github/workflows/run_backtest.yml` | `5b5a6946dec89568dc718698e714fcf0ce1e7354` | `fc5824bd52e98e8f9857feb8e15a67cdcaef4424ba0da48c117fbafe56c5db6f` |
| `.github/workflows/run_paper_session.yml` | `43154eb98aa9c88e404ef2983f5a2b959289c1f0` | `adcbb9cffad24c7191d39e436e6299c19c7903f6aaeccd539b241ce220dbcb9d` |
| `.github/workflows/run_trading_loop.yml` | `870e9ce01e51522a0579b6feba896b446309edb3` | `798ce26d341fed3d6b133aeb69858600c8a61eaf2490e9d12c702a80a39c7448` |
| `.github/workflows/test_email.yml` | `a15dfb3621a053561ed1799cd7f24aed066dba04` | `6b08877ed4e062d5055b5599a24689ae560d3815f0b0f4fc1e62146129bc5955` |
| `.github/workflows/tests.yml` | `3263d7f77874f29f2c9f15071fc0e95c55e7cd07` | `9cb0f65e9f8aef2df2d865a9a9fb187c43e47b97cb1d81769d7774eeea066b67` |
| `.github/workflows/train_models.yml` | `51414b6ab7c665be31ded66c8157a7ac2cadd7cb` | `cee9f9ce00c8166bc59110dbbc4bd3cde76c9b7ed54a770340f84d1491bffbe4` |
| `.github/workflows/verify_phases.yml` | `7ed325ad74b6f0c7161815ed1ae5e55bc8d732b7` | `e90489aa43a21db6e782b273d1b3a0fec431cda0f54ffeed61d6ff439fc59f33` |
| `.github/workflows/version_comparison.yml` | `fc627f11ab37936019dda127c19184d50ecf2488` | `316a9585b5fa00f5d99b0752f45ddf1ee122beb4f170b895d5659e67ae2cc5b2` |
| `docs/TECHNICAL_DEBT_REGISTER.md` | `ac88860367149648a92fbf2f0550e7c958207dbb` | `f3681544a283b813ea6002dd611bbe75c113eccb09fb972987aa7f7af9cdc05a` |
| `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | `b0ca6c425881aa0301ff371c8bc967aac41becee` | `730b70e0105b8bac016853128bb109b85350f5415cddaf4a3a48a6b8a4eae138` |
| `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` | `2f5ce2b73e72f778ee2b552527c7ac36d56b5c57` | `d8f79d1f8f68db49acc43787617086ea4933ef09c4a7e8f936d755020af4a50a` |
| `docs/quanonic/RESEARCH_PROGRESS.md` | (absent: new in M08) | — |
| `docs/quanonic/ci/ACTIONS_PINS.md` | (absent: new in M08) | — |
| `docs/quanonic/dashboard/EXPOSURE_MANIFEST.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M07b_ci_parity_fix_2026_12_03/COMMIT_RECORD.md` | `4c3664e9d25bb05892e0090121407c02bfc13f08` | `965edadedc86ccb533bc076a41de63302c152ef83ee839f5e2cd8960a6609640` |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/00_MISSION_REPORT.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/BASELINE_HASHES.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/CHANGE_MANIFEST.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/CHECKPOINT.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/DEPENDENCY_AUDIT.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/OWNER_QUESTIONS.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/PART_A_REPORT.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/POST_MERGE_WATCH.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/RUNBOOK_ALERTS_GMAIL.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/RUNBOOK_UNIQUE_INDEXES.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/SECURITY_GUIDANCE_CHECK.md` | (absent: new in M08) | — |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/VERSIONING_DECISIONS.md` | (absent: new in M08) | — |
| `requirements.txt` | `ffcbc0df523a11e75548abc59be236d6327e379d` | `0568dc579b97f58d652372b1524d38cf22f9d28583d3dc823d5875745395ae46` |
| `scripts/alert_selftest.py` | (absent: new in M08) | — |
| `scripts/build_owner_dashboard.py` | (absent: new in M08) | — |
| `scripts/migrate_unique_indexes.py` | `3b12a796d224f456b7ac24b2d68461e1271661e3` | `8585b1360aeb25cd9035c63d791dcc19ea2e56d0d9d15a3513f94e775ccab492` |
| `scripts/public_exposure_audit.py` | (absent: new in M08) | — |
| `scripts/run_health_summary.py` | (absent: new in M08) | — |
| `scripts/version_comparison_report.py` | `eaaf1f4eb8c4c6e3e7956f2a186dadb8f49906c7` | `d90754839c68a0005ed25ebf0c8e6deeb7771fa391f68d8de694dc5a67e8b0fe` |
| `src/dashboard.py` | `9f313d522e1b7967fe289cfed67a18f7edb94a4b` | `8efef872a1dc9d37cc85a24d3ccb2c115843a2884017ea1bd551809c7bd46665` |
| `src/data_access/trading_loop_schema.py` | `7bb7d22e1d2ca0afce55793a0909f4423dcdfef6` | `087aa4aff664303bf167e941932efa540919688e350bd45dc89a1d499502284d` |
| `src/data_access/unique_index_migrations.py` | `85c4abe4696ee834e7b6b9fdf36e0799055555a5` | `088435c1d184a0037c827e403b1df21dbb30b4213ac7fa442c4298d0429d9f87` |
| `src/domain/trading_loop_models.py` | `6bac927ea0450c149ceb8ea9c3a2a750334c573c` | `64360a92a598cd728c3814d67295646fc6f9e51e7af6bd9e0992941184d70672` |
| `src/email_notifier.py` | `f9df54f26dbcae325edd8fef65ccbc58b2b9eb6a` | `47f8e9a62096cfb145591e9aacb83e41d3c7792583598da9dad8b80c27bcf487` |
| `src/safety/denylist_reader.py` | (absent: new in M08) | — |
| `src/safety/public_exposure.py` | (absent: new in M08) | — |
| `src/trading/eligibility.py` | `b7cb13bd360c15d66e5632d8428c1cbdbc129a58` | `692d5aba04121ef323e0b445457632b4506ac75571ba738d04b92851bfde1945` |
| `src/trading/repository.py` | `242c0af490c9e92a034e1ab1c1df8ac58b325988` | `7b052d9614f6068485745da6f615d30044d0ba1fc282b0bc02de781fa33b1b10` |
| `test_email_setup.py` | `abdd16f011e2251270e53ba89ed2f0479cce9383` | `05b096b7947d6f79b8f2dbe61e5c569c76e8027bd907d07e558a91cac427223f` |
| `tests/safety/fixtures/m08_dashboard_payload_pre_m08.json` | (absent: new in M08) | — |
| `tests/safety/fixtures/m08_dashboard_payload_terminal_data_v2.json` | (absent: new in M08) | — |
| `tests/safety/test_m05_action_pinning.py` | `7149c934f617e41f90d4f906379ff78b207abcb1` | `e72e0d332cea6e181d3db4e7034eba89c6d2bffa95e4ca0f6cd328cb08c6f23c` |
| `tests/safety/test_m05_protected_content.py` | `d9159af757bef77123266a66e03f166077e01652` | `1f406dcb546f234a58d3af7cbd72eb75aaa4e3d76c2f3ca9defe058feb619dce` |
| `tests/safety/test_m06_protection_v2.py` | `45f443a7c2083ca6fc336d3a1a79d8d5206869c0` | `0f33db4f22de90fa35a6d6d1fa16a12e3ef9a1ba81390928eef7e759b49b8dce` |
| `tests/safety/test_m06_unique_indexes.py` | `dee3021fc48e59f4b2920936e86f2bb26b19b748` | `4b0270e599f55e7d15722416227b7476d30f71caf752eb5a45bee654b1544531` |
| `tests/safety/test_m07_loop_protected_gate.py` | `2d4ac3943dfed34ce491182181392ae2ee5e399f` | `90388b0db9aefb6d5118974efcfaccb8e3078d72ea4aa577f544efc15adf862e` |
| `tests/safety/test_m08_actions_manifest.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_alerts.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_dashboard_exposure.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_dependency_pins.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_exposure_audit_script.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_owner_view.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_pages_guard.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_run_health_summary.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_unique_index_tooling.py` | (absent: new in M08) | — |
| `tests/safety/test_m08_versions.py` | (absent: new in M08) | — |
| `tests/scripts/test_td35_scope_b_publication.py` | `d1d3d9240f8d07d0aa3230be6bc9bf98ae351bbd` | `581b7bbe50e4cc6caeb4bf8e95545aff76ac8128d5b42cc3090e88ac6bd5946b` |

## 2. Postflight: working tree before the commit

`git hash-object` applies the clean filter (`core.autocrlf=true`), so it equals the blob id the commit will record.
The SHA-256 is of the working-tree bytes. CRLF files are still CRLF (10), and no file has mixed line endings.

| Path | working-tree SHA-256 | `git hash-object` | line endings |
|---|---|---|---|
| `.github/workflows/alert-selftest.yml` | `4f32318e9204fb89dd127fc1b1dae63855a67fd3aeac1d521760769800d22cfd` | `067a3ad0fa5717059b352d5359f476643f5349fb` | LF |
| `.github/workflows/archive_articles.yml` | `985c613054b5c9caa71963751dc2fc9dc4811e159705c26e1b11a98cff197d45` | `f9dd8b1b48dd3b65a373d38ef3f56ec18e7d0336` | LF |
| `.github/workflows/backfill_article_entities.yml` | `2af9b49f4454e53ea5bea9d251f944c2ad45fcdfe7023d611a6cf11b53192d49` | `e91062c08967813b6271725baaffd635465e76ec` | LF |
| `.github/workflows/bootstrap_db_publication.yml` | `86f09992e32a338a88023a69fbeb779529d1fd36395bd0f653393a11b9ed3157` | `02e4aeb0cfc0e03b5fc61a18510a60d535db32f5` | LF |
| `.github/workflows/build_event_studies.yml` | `b2b4b7b7031c170ab172e46b06bad1edc412613896e135d626a530db1d2d0247` | `22e0eed98577a36ce4a9068e58fbadaa95ef44cd` | LF |
| `.github/workflows/build_research_observations.yml` | `647e1f9a6dc418262476795c1aac25083a7d0517a779d03cc436c5b685aedbc5` | `75a602b0447e2e72d7d68881d23abb55a1472f9e` | LF |
| `.github/workflows/cache_price_candles.yml` | `aceb2592e5a8089d8dc7a48fb8749535a60566bf4176d5eaea10c1569120701b` | `cb2207286deb073a93e74292530a9b3ad6c3206c` | LF |
| `.github/workflows/compute_features.yml` | `2a2bc94a941eda2773ff428ad5094143afe20b3dd5d6303f01284e146868aa4f` | `704483adbf2756eb0ab575ac727f0c0edd425744` | LF |
| `.github/workflows/daily.yml` | `e27560bcd1f36f299d0835d16c09cadc81e082f3c1c4db28931052dd78dff70b` | `e0ca8364ef289bbaf99db2ed787027c3bfbf4193` | LF |
| `.github/workflows/evaluate_portfolio_risk.yml` | `1d0589a46ae5c5af6530df48be58db3580b7c55706bf5495b0412f460480e497` | `d676d894a4d429bee0a3dbee2ef797ae21b5f06a` | LF |
| `.github/workflows/evaluate_signals.yml` | `57d3b4d4e61f0ccab82ffee4206702472b5c3217488cdfa17bda6ac2cc9d6f7b` | `095cb91af78c51eac8b68f063f561d1ccef2b942` | LF |
| `.github/workflows/fuse_events.yml` | `4eb6d8309bf6767a4cf68999ef28f6325764fbf5146a982ad4aba03a1311820b` | `f327b6f01dadf131714fc63502b165eadce75b44` | LF |
| `.github/workflows/generate_signals.yml` | `f3049dcd5bc83ee4726b85b0cd6f6440531bced19a94af2259f3f4cf20d500d6` | `564b84c9db34ea10e6733f6548b1803217a40f8d` | LF |
| `.github/workflows/migrate_phase1.yml` | `f8310b401e3dc8e404069aeac4465e42874ab5df13f6c2d074adcc1fc752148f` | `56ff6cb583072bcaeb1a3bb22a8d023a8d1b93b1` | LF |
| `.github/workflows/monthly_backfill.yml` | `f8310b401e3dc8e404069aeac4465e42874ab5df13f6c2d074adcc1fc752148f` | `56ff6cb583072bcaeb1a3bb22a8d023a8d1b93b1` | LF |
| `.github/workflows/pipeline.yml` | `edf9c2c78bf41b557e21099a7a43e0a6d87809779ce5eacc18e83b402eba098a` | `ef54eef2501196d8386e9c380b848c1a67e29729` | CRLF |
| `.github/workflows/populate_events.yml` | `5312b283445d64c9d76b2c1230b90976b2c908b9e30f7e9793b8d541000a3e83` | `7025c6336bdcc960fedaae592a45805fc7544b72` | LF |
| `.github/workflows/predict.yml` | `5567d866894676884953818d2ef0f85fd9eca5f1cf0619ed6772e1c5780126ce` | `96001347b50454180a291cb12378b846eecb6f68` | LF |
| `.github/workflows/rebuild_dashboard.yml` | `8a698e24ce2d2e256848cb14119e3a4061837312f020bf193b252366d81532a8` | `e8980972a6292c7583960ee9bfdbd695458bc770` | LF |
| `.github/workflows/reduce_db_size.yml` | `14846c4e5d27187b16baf40cb049ad08ef72823bf91649a20aff3434a2553be7` | `1a5f96b082a6d2c4eb04b07f8068e9ec724a3008` | LF |
| `.github/workflows/run_backtest.yml` | `051123539c779fb33e6cfbe7ad229b4556ebb9188654f31b855f55334fd487d5` | `0c30ef3014ca9f6c793e7aca0d1d84087b5fe138` | LF |
| `.github/workflows/run_paper_session.yml` | `9f4e460725bfde518397fa5a856fc7cc24c0a743059bcecc57c3d8c0b8215911` | `71731766a58732b3f649413a5ea090a9e045e387` | LF |
| `.github/workflows/run_trading_loop.yml` | `96569fb31444712397aae933d39f1668d93554ec8f837dfdbaa9a23377447852` | `51b4bd0d38fcebf831371ac3244e56f84b453a76` | CRLF |
| `.github/workflows/test_email.yml` | `d464ab00c9d141bc645e613604ac9949567984282928acce2dccdf738955d5a3` | `cdc0c5248f3e9dcc9e843c550c5c6e674e2ca727` | LF |
| `.github/workflows/tests.yml` | `c2678f4670a815389a8644813bc1446333aca01f2d67215918f0a3521dcc5906` | `8838fbd3ee07c1187901c98647e3b1dfa0f300ef` | LF |
| `.github/workflows/train_models.yml` | `b54c4e43a6e49f0e8189ba4b6780255efc6c8c70eba8ae8347b1dc7ebacade8b` | `8cfc068db4a2a69d0362b579fe452ae216981595` | LF |
| `.github/workflows/verify_phases.yml` | `c6987901a913fa0f2204070f63e5376591c2e5efc9d70761482a9dc505a156fc` | `624324c5dd378064c8767f3521d4ab57647efdce` | LF |
| `.github/workflows/version_comparison.yml` | `f5524917dd1ba56a857feeefbc7af901920e254a7bb2506a986a2c6be8bca793` | `bf0574eb11cfeb37b1f734c49866b6b6ae72e929` | LF |
| `docs/TECHNICAL_DEBT_REGISTER.md` | `c1b5212e4b35c46d91246f2e3933609c247c39bb49132de8f3550cccc2f1dbcb` | `1711280ca9a0bf8d29cac0db9f00f607f45fc037` | LF |
| `docs/quanonic/OPERATIONS_AND_RUNBOOKS.md` | `b4d13b41567607803bd9b84a91002224f5691f41b9d2a3c93163d1bf343c696f` | `7a34952499de3ef82182ab628879d8ed2c2f389d` | LF |
| `docs/quanonic/PORTFOLIO_RISK_AND_EXECUTION_BOUNDARIES.md` | `8972a3349e122685929b83495341f111a68bc7257e1bf9d2c357cbd5c354d221` | `998bb7309956a31f5b1a83472cbdcc978ec61020` | LF |
| `docs/quanonic/RESEARCH_PROGRESS.md` | `a0a5f140650a69a07e7d08b2a694d1523107f1df517cf31e4486fca6dbaf369b` | `9baee501547414e8a1098a07580c1fb251cb9bd5` | LF |
| `docs/quanonic/ci/ACTIONS_PINS.md` | `a9fd926c83d86452b59379f6b23a1172abdc31067e43f6dd1c5fe8584d662f93` | `2af0ff65b01c2d7e0b0844eb2596b140f15ea53f` | LF |
| `docs/quanonic/dashboard/EXPOSURE_MANIFEST.md` | `a38ed388819c2f0f8b251854f2512a269f47e179e051b6834277eceadce0f5b9` | `86e585cbe73fd399e797b825bb4ecbb44383c65a` | LF |
| `docs/quanonic/missions/M07b_ci_parity_fix_2026_12_03/COMMIT_RECORD.md` | `837faab345b07128a218249219a5497330b5e6708b5bcd041167ee46bf2788ea` | `f4beabd0257f5e0085bfc91a8898dc6c05f381a6` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/00_MISSION_REPORT.md` | `f8c2ff87143423d1a68f398d84ea1fa064fa7fb5c3d23edbe615d7220be4ee5b` | `d6825c4b51cfb0438f75fb26fb6f6ca098559878` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/BASELINE_HASHES.md` | `73dd9e8d6a4ea41fa818fb573767aa653559f0370d69a62463dbe074189ce242` | `56fc5e37af08c6dff7df57f591824529e2948daa` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/CHANGE_MANIFEST.md` | `578bc3091f4ad62709eb3bebe7a56798c9c4dbd1438bd4deb3a1fbc1a212eaff` | `fe2b40a836383a3ee895493af878d7027c65f50e` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/CHECKPOINT.md` | `28a88182505ec611d151905b91c58730f36fc6eb0a439e3cdc10f5aee28539f9` | `6b98dbe37d0cbdec339e2b12615b466389db6aec` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/DEPENDENCY_AUDIT.md` | `b38d2fde1b2a663b44f8360129119a71b0c8f441defbd5870167c4dc22c333b2` | `af7b5e34fee6348f57410f239306323ffa0d72f4` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/OWNER_QUESTIONS.md` | `26c0c084eaa4cf800c17c1d0436685f67b0464fb876ee43f1216fd52ad5bcccc` | `92a29e9bd9398ecb569e4fdf2dbfe2d727e92540` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/PART_A_REPORT.md` | `d990c92663b9bb2bf6968e8e0f5af1cb98287514f18064f67f05a6a8805a44fd` | `7534a2740a8a04627a0ae87742d3e1ecdc0babe2` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/POST_MERGE_WATCH.md` | `2e93033cd592eed6641a5443c9f899a2782d80f47ba864aa3569b864b1e52ef7` | `8462e8a93deec2baa22f1bf1e8a89d3f277800b0` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/RUNBOOK_ALERTS_GMAIL.md` | `9ed87534722658a3791bf0fb20c45c105b42ca3e43bf6ea6b6b29d135adfd18c` | `be8438b509ed3e204a6d4d198be27eb3bb2287e3` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/RUNBOOK_UNIQUE_INDEXES.md` | `1c0a42b1e1c1f1c2d3e7f7afeba45a9f4751a2da0c75982b1c3ad592d8c53990` | `c7c77111a01a6330d38abfd8ee86889b14b72914` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/SECURITY_GUIDANCE_CHECK.md` | `e78636d541171b936b91c6b9cdbda278227abb20c77a32572efcfca4f78556da` | `0c727696c1573784717086f612bdb0d7fae07d71` | LF |
| `docs/quanonic/missions/M08_post_launch_hardening_2026_12_04/VERSIONING_DECISIONS.md` | `20cc7498bfb60adff1e7e08e36f7e5330021d832ce595a25fb6ee31acf5a3ca1` | `c3557e71e779495e19d9421109130d1f61682b7e` | LF |
| `requirements.txt` | `d2a3c662441394c4d59836457757e0b3a3b63506b2d0f8255a3e0e4b13819bd9` | `3c83f223ad96843e3210abb827f4c0edde89195f` | CRLF |
| `scripts/alert_selftest.py` | `4fcc442801aea1850d764968f54ec4859a3adf905bd50933f903343c0f03de1a` | `ba1d0fabcf9ebf4c7722d7055e7bbd5e9c8b5f66` | LF |
| `scripts/build_owner_dashboard.py` | `2e0888e5c59ee819582284f41f0a3fdfffa6701d2feac5259ae3be7fc7b2eee0` | `041e3fc7104eaba51875f975512bda191550e718` | LF |
| `scripts/migrate_unique_indexes.py` | `0c09d2faa90c99598cb3a464d84a9698d9134fb5860a9dddbb71925c65e75b6d` | `fb2b185592dcab158698c618f7bf5807ab42f7b7` | LF |
| `scripts/public_exposure_audit.py` | `3f8e2dc141208d9d5a65f4046da3a581b798ed5487dd78fad327489b18202646` | `a460c1f10e67ce8bb20814e2b82eb318ee4d8e0d` | LF |
| `scripts/run_health_summary.py` | `8d1e5525414c3569bed8f82ab8b44105e7583e314ef5b32a772869e5d180df1e` | `549e830d61099d994dd2040bec411cd2daa997a8` | LF |
| `scripts/version_comparison_report.py` | `e8b8adcd403bbee5986b0918083aa85c4b1bf09517d61e19e6644d60771e132a` | `05cac65d256f82c7ec9dd5d1643c908f5b762285` | LF |
| `src/dashboard.py` | `2629e3083d647ca1bc44c6da241c519425094efdb8c9e96ae5a7727b4976adb5` | `cb9a2172bb8bfd602692888a726c1b2dc28f4746` | CRLF |
| `src/data_access/trading_loop_schema.py` | `8227655fcded06cf72c5a065a517cee89fb8cb0259ba8ee9baad0839786968d9` | `f3d93e6df5b1d37731d37f4b6dd2fcb9009fc4f8` | CRLF |
| `src/data_access/unique_index_migrations.py` | `f6f708f9b010fd3f065a816afb39fd013e0eea554630e34c1a9fac930b318918` | `80cb690cda2031b9d706be1e475dd5ea1322e14a` | LF |
| `src/domain/trading_loop_models.py` | `315b7541c50f14dbb87a4ea0c58cd1b822dcc2b3194f7bdae5e933ef59d0b9f2` | `964d1824f1b30d87c3476f3fc5be44a062800b75` | CRLF |
| `src/email_notifier.py` | `ea9c5176d0922ec2f9b0b11ba9c3e72ace565bf2ff2634992ad7dcd7c9755fff` | `af149cee116e067e397876401dfa58a187b645c4` | CRLF |
| `src/safety/denylist_reader.py` | `a4367dcaf259b7b8d45a8e76b468401caa460bfe57ab203bc16cea664f7090a5` | `1b0c031f8711aa3d7a0dbc1b05b6844aeccd8d8e` | LF |
| `src/safety/public_exposure.py` | `6c42ec8cdeb83f981f7dab28bf29299db941fc1711d113a6ea5d28468fbd961b` | `848ea05859a9b0eb1521608e1ce7ad35249186fe` | LF |
| `src/trading/eligibility.py` | `83a9f10a1229a2362ccb3f2e3241c3fe0d645252d17707fd2d497fcc51cd1c63` | `a413293ca64b31e8785402db6469227a0391939d` | CRLF |
| `src/trading/repository.py` | `e0ec9401a694eea6642b71273684eb1aa9336175dc32e10b5a5842cd91e02082` | `44bf3e1663a0fabd8bdda638d48f0d4fb3978601` | CRLF |
| `test_email_setup.py` | `6ab7392de50693776d714ac5f3600a336aa5b988e7d26ac235998d4a6f5139e4` | `097452657c9d1b4333dd972a9f6e06563575237b` | CRLF |
| `tests/safety/fixtures/m08_dashboard_payload_pre_m08.json` | `44e7dd772486a4735939bc473f35cec3f81af5213543adef75b5ff25141335ff` | `92cdc275f3afb621bacb4d0036789db34fa91008` | LF |
| `tests/safety/fixtures/m08_dashboard_payload_terminal_data_v2.json` | `51a3742d7eff1996724891fad9238acf201a0b78b5164daa8aadb1092df711b6` | `fa7bd8cb17ccc7d0ad0da3168ea39d12d487fb00` | LF |
| `tests/safety/test_m05_action_pinning.py` | `581f6c9c1a01d477baac6c96198d95d9df83db0bb7d33d41a950d33b88bb687d` | `d28898238df2fb8cc703e216e7d806afc1b2a011` | LF |
| `tests/safety/test_m05_protected_content.py` | `777322d2402a49bfc31f59c8a7aa8ed7614e0919fe95ead8c0b0233c3df5e0af` | `2720ecca1c4764249c903b2acf1b2bfd68271751` | LF |
| `tests/safety/test_m06_protection_v2.py` | `98bd22e99c9c23e57454f670a3afd2d4f8c251df9e5271d21fe12f297d473ca1` | `96862ae0a8a6bf3d7cef6d13f85250f4718731dc` | LF |
| `tests/safety/test_m06_unique_indexes.py` | `dafb6f53743c7e8e729f89ec9b62c0106ec3e23abae0c7164fc63c134ab919aa` | `c11c06d742cead632a627608ff69b6289796f37d` | LF |
| `tests/safety/test_m07_loop_protected_gate.py` | `4d08c62fcb7b1cdfcd706995f9296758d34b2379d03d2f4fefdd1a579e06874f` | `de8efb84805352b14af3ad9b43bb191762e3274b` | LF |
| `tests/safety/test_m08_actions_manifest.py` | `f8df6a457a5c47893c5e4d41f380e7fe55abb5077dda115870593e6ed9598698` | `a173b5db9359be62b39d3574c53960fb421298ed` | LF |
| `tests/safety/test_m08_alerts.py` | `7356b22082f1b258b01f7ba6d605c8e29b02f9a58b1651b85cdfc327cf45b189` | `3c222f8d2bfee895e10fb925ed2bba851798fc7c` | LF |
| `tests/safety/test_m08_dashboard_exposure.py` | `21fcb8395c036d313eb3afdcb8b35409ab8f4537418aff677e6a1783f36eb2c6` | `e62b7df19f93ec9df6b653be33054a79005dcf54` | LF |
| `tests/safety/test_m08_dependency_pins.py` | `a0438705e5a206245fd5c06a1e98f18082abc18b6033ae86a58146cb49153c74` | `28d86afcab276df7e23a18fef6f60f790863e240` | LF |
| `tests/safety/test_m08_exposure_audit_script.py` | `839191d7dec7e95c0afa0b85f0d5ec5e7e7fdf7ee914e6fe3bc1f3e29f490530` | `f29ab697ee1f640821eea15ed4cf512e306f3d20` | LF |
| `tests/safety/test_m08_owner_view.py` | `b1e65725007414a6548c2ad02e904f04ee6c86b6aec8d4b3bc1ffe8847a17423` | `231889a02a91cd0d0a7be1b23de5cb0f0669a4f4` | LF |
| `tests/safety/test_m08_pages_guard.py` | `4dbe41edff96222cfb5f47a8b81bfb918df646e9a28e6d59355630514fd24663` | `808eae28407ee73ec713ccf458d9579be085e14e` | LF |
| `tests/safety/test_m08_run_health_summary.py` | `a96831c5cb9f208a4c44324a14ebb3d755a8bd82affbe5e72421a7077113d171` | `3760caf3a08f9214cd9422188c554b92f3dcf0c3` | LF |
| `tests/safety/test_m08_unique_index_tooling.py` | `3961e710e218c09fd94117fcac39bc52f1244dbac6c1292f7a75f158a2678482` | `fd9964a75d4de9d877b8821f1ed75f281c6306e3` | LF |
| `tests/safety/test_m08_versions.py` | `e1cb14709bd18e94703dc1afea964b41b0cdd3e9a98b68eab3d307a95126d1d5` | `340a303140902b5a3163ab3a4f35c78abc8b00fc` | LF |
| `tests/scripts/test_td35_scope_b_publication.py` | `3fc0297df24e732a98ca548c486da1b0a109f146f71bfff4286439dd0f93fad2` | `082401f0f0c19784c076a68593027f70eb6b522e` | LF |

## 3. Protected paths: metadata only (existence, size, mtime)

Identical to `BASELINE_HASHES.md` §2 for all 9 paths (VERIFIED). No content was opened, hashed or staged.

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
