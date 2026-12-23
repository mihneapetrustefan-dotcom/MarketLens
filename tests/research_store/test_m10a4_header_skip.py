"""
M10A4: `sec-header-skip-v1` (src/research_store/sec_edgar.py), offline, at N = 1 and N = 4.

A filing header that keeps answering 5xx is skipped, listed, and asked for again; the stored rows are those of a run
without errors. Every response comes from the synthetic mock EDGAR of M10A3 (loopback only); the companies, filings
and secrets are invented; the stores are files in temporary folders.

The world below is built so that a wrong write order gives a different amendment link (`fact_hash` does not cover the
link fields, so the tests compare whole rows with `store_digest`, and the links by value).
"""

import itertools
import os
import random
import shutil
import threading
import time
import unittest
from unittest import mock

from scripts import research_backfill as cli
from src.research_store import sec_edgar, sec_parallel
from src.research_store.http import ServerErrorStop, VendorStop
from src.research_store.rate_limit import RateLimiter
from src.research_store.reader import ResearchStoreReader
from src.research_store.sec_edgar import RETRY_WAITS, header_path, ingest_quarter, quarter_index_path
from src.research_store.writer import ResearchStoreWriter
from tests.research_store.m10a3_worlds import FETCHED, MASTER_HEAD, _header
from tests.research_store.mock_edgar import Fault, MockEdgar, MockEdgarTransport
from tests.research_store.test_m10a3_sec_parallel import (Case, Interrupter, ScriptedTransport, _parallel_http,
                                                          _serial_http)

Q3, Q4 = (2019, 3), (2019, 4)
MODES = (1, 4)
RESUME = " (resumable: run again with --resume)"
FULL_BACKOFF = [2.0, 4.0, 8.0, 16.0, 32.0]


def cik(company):
    return f"{4000000 + company:010d}"


class World:
    """Two quarters of invented 8-K filings. `acc[name]` is an accession, `path[name]` its header's URL path."""

    def __init__(self, fillers=12):
        self.routes, self.acc, self.path, self.rows = {}, {}, {}, {Q3: [], Q4: []}
        add = self.add
        add("one", 1, "8-K", "2019-07-08", "2019-07-05", "090000")                  # one original, then its amendment
        add("one/A", 1, "8-K/A", "2019-08-20", "2019-07-05", "100000")
        add("two-a", 2, "8-K", "2019-07-15", "2019-07-12", "090000")                # two originals of one period
        add("two-b", 2, "8-K", "2019-08-02", "2019-07-12", "090000")
        add("two/A", 2, "8-K/A", "2019-09-03", "2019-07-12", "100000")
        add("none/A", 3, "8-K/A", "2019-08-06", "2019-08-01", "100000")             # an amendment without an original
        # the index says 8-K, the header 8-K/A: linked among the originals, and a later original (earlier acceptance)
        # must not be in the store yet when it is
        add("mixed-a", 4, "8-K", "2019-07-22", "2019-07-19", "090000")
        add("mixed", 4, "8-K", "2019-08-12", "2019-07-19", "170000", header_form="8-K/A")
        add("mixed-b", 4, "8-K", "2019-08-12", "2019-07-19", "080000")
        add("joint", 5, "8-K", "2019-07-30", "2019-07-29", "090000", also=(6,))     # co-registrants, one accession
        add("joint/A", 6, "8-K/A", "2019-09-10", "2019-07-29", "100000")
        # the same across two companies: "chain" waits for company 8's original, so company 9's later one waits too
        add("chain-a", 8, "8-K", "2019-07-24", "2019-07-23", "090000")
        add("chain", 8, "8-K", "2019-08-13", "2019-07-23", "170000", also=(9,), header_form="8-K/A")
        add("chain-b", 9, "8-K", "2019-08-13", "2019-07-23", "080000")
        add("gone", 7, "8-K", "2019-08-15", "2019-08-15", "090000", served=False)   # answers 404
        add("other", 7, "8-K", "2019-08-16", "2019-08-16", "090000", header_form="10-K")
        for i in range(fillers):
            add(f"fill-{i:02d}", 20 + i, "8-K", f"2019-{7 + i % 3:02d}-{2 + (7 * i) % 26:02d}", "2019-07-01", "120000")
        add("late/A", 1, "8-K/A", "2019-10-09", "2019-07-05", "100000", quarter=Q4)  # links back to Q3's "one"
        add("next", 1, "8-K", "2019-10-10", "2019-10-08", "090000", quarter=Q4)
        for quarter, rows in self.rows.items():
            self.routes[quarter_index_path(*quarter)] = MASTER_HEAD + "\n".join(sorted(rows)) + "\n"
        self.ciks = sorted({row.split("|")[0] for rows in self.rows.values() for row in rows}, key=int)

    def add(self, name, company, form, filed, period, accepted, *, header_form=None, also=(), quarter=Q3, served=True):
        accession = f"{cik(company)}-19-{len(self.acc) + 1:06d}"
        self.acc[name] = accession
        self.path[name] = header_path(cik(company), accession)
        filers = [(cik(c), f"SYN {c:02d} INC") for c in (company, *also)]
        for number, title in filers:
            self.rows[quarter].append(f"{int(number)}|{title}|{form}|{filed}|edgar/data/{int(number)}/{accession}.txt")
        if served:
            self.routes[self.path[name]] = _header(accession, header_form or form, filed, period, accepted,
                                                   ("2.02", "9.01"), filers)

    def originals(self):
        """Q3's names in the input order of the originals phase."""
        filed = {row.split("|")[4].rsplit("/", 1)[1][:-4]: row.split("|")[3] for row in self.rows[Q3]
                 if row.split("|")[2] == "8-K"}
        return [n for n in sorted(self.acc, key=lambda n: (filed.get(self.acc[n], ""), self.acc[n]))
                if self.acc[n] in filed]


class SkipCase(Case):
    def setUp(self):
        super().setUp()
        self.world = World()
        # no pacing, except in the tests that measure the rate (they build their client with `sleep=None`)
        self.unpaced = mock.patch.dict(sec_parallel.FetchGate.__init__.__kwdefaults__,
                                       {"min_interval": 0.0, "max_per_second": 100000})
        self.unpaced.start()
        self.addCleanup(self.unpaced.stop)
        self.template = super().store("template")
        ResearchStoreWriter(self.template).close()

    def store(self, name):
        """A new empty store: a copy of one with the schema only (creating it takes most of a small test's time)."""
        path = super().store(name)
        os.makedirs(os.path.dirname(path))
        shutil.copyfile(self.template, path)
        return path

    def ingest(self, path, server, n, quarters=(Q3, Q4), **kwargs):
        """Fast (no pacing, no waiting): the quarters into the store at `path`; their counts."""
        client = self.client(server, n, fast=True, **kwargs)
        with ResearchStoreWriter(path) as writer:
            return [ingest_quarter(client, writer, year=y, quarter=q, run_id="t", fetched_at=FETCHED)
                    for y, q in quarters]

    def reference(self, world=None):
        path = self.store(f"reference_{random.random()}")
        with MockEdgar((world or self.world).routes, latency=(0.0, 0.0)) as server:
            self.ingest(path, server, 1)
        return self.digests(path)

    def links(self, path):
        names = {accession: name for name, accession in self.world.acc.items()}
        with ResearchStoreReader(path) as reader:
            rows = reader.conn.execute("SELECT accession, cik, amendment_link, amends_accession FROM rs_filings_8k "
                                       "WHERE form = '8-K/A'").fetchall()
        return {names[a] + ("@9" if number == cik(9) else ""):
                (link.split(":")[1] if link.startswith("unresolved") else "linked", names.get(target))
                for a, number, link, target in rows}

    def stored(self, path):
        with ResearchStoreReader(path) as reader:
            return {r[0] for r in reader.conn.execute("SELECT accession FROM rs_filings_8k")}

    def latest(self, path, quarter=Q3):
        with ResearchStoreWriter(path) as writer:
            return writer.latest_checkpoint("sec-edgar", "sec-8k:{}Q{}".format(*quarter))

    def argv(self, store, n, *extra, start="2019-07-01"):
        return ["--source", "sec", "--from", start, "--to", "2019-12-31", "--store", store, "--sample",
                ",".join(f"CIK:{c}" for c in self.world.ciks), "--sec-concurrency", str(n), *extra]

    def cli(self, path, server, n, *extra, timeout=2.0, **kwargs):
        kwargs.setdefault("sleep", lambda _s: None)
        start = kwargs.pop("start", "2019-07-01")
        code, out, err = self.run_cli(self.argv(path, n, *extra, start=start),
                                      MockEdgarTransport(server, timeout=timeout), limiter=RateLimiter(1000, 1.0),
                                      **kwargs)
        return code, self.records(out), err.strip()

    def each_mode(self):
        for n in MODES:
            with self.subTest(n=n):
                yield n


class CtrlCWhen(Interrupter):
    """Ctrl+C half a second after `condition()` becomes true (not after a fixed time, which a slow machine can miss)."""

    def __init__(self, condition):
        super().__init__(0.5)
        self.condition = condition

    def __enter__(self):
        def watch():
            while self.running and not self.condition():
                time.sleep(0.02)
            time.sleep(self.after)
            self._fire()
        self.timer = threading.Thread(target=watch, daemon=True)
        self.timer.cancel = lambda: None                                   # `running` ends the watch
        return super().__enter__()


EXPECTED_LINKS = {"one/A": ("linked", "one"), "two/A": ("ambiguous", None), "none/A": ("no-original-in-store", None),
                  "mixed": ("linked", "mixed-a"), "joint/A": ("linked", "joint"), "late/A": ("linked", "one"),
                  "chain": ("linked", "chain-a"), "chain@9": ("no-original-in-store", None)}
AMONG_ORIGINALS = {"mixed", "chain", "chain@9"}        # indexed as 8-K, so written in the originals phase


# ============================================================================ the same stored rows
class TestSameRows(SkipCase):
    def test_the_world_has_every_kind_of_link(self):
        path = self.store("plain")
        with MockEdgar(self.world.routes, latency=(0.0, 0.0)) as server:
            counts = self.ingest(path, server, 1)
        self.assertEqual(self.links(path), EXPECTED_LINKS)
        self.assertEqual((counts[0]["header_missing"], counts[0]["form_mismatch"]), (1, 1))
        self.assertEqual([counts[0][k] for k in sec_edgar.SKIP_COUNTS], [0, 0, 0])
        states = [(scope, state) for _s, scope, state, _c, counts_json in self.checkpoints(path)]
        self.assertEqual(states, [("sec-8k:2019Q3", "in-progress"), ("sec-8k:2019Q3", "done"),
                                  ("sec-8k:2019Q4", "in-progress"), ("sec-8k:2019Q4", "done")])   # none is added
        self.assertNotIn("missing_accessions", "".join(row[4] for row in self.checkpoints(path)))

    def test_one_stuck_header_is_skipped_then_recovered(self):
        reference = self.reference()
        for n in self.each_mode():
            path = self.store(f"one_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.01)) as server:
                server.fail(self.world.path["fill-03"], *[Fault.status_(504)] * 7)      # fails in rounds 0 and 1 too
                code, records, err = self.cli(path, server, n)
                self.assertEqual(server.hits(self.world.path["fill-03"]), 8)
            self.assertEqual((code, err), (0, ""))
            for record in (records[0], records[-1]):                                    # the quarter, the final line
                self.assertEqual([record[k] for k in sec_edgar.SKIP_COUNTS], [1, 1, 0])
            self.assertEqual((records[-1]["http_5xx"], records[-1]["run"]), (7, "finished"))
            self.assertEqual(self.digests(path), reference)
            listed = [self.world.acc["fill-03"] in row[4] for row in self.checkpoints(path)
                      if row[1] == "sec-8k:2019Q3"]
            self.assertEqual(listed, [False, True, True, False])      # start; before rounds 0 and 1; done
            self.assertEqual(self.latest(path)["state"], "done")

    def test_a_skipped_original_leaves_every_link_as_without_errors(self):
        reference = self.reference()
        cases = (["one"], ["two-a"], ["two-b"], ["two-a", "two-b"], ["mixed-a"], ["mixed"], ["mixed-b"],
                 ["mixed-a", "mixed"], ["chain-a"], ["chain"], ["chain-b"], ["joint"], ["one/A"], ["two/A", "joint/A"], ["late/A"], ["gone"], ["other"])
        for n in MODES:
            for names in cases:
                with self.subTest(n=n, names=names):
                    path = self.store(f"links_{n}_{'_'.join(names).replace('/', '-')}")
                    with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server:
                        for name in names:
                            server.fail(self.world.path[name], *[Fault.status_(502)] * 4)
                        self.ingest(path, server, n)
                    self.assertEqual(self.links(path), EXPECTED_LINKS)
                    self.assertEqual(self.digests(path), reference)

    def test_random_failures_never_change_the_stored_rows(self):
        reference = self.reference()
        names = sorted(self.world.path)
        for seed in range(30):
            rng = random.Random(seed)
            chosen = {name: rng.choice((1, 2, 3, 4, 7)) for name in rng.sample(names, rng.randint(2, 14))}
            n = rng.choice((1, 2, 4, 6))
            with self.subTest(seed=seed, n=n, chosen=chosen):
                path = self.store(f"random_{seed}")
                with MockEdgar(self.world.routes, latency=(0.0, 0.004), seed=seed) as server:
                    for name, times in chosen.items():
                        server.fail(self.world.path[name], *[Fault.status_(rng.choice((500, 502, 503, 504)))] * times)
                    counts = self.ingest(path, server, n)
                self.assertEqual(self.digests(path), reference)
                self.assertEqual([c["headers_missing"] for c in counts], [0, 0])
                self.assertEqual([c["headers_skipped"] for c in counts], [c["headers_recovered"] for c in counts])

    def test_stops_and_resumes_in_the_middle_of_failures_end_in_the_same_rows(self):
        reference = self.reference()
        names = sorted(self.world.path)
        for seed in range(12):
            rng = random.Random(1000 + seed)
            path = self.store(f"stops_{seed}")
            with self.subTest(seed=seed), MockEdgar(self.world.routes, latency=(0.0, 0.004), seed=seed) as server:
                for name in rng.sample(names, 9):
                    server.fail(self.world.path[name], *[Fault.status_(503)] * rng.choice((3, 5, 9, 20)))
                codes = []
                for _attempt in range(40):
                    code, _records, err = self.cli(path, server, rng.choice((1, 4)), "--resume", "--max-requests",
                                                   str(rng.randint(12, 45)))
                    codes.append(code)
                    self.assertIn(code, (0, cli.EXIT_BUDGET, cli.EXIT_VENDOR), err)
                    done = self.latest(path)["state"] == "done"
                    if not done:                                            # nothing of the next quarter before that
                        self.assertNotIn(self.world.acc["late/A"], self.stored(path))
                    if code == 0:
                        break
                self.assertEqual(codes[-1], 0)
                self.assertIn(cli.EXIT_BUDGET, codes)
            self.assertEqual(self.digests(path), reference)


# ============================================================================ a header that never answers
class TestStillMissing(SkipCase):
    def test_a_header_that_never_recovers_stops_the_quarter_and_a_resume_finishes_it(self):
        reference = self.reference()
        for n in self.each_mode():
            path, waits = self.store(f"never_{n}"), []
            with MockEdgar(self.world.routes, latency=(0.0, 0.005)) as server:
                for name in ("one", "fill-05"):                                         # the message gives the last status
                    server.fail(self.world.path[name], *[Fault.status_(502)] * 3, *[Fault.status_(504)] * 500)
                code, records, err = self.cli(path, server, n, sleep=waits.append)
                self.assertEqual(server.hits(quarter_index_path(*Q4)), 0)               # the next quarter not started
                self.assertEqual(server.hits(self.world.path["none/A"]), 0)             # no amendment even asked for
            self.assertEqual(code, cli.EXIT_VENDOR)
            self.assertEqual(err, "STOPPED: sec-edgar: HTTP 504 persisted for 2 filing(s) at the end of 2019Q3" + RESUME)
            self.assertRegex(err, r"sec-edgar: HTTP 5\d\d persisted")                   # the owner's helper script
            self.assertEqual([w for w in waits if w >= 30], [w for w in RETRY_WAITS if w])
            self.assertEqual([records[-1][k] for k in sec_edgar.SKIP_COUNTS], [2, 0, 2])
            latest = self.latest(path)
            self.assertEqual(latest["state"], "stopped")
            self.assertEqual(latest["counts"]["missing_accessions"], sorted(self.world.acc[k] for k in ("one", "fill-05")))
            self.assertEqual(latest["counts"]["skip_rule"], "sec-header-skip-v1")
            self.assertEqual(self.links(path), {k: EXPECTED_LINKS[k] for k in AMONG_ORIGINALS})
            with MockEdgar(self.world.routes, latency=(0.0, 0.005)) as server:
                self.assertEqual(self.cli(path, server, n)[0], cli.EXIT_USAGE)          # --resume is still required
                code, records, err = self.cli(path, server, n, "--resume")
                self.assertEqual(server.hits(self.world.path["fill-00"]), 0)            # stored: not asked for again
            self.assertEqual((code, err), (0, ""))
            self.assertEqual([records[-1][k] for k in sec_edgar.SKIP_COUNTS], [0, 2, 0])
            self.assertEqual(self.digests(path), reference)

    def test_an_amendment_that_never_recovers_also_keeps_the_quarter_open(self):
        for n in self.each_mode():
            path = self.store(f"never_a_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.005)) as server:
                server.fail(self.world.path["two/A"], *[Fault.status_(502)] * 500)
                code, _records, err = self.cli(path, server, n)
                self.assertEqual(server.hits(quarter_index_path(*Q4)), 0)
            self.assertEqual((code, err), (cli.EXIT_VENDOR, "STOPPED: sec-edgar: HTTP 502 persisted for 1 filing(s) at "
                                                            "the end of 2019Q3" + RESUME))
            self.assertEqual(self.latest(path)["state"], "stopped")
            self.assertEqual(set(self.links(path)), AMONG_ORIGINALS | {"one/A", "none/A", "joint/A"})

    def test_filings_held_behind_a_missing_one_are_not_written_and_are_counted(self):
        for n in self.each_mode():
            path = self.store(f"held_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.005)) as server:
                server.fail(self.world.path["mixed-a"], *[Fault.status_(503)] * 500)
                code, _records, _err = self.cli(path, server, n)
            latest = self.latest(path)["counts"]
            self.assertEqual((code, latest["filings_held"], latest["headers_missing"]), (cli.EXIT_VENDOR, 2, 1))
            self.assertFalse({self.world.acc["mixed"], self.world.acc["mixed-b"]} & self.stored(path))

    def test_the_request_cap_and_the_missing_list(self):
        for n in self.each_mode():
            path = self.store(f"cap_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.005)) as server:
                server.fail(self.world.path["one"], *[Fault.status_(503)] * 500)
                code, _records, _err = self.cli(path, server, n, "--max-requests", str(1 + len(self.world.originals()) + 4))
            self.assertEqual((code, self.latest(path)["state"]), (cli.EXIT_BUDGET, "stopped"))
            self.assertEqual(self.latest(path)["counts"]["missing_accessions"], [self.world.acc["one"]])

    def test_the_retries_stay_under_fifteen_minutes_a_quarter(self):
        self.assertEqual(sorted(RETRY_WAITS), list(RETRY_WAITS))
        self.assertLessEqual(2 * sum(RETRY_WAITS), sec_edgar.RETRY_LIMIT_SECONDS)
        self.assertEqual(sec_edgar.RETRY_LIMIT_SECONDS, 15 * 60)
        for n in self.each_mode():                          # slow answers count too: each round takes 200 s here
            waits, ticks, path = [], itertools.count(0, 200), self.store(f"limit_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server, \
                    mock.patch.object(sec_edgar, "_clock", lambda: next(ticks)):
                server.fail(self.world.path["fill-05"], *[Fault.status_(504)] * 500)
                _code, _records, err = self.cli(path, server, n, sleep=waits.append)
                self.assertEqual(server.hits(self.world.path["fill-05"]), 3 * (1 + 4))
            self.assertEqual([w for w in waits if w >= 30], [30, 60, 120])               # 800 s used: no wait of 240 s
            self.assertIn("HTTP 504 persisted for 1 filing(s) at the end of 2019Q3", err)

    def test_a_filing_stored_after_the_last_checkpoint_listed_it(self):
        """An abrupt end just after a missing filing was written: stored, but still on the list."""
        reference = self.reference()
        for n in self.each_mode():
            path = self.store(f"listed_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server:
                self.assertEqual(self.cli(path, server, n)[0], 0)
                with ResearchStoreWriter(path) as writer:
                    writer.checkpoint(source="sec-edgar", scope_key="sec-8k:2019Q3", state="in-progress", run_id="t",
                                      counts={"headers_missing": 1, "missing_accessions": [self.world.acc["one"]]})
                code, records, err = self.cli(path, server, n, "--resume")
            self.assertEqual((code, err, records[-1]["headers_missing"]), (0, "", 0))
            self.assertEqual((self.latest(path)["state"], self.digests(path)), ("done", reference))

    def test_a_checkpoint_of_the_earlier_code_resumes_normally(self):
        """`stopped` and `in-progress` as M10A3 wrote them: no new count, the stored filings a prefix of the order."""
        reference = self.reference()
        old_counts = {"index_rows": 25, "accessions": 23, "already_stored": 0, "headers_fetched": 9, "header_missing": 0,
                      "header_unparseable": 0, "filings_written": 9, "items_written": 18, "earnings_events": 9,
                      "unmapped_items": 0, "form_mismatch": 0}
        for n in MODES:
            for state in ("stopped", "in-progress"):
                with self.subTest(n=n, state=state):
                    path = self.store(f"old_{n}_{state}")
                    with MockEdgar(self.world.routes, latency=(0.0, 0.005)) as server:
                        code, _r, _e = self.cli(path, server, 1, "--max-requests", "10")
                        self.assertEqual(code, cli.EXIT_BUDGET)
                        with ResearchStoreWriter(path) as writer:
                            writer.checkpoint(source="sec-edgar", scope_key="sec-8k:2019Q3", state=state, run_id="old",
                                              counts=old_counts)
                        self.assertEqual(self.cli(path, server, n, "--resume")[0], 0)
                    self.assertEqual(self.digests(path), reference)


# ============================================================================ a quarter is never passed over
class TestRefusals(SkipCase):
    def stopped_store(self, name, missing="one"):
        path = self.store(name)
        with MockEdgar(self.world.routes, latency=(0.0, 0.0)) as server:
            server.fail(self.world.path[missing], *[Fault.status_(503)] * 500)
            self.assertEqual(self.cli(path, server, 1)[0], cli.EXIT_VENDOR)
        return path

    def test_a_later_quarter_is_refused_while_an_earlier_one_misses_a_filing(self):
        path = self.stopped_store("later")
        with MockEdgar(self.world.routes, latency=(0.0, 0.0)) as server:
            code, _records, err = self.cli(path, server, 1, "--resume", start="2019-10-01")
            self.assertEqual(server.log, [])
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("2019Q3 still misses 1 filing(s) that answered HTTP 5xx; run it before 2019Q4", err)
        self.assertIsNone(self.latest(path, Q4))

    def test_an_empty_index_or_fewer_companies_never_close_the_gap(self):
        path = self.stopped_store("gap")
        listed = [self.world.acc["one"]]
        routes = {k: v for k, v in self.world.routes.items() if k != quarter_index_path(*Q3)}
        with MockEdgar(routes, latency=(0.0, 0.0)) as server:                            # the index answers 404
            code, _records, err = self.cli(path, server, 1, "--resume")
        self.assertEqual((code, self.latest(path)["counts"]["missing_accessions"]), (cli.EXIT_USAGE, listed))
        self.assertIn("still misses 1 filing(s) that SEC's index of the quarter does not list now", err)
        self.assertEqual(_records[-1]["headers_missing"], 1)
        with mock.patch.object(self.world, "ciks", ["4000002"]), \
                MockEdgar(self.world.routes, latency=(0.0, 0.0)) as server:
            code, _records, err = self.cli(path, server, 1, "--resume")
        self.assertEqual((code, self.latest(path)["counts"]["missing_accessions"]), (cli.EXIT_USAGE, listed))
        self.assertIn("outside this run's companies", err)
        self.assertNotEqual(self.latest(path)["state"], "done")

    def test_an_index_that_lost_the_missing_filing_does_not_close_the_quarter(self):
        path = self.stopped_store("gone", missing="fill-05")
        routes = dict(self.world.routes)
        index = quarter_index_path(*Q3)
        routes[index] = "\n".join(line for line in routes[index].split("\n") if self.world.acc["fill-05"] not in line)
        with MockEdgar(routes, latency=(0.0, 0.0)) as server:
            self.assertEqual(self.cli(path, server, 1, "--resume")[0], cli.EXIT_USAGE)
        latest = self.latest(path)
        self.assertNotEqual(latest["state"], "done")
        self.assertEqual(latest["counts"]["missing_accessions"], [self.world.acc["fill-05"]])
        with MockEdgar(self.world.routes, latency=(0.0, 0.0)) as server:                 # the index is whole again
            self.assertEqual(self.cli(path, server, 1, "--resume")[0], 0)
        self.assertEqual(self.digests(path), self.reference())


# ============================================================================ bursts and outages
class TestOutage(SkipCase):
    def test_a_short_burst_recovers_and_the_run_goes_on(self):
        """Three in a row fail with the short back-off; the third answers within the full one."""
        reference, order = self.reference(), self.world.originals()
        for n in self.each_mode():
            path, waits = self.store(f"burst_{n}"), []
            with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server:
                for name in order[4:7]:
                    server.fail(self.world.path[name], *[Fault.status_(503)] * 5)
                code, records, err = self.cli(path, server, n, sleep=waits.append)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual([records[-1][k] for k in sec_edgar.SKIP_COUNTS], [3, 3, 0])
            self.assertEqual(self.digests(path), reference)
            self.assertEqual(sorted(waits), [2.0] * 4 + [2.0] * 2 + [4.0] * 6)      # no round after round 0 was needed

    def test_a_real_outage_stops_with_todays_message(self):
        reference, order = self.reference(), self.world.originals()
        for n in self.each_mode():
            path, waits = self.store(f"outage_{n}"), []
            down = {self.world.path[name] for name in order[5:]}
            with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server:
                server.fault_rule(lambda p, _number: Fault.status_(503) if p in down else None)
                code, records, err = self.cli(path, server, n, sleep=waits.append)
                self.assertEqual([server.hits(self.world.path[name]) for name in order[5:8]], [3, 3, 9])
            self.assertEqual((code, err), (cli.EXIT_VENDOR, "STOPPED: sec-edgar: 3 documents in a row failed with HTTP "
                                                            "503 (an outage?)" + RESUME))
            self.assertEqual([w for w in waits if w >= 8], FULL_BACKOFF[2:])          # the full back-off, once
            self.assertEqual(records[-1]["headers_missing"], 3)
            latest = self.latest(path)
            self.assertEqual(latest["state"], "stopped")
            self.assertEqual(latest["counts"]["missing_accessions"], sorted(self.world.acc[k] for k in order[5:8]))
            with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server:
                self.assertEqual(self.cli(path, server, n, "--resume")[0], 0)
            self.assertEqual(self.digests(path), reference)

    def test_failures_that_are_not_in_a_row_are_not_an_outage(self):
        """Also on a resume, where the filings between the stuck ones are stored and not asked for."""
        order = self.world.originals()
        stuck = []                       # before "gone" and "other": those two are never stored, so asked for each time
        for i, name in enumerate(order[:order.index("gone")]):
            if name.startswith("fill") and order[i - 1] not in stuck:
                stuck.append(name)
        self.assertGreaterEqual(len(stuck), 3)
        for n in self.each_mode():
            path = self.store(f"apart_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server:
                for name in stuck:
                    server.fail(self.world.path[name], *[Fault.status_(504)] * 500)
                for extra in ((), ("--resume",)):
                    _code, _records, err = self.cli(path, server, n, *extra)
                    self.assertIn(f"HTTP 504 persisted for {len(stuck)} filing(s) at the end of 2019Q3", err)


# ============================================================================ 403 stays as strict
class TestRefused403(SkipCase):
    MESSAGE = "STOPPED: sec-edgar: 3 consecutive HTTP 403 refusals" + RESUME

    def test_403_during_a_skip_a_retry_round_or_spread_over_both(self):
        s = Fault.status_
        scripts = {"during the short back-off": [s(503), s(403), s(403), s(403)],
                   "in a retry round": [s(503)] * 3 + [s(403)] * 3,
                   "one in each try of the same header": ([s(403), s(503), s(503)] + [s(503), s(403), s(503)]
                                                          + [s(403)])}
        for n in MODES:
            for name, faults in scripts.items():
                with self.subTest(n=n, name=name):
                    path = self.store(f"r403_{n}_{name.replace(' ', '_')}")
                    with MockEdgar(self.world.routes, latency=(0.0, 0.005)) as server:
                        server.fail(self.world.path["fill-04"], *faults, *[s(403)] * 5)
                        code, records, err = self.cli(path, server, n)
                        self.assertEqual(server.hits(self.world.path["fill-04"]), len(faults))    # not one more
                        seen = len(server.log)
                        time.sleep(0.1)
                        self.assertEqual(len(server.log), seen)
                        self.assertEqual(server.hits(quarter_index_path(*Q4)), 0)
                    self.assertEqual((code, err, records[-1]["http_403"]), (cli.EXIT_VENDOR, self.MESSAGE, 3))
                    self.assertEqual(self.latest(path)["state"], "stopped")

    def test_403_on_other_headers_while_one_is_skipped(self):
        for n in self.each_mode():
            path = self.store(f"r403_other_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.005)) as server:
                bad = self.world.path["fill-04"]
                server.fault_rule(lambda p, number: Fault.status_(503) if p == bad else
                                  Fault.status_(403) if number > 12 else None)
                code, _records, err = self.cli(path, server, n)
            self.assertEqual((code, err), (cli.EXIT_VENDOR, self.MESSAGE))


# ============================================================================ the back-off of one header
class TestLocalBackoff(SkipCase):
    def test_the_other_workers_keep_working_and_the_limits_hold(self):
        world = World(fillers=60)
        slow = world.path[world.originals()[2]]
        with MockEdgar(world.routes, latency=(0.1, 0.3)) as server:
            server.fail(slow, Fault.status_(503), Fault.status_(503))
            client = self.client(server, 4, sleep=None)                    # real back-offs: 2 s, then 4 s
            client.http.gate.starts = []
            client.http.gate.min_interval, client.http.gate.max_per_second = sec_parallel.MIN_START_INTERVAL, 8
            with ResearchStoreWriter(self.store("local")) as writer:
                counts = ingest_quarter(client, writer, year=2019, quarter=3, run_id="t", fetched_at=FETCHED)
            gate, log = client.http.gate, list(server.log)
        self.assertEqual((gate.pauses, gate.local_waits, counts["headers_skipped"]), (0, 2, 0))
        tries = [e for e in log if e["path"] == slow]
        for before, after, seconds in ((tries[0], tries[1], 2.0), (tries[1], tries[2], 4.0)):
            self.assertGreaterEqual(after["arrived"] - before["ended"], seconds - 0.05)
            others = [e["arrived"] for e in log if before["ended"] < e["arrived"] < after["arrived"]]
            self.assertGreater(len(others), 5 * seconds)                   # well above half of 8/s, up to the end
            self.assertLess(after["arrived"] - max(others), 1.0)           # with 4 x N ahead they stop 2 s before
        self.assertLessEqual(server.max_in_window(1.0, tolerance=0.05), 8)
        self.assertLessEqual(server.max_in_flight, 4)
        self.assertEqual(len(gate.starts), len(log))                       # the retries passed the gate

    def test_retry_after_and_429_still_pause_every_worker(self):
        for fault in (Fault.status_(503, "1"), Fault.status_(429)):
            with self.subTest(status=fault.status), MockEdgar(self.world.routes, latency=(0.02, 0.05)) as server:
                server.fail(self.world.path[self.world.originals()[3]], fault)
                client = self.client(server, 4, sleep=None)
                with ResearchStoreWriter(self.store(f"global_{fault.status}")) as writer:
                    ingest_quarter(client, writer, year=2019, quarter=3, run_id="t", fetched_at=FETCHED)
                log = list(server.log)
                self.assertEqual((client.http.gate.pauses, client.http.gate.local_waits), (1, 0))
            failed = next(e for e in log if e["status"] == fault.status)
            self.assertEqual([e for e in log if failed["ended"] + 0.4 < e["arrived"] < failed["ended"] + 1.95], [])

    def test_the_http_layers_agree(self):
        """Serial and parallel: the same requests, waits and outcome for a `local_5xx` call."""
        scripts = {"gives up": ([503] * 9, [2, 4], "HTTP 503 persisted after 2 back-offs"),
                   "answers": ([503, 502], [2, 4], None),
                   "Retry-After on every one": ([(503, "20")] * 9, [20, 20, 20], "HTTP 503 persisted after 2 back-offs"),
                   "a date in Retry-After": ([(503, "Wed, 23 Dec 2026 10:00:00 GMT")], [2], None),
                   "a refusal in between": ([503, 403], [2, 4], None)}
        for name, (script, waits, message) in scripts.items():
            for build in (_serial_http, _parallel_http):
                with self.subTest(name=name, build=build.__name__):
                    slept, transport = [], ScriptedTransport(script)
                    http = build(transport, slept=slept)
                    if message:
                        with self.assertRaises(ServerErrorStop) as caught:
                            http.get("https://www.sec.gov/x", attempts_5xx=2, local_5xx=True)
                        self.assertEqual(caught.exception.reason, message)
                    else:
                        self.assertEqual(http.get("https://www.sec.gov/x", attempts_5xx=2, local_5xx=True).status, 200)
                    self.assertEqual(slept, waits)
                    if build is _parallel_http:
                        local = sum(1 for item in script[:len(waits)] if item in (502, 503))
                        self.assertEqual((http.gate.local_waits, http.gate.pauses), (local, len(waits) - local))

    def test_refusals_of_one_url_are_carried_over_its_calls(self):
        for build in (_serial_http, _parallel_http):
            with self.subTest(build=build.__name__):
                http = build(ScriptedTransport([403, 503, 503, 200, 403, 403]))
                with self.assertRaises(ServerErrorStop):
                    http.get("https://www.sec.gov/x", attempts_5xx=2, local_5xx=True)
                http.get("https://www.sec.gov/other")                                    # resets the shared count
                with self.assertRaises(VendorStop) as caught:
                    http.get("https://www.sec.gov/x", attempts_5xx=2, local_5xx=True)
                self.assertEqual(caught.exception.reason, "3 consecutive HTTP 403 refusals")


# ============================================================================ Ctrl+C
class TestInterrupt(SkipCase):
    def test_ctrl_c_ends_a_retry_wait_at_once_and_the_run_resumes(self):
        reference = self.reference()
        for n in self.each_mode():
            path = self.store(f"ctrlc_{n}")
            with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server, \
                    mock.patch.object(sec_edgar, "HEADER_ATTEMPTS_5XX", 0):
                server.fail(self.world.path["one"], *[Fault.status_(504)] * 500)
                stuck = self.world.path["one"]                                # its second request is retry round 0
                with CtrlCWhen(lambda: server.hits(stuck) == 2 and server.in_flight == 0) as interrupter:
                    code, records, err = self.cli(path, server, n, sleep=None)           # real waits: 30 s is running
                returned = time.monotonic()
                self.assertGreater(interrupter.fired_at - max(e["ended"] for e in server.log), 0.4)
            self.assertLess(returned - interrupter.fired_at, 3.0)                        # 30 s were left to wait
            self.assertEqual((code, err), (cli.EXIT_INTERRUPTED, "STOPPED: interrupted" + RESUME))
            self.assertEqual([records[-1][k] for k in sec_edgar.SKIP_COUNTS], [1, 0, 1])
            latest = self.latest(path)
            self.assertEqual((latest["state"], latest["counts"]["missing_accessions"]),
                             ("in-progress", [self.world.acc["one"]]))
            with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server:
                self.assertEqual(self.cli(path, server, n, "--resume")[0], 0)
            self.assertEqual(self.digests(path), reference)

    def test_ctrl_c_during_the_outage_retry_waits_for_its_request_once(self):
        order = self.world.originals()
        path = self.store("ctrlc_outage")
        with MockEdgar(self.world.routes, latency=(0.0, 0.003)) as server, \
                mock.patch.object(sec_edgar, "HEADER_ATTEMPTS_5XX", 0), \
                mock.patch.object(sec_parallel.ParallelFetcher.__init__, "__kwdefaults__",
                                  {"lookahead": None, "drain_seconds": 3.0}):
            for name in order[2:4]:
                server.fail(self.world.path[name], Fault.status_(503))
            server.fail(self.world.path[order[4]], Fault.status_(503), Fault.hang(20.0))
            hanging = self.world.path[order[4]]
            with CtrlCWhen(lambda: server.hits(hanging) == 2) as interrupter:
                code, _records, _err = self.cli(path, server, 4, timeout=30.0)
            waited = time.monotonic() - interrupter.fired_at
        self.assertEqual(code, cli.EXIT_INTERRUPTED)
        self.assertLess(waited, 5.5)                                       # one drain of 3 s, not two
        self.assertEqual(self.latest(path)["counts"]["headers_missing"], 3)


# ============================================================================ the pool
class TestPool(unittest.TestCase):
    def test_a_single_call_goes_before_the_units_queued_ahead(self):
        gate = sec_parallel.FetchGate(concurrency=2, limiter=RateLimiter(1000, 1.0), min_interval=0.0)
        pool = sec_parallel.ParallelFetcher(gate)
        self.addCleanup(pool.close)
        seen, lock = [], threading.Lock()

        def fetch(unit):
            with lock:
                seen.append(unit)
            time.sleep(0.02)
            return unit

        with pool.ordered(((i, True) for i in range(40)), fetch, lookahead_per_worker=16) as run:
            for unit, _value in run:
                if unit == 0:
                    pool.call(lambda: fetch("call"))
                    break
            self.assertLess(seen.index("call"), 8)                         # about 30 units were queued before it

    def test_the_look_ahead_of_the_headers(self):
        gate = sec_parallel.FetchGate(concurrency=2, limiter=RateLimiter(1000, 1.0), min_interval=0.0)
        for own, expected in ((None, 32), (6, 6)):
            pool = sec_parallel.ParallelFetcher(gate, lookahead=own)
            with mock.patch.object(pool, "_ensure_started"), mock.patch.object(pool, "_run") as run:
                pool.ordered([], None, lookahead_per_worker=sec_parallel.HEADER_LOOKAHEAD_PER_WORKER)
            self.assertEqual(run.call_args.args[2], expected)


if __name__ == "__main__":
    unittest.main()
