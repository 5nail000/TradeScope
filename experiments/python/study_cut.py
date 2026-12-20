"""STUDY-02. Point-in-time MAE ranks with an explicit historical roster."""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json

from recovery_lab import Case, historical_rank


@dataclass(frozen=True)
class Plan:
    cohort: str
    threshold: int
    locked: int
    holdout_start: int
    holdout_end: int
    training_until: int  # exclusive
    training_known: int


@dataclass(frozen=True)
class Revision:
    case: Case
    opened: int
    closed: int | None
    known: int  # latest availability of all dependencies including membership and version
    revision: str


@dataclass(frozen=True)
class Roster:
    revision: str
    known: int
    ids: tuple


def rank_cut(plan, roster, revisions, asof, *, retrospective=None):
    """Use a frozen historical population including retired EAs. No live directory."""
    if not (plan.cohort and plan.threshold >= 0 and plan.training_until <= plan.locked
            and plan.training_known <= plan.locked < plan.holdout_start <= asof < plan.holdout_end):
        raise ValueError("Unsealed control period")
    if (not roster.revision or roster.known > asof or len(set(roster.ids)) != len(roster.ids)
            or not all(roster.ids)):
        raise ValueError("Missing or late population")
    if retrospective is not None and retrospective <= asof:
        raise ValueError("A corrected cut needs a later knowledge date")
    known = asof if retrospective is None else retrospective
    index = {k:{} for k in roster.ids}
    for r in revisions:
        if r.known > known or r.case.uid not in index:
            continue
        if not r.revision or r.opened > r.known or (r.closed is not None and
                not r.opened <= r.closed <= r.known) or r.case.closed != (r.closed is not None):
            raise ValueError("Invalid history")
        series = index[r.case.uid]
        if series.setdefault(r.known,r) != r:
            raise ValueError("Conflicting knowledge time")
    rows, eligible, reasons = [], [], {}
    for uid, series in sorted(index.items()):
        r = series[max(series)] if series else None
        rows.append((uid,asdict(r) if r else None))
        if not r:
            reasons[uid] = "not_observed"
        elif r.opened >= asof:
            reasons[uid] = "not_started"
        elif r.closed is None or r.closed >= asof:
            reasons[uid] = "open_at_cut"
        elif r.case.cohort != plan.cohort:
            reasons[uid] = "other_cohort"
        elif (not r.case.complete_start or not r.case.path
              or any(a is None or a < 0 for _,_,a in r.case.path)):
            reasons[uid] = "incomplete_path"
        else:
            eligible.append((r.case,r.closed))
    # Rank is descriptive only. Holdout rows never enter the training cut.
    payload = ["study-cut-v1",asdict(plan),roster.revision,roster.known,asof,known,rows]
    key = sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    result = historical_rank(plan.threshold,eligible,asof,plan.cohort)
    return dict(cut=key,asof=asof,known=known,retrospective=retrospective is not None,
                population=len(index),members=tuple(c.uid for c,_ in eligible),
                revisions={k:v["revision"] if v else None for k,v in rows},
                excluded=reasons,**result)


def common_paths(population, scenarios):
    """Keep the original denominator and the identities of missing observations."""
    ids = tuple(population)
    if not scenarios or not ids or len(set(ids)) != len(ids):
        raise ValueError("Missing comparison population")
    missing = {}
    for name, outcomes in scenarios.items():
        if outcomes.keys() - set(ids):
            raise ValueError("Unregistered outcome")
        missing[name] = tuple(k for k in ids if outcomes.get(k) is None)
    lost = set().union(*missing.values())
    common = tuple(k for k in ids if k not in lost)
    return dict(common=common,missing=missing,total=len(ids),conditional=bool(lost),
                totals={name:sum(values[k] for k in common) if common else None
                        for name,values in scenarios.items()})
