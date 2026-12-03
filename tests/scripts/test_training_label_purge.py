"""
tests/scripts/test_training_label_purge.py
---------------------------------------------
Training rows whose label window reaches into the test period are purged
(2026-11-12 transformation audit).

The chronological split's embargo is a fixed 6 calendar days, while a d5
label spans five sessions -- at least seven calendar days. A training row
just before the split boundary was therefore fitted on a label measured
from prices inside the test period. The label's real end is stored
(`research_labels.measured_at`), so the purge is exact.
"""

import inspect
import os
import sqlite3
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from scripts import train_models  # noqa: E402
from scripts.train_models import (  # noqa: E402
    EMBARGO_DAYS, chronological_split, label_end_times, purge_label_overlap,
)
from src.data_access.research_schema import initialize_research_schema  # noqa: E402

T0 = datetime(2026, 3, 2, 14, 0, tzinfo=timezone.utc)


class TestPurge(unittest.TestCase):
    def test_the_fixed_embargo_alone_leaves_a_label_that_resolves_inside_the_test_period(self):
        # Forty observations, one a day. A d5 label covers five sessions measured from the
        # first session AFTER the cutoff: eight calendar days across a weekend.
        cutoffs = [T0 + timedelta(days=day) for day in range(40)]
        ends = [cutoff + timedelta(days=8) for cutoff in cutoffs]
        train, test, _ = chronological_split(cutoffs, 0.7, EMBARGO_DAYS)
        first_test = min(cutoffs[i] for i in test)
        leaking = [i for i in train if ends[i] >= first_test]
        self.assertTrue(leaking)                                     # the defect: the embargo let these through
        kept, purged = purge_label_overlap(train, test, cutoffs, ends, "d5.abnormal_return")
        self.assertEqual(purged, len(leaking))
        self.assertTrue(all(ends[i] < first_test for i in kept))
        self.assertEqual(sorted(set(train) - set(kept)), leaking)

    def test_rows_resolved_before_the_test_period_are_all_kept(self):
        cutoffs = [T0 + timedelta(days=day) for day in range(40)]
        ends = [cutoff + timedelta(hours=1) for cutoff in cutoffs]
        train, test, _ = chronological_split(cutoffs, 0.7, EMBARGO_DAYS)
        self.assertEqual(purge_label_overlap(train, test, cutoffs, ends, "d5.abnormal_return"), (train, 0))

    def test_longer_horizons_purge_more(self):
        cutoffs = [T0 + timedelta(days=day) for day in range(60)]
        train, test, _ = chronological_split(cutoffs, 0.7, EMBARGO_DAYS)
        d5 = purge_label_overlap(train, test, cutoffs, [c + timedelta(days=7) for c in cutoffs], "d5.x")[1]
        d20 = purge_label_overlap(train, test, cutoffs, [c + timedelta(days=28) for c in cutoffs], "d20.x")[1]
        self.assertGreater(d20, d5)

    def test_unknown_label_end_falls_back_to_the_horizon_bound_or_is_purged(self):
        cutoffs = [T0 + timedelta(days=day) for day in range(40)]
        train, test, _ = chronological_split(cutoffs, 0.7, EMBARGO_DAYS)
        first_test = min(cutoffs[i] for i in test)
        unknown = [None] * len(cutoffs)
        kept, _ = purge_label_overlap(train, test, cutoffs, unknown, "d5.abnormal_return")
        self.assertTrue(kept)                                         # d5 bound = 11 days: early rows are provably clean
        self.assertTrue(all(cutoffs[i] + timedelta(days=11) < first_test for i in kept))
        kept, purged = purge_label_overlap(train, test, cutoffs, unknown, "custom_label")
        self.assertEqual((kept, purged), ([], len(train)))            # cannot be shown clean -> not used

    def test_no_test_set_purges_nothing(self):
        self.assertEqual(purge_label_overlap([0, 1], [], [T0, T0], [None, None]), ([0, 1], 0))

    def test_label_end_times_reads_measured_at(self):
        # M04 (QB-088, evaluation-contract-v2): measured_at is the START of the
        # label's end session; the label is knowable no earlier than the
        # legacy allowance after it (no observation row here, so no
        # instrument and no close-publication bound).
        conn = sqlite3.connect(":memory:")
        initialize_research_schema(conn)
        conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at) "
                     "VALUES ('o1','d5.abnormal_return','0.01','2026-03-10T20:00:00+00:00')")
        conn.execute("INSERT INTO research_labels (observation_id, name, value_json, measured_at) "
                     "VALUES ('o2','d5.abnormal_return','0.02',NULL)")
        ends = label_end_times(conn, "d5.abnormal_return", ["o1", "o2", "o3"])
        self.assertEqual(ends, {"o1": datetime(2026, 3, 11, 20, 0, tzinfo=timezone.utc), "o2": None})
        conn.close()

    def test_the_training_script_applies_the_purge_after_the_split(self):
        source = inspect.getsource(train_models.main)
        self.assertLess(source.index("chronological_split("), source.index("purge_label_overlap("))
        self.assertLess(source.index("purge_label_overlap("), source.index("X_train = "))


if __name__ == "__main__":
    unittest.main()
