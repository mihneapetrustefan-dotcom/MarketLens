"""
src/research_store/prereg.py
----------------------------
M10A A8: the pre-registration gate of the research engines.

* `PREREG_RELPATH`: the committed pre-registration of Stage B (M10B). Its SHA-256 is recorded
  in the store (`rs_prereg_registry`) when M10B starts — never in M10A.
* `check_run` decides whether an engine may run, BEFORE any price is read:
    sample       Part B only: the SAMPLE store (or a test store), development dates only, every
                 output labelled `SAMPLE: NOT EVIDENCE`; refused on the full store.
    development  the store must hold a recorded pre-registration hash EQUAL to the hash of the
                 pre-registration file now (a mismatch or none -> refused).
    holdout      as development, plus the one-time unseal for that exact hash (E9).
* Every test an engine computes is registered in `rs_variant_registry` (E10) through the
  `registry` callable the runner passes; an engine refuses to summarise without it.
"""

from __future__ import annotations

import hashlib
import os
import pathlib
from dataclasses import dataclass
from typing import Callable, Optional

from src.research_store import location
from src.research_store.holdout import DEV_END, DEV_START, UnsealToken

PREREG_RELPATH = "docs/quanonic/research/preregistration/M10B_STAGE_B_PREREG.md"
PREREG_VERSION = "prereg-m10b-v1"
RUN_KINDS = ("sample", "development", "holdout")
SAMPLE_LABEL = "SAMPLE: NOT EVIDENCE"


class RefusedRun(RuntimeError):
    """The run is refused; the message names the rule, never a value."""


def repo_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[2]


def file_sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def current_prereg_sha256(path=None) -> str:
    return file_sha256(path or repo_root() / PREREG_RELPATH)


@dataclass(frozen=True)
class RunContext:
    run_kind: str
    prereg_sha256: Optional[str]
    label: str
    unseal: Optional[UnsealToken] = None
    first_date: str = DEV_START.isoformat()
    last_date: str = DEV_END.isoformat()


def check_run(reader, *, run_kind: str, store_path, prereg_path=None) -> RunContext:
    if run_kind not in RUN_KINDS:
        raise RefusedRun("run kind is sample, development or holdout")
    store = pathlib.Path(os.path.abspath(str(store_path)))
    full = pathlib.Path(os.path.abspath(str(location.full_store_path())))
    if run_kind == "sample":
        if store == full:
            raise RefusedRun("refused: a sample run never reads the full research store")
        return RunContext("sample", None, SAMPLE_LABEL)
    recorded = [r["prereg_sha256"] for r in reader.recorded_preregs()]
    if not recorded:
        raise RefusedRun("refused: no pre-registration hash is recorded in the store (M10B has not started)")
    now = current_prereg_sha256(prereg_path)
    if recorded[-1] != now:
        raise RefusedRun("refused: the pre-registration file does not match the recorded hash")
    if run_kind == "development":
        return RunContext("development", now, f"DEVELOPMENT {PREREG_VERSION}")
    token = UnsealToken(now)
    if not reader.unsealed_for(token):
        raise RefusedRun("refused: the holdout is sealed for this pre-registration hash")
    from src.research_store.holdout import HOLDOUT_END, HOLDOUT_START
    return RunContext("holdout", now, f"HOLDOUT {PREREG_VERSION}", token, HOLDOUT_START.isoformat(),
                      HOLDOUT_END.isoformat())


Registry = Callable[..., bool]


def variant_key(engine: str, family: str, hypothesis_id: str, spec: dict, ctx: RunContext) -> str:
    import json
    text = json.dumps({"engine": engine, "family": family, "h": hypothesis_id, "spec": spec, "kind": ctx.run_kind,
                       "prereg": ctx.prereg_sha256}, sort_keys=True, separators=(",", ":"))
    return "var-" + hashlib.sha256(text.encode()).hexdigest()[:24]


def register(registry: Optional[Registry], *, engine: str, family: str, hypothesis_id: str, spec: dict,
             ctx: RunContext) -> str:
    """Count the test BEFORE it is computed (E10). Refuses without a registry."""
    if registry is None:
        raise RefusedRun("refused: every test is registered in the variant registry (E10); no registry given")
    if ctx.run_kind == "sample":
        family = "sample"
    key = variant_key(engine, family, hypothesis_id, spec, ctx)
    registry(variant_key=key, prereg_sha256=ctx.prereg_sha256 or "0" * 64, engine=engine, family=family,
             hypothesis_id=hypothesis_id, spec=spec, run_kind=ctx.run_kind)
    return key


__all__ = ["check_run", "RunContext", "RefusedRun", "register", "variant_key", "current_prereg_sha256",
           "file_sha256", "PREREG_RELPATH", "PREREG_VERSION", "SAMPLE_LABEL", "RUN_KINDS"]
