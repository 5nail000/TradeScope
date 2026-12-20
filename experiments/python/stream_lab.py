"""WIRE-03. Local operator view for registered tick streams. No client read endpoint."""
import json

from archive_lab import Scope
from protocol_lab import require, symbol_id


def merges(intervals):
    spans=[]
    for a,b in sorted(intervals):
        if a>=b:
            continue
        if spans and a<=spans[-1][1]:
            spans[-1]=(spans[-1][0],max(spans[-1][1],b))
        else:
            spans.append((a,b))
    return spans


def numeric(value):
    return int(value) if value is not None else None


def coverage(db,who,symbol,left,right,archive,now_ms,heartbeat_limit):
    """UTC formation/first arrival determine liveness. Only broker_ms delimit tick holes."""
    symbol_id(symbol)
    require(0<=left<right and now_ms>=0 and heartbeat_limit>=0,"bad range")
    scope=Scope(who.account,who.agent,"ticks",symbol,"broker_ms")
    sessions=db.execute("""SELECT t.session,t.symbols FROM tracking t JOIN sessions s
                 USING(account,agent,session) WHERE t.account=? AND t.agent=? AND s.assignment=?
                 ORDER BY ordinal""",(who.account,who.agent,who.assignment)).fetchall()
    require(sessions and symbol in json.loads(sessions[-1][1]),"unregistered symbol")
    boundaries=[]
    signals=[]
    late=0
    previous=None
    for session,roster in sessions:
        if symbol not in json.loads(roster):
            continue
        signals=[]
        ranges=[]
        rows=db.execute("""SELECT o.body,a.received_ms,a.current_session FROM observations o
               JOIN arrivals a USING(account,agent,session,id)
               WHERE o.account=? AND o.agent=? AND o.session=? ORDER BY length(o.seq),o.seq""",
               (who.account,who.agent,session))
        for raw,received,current in rows:
            item=json.loads(raw)
            p=item["payload"]
            if p["symbol"]!=symbol:
                continue
            if item["kind"]=="symbol_gap":
                boundaries.append((numeric(p["from_ms"]),numeric(p["until_ms"]),p["reason"],session))
                continue
            if not current:
                late+=1
                continue
            signals.append(dict(session=session,formed_ms=int(p["formed_ms"]),received_ms=received,
                                latest_tick_ms=numeric(p["latest_tick_ms"])))
            if p["since_ms"] is not None:
                ranges.append((int(p["since_ms"]),int(p["until_ms"])))
        segments=merges(ranges)
        if previous is not None:
            prior,edge=previous
            resume=segments[0][0] if segments else None
            if edge is None or resume is None or edge<resume:
                boundaries.append((edge,resume,"restart",prior))
        for (_,a),(b,_) in zip(segments,segments[1:]):
            boundaries.append((a,b,"discontinuity",session))
        previous=(session,segments[-1][1] if segments else None)

    if not segments and not boundaries:
        boundaries.append((None,None,"no_boundary",sessions[-1][0]))
    last=signals[-1] if signals else None
    status="missing"
    if last:
        created,arrived=last["formed_ms"],last["received_ms"]
        status=("clock_conflict" if not created<=arrived<=now_ms else
                "stale" if now_ms-created>heartbeat_limit else "fresh")
    # Retain original evidence. Never convert an unknown endpoint to a stored zero.
    holes=merges((left if a is None else max(left,a),right if b is None else min(right,b))
                 for a,b,_,_ in boundaries)
    unresolved=[gap for a,b in holes for gap in archive.missing(scope,a,b)]
    return dict(session=sessions[-1][0],signal=last,heartbeat=status,late=late,
                boundaries=boundaries,holes=holes,unresolved=unresolved,
                history="unknown" if unresolved else "archive_reconciled" if holes else "no_known_gap")
