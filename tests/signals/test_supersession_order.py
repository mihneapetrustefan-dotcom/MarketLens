"""
tests/signals/test_supersession_order.py
-------------------------------------------
One ACTIVE signal per (strategy, instrument), whatever order signals arrive in
(2026-11-12 transformation audit).

`SignalEngine._find_superseded` only demoted an ACTIVE signal OLDER than the
incoming one. Contexts are not processed in chronological order, so a signal
that arrived after a newer one was stored ACTIVE beside it.
"""

import os
import sys
import unittest
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.domain.signal_models import SignalStatus  # noqa: E402
from tests.signals.test_signal_engine import NOW, EngineTestCase, make_context, make_strategy  # noqa: E402


class TestOutOfOrderArrival(EngineTestCase):
    def run_at(self, days, value=0.03):
        moment = NOW + timedelta(days=days)
        return self.engine.run([make_strategy()], [make_context(cutoff=moment, value=value)], now=moment)

    def statuses(self):
        return sorted((s.provenance.source_information_cutoff, s.status)
                      for s in self.repo.conn.execute("SELECT signal_id FROM signals").fetchall()
                      for s in [self.repo.get(s[0])])

    def test_signal_arriving_after_a_newer_one_is_recorded_but_never_active(self):
        self.run_at(5)                                               # the newer view arrives first
        report = self.run_at(0, value=-0.04)                         # then an older, opposite one
        active = self.repo.active_signals("inst-nvda")
        self.assertEqual(len(active), 1)                             # was 2 before the fix
        self.assertEqual(active[0].provenance.source_information_cutoff, NOW + timedelta(days=5))
        self.assertEqual((report.signals_created, report.stale_on_arrival, report.signals_superseded), (1, 1, 0))
        self.assertTrue(report.is_balanced)
        older = [s for _, s in self.statuses()][0]
        self.assertEqual(older, SignalStatus.SUPERSEDED)

    def test_stale_arrival_points_at_the_signal_that_replaced_it_and_keeps_its_claim(self):
        self.run_at(5)
        newest = self.repo.active_signals("inst-nvda")[0]
        self.run_at(0, value=-0.04)
        rows = self.repo.conn.execute("SELECT signal_id FROM signals WHERE signal_id <> ?",
                                      (newest.signal_id,)).fetchall()
        stale = self.repo.get(rows[0][0])
        self.assertEqual(stale.superseded_by, newest.signal_id)
        self.assertEqual(stale.direction, "short")                   # the original claim is intact

    def test_any_arrival_order_leaves_exactly_one_active_signal_the_newest(self):
        for order in ((3, 1, 2), (1, 3, 2), (2, 3, 1), (3, 2, 1), (1, 2, 3)):
            with self.subTest(order=order):
                self.tearDown()
                self.setUp()
                for days in order:
                    self.run_at(days)
                active = self.repo.active_signals("inst-nvda")
                self.assertEqual(len(active), 1)
                self.assertEqual(active[0].provenance.source_information_cutoff, NOW + timedelta(days=3))

    def test_chronological_arrival_is_unchanged(self):
        self.run_at(0)
        report = self.run_at(1)
        self.assertEqual((report.signals_superseded, report.stale_on_arrival), (1, 0))
        self.assertEqual(len(self.repo.active_signals("inst-nvda")), 1)


if __name__ == "__main__":
    unittest.main()
