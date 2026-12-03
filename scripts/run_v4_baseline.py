"""
scripts/run_v4_baseline.py
-------------------------------------
QUANT & MODELS -- the corrected V4 baseline (src/modeling/v4_baseline.py;
docs/QUANT_MODELS_V4_CORRECTED_BASELINE_2026_11_10.md).

    PYTHONPATH=src python scripts/run_v4_baseline.py --out <NEW path>.json

GATES (each fails closed, exit 1):
  1. V4 exists and its SHA-256 is the recorded V4 hash.
  2. The independent TD-29/TD-30 verifier passes on V4 (skip only with
     --skip-verifier, for tests on synthetic data).
  3. The copied-feature point-in-time audit re-performs every INCLUDED
     copied feature with 0 mismatches, against an archive whose digests
     match the T6A manifest.
  4. V4's SHA-256 is unchanged after the run.
Output is refused if the path exists; it is written via `<out>.partial`.
No network, broker, market-data, production or ledger access.
"""

import argparse
import json
import os
import platform
import sqlite3
import sys

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, REPO)

from src.safety.protected_paths import add_db_arguments, RESEARCH_CATEGORIES, allow_from_args, guard_path  # noqa: E402
from src.modeling import first_baseline as fb  # noqa: E402
from src.modeling import v4_baseline as v4  # noqa: E402
from src.modeling import v4_feature_audit as audit  # noqa: E402
from src.research import td29_td30_verifier as verifier  # noqa: E402

# M02 (QB-194): the T7 source is named by the owner (--source-t7); no hard-coded default.
T7_SHA256 = "00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45"
ARCHIVE = os.path.join(REPO, "data", "archives")
MANIFEST = os.path.join(REPO, "docs", "recovery", "TD20_T6A_CANDIDATE_MANIFEST_2026_11_09.json")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_db_arguments(parser)
    parser.add_argument("--out", default=None, help="NEW path for the full result JSON")
    parser.add_argument("--expected-sha256", default=v4.EXPECTED_V4_SHA256)
    parser.add_argument("--source-t7", default=None,
                        help="the T7 research database (required unless --skip-verifier)")
    parser.add_argument("--archive", default=ARCHIVE)
    # M02 (QB-194): the T6A manifest lives under docs/recovery/ (protected); it is
    # named explicitly and needs --allow-protected-db.
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--skip-verifier", action="store_true")
    args = parser.parse_args()
    guard_path(args.db, allow_protected=allow_from_args(args, RESEARCH_CATEGORIES),
               purpose="open the database")   # M02 (QB-194): no protected default
    guard_path(args.manifest, allow_protected=allow_from_args(args, RESEARCH_CATEGORIES), purpose="read the T6A manifest")

    if not os.path.exists(args.db):
        print(f"REFUSED: V4 not found: {args.db}")
        return 1
    if args.out and (os.path.exists(args.out) or os.path.exists(args.out + ".partial")):
        print(f"REFUSED: output (or its .partial) exists: {args.out}")
        return 1
    before = fb.sha256_file(args.db)
    print(f"V4 sha256 before: {before}")
    if before != args.expected_sha256:
        print("REFUSED: V4 hash differs from the recorded hash")
        return 1

    gates = {}
    if not args.skip_verifier:
        if not args.source_t7:
            parser.error("--source-t7 is required unless --skip-verifier (M02, QB-194)")
        guard_path(args.source_t7, allow_protected=allow_from_args(args, RESEARCH_CATEGORIES), purpose="open the database")
        result = verifier.verify(args.db, args.source_t7, expected_source_sha256=T7_SHA256)
        gates["v4_independent_verifier"] = {"status": result["status"], "checks": len(result["checks"]),
                                            "fail": result["fail_count"]}
        print(f"V4 independent verifier: {result['status']} ({len(result['checks'])} checks, "
              f"{result['fail_count']} FAIL)")
        if result["status"] != "PASS":
            print("REFUSED: V4 does not pass independent verification")
            return 1

    conn = fb.open_read_only(args.db)
    try:
        fingerprint_row = conn.execute("SELECT value FROM remediation_run WHERE key = 'build_report'").fetchone()
        audit_result = audit.audit(conn, args.archive, args.manifest)
        included_copied = [m["feature"] for m in v4.MANIFEST
                           if m["decision"] == "include" and m["provenance"] == "copied_unaffected"]
        bad = {f: audit_result["features"][f]["mismatch"] for f in included_copied
               if audit_result["features"].get(f, {}).get("mismatch", 1) != 0}
        gates["copied_feature_audit"] = {
            "archive_ok": audit_result["archive"]["ok"],
            "features": {f: {k: audit_result["features"][f][k] for k in ("rows", "match", "mismatch")}
                         for f in audit_result["features"]},
            "window_articles": audit_result.get("window_articles"),
            "window_articles_collected_after_cutoff": audit_result.get("window_articles_collected_after_cutoff"),
        }
        print(f"copied-feature audit: archive ok={audit_result['archive']['ok']}, "
              f"included-feature mismatches={bad or 0}")
        if not audit_result["archive"]["ok"] or bad:
            print("REFUSED: an included copied feature failed point-in-time re-performance")
            return 1
        result = v4.run(conn)
    finally:
        conn.close()

    after = fb.sha256_file(args.db)
    print(f"V4 sha256 after : {after}")
    if after != before:
        print("FAILED: V4 changed during a read-only run")
        return 1

    output = dict(result)
    output["input"] = {"db": os.path.basename(args.db), "sha256": before, "size_bytes": os.path.getsize(args.db),
                       "build_report_logical_fingerprint_expected": v4.EXPECTED_V4_FINGERPRINT}
    output["gates"] = gates
    output["runtime"] = {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                         "platform": sys.platform}

    m, b = result["all_out_of_sample"]["model"], result["all_out_of_sample"]["baseline"]
    ds = result["dataset"]
    print(f"eligible {ds['eligible']} of {ds['observations_total']}; instruments {ds['eligible_instruments']}")
    for f in result["folds"]:
        if f.get("skipped"):
            print(f"  {f['fold']:14s} train {f['train_rows']:4d} test {f['test_rows']:4d}  SKIPPED: {f['skipped']}")
        else:
            fm = f["metrics"]
            print(f"  {f['fold']:14s} train {f['train_rows']:4d} test {f['test_rows']:4d}  "
                  f"AUC {fm['model']['roc_auc']}  Brier {fm['model']['brier']} vs {fm['baseline']['brier']}  "
                  f"skill {fm.get('brier_skill_vs_baseline')}")
    print(f"all OOS n={result['all_out_of_sample']['n_scored']} AUC {m['roc_auc']} "
          f"Brier {m['brier']} vs {b['brier']} skill {result['all_out_of_sample'].get('brier_skill_vs_baseline')}")
    print(f"result_digest: {result['result_digest']}")

    if args.out:
        temp = args.out + ".partial"
        with open(temp, "x", encoding="utf-8") as handle:
            json.dump(output, handle, indent=1, sort_keys=True, default=str)
        if os.path.exists(args.out):
            print(f"REFUSED: output appeared during the run; kept {temp}")
            return 1
        os.rename(temp, args.out)
        print(f"written: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
