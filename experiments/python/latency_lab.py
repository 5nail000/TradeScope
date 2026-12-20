"""POC-016..018. All stamps in milliseconds. One synthetic time base unless calibrated."""
from dataclasses import dataclass, field, replace
from itertools import combinations
from math import ceil, isfinite
from statistics import median


@dataclass(frozen=True)
class Probe:
    session: str
    send: float
    server: float
    receive: float


def consistent_offsets(windows, allowance):
    """Necessary pairwise drift check, independent of the timestamp unit."""
    for (start, stop, a, b), (left, right, c, d) in combinations(windows, 2):
        distance = max(abs(start-right), abs(left-stop))
        if max(a-d, c-b) > allowance(distance):
            return False
    return True


def bounds(event, session, probes, *, resolution_ms, drift_ppm):
    """Intersect offset bounds without assuming symmetric round trips."""
    if drift_ppm is None or resolution_ms is None:
        return None
    if not all(isfinite(x) and x >= 0 for x in (drift_ppm, resolution_ms)) or not isfinite(event):
        raise ValueError("Invalid uncertainty")
    if len(probes) != 10 or any(p.session != session for p in probes):
        return None
    # This legacy profile has no exchange IDs. Repeated local windows cannot
    # prove that ten distinct calibration exchanges took place.
    if len({(p.send, p.receive) for p in probes}) != 10:
        return None
    if sum(p.receive < event for p in probes) != 5 or sum(p.send > event for p in probes) != 5:
        return None
    low, high = float("-inf"), float("inf")
    windows = []
    for p in probes:
        if p.receive < p.send or not all(isfinite(x) for x in (p.send, p.server, p.receive)):
            return None
        radius = resolution_ms + drift_ppm*max(abs(event-p.send), abs(event-p.receive))/1_000_000
        windows.append((p.send, p.receive, p.server-p.receive-resolution_ms,
                        p.server-p.send+resolution_ms))
        low = max(low, p.server - p.receive - radius)
        high = min(high, p.server - p.send + radius)
    if not consistent_offsets(windows, lambda distance: distance*drift_ppm/1_000_000):
        return None
    return (event+low, event+high) if low <= high else None


def arrival_difference(a, b):
    if a is None or b is None:
        return dict(interval=None, order="unavailable")
    low, high = b[0]-a[1], b[1]-a[0]
    return dict(interval=(low, high), order="A_first" if low > 0 else "B_first" if high < 0 else "ambiguous")


@dataclass(frozen=True)
class Quote:
    ms: int
    bid: int  # integer price steps
    ask: int


def stop_delay(kind, level, placed, fill, ticks, *, complete=True, ordered=True, level_known=True):
    """Ordinary OTC stop with a confirmed unchanged level during this segment."""
    result = dict(state="unsupported", observed_ms=None, trigger_quote_ms=None, jump=None,
                  broker_activation_ms=None)
    if kind not in ("BUY_STOP", "SELL_STOP"):
        return result
    if not level_known or level is None:
        return dict(result, state="unknown_level")
    if not complete:
        return dict(result, state="gap")
    if fill < placed or any(t.bid > t.ask for t in ticks) or any(
            x.ms > y.ms for x,y in zip(ticks, ticks[1:])):
        return dict(result, state="conflict")
    prior = False
    for tick in ticks:
        if not placed <= tick.ms <= fill:
            continue
        distance = tick.ask-level if kind == "BUY_STOP" else level-tick.bid
        if distance >= 0:
            if not prior:
                return dict(result, state="no_baseline")
            if not ordered and (tick.ms in (placed, fill) or sum(t.ms == tick.ms for t in ticks) > 1):
                return dict(result, state="ambiguous")
            return dict(result, state="estimated", observed_ms=fill-tick.ms, trigger_quote_ms=tick.ms,
                        jump=distance > 0)
        prior = True
    return dict(result, state="no_crossing")


@dataclass(frozen=True)
class Cohort:
    account: str = "LAB"
    method: str = "registration_to_first"
    operation: str = "market_entry"
    side: str = "BUY"
    symbol: str = "EURUSD"
    lots: str = "0.10"
    ea: str = "Breakout"
    version: str = "v1"
    settings: str = "A"
    session: str = "EU"


@dataclass(frozen=True)
class Sample:
    ticket: int
    ms: int | float | None
    cohort: Cohort = Cohort()
    # A contextual property read does not identify a trade or change its duration.
    ping_us: int | None = field(default=None,compare=False)
    limits_ms: tuple[float,float] | None = None  # absent only for exact synthetic samples


def window(rows, cohort):
    """One result per order, even after replays or several fills."""
    seen, excluded = {}, {}
    for row in rows:
        key = (row.cohort.account, row.ticket)
        if key in seen and seen[key] != row:
            excluded[key] = "conflicting_observations"
        elif row.cohort != cohort:
            excluded[key] = "cohort"
        elif row.ms is None or not isfinite(row.ms) or row.ms < 0:
            excluded[key] = "missing_or_conflicting_time"
        elif row.limits_ms is not None and (len(row.limits_ms)!=2 or not all(map(isfinite,row.limits_ms))
                or not 0<=row.limits_ms[0]<=row.ms<=row.limits_ms[1]):
            excluded[key] = "invalid_limits"
        seen[key] = row
    valid = [r for key,r in seen.items() if key not in excluded]
    values = sorted(r.ms for r in valid)
    n = len(values)
    result = dict(n=n, total=len(seen), complete=n == len(seen) == 20,
                  excluded=[dict(account=k[0], ticket=k[1], reason=v) for k,v in excluded.items()],
                  tickets=[r.ticket for r in valid])
    result["p50"] = median(values) if n else None
    for p in (90, 95, 99):
        result["p"+str(p)] = values[ceil(n*p/100)-1] if n else None
    for limit in (500, 1000):
        hits,unknown = [],[]
        for r in valid:
            low,high=r.limits_ms or (r.ms,r.ms)
            if low>=limit:
                hits.append(r.ticket)
            elif high>=limit:
                unknown.append(r.ticket)
        denominator=n-len(unknown)
        result["at_least_"+str(limit)] = dict(hits=hits,unknown=unknown,denominator=denominator,
                                               fraction=len(hits)/denominator if denominator else None)
    return result


def detect(blocks, cohort=Cohort()):
    """Fixed baseline and non-overlapping predeclared windows. Synthetic rule only."""
    baseline = None
    streak = 0
    used = set()
    for i, block in enumerate(blocks):
        report = window(block, cohort)
        # Excluded observations still reserve their original place in the plan.
        keys = {(cohort.account, ticket) for ticket in report["tickets"]}
        keys.update((item["account"], item["ticket"]) for item in report["excluded"])
        if used.intersection(keys):
            raise ValueError("Order repeated across windows")
        used.update(keys)
        if i == 0 and report["complete"]:
            baseline = report["p50"]
        delta = report["p50"] - baseline if baseline is not None and report["complete"] else None
        streak = streak+1 if delta is not None and delta >= 500 else 0
        yield dict(report, index=i, delta=delta, shift=streak >= 2, first_signal=streak == 2,
                   evidence=[i-1, i] if streak >= 2 else [], outliers=report["at_least_1000"]["hits"])


@dataclass(frozen=True)
class Boundary:
    """Already linked observation. Timestamp and absolute uncertainty in microseconds."""
    account: str
    order: str
    origin: str
    session: str
    us: int
    request: str = ""
    uncertainty_us: int | None = None


def interval(left,right,*,origin,request=None):
    unavailable=dict(ms=None,observed_ms=None,limits_ms=None,at_least_500=None,at_least_1000=None)
    if left is None or right is None:
        return dict(unavailable,state="missing_boundary")
    if (not left.account or not left.order or not left.session or not origin
            or left.origin!=origin or right.origin!=origin or left.account!=right.account
            or left.order!=right.order or left.session!=right.session
            or request is not None and (not request or left.request!=request or right.request!=request)):
        return dict(unavailable,state="unlinked")
    if any(type(m.us) is not int or m.us<0 for m in (left,right)):
        return dict(unavailable,state="invalid_clock")
    delta=right.us-left.us
    if any(type(m.uncertainty_us) is not int or m.uncertainty_us<0 for m in (left,right)):
        if delta<0:
            return dict(unavailable,state="conflict")
        return dict(unavailable,state="unknown_precision",observed_ms=delta/1000)
    radius=left.uncertainty_us+right.uncertainty_us
    low,high=delta-radius,delta+radius
    if delta<0 or low<0:
        return dict(unavailable,state="conflict" if high<0 else "ambiguous_order")
    def reaches(t):
        return True if low>=t else False if high<t else None
    return dict(state="measured",ms=delta/1000,observed_ms=delta/1000,limits_ms=(low/1000,high/1000),
                at_least_500=reaches(500000),at_least_1000=reaches(1000000))


def execution(registered,first,*,sender=None,mode=None,request=None,
              before=None,returned=None,reply=None,order_key=None):
    """Market orders. A sender trace is optional. No cross-clock subtraction."""
    history=interval(registered,first,origin="broker")
    keys={(m.account,m.order) for m in (registered,first) if m is not None}
    if order_key is not None:
        keys.add(order_key)
    def external(end):
        start=before
        if (mode not in ("sync","async") or not request or not sender or sender=="broker"
                or not start or keys!={(start.account,start.order)}):
            start=None
        return interval(start,end,origin=sender,request=request)
    call,response=external(returned),external(reply)
    if call["observed_ms"] is not None and response["observed_ms"] is not None and returned.us>reply.us:
        response=dict(interval(None,None,origin=sender),state="conflict")
    return dict(history=history,call=call,response=response,mode=mode,
                before_registration_ms=None,broker_cause=None)


def hidden_cases(pauses=(0,1000)):
    """The injection is known only to the fixture and is never passed to execution()."""
    out=[]
    for ticket,pause in enumerate(pauses,1):
        if type(pause) is not int or pause<0:
            raise ValueError("Invalid synthetic delay")
        placed=Boundary("LAB",str(ticket),"broker","calendar",80_000_000,uncertainty_us=0)
        fill=replace(placed,us=placed.us+5000)
        start=Boundary("LAB",str(ticket),"A","S1",400_000,"request-"+str(ticket),0)
        end=replace(start,us=start.us+(pause+5)*1000)
        out.append(dict(injected_ms=pause,passive=execution(placed,fill),
                        control=execution(placed,fill,sender="A",mode="sync",request=start.request,
                                          before=start,returned=end,reply=end)))
    return out
