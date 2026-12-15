# M10A — Postflight hashes (Part A)

Recorded **2026-12-13 15:40:34 UTC**, just before the Part A commit, by the mission helper `baseline_m10a.py` (stdlib
only, `python -I`, outside the repository). Protected paths are checked with `os.stat` only: no protected file was
opened, read or hashed (mission prompt §2.1).

## 1. Code

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` at the branch base | `f7fae485c3da1f352035836eb74d3bbbc1f382a6` | `1166ba05be7dcdf2f7530440849602dcc43a2cdb` |
| `origin/main` at close-out (moved, see below) | `12c2f790c4792a156b2f658668817c9785f79a42` | `fd2c6587755959367ee2b5cb532199cdc20cf514` |
| `HEAD` before the Part A commit (`babd5b4`) | `babd5b4406547ea5c839677dfe7865d55b2e697f` | `43d17fb64ab81d56e2ded895947764ee5a17857b` |
| CI-parity candidate of the Part A change set (dangling, built from a temporary index file; see `evidence/A12_CI_PARITY.md`) | `add243dba34c209bb03e93f664a92e80cdbd9eda` | `490910295f43a048287b1bcb256e18cc0471f022` |
| Candidate merged with `origin/main` `12c2f79` (CI-parity run 2) | — | `92c79e04fe24d5fe3c89053d273b63c35ab88558` |

`origin/main` moved during the close-out, through the desktop app's background fetch (reflog, 15:40 UTC). It moved
by one bot commit, `12c2f79` "Pipeline run 2026-12-13 15:25 UTC", which changes one line of `docs/index.html`; it
touches no Part A path. CI parity was re-run on the new merged tree (§2.7). The branch is not merged with it in Part
A.

## 2. Protected paths — metadata only

**Identical to `BASELINE_HASHES.md` §3** (VERIFIED, all 15 entries: existence, kind, size or direct-entry count,
mtime). This is also identical to the M09 postflight record. In particular:
- `data/marketlens.db` is 195,997,696 B and `data/marketlens_corpus_v2.db` is 205,807,616 B;
- their mtimes are 2026-09-11 08:21:56 and 2026-10-04 16:55:40 UTC;
- there is no `-wal` or `-shm` file;
- the 5 untracked protected files are unchanged and were never staged.

## 3. The Part A change set as tested

The git blob id of each of the 59 paths of the CI-parity candidate `add243d`, as git stores it. The commit adds three
close-out records written after the candidate:
- this file;
- `evidence/A12_CI_PARITY.md`;
- `evidence/A12_PRECOMMIT_SCAN.md`.

The check that the committed blobs equal these is in `COMMIT_RECORD.md`.

| Path | Git blob id |
|---|---|
| `docs/TECHNICAL_DEBT_REGISTER.md` | `91ebb4002e99a9e357e3411ded68c8142ed14b38` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/BASELINE_HASHES.md` | `6c1fbb45f71eee71b29d3708c295fc4c217a0eb3` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/CHANGE_MANIFEST.md` | `fd52c49b3edfa31c2a6ab7889ac8ff12905b9349` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/CHECKPOINT.md` | `47cb271b503a07d97683ab7c3567f49461bf3b46` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/COMMIT_RECORD.md` | `be68c5bbd2e2b4a0e97f84652e9e5a642b441bcb` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/MISSION_PROMPT.md` | `6a675c035dd4f1720c7e2c4228369e11f3175289` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/OWNER_QUESTIONS.md` | `9c10977f01d6eb8801347508935e778bd4303ab5` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/RUNBOOK_RESEARCH_BACKFILL.md` | `930089ff0513c8da2961d5c151935eb06ba96e91` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/evidence/A0_BASELINE_CI_PARITY.md` | `a301a2e9020ea3e4ed361bc40afc60eb659135a7` |
| `docs/quanonic/research/EVENT_STUDY_V2_SPEC.md` | `695c3957eab6c3116150506e7b364491fd9a75e2` |
| `docs/quanonic/research/RESEARCH_STORE_DESIGN.md` | `1d69f70225d49edf445c69628e9686d1114cdc29` |
| `docs/quanonic/research/SECURITY_MASTER_V2_DESIGN.md` | `79e8954e3c326db4e250a064b1dad29c8a7d00fc` |
| `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` | `29f351bd7c71844c2f3fc85d43ebfbf0dd5eb037` |
| `scripts/build_owner_dashboard.py` | `3f253ff214d93f4502efcd3c7115bef2e3a8424f` |
| `scripts/research_backfill.py` | `c33363d43341acebe27328ee53e814753648de95` |
| `scripts/research_data_quality.py` | `03429a331c9a85bdf0b21992c30af85a350ae9fd` |
| `scripts/research_engines.py` | `36e3dd40b12b8d3ab3b5e1c648606d9032334a56` |
| `scripts/research_owner_view.py` | `244b57b78105ed0313b803adb58378cf801825cb` |
| `scripts/research_stage_gate.py` | `294fd6b308ca3c6d2965982676ac1ee5c9c34412` |
| `scripts/research_unseal_holdout.py` | `f32928f8f5af7a2e2bacb636edac61d814f43bcd` |
| `src/data_access/table_owners.py` | `bd6631a03876eb28a77b94bdc5aa2a90f0e52b17` |
| `src/research_store/actions_v2.py` | `3ce967be5472646318cf54544c19c0fb7a826b0f` |
| `src/research_store/backfill_v2.py` | `c2425943958cfa06f811161b0481e629f99cc631` |
| `src/research_store/backtest_v2.py` | `6a498c1f2968bccfe25acae918c00a2039dd2f7d` |
| `src/research_store/bars_v2.py` | `438bb4a39a7b366aac94498ad3b6b273b1b050ac` |
| `src/research_store/costs.py` | `08318b6053849c063cf3d9f2265d0196263844dc` |
| `src/research_store/engine_runner.py` | `f5d2e617cb908fbda46e112087c7361c179f5266` |
| `src/research_store/event_clock.py` | `53bce37082885841a13042e6c6334d3db89fd391` |
| `src/research_store/event_study_v2.py` | `02d78b71d184117195950d35e06c69008ee82779` |
| `src/research_store/events_m10.py` | `ccf1eda83ee4f718aabb549d6f690eb333dff520` |
| `src/research_store/holdout.py` | `f649607c0cd0f2adda8e8cbe1ece335d40f09cab` |
| `src/research_store/owner_section.py` | `bb836fb51b4cb37f980089cd6f628f17c02f8b9a` |
| `src/research_store/prereg.py` | `5860e9255a0c2cb81e7a9e3660130636da9100c0` |
| `src/research_store/quality.py` | `f31cb3f0fdb16c425d33a52ee9fce7df9e803002` |
| `src/research_store/quality_v2.py` | `017a9bc9ac9f312b05be6d1be1ad8137d7a67052` |
| `src/research_store/reader.py` | `32eb5c7e1a502938ba89ae357580ffb8adfd6f28` |
| `src/research_store/reader_v2.py` | `367e08226be9f356defaf9fa994352e708c7159a` |
| `src/research_store/returns_v2.py` | `2be51349a2f1ddf525150c398c2e84355ea68d9a` |
| `src/research_store/schema_v2.py` | `cb82b2b3651a122f557c97cd3471e65922c2e26f` |
| `src/research_store/sec_listing.py` | `ea293a6d7098e0bb44aa9a815ab8b773cab90ed9` |
| `src/research_store/security_master.py` | `5356edef6d075caa45ef5955ce1b5e3bbcda1ef2` |
| `src/research_store/stage_gate.py` | `2d21bc11e473fd4ebff6df7f60c1eac548bdee8a` |
| `src/research_store/stats_v2.py` | `2c0b5a8c6ea046e06f1be44e892fada997a7d664` |
| `src/research_store/subtypes.py` | `d8673b98257d9eaa67fd4a606e93b37e4ad6c000` |
| `src/research_store/universe_v2.py` | `ffec016c8d3b6cf5653bfebe9d0b4124475125f5` |
| `src/research_store/writer.py` | `e6d8aff900e6cc07cb72012a9e97ee6ee70c3e9a` |
| `tests/research_store/test_m10a_backfill_v2.py` | `c5744f3d6441ad80f64caaca8774ab0b3d5fab4b` |
| `tests/research_store/test_m10a_backtest_v2.py` | `8b37443e60a70fb9aab5781b61267e511d4aac24` |
| `tests/research_store/test_m10a_bars_returns.py` | `f260488903d99b8d6ce8a5897df6f98478b46b19` |
| `tests/research_store/test_m10a_engines_dry_run.py` | `32325a75ccb94b0d43bf3ba41be4579718659978` |
| `tests/research_store/test_m10a_event_study.py` | `34ca48a6ea6cdcbf7a9000faef951efd7b8f0f1a` |
| `tests/research_store/test_m10a_owner_section.py` | `b9a3d2301dad13ab3bb3b43d93d3458fed95b0e9` |
| `tests/research_store/test_m10a_prereg_gate.py` | `02645fee9cb06735efab184ccd21af3771e0c830` |
| `tests/research_store/test_m10a_quality_v2.py` | `e94d30f608f265a165a02bb2d6dc3e5298d3c6b0` |
| `tests/research_store/test_m10a_schema_v2.py` | `fb0a7156b958550318976556e19261c29ae936c5` |
| `tests/research_store/test_m10a_security_master.py` | `d7f13c8f9b8a0b80bc09465ffa6ac0f07861afb4` |
| `tests/research_store/test_m10a_universe_v2.py` | `b58a402851af5c3756a501b97e2d3a56bbc9ed65` |
| `tests/safety/test_m09_research_store_guards.py` | `9e42371350c3c3823f6caec3f6e1d1a59526e287` |
| `tests/safety/test_m10a_research_guards.py` | `43cfd7f278ceea9a8fa034d160a537d90641f6ec` |

# Part B postflight (2026-12-14)

Recorded **2026-12-14** by the same helper (`baseline_m10a.py`, `os.stat` only), after the review fixes and before the
B3 commit. No protected file was opened, read or hashed.

## B.1 Code

| Ref | Commit | Tree |
|---|---|---|
| `origin/main` (unchanged since the B3 merge; `git ls-remote` checked) | `689c99896481beb78eec9ed943adff7041bb77f4` | `0ebe344987c258a026172655c51936520f8f7a55` |
| `HEAD` before the B3 commit: the merge `4884de6` | `4884de693ff7c0b9614d3e61f3b1ef6c3b0cc342` | `5533136f2b7920f91a2e1e082475bc5a31c38a52` (= CI-parity run 1 tree) |
| CI-parity candidate of the B3 change set (dangling, `git commit-tree` from the index; no branch moved) | `9cb9ba506ce521178177d90afdeaad7ed6780cca` | `f9e25eb7ca546464f5899fd5e0fcdf776f881153` (= `merge-tree origin/main` of it, CI-parity run 2) |

## B.2 Protected paths — metadata only

**Identical to the B0 re-entry record and to the first Part B postflight** (VERIFIED, 15 of 15 entries: existence,
kind, size or direct-entry count, mtime); no `-wal` or `-shm` file; the 5 untracked protected files unchanged and
never staged.

## B.3 The Part B change set as tested

The git blob id, in the candidate `9cb9ba5`, of each path changed by Part B (`edb7edf`) and by the B3 review fixes,
except the five records the B3 commit still completes after the candidate (`CHECKPOINT.md`, `COMMIT_RECORD.md`, this
file, `00_MISSION_REPORT.md`, `evidence/B3_CHECKS_AND_REVIEW.md`). The check that the committed blobs equal these is
in `COMMIT_RECORD.md`.

| Path | Git blob id |
|---|---|
| `docs/TECHNICAL_DEBT_REGISTER.md` | `df6cdebdd6563fc3b63876dcc09560ba9dc0fc43` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/CHANGE_MANIFEST.md` | `83d136a4364f4253d03ac436a5ba102703923fa4` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/OWNER_QUESTIONS.md` | `d8253f00642e0fdb6aa03a9b5fcb2781e29bce5c` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/PART_A_REPORT.md` | `f06f3328abc1094c29f41e2a8c337c96ebb291dd` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/RUNBOOK_RESEARCH_BACKFILL.md` | `61d61a7151e953c466b49202999eb3ebfb8db773` |
| `docs/quanonic/missions/M10A_research_framework_2026_12_13/evidence/B1_B2_SAMPLE.md` | `47bc10425748aeda36133bf3f179bfc1c9bb91ef` |
| `docs/quanonic/research/RESEARCH_STORE_DESIGN.md` | `00e3dcb6051641959ddc756da77414ec2ef3de3c` |
| `docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md` | `b9293992ef1124882127ea56891dd1694e0dac8d` |
| `scripts/research_backfill.py` | `358f32bf9e4d68eb53cd7e98eb074f7d800b974e` |
| `scripts/research_engines.py` | `ca21d6306ebc74cf5f49a129eb553b21db4f9874` |
| `scripts/research_unseal_holdout.py` | `788db5340697d8dc61b39a1c82d45ccc7ae5a4e1` |
| `src/research_store/backfill_v2.py` | `e7c435e0b7f8cf01232e30ded51bb83af8163280` |
| `src/research_store/backtest_v2.py` | `9789d65cbbf66338f3e690451ce3c4fd2d155c0f` |
| `src/research_store/bars_v2.py` | `330d6c065902fb342b1996610d4fc92e153f7f6e` |
| `src/research_store/engine_runner.py` | `10c430312a9243769b637feb2d946e87e1d8db26` |
| `src/research_store/event_study_v2.py` | `30cb719ce00605ee2671a7b6e0e847c142bf46e3` |
| `src/research_store/events_m10.py` | `44136c2994f69a79463801b648d8b30a2272064b` |
| `src/research_store/holdout.py` | `6fea4f7f84a5b53e0fae14ba83178b82c6160c89` |
| `src/research_store/http.py` | `c00968c575ac3a5acd32fe590147bb115ea80e9a` |
| `src/research_store/prereg.py` | `dd383de0eed2728321666056e5127609cd30dd07` |
| `src/research_store/reader.py` | `84d7f2233110dc8e84090c764e942bf8939dd519` |
| `src/research_store/reader_v2.py` | `cd1b9bcec144baa7a4367e4ca8beac58e1ff2837` |
| `src/research_store/returns_v2.py` | `0d8fa2eadbc744368572833e684930a73702e605` |
| `src/research_store/sec_edgar.py` | `0d0844d72512ddf65fa5be2526da350eea8fd807` |
| `src/research_store/sec_listing.py` | `de9de218bc5b8c0923dda9e53844d712545015da` |
| `src/research_store/security_master.py` | `a8e6d6e526d9c4a81c425930ae666d222436a89b` |
| `src/research_store/subtypes.py` | `e47bf17f53db730433e0aa1a4a26d07ca6b2b412` |
| `src/research_store/writer.py` | `d97222c8c1bcdc304f11d6fc386620f03c9c5f76` |
| `tests/research_store/test_m10a_backfill_v2.py` | `d41939c890e4d37609798c8123c7710d7f7e2216` |
| `tests/research_store/test_m10a_engines_dry_run.py` | `34f38f302d25a797bb283deb08f830895a0862c3` |
| `tests/research_store/test_m10a_prereg_gate.py` | `6c4adff1844f628c524401339ddb93850849e464` |
| `tests/research_store/test_m10a_review_fixes.py` | `56eaae7772915e108237e5c58bba70b54298e8ca` |
| `tests/research_store/test_m10a_security_master.py` | `d4a3e6a1d5b404c3ec1989f420de65029db30f9e` |
| `tests/research_store/test_m10a_server_errors.py` | `15c18e556946d78f517441e8b84fc34ebd05985b` |
| `tests/research_store/test_m10a_subtype_scope.py` | `7a673d6526ad8c4bcb9f2f7c387cfd718fd62d01` |
