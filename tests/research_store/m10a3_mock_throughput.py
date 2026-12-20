"""
M10A3 WP4: mock throughput of the SEC transport, an ESTIMATE (not a test; not collected by unittest or pytest).

The M09 8-K step runs against the synthetic local mock EDGAR (`mock_edgar`, loopback only) with injected latency,
the real `RequestsTransport` per thread and the production limiter (8 starts per rolling second), at
`--sec-concurrency` 1, 2, 3, 4 and 6, for two latency profiles:

  * `prompt`  uniform 50-400 ms (mission prompt §6 WP4);
  * `serial-like`  uniform 200-500 ms (mean 350 ms: about the ~2.8 requests/second measured on the serial path).

It prints one JSON line per run (requests, seconds, requests/second, the largest number in flight and in any
rolling second as the server saw them) and a Markdown table. The mock's latency is invented: the numbers estimate
the shape (latency-bound vs cap-bound), not the live SEC rate, which only Part B measures.

    python -m tests.research_store.m10a3_mock_throughput            (from the repository root, PYTHONPATH=src)
"""

import json
import os
import shutil
import sys
import tempfile
import time

from src.research_store import location
from src.research_store.rate_limit import RateLimiter, RequestBudget
from src.research_store.sec_edgar import SecEdgarClient, ingest_quarter
from src.research_store.writer import ResearchStoreWriter
from tests.research_store._helpers import fake_sec_contact
from tests.research_store.m10a3_worlds import FETCHED, eight_k_world
from tests.research_store.mock_edgar import MockEdgar, MockEdgarTransport

QUARTERS = [(2019, 3), (2019, 4), (2020, 1)]
PROFILES = {"prompt": (0.05, 0.4), "serial-like": (0.2, 0.5)}
CONCURRENCY = (1, 2, 3, 4, 6)


def one_run(world, latency, n, folder):
    path = os.path.join(folder, f"n{n}_{latency[0]}", "research.db")
    with MockEdgar(world["routes"], latency=latency, seed=11) as server:
        client = SecEdgarClient(transport=MockEdgarTransport(server, timeout=10.0),
                                budget=RequestBudget("sec", None), contact=fake_sec_contact(),
                                limiter=RateLimiter(8, 1.0), sleep=time.sleep, concurrency=n)
        begin = time.monotonic()
        try:
            with ResearchStoreWriter(path) as writer:
                for year, quarter in QUARTERS:
                    ingest_quarter(client, writer, year=year, quarter=quarter, run_id=f"n{n}", fetched_at=FETCHED)
        finally:
            client.close()
        seconds = time.monotonic() - begin
        requests = len(server.log)
        return {"concurrency": n, "requests": requests, "seconds": round(seconds, 2),
                "requests_per_second": round(requests / seconds, 2), "server_max_in_flight": server.max_in_flight,
                "server_max_per_rolling_second": server.max_in_window(1.0, tolerance=0.05)}


def main() -> int:
    folder = tempfile.mkdtemp(prefix="m10a3_throughput_")
    workspace = os.path.join(folder, "workspace")
    os.makedirs(workspace)
    os.environ[location.WORKSPACE_ENV] = workspace
    world = eight_k_world(QUARTERS, ciks=16, per_cik=4)
    rows = []
    try:
        for profile, latency in PROFILES.items():
            for n in CONCURRENCY:
                row = {"profile": profile, "latency_seconds": list(latency), **one_run(world, latency, n, folder)}
                rows.append(row)
                print(json.dumps(row), flush=True)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print("\n| Profile | N | Requests | Seconds | Requests/s | Max in flight | Max per rolling second |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['profile']} | {r['concurrency']} | {r['requests']} | {r['seconds']} | "
              f"{r['requests_per_second']} | {r['server_max_in_flight']} | {r['server_max_per_rolling_second']} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
