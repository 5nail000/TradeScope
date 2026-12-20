"""Differences between two post-event marks on a full synthetic basket replay."""
from basket_lab import ZERO, portfolio


def virtual_period(timeline, owner, left, right, initial_balance):
    """K is the opening balance. Return on allocated balance and opening equity differ."""
    if initial_balance<=0:
        raise ValueError("Invalid opening balance")
    span = window(timeline,left,right,[{owner}])
    start = next(r for r in timeline if r["ms"]==left)
    f0 = start["owners"].get(owner,{}).get("floating",ZERO)
    f1 = next(r for r in timeline if r["ms"]==right)["owners"].get(owner,{}).get("floating",ZERO)
    opening = initial_balance+f0 if f0 is not None else None
    change = span["changes"][-1]
    pnl = change["total"]
    balance = initial_balance+change["booked"]
    return dict(opening_equity=opening,balance=balance,equity=balance+f1 if f1 is not None else None,
                pnl=pnl,on_balance=pnl/initial_balance if pnl is not None else None,
                on_equity=pnl/opening if pnl is not None and opening is not None and opening>0 else None)


def window(timeline, left, right, groups=None):
    """Use exact marks only. The first is a baseline, the last includes its events."""
    times = [r["ms"] for r in timeline]
    if (left >= right or left not in times or right not in times
            or any(t >= u for t, u in zip(times, times[1:]))):
        raise ValueError("Expected distinct ordered snapshot boundaries")
    known = {name for row in timeline for name in row["owners"]}
    chosen = known if groups is None else set().union(*groups)
    if not chosen or not chosen <= known:
        raise ValueError("Empty or unknown selection")

    # The replay retains every owner after first appearance, including closed positions.
    seen = set()
    for row in timeline:
        if row["ms"] > right:
            break
        if not seen.issubset(row["owners"]):
            raise ValueError("Incomplete owner state")
        seen.update(chosen.intersection(row["owners"]))

    empty = dict(booked=ZERO, floating=ZERO, positions=0)
    base = timeline[times.index(left)]["owners"]
    changes = []
    def relative(row):
        owners = {}
        for name in sorted(chosen):
            first = base.get(name, empty)
            now = row["owners"].get(name, empty)
            booked = now["booked"] - first["booked"]
            f0, f1 = first["floating"], now["floating"]
            delta = None if f0 is None or f1 is None else f1 - f0
            owners[name] = dict(booked=booked, floating_change=delta, positions=now["positions"],
                                total=None if delta is None else booked + delta)
        def aggregate(key):
            values = [v[key] for v in owners.values()]
            return None if None in values else sum(values, ZERO)
        return dict(ms=row["ms"], owners=owners, booked=aggregate("booked"),
                    floating_change=aggregate("floating_change"), total=aggregate("total"))
    for row in timeline[times.index(left):times.index(right)+1]:
        point = relative(row)
        if row["ms"]>left and row.get("steps"):
            point["steps"] = [relative(step) for step in row["steps"]]
        changes.append(point)
    return dict(left=left, right=right, changes=changes, portfolio=portfolio(changes),
                missing_ms=[r["ms"] for r in changes if r["total"] is None or
                            any(s["total"] is None for s in r.get("steps",()))])
