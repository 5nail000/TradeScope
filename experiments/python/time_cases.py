"""Reproducible POC-009 examples. Optional archives are read locally and reported separately."""
import argparse
from dataclasses import asdict, is_dataclass
from datetime import datetime as dt, timedelta
from decimal import Decimal as D
import json

from broker_time import Calendar, Offset, Record, MS, UTC, clock_summary, elapsed, history, partition, version_at

DAY = dt(2026, 6, 3)
MIDNIGHT = DAY + timedelta(days=1)
REPEATED = dt(2026, 10, 25, 2, 30)
SPRING = dt(2026, 3, 29, tzinfo=UTC)
AUTUMN = dt(2026, 10, 25, tzinfo=UTC)
FIRST = dt(2026, 1, 1, tzinfo=UTC)
LAST = dt(2027, 1, 1, tzinfo=UTC)
FIXED = Calendar(Offset(FIRST, LAST, 180, "TEST-DASH-001"))
DST = Calendar(Offset(FIRST, SPRING, 120, "LAB-winter"),
               Offset(SPRING, AUTUMN, 180, "LAB-summer"),
               Offset(AUTUMN, LAST, 120, "LAB-winter"))
GROUPS = ("gold", "scalpers")


def rows():
    return [
        Record("D1", DAY.replace(hour=9), D(20), GROUPS),
        Record("D2", DAY.replace(hour=10), D(-8), ("gold",)),
        Record("D3", DAY.replace(hour=11), D(3), ("scalpers",)),
        Record("D4", DAY.replace(hour=12), D(5), ("trend",)),
        Record("C1", DAY.replace(hour=13), D(200), kind="cash"),
        Record("D5", MIDNIGHT, D(12), GROUPS),
    ]


def dashboard(records, opening=D(-100), groups=GROUPS):
    """Fixed fixture. The only floating position belongs to both example groups."""
    trades = [r for r in records if r.kind == "trade"]
    selected = [r for r in trades if set(groups).intersection(r.groups)]
    net = sum((r.amount for r in selected), D(0))
    realized = sum((r.amount for r in trades), D(0))
    funding = sum((r.amount for r in records if r.kind == "cash"), D(0))
    closing = D(-30)
    balance = D(10000) + realized + funding
    equity = balance + closing
    change = closing - opening if opening is not None else None
    owns_open = bool(set(groups).intersection(GROUPS))
    selected_change = change if owns_open else D(0)
    return dict(columns={g: sum((r.amount for r in trades if g in r.groups), D(0)) for g in groups},
                selected=[r.id for r in selected], net=net, floating=closing if owns_open else D(0),
                change=selected_change, contribution=net + selected_change if selected_change is not None else None,
                realized=realized, funding=funding, balance=balance, equity=equity,
                opening_equity=D(10000) + opening if opening is not None else None,
                trading=realized + change if change is not None else None)


def day_case():
    # Keep additional boundary probes separate from the financial example.
    edge = [Record("last", MIDNIGHT - MS, None, kind="probe"),
            Record("same_second", MIDNIGHT + 999*MS, None, kind="probe"),
            Record("prior", DAY + 10*MS, None, kind="order", setup=DAY - 500*MS)]
    end = MIDNIGHT + timedelta(days=1)
    bounds = [FIXED.resolve(x).utc for x in (DAY, MIDNIGHT, end)]
    data = rows() + edge
    whole = history(data, DAY, end)
    pieces = history(data, DAY, MIDNIGHT) + history(data, MIDNIGHT, end)
    result = partition(pieces, FIXED, bounds)
    if result != partition(whole, FIXED, bounds):
        raise AssertionError("Partition changed after overlap")
    (today, tomorrow), pending, outside = result
    if pending or outside:
        raise AssertionError("Unresolved fixture records")
    return dict(whole=len(whole), split=len(pieces), bounds=bounds,
                periods=[[r.id for r in day] for day in (today, tomorrow)],
                timeline=[dict(record=r, stamp=FIXED.resolve(r.local)) for r in today + tomorrow],
                account=dashboard(today), no_opening=dashboard(today, None))


def dst_case():
    a, b = [DST.resolve(REPEATED, minutes) for minutes in (180, 120)]
    return dict(rules=DST.rules, first=a, second=b, between=elapsed(a, b),
                ambiguous=DST.resolve(REPEATED), missing_rules=Calendar().resolve(REPEATED),
                skipped=DST.resolve(dt(2026, 3, 29, 2, 30)),
                day_hours=[(DST.resolve(d + timedelta(days=1)).utc - DST.resolve(d).utc) // timedelta(hours=1)
                           for d in (dt(2026, 3, 29), dt(2026, 10, 25))])


def version_case():
    start, end = [FIXED.resolve(t).utc for t in (DAY, MIDNIGHT)]
    old, new = [FIXED.resolve(DAY.replace(hour=h)).utc for h in (10, 11)]
    def periods(cut):
        return [(start, cut, "V1/A"), (cut, end, "V2/B")]

    fills = [(FIXED.resolve(DAY.replace(hour=9)), D("100.00")),
             (FIXED.resolve(DAY.replace(hour=10, minute=30)), D("100.50"))]

    def assign(cut):
        versions = [version_at(stamp, periods(cut))["version"] for stamp, _ in fills]
        return dict(versions=versions, mixed=len(set(versions)) > 1)

    uncertain = DST.resolve(REPEATED)
    return dict(fills=fills, original=assign(old), corrected=assign(new),
                revisions=[dict(previous=old, replacement=new, source="synthetic_owner_correction")],
                exact_boundary=version_at(FIXED.resolve(DAY.replace(hour=10)), periods(old)),
                overlap=version_at(fills[-1][0], [periods(new)[0], periods(old)[1]]),
                unknown_time=version_at(uncertain, [(FIRST, AUTUMN, "V1/A"), (AUTUMN, LAST, "V2/B")]),
                unknown_cut=version_at(DST.resolve(REPEATED, 120),
                                       [(FIRST, uncertain.utc, "V1/A"), (uncertain.utc, LAST, "V2/B")]))


def latency_case():
    def measure(setup, fill, response):
        # A registration and execution on either side of the autumn clock change.
        def stamp(ms):
            utc = AUTUMN + (ms - 500)*MS
            minutes = 180 if utc < AUTUMN else 120
            return DST.resolve(utc.replace(tzinfo=None) + timedelta(minutes=minutes), minutes)

        start, finish = stamp(setup), stamp(fill)
        return dict(registration=start, fill=finish, server=elapsed(start, finish),
                    independent_control=elapsed(stamp(0), stamp(response)),
                    history_only_roundtrip=None, delivery_ms=2000, ping_ms=D(3200)/1000)

    return dict(A=measure(10, 1010, 1020), B=measure(1010, 1015, 1025))


def encode(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dt):
        return value.isoformat(timespec="milliseconds")
    if isinstance(value, D):
        return str(value)
    raise TypeError(type(value))


def report(archives=()):
    return dict(synthetic=dict(day=day_case(), dst=dst_case(), versions=version_case(),
                               latency=latency_case()),
                observed=[clock_summary(path) for path in archives])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archives", nargs="*")
    print(json.dumps(report(parser.parse_args().archives), default=encode, indent=2))
