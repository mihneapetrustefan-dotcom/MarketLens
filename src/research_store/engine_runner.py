"""
src/research_store/engine_runner.py
-----------------------------------
M10A A9: the local runner of the research engines (`scripts/research_engines.py`).

* `check_run` (prereg.py) first decides whether the run may happen at all: `sample` never reads
  the full store; `development` needs the recorded pre-registration hash (recorded only when
  M10B starts); `holdout` also needs the one-time unseal. In M10A only `sample` runs happen.
* Events: `event-types-m10-v1` from the M09 8-K rows knowable at the run cutoff (all items of
  each filing, for the confound flags) -> securities from `universe-v3` (M10A2; `universe-v2` and
  `security-master-v2` builds are superseded and refused) on the event's first session
  (`no-universe-member` otherwise; `multi-class-ambiguous` when the CIK has several member classes)
  -> subtypes from `rs_filing_documents` -> overlaps (`event-overlap-v1`) -> the run kind's period.
* Prices: `bars-v3-segment` bars only (event_study_v2.Prices).
* `event_study` runs `event-study-v2` (every summary registered first, E10).
* `backtest` runs `backtest-v2` per primary direction hypothesis with the direction d taken from
  the event-study output (section 5 of the pre-registration), the 2.02 entry sessions as the
  pre-earnings exits, contrary events as safety exits, the universe by month for the placebo,
  and the deflated Sharpe with trials = every non-sample variant under EVERY recorded pre-registration
  hash (Q-M10A-16; the output names the basis, `trial_basis`).
* M10A2 `short-sign-paper-v1` (Q-M10A-11, owner-approved 2026-12-15): a primary direction hypothesis whose
  development sign is SHORT (d = -1) is backtested on the long/short PAPER variant, stays in the primary
  family, and is flagged not tradeable with real money until a margin account exists. A whole run with
  `--long-short` stays the secondary long/short family, as before.
* G1 addendum item 3 (owner-approved 2026-12-16): every output states its universe family, the family label and
  its period (`period` for the event study, `spec.start`/`spec.end` for a backtest); a `static-reference` output
  whose period starts before 2019-07-01 carries `survivorship` ("survivorship-biased: descriptive only, never a
  gate input"). The stage gate refuses an input without a family or a period (`stage_gate.check_inputs`).
Outputs are returned as dicts; the script writes them to `_research_store\\reports\\` only.
"""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional, Tuple

from src.research_store import backtest_v2, event_study_v2, events_m10 as em
from src.research_store.event_clock import HORIZONS, entry_plan
from src.research_store.prereg import RefusedRun, RunContext
from src.research_store.timeutil import ResearchCalendar
from src.research_store.universe_v3 import (FAMILY_LABEL, RULE_VERSION as UNIVERSE_RULE, STRICT_FROM,
                                            SURVIVORSHIP_LABEL, survivorship_label)

MASTER_V3_PREFIX = "sm3-"
SHORT_SIGN_RULE = "short-sign-paper-v1"
SHORT_SIGN_NOTE = "short sign: evaluated on the long/short paper variant; not tradeable with real money until a " \
                  "margin account exists (Q-M10A-11)"

#: Every 8-K item code (Form 8-K General Instructions), so that the confound flags see all items of a filing.
ALL_8K_ITEMS = ("1.01", "1.02", "1.03", "1.04", "1.05", "2.01", "2.02", "2.03", "2.04", "2.05", "2.06", "3.01",
                "3.02", "3.03", "4.01", "4.02", "5.01", "5.02", "5.03", "5.04", "5.05", "5.06", "5.07", "5.08",
                "6.01", "6.02", "6.03", "6.04", "6.05", "7.01", "8.01", "9.01")


def family_fields(mode: str, first: str) -> dict:
    """G1 addendum item 3: the family, its label and, for a secondary-family period starting before 2019-07-01,
    the survivorship label (those months are descriptive only, never a gate input)."""
    out = {"mode": mode, "family_label": FAMILY_LABEL[mode]}
    if survivorship_label(mode, first):
        out["survivorship"] = {"before": STRICT_FROM, "label": SURVIVORSHIP_LABEL}
    return out


def registry_of(writer):
    """The E10 registry callable over the writer (idempotent per variant key)."""
    return lambda **kw: writer.register_variant(**kw)


def require_v3_build(build_id: str, reader=None) -> str:
    """M10A2: the engines run on `security-master-v3` builds only (v2 builds and their universe are superseded), and,
    given the reader, only on a build made under the current rules (`security_master_v3.require_current_build`:
    `class-key-v3`, `rule-b-chronological-v1`; review F1/F2)."""
    if not (build_id or "").startswith(MASTER_V3_PREFIX):
        raise RefusedRun("refused: a security-master-v2 build (and its universe-v2) is superseded by "
                         "security-master-v3 / universe-v3 (M10A2); build the v3 master first")
    if reader is not None:
        from src.research_store.security_master_v3 import SupersededBuild, require_current_build
        try:
            require_current_build(reader, build_id)
        except SupersededBuild as exc:
            raise RefusedRun(f"refused: {exc}") from None
    return build_id


def load_events(reader, ctx: RunContext, *, run_cutoff: str, mode: str, build_id: str, variant: str = "B",
                calendar: Optional[ResearchCalendar] = None) -> Tuple[List[em.Event], dict]:
    calendar = calendar or ResearchCalendar()
    require_v3_build(build_id, reader)
    view = reader.as_of_v3(run_cutoff, unseal=ctx.unseal)
    built = em.build_events(view.item_filings(ALL_8K_ITEMS), calendar)
    events = [e for e in built["events"] if ctx.first_date <= e.first_session <= ctx.last_date]
    counts = {**built["counts"], "events_in_period": len(events)}
    members: Dict[str, Dict[str, dict]] = {}
    for session in sorted({e.first_session for e in events}):
        by_cik: Dict[str, List[dict]] = {}
        for m in view.universe_v3(session, UNIVERSE_RULE, mode, build_id):
            by_cik.setdefault(m["cik"], []).append(m)
        members[session] = by_cik
    em.attach_securities(events, members)
    subtypes: Dict[Tuple[str, str], str] = {(d["accession"], d["item_code"]): d["subtype"]
                                            for d in view.filing_documents()}
    for event in events:
        found = [subtypes[(event.accession, code)] for code in event.items if (event.accession, code) in subtypes]
        if found:
            event.subtype = next((s for s in found if s != "unclassified"), "unclassified")
    counts.update(em.apply_overlap(events, entry_session_of=lambda e: entry_plan(e.decision_utc, variant,
                                                                                 calendar).entry_session,
                                   horizon_sessions=max(HORIZONS), calendar=calendar))
    counts["attached"] = sum(1 for e in events if e.excluded is None)
    return events, counts


def listed_to_of(reader, *, mode: str, build_id: str, run_cutoff: str) -> Dict[str, Optional[str]]:
    require_v3_build(build_id, reader)
    if mode == "static-reference":
        rows = reader.static_security_master_v3(build_id)
    else:
        rows = reader.as_of_v3(run_cutoff).security_master_v3(build_id)
    out: Dict[str, Optional[str]] = {}
    for row in rows:
        ends = out.setdefault(row["security_id"], row.get("listed_to"))
        if row.get("listed_to") and (ends is None or row["listed_to"] > ends):
            out[row["security_id"]] = row["listed_to"]
    return out


def development_directions(study: Optional[dict], ctx: RunContext, *, mode: str) -> Dict[str, int]:
    """
    {hypothesis id: d} from the DEVELOPMENT event study of the same pre-registration hash and mode: a
    holdout run trades the development sign (prereg section 5) and never re-chooses it (B3 review, F2).
    """
    if not study or study.get("run_kind") != "development" or not ctx.prereg_sha256 \
            or study.get("prereg_sha256") != ctx.prereg_sha256 or study.get("mode") != mode:
        raise RefusedRun("refused: a holdout event study takes each direction from the development event study "
                         "of the same pre-registration hash and mode (--direction-from)")
    out = {}
    for summary in study.get("summaries", []):
        d = (summary.get("result") or {}).get("direction")
        if summary.get("hypothesis_id", "").startswith("direction:") and d in (1, -1):
            out[summary["hypothesis_id"]] = d
    return out


#: what `trial_count` counted: {is a sample run: basis}
TRIAL_BASIS = {False: "all-prereg-hashes", True: "sample-variants"}


def trial_count(reader, ctx: RunContext) -> int:
    """
    E10 trials for the deflated Sharpe: every variant registered so far, plus this one. A development or
    holdout run counts every non-sample variant under EVERY recorded pre-registration hash, so recording a
    new hash never restarts the count (B3 review, F3); a sample run counts sample variants.
    """
    counts = reader.variant_counts()
    if ctx.run_kind == "sample":
        n = sum(counts.get("sample", {}).values())
    else:
        n = sum(v for family, kinds in counts.items() if family != "sample"
                for kind, v in kinds.items() if kind != "sample")
    return n + 1


def event_study(reader, writer, ctx: RunContext, *, run_cutoff: str, mode: str, build_id: str, variant: str = "B",
                calendar: Optional[ResearchCalendar] = None, development_study: Optional[dict] = None) -> dict:
    directions = development_directions(development_study, ctx, mode=mode) if ctx.run_kind == "holdout" else None
    events, counts = load_events(reader, ctx, run_cutoff=run_cutoff, mode=mode, build_id=build_id, variant=variant,
                                 calendar=calendar)
    prices = event_study_v2.Prices(reader, ctx, run_cutoff)
    out = event_study_v2.run([e for e in events if e.excluded is None], prices, ctx, registry_of(writer),
                             variant=variant, listed_to=listed_to_of(reader, mode=mode, build_id=build_id,
                                                                     run_cutoff=run_cutoff), calendar=calendar,
                             directions=directions)
    out.update(event_counts=counts, run_kind=ctx.run_kind, build_id=build_id, run_cutoff=run_cutoff,
               prereg_sha256=ctx.prereg_sha256, direction_source="development" if directions is not None else "data",
               period={"first": ctx.first_date, "last": ctx.last_date}, **family_fields(mode, ctx.first_date))
    return out


def _universe_by_month(reader, ctx: RunContext, *, run_cutoff: str, mode: str, build_id: str, start: str, end: str,
                       calendar: ResearchCalendar) -> Dict[str, List[Tuple[str, str, str]]]:
    """{month: [(session, security id, symbol)]}: the placebo draws a member OF the drawn session (F9)."""
    view = reader.as_of_v3(run_cutoff, unseal=ctx.unseal)
    out: Dict[str, set] = {}
    for day in calendar.sessions(date.fromisoformat(start), date.fromisoformat(end)):
        session = day.isoformat()
        for m in view.universe_v3(session, UNIVERSE_RULE, mode, build_id):
            out.setdefault(session[:7], set()).add((session, m["security_id"], m["symbol"]))
    return {k: sorted(v) for k, v in out.items()}


def backtest(reader, writer, ctx: RunContext, *, study: dict, run_cutoff: str, mode: str, build_id: str,
             start: str, end: str, hypotheses: Optional[List[str]] = None, long_short: bool = False,
             placebo_draws: int = 1000, calendar: Optional[ResearchCalendar] = None) -> Dict[str, dict]:
    """{hypothesis id: backtest-v2 output} for the primary direction hypotheses present in `study`."""
    calendar = calendar or ResearchCalendar()
    if study.get("label") != ctx.label or study.get("run_kind") != ctx.run_kind:
        raise RefusedRun("refused: the event-study output belongs to another run kind or label")
    if ctx.run_kind != "sample" and study.get("prereg_sha256") != ctx.prereg_sha256:
        raise RefusedRun("refused: the event-study output belongs to another pre-registration hash")
    if ctx.run_kind == "holdout" and study.get("direction_source") != "development":
        raise RefusedRun("refused: a holdout backtest needs the holdout event study run with the development "
                         "directions")
    directions = {s["hypothesis_id"]: (s["result"] or {}).get("direction")
                  for s in study.get("summaries", []) if s["hypothesis_id"].startswith("direction:")
                  and s["hypothesis_id"].endswith(":B") and s.get("subtype") is None}
    wanted = hypotheses or sorted(directions)
    events, _counts = load_events(reader, ctx, run_cutoff=run_cutoff, mode=mode, build_id=build_id, variant="B",
                                  calendar=calendar)
    attached = [e for e in events if e.excluded is None]
    earnings: Dict[str, List[str]] = {}
    for e in attached:
        if e.event_type == "earnings":
            earnings.setdefault(e.security_id, []).append(entry_plan(e.decision_utc, "B", calendar).entry_session)
    listed_to = listed_to_of(reader, mode=mode, build_id=build_id, run_cutoff=run_cutoff)
    universe = _universe_by_month(reader, ctx, run_cutoff=run_cutoff, mode=mode, build_id=build_id, start=start,
                                  end=end, calendar=calendar)
    prices = event_study_v2.Prices(reader, ctx, run_cutoff)
    registry = registry_of(writer)
    out: Dict[str, dict] = {}
    for hid in wanted:
        if hid not in directions or directions[hid] not in (1, -1):
            raise RefusedRun(f"refused: no event-study direction for {hid}")
        _kind, etype, horizon, _variant = hid.split(":")
        h = int(horizon[1:])
        signals = []
        for e in attached:
            if e.event_type != etype:
                continue
            later = [o for o in attached if o.security_id == e.security_id]
            contrary = em.contrary_exit(e, later)
            signals.append(backtest_v2.Signal(e.event_id, e.security_id, e.symbol or "", e.decision_utc,
                                              directions[hid], h, earnings_sessions=[
                                                  s for s in earnings.get(e.security_id, [])
                                                  if etype != "earnings" or s != entry_plan(e.decision_utc, "B",
                                                                                            calendar).entry_session],
                                              contrary_decisions=[contrary] if contrary else [],
                                              listed_to=listed_to.get(e.security_id)))
        trials = trial_count(reader, ctx)
        short_sign = directions[hid] == -1 and not long_short
        out[hid] = backtest_v2.run(signals, prices, ctx, registry, start=start, end=end, hypothesis_id=hid,
                                   family="primary-direction" if not long_short else "secondary",
                                   universe_by_month=universe, long_short=long_short or short_sign,
                                   placebo_draws=placebo_draws, trials=trials, calendar=calendar, listed_to=listed_to,
                                   earnings=earnings)
        out[hid].update(family_fields(mode, start))
        out[hid]["trial_basis"] = TRIAL_BASIS[ctx.run_kind == "sample"]
        out[hid]["direction"] = directions[hid]
        out[hid]["real_money_tradeable"] = directions[hid] == 1 and not long_short
        if short_sign:
            out[hid]["short_sign"] = {"rule": SHORT_SIGN_RULE, "variant": "long-short-paper", "note": SHORT_SIGN_NOTE}
    return out


__all__ = ["load_events", "event_study", "backtest", "registry_of", "listed_to_of", "development_directions",
           "trial_count", "ALL_8K_ITEMS", "require_v3_build", "MASTER_V3_PREFIX", "SHORT_SIGN_RULE", "TRIAL_BASIS",
           "family_fields"]
