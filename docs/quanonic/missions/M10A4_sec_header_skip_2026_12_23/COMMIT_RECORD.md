# M10A4: commit record

Branch `quanonic-m10a4-sec-header-skip`, created from `origin/main` `87d55cc` with `git switch --no-track -c`, carrying the 3 uncommitted M10A3 record files. No upstream until the push.

Before every commit: the noreply check (config, author, committer; by pattern, never printed), the exposure scan (`precommit_scan_m10a.py --cached`), the return/price pattern check (`return_price_check_m10a3.py --cached`, matches classified by hand). After it: 0 CR bytes in the commit object, `post_commit_check.sh`.

| # | Commit | Message | Files | Pre-commit scan | Return/price check | Noreply (config / author / committer) |
|---|---|---|---|---|---|---|
| 1 | `eead894` | `M10A3: post-push records` | 3 (the M10A3 `CHECKPOINT.md`, `COMMIT_RECORD.md`, `OWNER_QUESTIONS.md`) | 29 added lines, 0 hits | 29 added lines, 2 matches: a session share of the owner card and an exit code, not research figures | PASS / PASS / PASS; 0 CR bytes |
| 2 | `717c2e3` | `M10A4: sec-header-skip-v1, a stuck filing header no longer stops the 8-K step` | 16 (code, tests, design note, runbook paragraph, debt register entry, mission records) | 1,347 added lines, 0 hits | 1,347 added lines, 0 matches | PASS / PASS / PASS; 0 CR bytes |
| 3 | `cac0738` | `M10A4: fixes from the independent review, live check record` | 13 (code, tests, design note, runbook, debt register, mission records and evidence) | 189 added lines, 0 hits | 189 added lines, 0 matches | PASS / PASS / PASS; 0 CR bytes |
| 4 | the commit that adds this row | `M10A4: mission report, full-suite result, owner questions` | records only, no code or test | see the scan of the full range | see the scan of the full range | checked after the commit |
