#!/usr/bin/env python3
"""
scripts/promote_model.py
------------------------------
Inspect model eligibility, and promote a model to ACTIVE.

THE ONLY WAY A MODEL BECOMES PRODUCTION-FACING
--------------------------------------------------
Nothing else in this repository sets `trained_models.status` to
'active'. Not `train_models.py`, not `predict.py`, not the pipeline
workflow. This script is the whole surface, it is manual, and it
requires a name and a reason:

    python scripts/promote_model.py --list
    python scripts/promote_model.py --model tm-abc123 \\
        --approved-by "your name" --reason "why" --apply

WHY IT WILL PROBABLY REFUSE TODAY
-------------------------------------
As of 2026-09-05 every trained model in production carries
`beats_all_baselines = 0` and a negative r-squared. The gate reads the
evaluator's own `is_deployable`, so it will decline all four, and
`--list` will show why for each.

That is the correct outcome, not a configuration problem. The fix for
"no model passes" is a better model, and there is deliberately no flag
here that produces any other answer.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.safety.protected_paths import add_db_arguments, allow_from_args, resolve_db
from src.data_access.model_promotion_schema import (
    initialize_model_promotion_schema,
)
from src.data_access.model_schema import initialize_model_schema
from src.modeling.promotion import PromotionRefused, demote, history, promote
from src.modeling.selection import (
    SELECTION_LABEL_NAME, SELECTION_LABEL_VERSION, candidates, eligibility,
)



def line(title: str) -> None:
    print(f"\n--- {title} " + "-" * max(0, 68 - len(title)))


def show_candidates(conn, label_name, label_version=SELECTION_LABEL_VERSION) -> int:
    # M05 (P8, O-M04-10): the pool is one label DEFINITION (name AND version).
    pool = candidates(conn, label_name, label_version)
    if not pool:
        print(f"  No trained model exists for label {label_name!r} (label version {label_version!r}).")
        print("  There is no fallback to another label or label version.")
        return 0

    line("MODELS")
    for candidate in pool:
        print(f"  {candidate.summary()}")
        print(f"      label      {candidate.label_name}")
        print(f"      trained    {candidate.trained_at[:19]}")
        if candidate.evaluated_at:
            print(f"      evaluated  {candidate.evaluated_at[:19]}"
                  f"  ({candidate.baseline_count} baseline comparison(s))")
        for reason in candidate.reasons:
            print(f"      - {reason}")
        print()

    promotable = [c for c in pool if c.may_be_promoted]
    active = [c for c in pool if c.is_active]
    line("VERDICT")
    print(f"  active now          {len(active)}"
          + (f"  ({active[0].trained_model_id})" if active else ""))
    print(f"  eligible to promote {len(promotable)}")
    if not promotable and not active:
        print()
        print("  No model passes the gate. The evaluator is reporting that")
        print("  none has shown an edge over its baselines on a large enough")
        print("  effective sample. There is no flag here that changes that.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    add_db_arguments(parser)
    # M05 (P8, O-M04-10): pinned by default to the label definition the
    # scheduled pipeline trains (src/modeling/selection.py). Never "any".
    parser.add_argument("--label", default=SELECTION_LABEL_NAME,
                        help=f"Models fitted against this label (default {SELECTION_LABEL_NAME}).")
    parser.add_argument("--label-version", default=SELECTION_LABEL_VERSION,
                        help=f"Label version (definition) of those models (default {SELECTION_LABEL_VERSION}).")
    parser.add_argument("--list", action="store_true",
                        help="Show every model and why it passes or fails.")
    parser.add_argument("--history", action="store_true",
                        help="Show past promotions and demotions.")
    parser.add_argument("--model", default=None, metavar="TRAINED_MODEL_ID")
    parser.add_argument("--approved-by", default=None,
                        help="Who is taking responsibility. Required to "
                             "promote; deliberately has no default.")
    parser.add_argument("--reason", default=None,
                        help="Why. Recorded permanently.")
    parser.add_argument("--demote", action="store_true",
                        help="Withdraw the model from production instead.")
    parser.add_argument("--apply", action="store_true",
                        help="Actually write. Without it this is a dry run.")
    args = parser.parse_args()

    if not (args.label or "").strip() or not (args.label_version or "").strip():
        # M05 (P8, review F8): an empty value would mean "every label" downstream.
        print("REFUSED: --label and --label-version must name one label definition (no empty value).")
        return 2

    if not os.path.exists(args.db):
        print(f"No database at {args.db}.")
        return 1

    conn = resolve_db(args.db, apply=args.apply, allow_protected=allow_from_args(args), scratch=True)
    initialize_model_schema(conn)
    initialize_model_promotion_schema(conn)

    print("=" * 72)
    print("MarketLens - model promotion")
    print("A model becomes production-facing ONLY through this script.")
    print("=" * 72)

    if args.history:
        records = history(conn, args.model)
        line("PROMOTION HISTORY")
        if not records:
            print("  Nothing has ever been promoted or demoted.")
        for record in records:
            print(f"  {record['promoted_at'][:19]}  {record['action']:8s}"
                  f"  {record['trained_model_id']}"
                  f"  {record['from_status']} -> {record['to_status']}")
            print(f"      by {record['approved_by']}"
                  + (f" @ {record['code_version']}" if record['code_version'] else ""))
            print(f"      {record['reason']}")
        conn.close()
        return 0

    if args.list or not args.model:
        result = show_candidates(conn, args.label, args.label_version)
        if not args.model:
            print()
            print("  To promote:  --model <id> --approved-by <name> "
                  "--reason <why> --apply")
        conn.close()
        return result

    if not args.approved_by or not args.reason:
        line("REFUSED")
        print("  --approved-by and --reason are both required.")
        print("  A promotion without a name and a reason is an automatic")
        print("  promotion with extra steps, which is the thing this gate")
        print("  exists to prevent.")
        conn.close()
        return 2

    action = "DEMOTION" if args.demote else "PROMOTION"
    if not args.demote:
        # M05 (P8): a model is promoted only within the selected label
        # definition. Demotion (withdrawal) stays possible for any model.
        target = eligibility(conn, args.model)
        exists = "no such trained model" not in target.reasons       # review F8: existence, not a field
        if exists and (target.label_name != args.label
                       or (target.label_version or "v1") != args.label_version):
            line("REFUSED")
            print(f"  {args.model} is trained on label {target.label_name!r} "
                  f"(label version {target.label_version or 'v1'!r}); the selected definition is "
                  f"{args.label!r} ({args.label_version!r}).")
            print("  Promotion never falls back to another label definition; name it explicitly")
            print("  with --label / --label-version if that is the intent.")
            conn.close()
            return 2
    if not args.apply:
        line(f"DRY RUN - {action}")
        show_candidates(conn, args.label, args.label_version)
        print(f"  Would {action.lower()} {args.model}.")
        print("  Add --apply to write it.")
        conn.close()
        return 0

    try:
        if args.demote:
            record = demote(conn, args.model, approved_by=args.approved_by,
                            reason=args.reason)
            records = [record]
        else:
            records = promote(conn, args.model, approved_by=args.approved_by,
                              reason=args.reason)
    except PromotionRefused as error:
        line("REFUSED")
        print(f"  {error}")
        conn.close()
        return 2

    line("WRITTEN")
    for record in records:
        print(f"  {record.action:8s}  {record.trained_model_id}"
              f"  {record.from_status} -> {record.to_status}")
    print()
    print("  scripts/predict.py will now use this model by default.")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
