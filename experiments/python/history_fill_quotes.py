"""Independent price references per synthetic execution, never deducted from net P/L."""
from datetime import datetime, timezone
from decimal import Decimal as D

from execution_costs import METHOD, Quote
from history_quotes import MAX_AGE_MS, Stream
from position_replay import deviation

EPOCH = datetime(1970,1,1,tzinfo=timezone.utc)


def millis(ts):
    delta = datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)-EPOCH
    return (delta.days*86400+delta.seconds)*1000+delta.microseconds//1000


def reference(row, stream, point, *, gap=False):
    ts, _, _, _, _, symbol, kind = row[:7]
    if symbol!=stream.symbol or kind not in (0,1):
        raise ValueError("Wrong execution side or symbol")
    side = "SELL" if kind else "BUY"
    at = millis(ts)
    quote, event = stream.before(at,side)
    if gap:
        quote = None
        event.update(state="gap",bid=None,ask=None,spread=None)
    out = dict(event,source=stream.source,basis="Bid" if kind else "Ask",
               adverse=None,points=None,spreadPoints=None)
    if quote:
        delta = deviation(side,D(row[11]),quote.bid if kind else quote.ask)
        out["adverse"] = str(delta)
        if point is not None and D(point).is_finite() and D(point)>0:
            out.update(points=str(delta/D(point)),spreadPoints=str(D(event["spread"])/D(point)))
    return out


def lesson(model):
    if model.get("synthetic") is not True:
        raise ValueError("Expected synthetic history")
    # Explicit pre-entry snapshots, separate from the post-entry excursion paths.
    initial = {
        "LAB-BUY":("2024-01-01 23:59:54.990","99.97","99.99"),
        "OPEN-SELL":("2024-01-02 11:59:49.995","99.98","100.00"),
        "OPEN-BUY":("2024-01-02 11:59:49.995","99.95","99.97"),
        "OPEN-PRICE":("2024-01-02 11:59:49.995","99.97","99.99")}
    sources = {symbol:Stream(symbol,"LAB-ENTRY",[Quote(D(bid),D(ask),millis(ts),"LAB-ENTRY")])
               for symbol,(ts,bid,ask) in initial.items()}
    paths = {**model["excursions"],**model["openExcursions"]}
    symbols = {row[3]:row[5] for row in model["rows"] if row[7]==0}
    items = {}
    for row in model["rows"]:
        _,ticket,_,pid,_,symbol,_,entry = row[:8]
        if ticket in items or symbols.get(pid)!=symbol or entry not in (0,1):
            raise ValueError("Ambiguous execution")
        path = paths[pid]
        if entry==0:
            stream = sources.get(symbol) or Stream(symbol,"LAB-ENTRY",[])
            items[ticket] = reference(row,stream,path["point"])
            continue
        ticks = path["ticks"]
        def value(t,key):
            return D(t[key]) if t["valid"] and t[key] is not None else None
        source = path["source"]
        feed = Stream(symbol,source,[Quote(value(t,"bid"),value(t,"ask"),t["ms"],source) for t in ticks])
        result = reference(row,feed,path["point"],gap=path["quality"]=="partial")
        if result["state"]=="ok":
            result["tickIndex"] = next(i for i,t in enumerate(ticks) if t["time"]==result["quote_time"])
        items[ticket] = result
    return dict(items=items,method=METHOD,maxAge=MAX_AGE_MS)
