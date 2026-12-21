"""HISTORY-24. Separate synthetic account with explicitly ordered funding observations."""
from datetime import datetime, timedelta
from decimal import Decimal as D

from metric_boundaries import AccountMark, account_drawdowns
from tickmill_dashboard import cents


def episode(points, key, loss, complete):
    """Locate the first maximum loss from the most recent equal high, in USD cents."""
    if not loss:
        return None
    peak = 0
    for low, point in enumerate(points):
        if point[key] >= points[peak][key]:
            peak = low
        if points[peak][key] - point[key] == loss:
            break
    else:
        raise ValueError("Drawdown does not match the observed path")
    recovery = next((i for i in range(low+1, len(points))
                     if points[i][key] >= points[peak][key]), None)
    elapsed = points[recovery]["ms"] - points[low]["ms"] if complete and recovery is not None else None
    return dict(peak=peak, low=low, recovery=recovery, recoveryMs=elapsed)


def drawdown_series(marks, *, max_age_ms, covered):
    if len(marks) < 2:
        raise ValueError("A path needs at least two observations")
    result = account_drawdowns(marks, max_age_ms=max_age_ms, covered=covered)
    points, cash = [], D(0)
    previous = None
    for row in marks:
        if previous is not None:
            if row.ms <= previous.ms:
                raise ValueError("Expected distinct increasing sample times")
            if row.cash_flow and (row.balance-previous.balance != row.cash_flow
                                  or row.equity-previous.equity != row.cash_flow
                                  or row.ms-previous.ms > max_age_ms):
                raise ValueError("Funding requires an isolated, observed movement")
        cash += row.cash_flow
        points.append(dict(ms=row.ms-marks[0].ms, flow=cents(row.cash_flow),
                           balance=cents(row.balance), equity=cents(row.equity),
                           adjusted_balance=cents(row.balance-cash), adjusted_equity=cents(row.equity-cash),
                           gap=previous is not None and row.ms-previous.ms > max_age_ms))
        previous = row
    complete = result["confirmed"] is not None
    observed = {k:cents(v) for k,v in result["observed"].items()}
    episodes = {k:episode(points, k, v, complete) for k,v in observed.items()}
    return dict(points=points, observed=observed, episodes=episodes,
                complete=complete, maxAge=max_age_ms)


def daily_path(model, observations, *, max_age_ms):
    """One explicitly aligned synthetic day without external flows, through file cutoff."""
    if not model.get("synthetic") or len(observations) < 2:
        raise ValueError("Expected synthetic account observations")
    end = datetime.fromisoformat(model["cutoff"])
    day = end.date()
    midnight = datetime.combine(day, datetime.min.time())
    prior = model["accountSnapshots"].get((day-timedelta(days=1)).isoformat())
    if not prior or any(at[:10] == str(day) for at,_ in model["funds"]):
        raise ValueError("Missing baseline or unsupported intraday cash flow")
    stop = (end-midnight)//timedelta(milliseconds=1)
    if observations[0] != (0,prior["balance"],prior["equity"]) or observations[-1] != (
            stop,model["balance"],model["equity"]):
        raise ValueError("Daily account endpoints disagree")
    bookings = iter(sorted((r[0],r[-1]) for r in model["rows"] if r[0][:10] == str(day)))
    pending = next(bookings,None)
    balance = prior["balance"]
    marks, labels = [], []
    for ms,b,e in observations:
        if any(type(x) is not int for x in (ms,b,e)):
            raise ValueError("Expected integer milliseconds and cents")
        at = (midnight+timedelta(milliseconds=ms)).isoformat(" ",timespec="milliseconds")
        while pending and pending[0] <= at:
            balance += pending[1]
            pending = next(bookings,None)
        if balance != b:
            raise ValueError("Account sample differs from signed postings")
        labels.append(at)
        marks.append(AccountMark(ms,D(b)/100,D(e)/100))
    if pending:
        raise ValueError("Posting after account cutoff")
    series = drawdown_series(marks,max_age_ms=max_age_ms,covered=False)
    for point,at in zip(series["points"],labels):
        point["at"] = at
    return dict(series,day=str(day),method="account-drawdown-v1")


def lesson():
    # Extend the audit-math control with a separate deposit and a subsequent recorded loss.
    path = [AccountMark(ms,D(balance),D(equity),D(flow)) for ms,balance,equity,flow in [
        (0,1000,1000,0), (10,600,600,-400), (20,600,570,0), (30,650,650,0),
        (40,750,750,100), (50,740,730,0)]]
    return dict(source="LAB-DD", method="account-drawdown-v1",
                full=drawdown_series(path,max_age_ms=10,covered=True),
                gap=drawdown_series(path[:2]+path[3:],max_age_ms=10,covered=True))
