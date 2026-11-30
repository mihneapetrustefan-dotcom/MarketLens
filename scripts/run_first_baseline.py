"""
scripts/run_first_baseline.py
-------------------------------------
QUANT & MODELS -- run the first predictive baseline on the isolated T7
research database (see src/modeling/first_baseline.py and
docs/QUANT_MODELS_FIRST_BASELINE_2026_11_10.md).

    PYTHONPATH=src python scripts/run_first_baseline.py
    PYTHONPATH=src python scripts/run_first_baseline.py --out <new .json path>

SAFETY
  * The database is opened `mode=ro`; its SHA-256 is measured before and
    after and the run fails if they differ.
  * `--out` refuses an existing path. Nothing is ever overwritten.
  * No network, broker, market-data or production access of any kind.
  * The output is an evaluation. It contains no signal, order intent,
    allocation or position, and nothing reads it as one.

Exit status: 0 on a completed run, 1 on any refusal or failed check.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from src.safety.protected_paths import add_db_arguments, RESEARCH_CATEGORIES, allow_from_args, guard_path  # noqa: E402
from src.modeling import first_baseline as fb  # noqa: E402

#: T7 as recorded in the T7/T8/T9 reports. A different file is refused.
EXPECTED_T7_SHA256 = "00998e9024ee5333e1f065082397ea176a82b879a398bbf23921d4d657f84b45"


def _fmt(value):
    return "-" if value is None else (f"{value:.4f}" if isinstance(value, float) else str(value))


def print_summary(result) -> None:
    ds = result["dataset"]
    print("=" * 78)
    print(f"{result['experiment_id']}  (v{result['experiment_version']})")
    print("=" * 78)
    print(f"target   : {result['target']['label']} {result['target']['positive_class']}")
    print(f"rows     : {ds['observations_total']} total, {ds['eligible']} eligible, "
          f"{ds['eligible_instruments']} instruments, positive rate {_fmt(ds['eligible_positive_rate'])}")
    for reason, count in ds["exclusions"].items():
        print(f"           {count:5d}  {reason}")
    print()
    print(f"{'fold':14s} {'test window':25s} {'train':>6s} {'test':>5s} {'purg':>5s} {'rel':>4s} "
          f"{'AUC':>7s} {'BalAcc':>7s} {'Brier':>7s} {'BrierB':>7s}")
    for f in result["folds"]:
        window = f"{f['test_window'][0][:10]}..{f['test_window'][1][:10]}"
        if f.get("skipped"):
            print(f"{f['fold']:14s} {window:25s} {f['train_rows']:6d} {f['test_rows']:5d} "
                  f"{f['purged_label_overlap']:5d} {f['purged_related']:4d}  SKIPPED: {f['skipped']}")
            continue
        m, b = f["metrics"]["model"], f["metrics"]["baseline"]
        print(f"{f['fold']:14s} {window:25s} {f['train_rows']:6d} {f['test_rows']:5d} "
              f"{f['purged_label_overlap']:5d} {f['purged_related']:4d} {_fmt(m.get('roc_auc')):>7s} "
              f"{_fmt(m.get('balanced_accuracy')):>7s} {_fmt(m.get('brier')):>7s} {_fmt(b.get('brier')):>7s}")
    print()
    for name in ("development", "final_holdout", "all_out_of_sample"):
        block = result.get(name)
        if not block:
            print(f"{name}: none")
            continue
        m, b = block["model"], block["baseline"]
        print(f"{name:18s} n={block['n_scored']:4d}  AUC {_fmt(m.get('roc_auc'))}  "
              f"BalAcc {_fmt(m.get('balanced_accuracy'))} (baseline {_fmt(b.get('balanced_accuracy'))})  "
              f"Brier {_fmt(m.get('brier'))} vs {_fmt(b.get('brier'))}  "
              f"skill {_fmt(block.get('brier_skill_vs_baseline'))}")
    for name in ("development_bootstrap", "final_holdout_bootstrap"):
        boot = result.get(name)
        if boot and "roc_auc_ci95" in boot:
            print(f"{name:24s} days={boot['days']} AUC CI95 {boot['roc_auc_ci95']} "
                  f"Brier-skill CI95 {boot['brier_skill_ci95']}")
    print()
    print(f"result_digest: {result['result_digest']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_db_arguments(parser)
    parser.add_argument("--out", default=None, help="write the full result JSON to this NEW path")
    parser.add_argument("--allow-unexpected-db", action="store_true",
                        help="run against a database whose hash is not the recorded T7 hash")
    args = parser.parse_args()
    guard_path(args.db, allow_protected=allow_from_args(args, RESEARCH_CATEGORIES),
               purpose="open the database")   # M02 (QB-194): no protected default

    if not os.path.exists(args.db):
        print(f"REFUSED: database not found: {args.db}")
        return 1
    if args.out and os.path.exists(args.out):
        print(f"REFUSED: output exists and will not be overwritten: {args.out}")
        return 1

    before = fb.sha256_file(args.db)
    print(f"db sha256 before: {before}")
    if before != EXPECTED_T7_SHA256 and not args.allow_unexpected_db:
        print("REFUSED: database hash is not the recorded T7 hash")
        return 1

    conn = fb.open_read_only(args.db)
    try:
        result = fb.run_experiment(conn)
    finally:
        conn.close()

    after = fb.sha256_file(args.db)
    print(f"db sha256 after : {after}")
    if after != before:
        print("FAILED: the database changed during a read-only run")
        return 1
    result_with_provenance = dict(result)
    result_with_provenance["input"] = {"db": os.path.basename(args.db), "sha256": before}

    print_summary(result)
    if args.out:
        temp = args.out + ".partial"
        if os.path.exists(temp):
            print(f"REFUSED: temporary path exists: {temp}")
            return 1
        with open(temp, "x", encoding="utf-8") as handle:
            json.dump(result_with_provenance, handle, indent=1, sort_keys=True, default=str)
        if os.path.exists(args.out):
            print(f"REFUSED: output appeared during the run; kept {temp} as evidence")
            return 1
        os.rename(temp, args.out)
        print(f"written: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
