"""Synthetic position snapshots only. No reconstruction of unseen SL/TP changes."""
from decimal import Decimal as D

from tickmill_dashboard import stamp


def observed_levels(data, pid, observations, cutoff, *, max_interval_ms=2000):
    if data.get("synthetic") is not True or type(max_interval_ms) is not int or max_interval_ms<=0:
        raise ValueError("Synthetic snapshots and positive interval required")
    trades = {}
    for d in data["deals"]:
        if d["type"] not in (0,1) or d["position_id"]!=pid:
            continue
        if trades.setdefault(d["ticket"],d)!=d:
            raise ValueError("Conflicting execution")
    events = sorted(trades.values(), key=lambda d:d["time_msc"])
    if not events or events[0]["entry"]!=0 or any(d["entry"]!=1 for d in events[1:]):
        raise ValueError("Expected a single opening with linked exits")
    symbol = events[0]["symbol"]
    actions = {}
    for d in events:
        ms = d["time_msc"]
        if ms>cutoff or ms in actions or d["symbol"]!=symbol:
            raise ValueError("Ambiguous execution order or scope")
        actions[ms] = d
    snapshots = {}
    for ms, position, instrument, sl, tp in observations:
        if (type(ms) is not int or ms>cutoff or ms in actions or (position,instrument)!=(pid,symbol)
                or snapshots.setdefault(ms,(sl,tp))!=(sl,tp)):
            raise ValueError("Ambiguous or unrelated snapshot")
        for value in (sl,tp):
            if value is not None and (not isinstance(value,str) or not D(value).is_finite() or D(value)<0):
                raise ValueError("Invalid level")
    path, previous, lots = [], None, D(0)
    for ms in sorted(set(actions)|set(snapshots)):
        if ms in actions:
            trade = actions[ms]
            size = D(trade["volume"])
            lots += size if trade["entry"]==0 else -size
            if size<=0 or lots<0:
                raise ValueError("Invalid volume")
            path.append(dict(at=stamp(ms), deal=trade["ticket"], lots=str(lots)))
            continue
        if lots<=0:
            raise ValueError("Snapshot outside position lifetime")
        sl,tp = snapshots[ms]
        changed = []
        if previous is not None:
            for key,old,new in zip(("SL","TP"),snapshots[previous],(sl,tp)):
                if None not in (old,new) and D(old)!=D(new):
                    changed.append(key)
        path.append(dict(at=stamp(ms), lots=str(lots), sl=sl, tp=tp, changed=changed,
                         gap=previous is not None and ms-previous>max_interval_ms))
        previous = ms
    active = [p for p in data["positions"] if p["identifier"]==pid]
    if len(active)>1 or (D(active[0]["volume"]) if active else D(0))!=lots:
        raise ValueError("Residual volume mismatch")
    end = cutoff if lots else events[-1]["time_msc"]
    return dict(path=path, observations=len(snapshots), maxInterval=max_interval_ms,
                age=end-previous if previous is not None else None, current=bool(lots) and end==previous)


def lesson(data,cutoff):
    def position(pid,symbol,observations):
        start = next(d["time_msc"] for d in data["deals"] if d["position_id"]==pid and d["entry"]==0)
        return observed_levels(data,pid,[(start+ms,pid,symbol,sl,tp) for ms,sl,tp in observations],cutoff)
    return {
        "103":position("103","LAB-BUY",[
            (200,"99.50","100.60"),(1900,"99.50","100.60"),(3250,"99.80","100.60"),
            (7500,None,None)]),
        "302":position("302","OPEN-BUY",[
            (100,"99.50","100.60"),(2000,"99.50","100.60"),(3500,"99.70","100.60"),
            (5000,"99.70","0"),(7000,"99.70","0"),(8500,"99.70","0"),(10000,"99.70","0")])}
