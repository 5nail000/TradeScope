"""Dialog 011. First-passage, competing outcomes and synthetic exit sensitivity."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
from math import ceil
import random


@dataclass(frozen=True)
class Case:
    uid: str
    cluster: str
    cohort: str
    # (elapsed ms, signed net USD cents, adverse price points). None inside the path marks a gap.
    path: tuple
    closed: bool = True
    complete_start: bool = True
    settlement_confirmed: bool = True


@dataclass(frozen=True)
class Endpoint:
    uid: str
    cluster: str
    elapsed: int
    outcome: str


def classify(case, threshold, deeper, goal):
    if not 0 < threshold < deeper or goal not in ("recovery","profit","deeper"):
        raise ValueError("Invalid study")
    if not case.complete_start:
        return None,"left_truncated"
    if not case.path:
        return None,"empty"
    first = previous = None
    for i,(ms,net,adverse) in enumerate(case.path):
        if ms<0 or (previous is not None and ms<previous):
            raise ValueError("Invalid chronology")
        if first is None:
            if adverse is None:
                return None,"gap_before_entry"
            if adverse<threshold:
                previous = ms
                continue
            if goal=="recovery":
                if net is None:
                    return None,"unknown_entry_value"
                if net>=0:
                    return None,"not_in_loss"
            first = previous = ms
        terminal = case.closed and i==len(case.path)-1
        # A known settlement does not require intervening quotes. The time
        # of a first crossing, however, cannot be recovered across a gap.
        if ((goal=="recovery" and net is None) or (goal=="deeper" and adverse is None)
                or (goal=="profit" and terminal and (net is None or not case.settlement_confirmed))):
            return Endpoint(case.uid,case.cluster,previous-first,"censored"),"gap"
        if ((goal=="recovery" and net>=0) or (goal=="profit" and terminal and net>0)
                or (goal=="deeper" and adverse>=deeper)):
            return Endpoint(case.uid,case.cluster,ms-first,"event"),"observed"
        if terminal:
            return Endpoint(case.uid,case.cluster,ms-first,"competing"),"observed"
        previous = ms
    if first is None:
        return None,"threshold_not_seen"
    return Endpoint(case.uid,case.cluster,previous-first,"censored"),"cutoff"


def cohort(cases, assignment, threshold, deeper, goal):
    seen,excluded,reasons,endpoints = {},Counter(),Counter(),[]
    for case in cases:
        if case.uid in seen:
            if seen[case.uid]!=case:
                raise ValueError("Revision conflict")
            continue
        seen[case.uid] = case
        if case.cohort!=assignment:
            excluded["other_cohort"] += 1
            continue
        outcome,reason = classify(case,threshold,deeper,goal)
        if outcome is None:
            excluded[reason] += 1
        else:
            endpoints.append(outcome)
            reasons[reason] += 1
    return endpoints,dict(excluded),dict(reasons)


def incidence(endpoints,horizon):
    """Single initial state, two competing absorbing outcomes, right censoring."""
    if horizon<0:
        raise ValueError("Negative horizon")
    at_risk = len(endpoints)
    events = defaultdict(Counter)
    for r in endpoints:
        if r.elapsed<0 or r.outcome not in ("event","competing","censored"):
            raise ValueError("Invalid endpoint")
        if r.elapsed<=horizon:
            events[r.elapsed][r.outcome] += 1
    p,q,s = F(0),F(0),F(1)
    curve=[]
    known = unknown = 0
    for t,counts in sorted(events.items()):
        a,b,c = (counts[k] for k in ("event","competing","censored"))
        p += s*F(a,at_risk)
        q += s*F(b,at_risk)
        s *= F(at_risk-a-b,at_risk)
        known += a
        if t < horizon:
            unknown += c
        curve.append(dict(ms=t, risk=at_risk, hits=a, competing=b, censored=c, incidence=p))
        at_risk -= a+b+c
    supported = bool(endpoints) and (not s or max(r.elapsed for r in endpoints)>=horizon)
    n = len(endpoints)
    return dict(n=n, observed=known, unknown=unknown, curve=curve,
                empirical_bounds=(F(known,n),F(known+unknown,n)) if n else None,
                event=p if supported else None, competing=q if supported else None,
                still_at_risk=s if supported else None)


def cluster_interval(endpoints,horizon,*,seed=587005,draws=1000,min_clusters=10):
    """Exploratory percentile interval. Do not silently drop unsupported bootstrap samples."""
    if draws<100 or min_clusters<2:
        raise ValueError("Invalid bootstrap settings")
    groups=defaultdict(list)
    for x in endpoints:
        if not x.cluster:
            return dict(reason="unknown_cluster",interval=None)
        groups[x.cluster].append(x)
    keys=sorted(groups)
    if len(keys)<min_clusters:
        return dict(reason="few_clusters",interval=None,clusters=len(keys))
    if incidence(endpoints,horizon)["event"] is None:
        return dict(reason="short_followup",interval=None)
    rng = random.Random(seed)
    estimates=[]
    for _ in range(draws):
        sample = [x for k in rng.choices(keys,k=len(keys)) for x in groups[k]]
        p = incidence(sample,horizon)["event"]
        if p is None:
            return dict(reason="unsupported_draw",interval=None)
        estimates.append(p)
    estimates.sort()
    if estimates[0]==estimates[-1]:
        return dict(reason="degenerate",interval=None)
    return dict(reason="exploratory",interval=tuple(estimates[ceil(p*draws)-1] for p in (.025,.975)),
                clusters=len(keys),draws=draws,seed=seed)


def historical_rank(current, completed, asof, assignment):
    """Empirical percentile of current adverse move among strictly prior complete paths."""
    if current<0:
        raise ValueError("Invalid current MAE")
    unique = {}
    for c,close in completed:
        if close < asof and unique.setdefault(c.uid,(c,close)) != (c,close):
            raise ValueError("Revision conflict")
    values=[max(a for _,_,a in c.path) for c,close in unique.values() if c.closed
            and c.complete_start and c.cohort==assignment and c.path
            and all(a is not None for _,_,a in c.path)]
    return dict(n=len(values),percentile=F(sum(x<=current for x in values),len(values)) if values else None)


def alternative(moves, *, sl=None,tp=None,arm=None,trail=None,completed=True):
    """Executable-side price movement in points. First observed eligible quote, not a broker fill."""
    if any(v is not None and v<=0 for v in (sl,tp,arm,trail)):
        raise ValueError("Invalid threshold")
    peak=0
    prior=None
    for t,x in moves:
        if prior is not None and t<prior:
            raise ValueError("Invalid chronology")
        if x is None:
            return dict(state="gap",ms=None,points=None)
        stops=[]
        if sl is not None:
            stops.append((-sl,"sl"))
        if arm is not None and peak>=arm:
            stops.append((0,"breakeven"))
        if trail is not None and peak>=trail:
            stops.append((peak-trail,"trailing"))
        if stops and x<=max(stops)[0]:
            level,why=max(stops)
            return dict(state=why,ms=t,points=x,level=level,jump=x<level)
        if tp is not None and x>=tp:
            return dict(state="tp",ms=t,points=x,level=tp,jump=x>tp)
        peak=max(peak,x)
        prior=t
    if prior is None or not completed:
        return dict(state="unknown",ms=None,points=None)
    return dict(state="original",ms=prior,points=x)
