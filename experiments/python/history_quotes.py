"""HISTORY-10. Match a synthetic, single-account v2 snapshot to independent quote streams."""
from bisect import bisect_right
from collections import defaultdict
from decimal import Decimal as D

from execution_costs import Fill, Quote, breakdown, quote_at
from order_timing import PROFILE, lots
from tickmill_dashboard import project, stamp

MAX_AGE_MS = 10  # TCA-01 fixture only, not a live freshness limit.


class Stream:
    """One symbol, one source and one clock. Gaps are half-open intervals."""
    def __init__(self, symbol, source, quotes, gaps=()):
        quotes = tuple(quotes)
        if not symbol or not source or any(q.source != source for q in quotes):
            raise ValueError("Mixed or unknown feed")
        self.symbol, self.source = symbol, source
        self.quotes = sorted(quotes, key=lambda q: q.at)
        self.times = [q.at for q in self.quotes]
        self.gaps = tuple(gaps)
        if any(start >= end for start, end in self.gaps):
            raise ValueError("Invalid coverage gap")

    def before(self, at, side, *, same_time_before=False):
        """Keep diagnostic timing but never pass an unusable price to TCA."""
        n = bisect_right(self.times, at)
        q = self.quotes[n-1] if n else None
        age = at-q.at if q else None
        if any(start <= at and (not q or end > q.at) for start, end in self.gaps):
            state = "gap"
        elif not q:
            state = "future" if self.times else "missing"
        elif (q.at == at and not same_time_before) or (n > 1 and self.times[n-2] == q.at):
            state = "ambiguous"
        elif any(v is None or not v.is_finite() for v in (q.bid, q.ask)):
            state = "invalid"
        else:
            _, state = quote_at(q, at, side, MAX_AGE_MS)
        valid = q if state == "ok" else None
        return valid, dict(event=stamp(at), quote_time=stamp(q.at) if q else None,
                           state=state, age_ms=age, bid=str(q.bid) if valid else None,
                           ask=str(q.ask) if valid else None,
                           spread=str(q.ask-q.bid) if valid else None)


def measure(order, deals, stream):
    """Caller supplies reconciled active deals, including any fills outside the report dates."""
    side = {0: "BUY", 1: "SELL"}[order["type"]]
    if stream.symbol != order["symbol"] or any(
            (d["order"], d["symbol"], d["type"], d["position_id"]) !=
            (order["ticket"], stream.symbol, order["type"], order["position_id"]) for d in deals):
        raise ValueError("Mismatched execution context")
    start = order["time_setup_msc"]
    initial, setup = stream.before(start, side)
    fills, events = [], {}
    for d in deals:
        at = d["time_msc"]
        quote, event = stream.before(at, side)
        event.update(ticket=d["ticket"], volume=str(d["volume"]), price=str(d["price"]))
        events[d["ticket"]] = event
        fills.append(Fill(d["ticket"], lots(d["volume"]), D(str(d["price"])), at, quote))
    result = breakdown(side, None, start, initial, fills, max_age_ms=MAX_AGE_MS,
                       expected_lots=lots(order["volume_initial"])-lots(order["volume_current"]))
    rows = [setup]
    for part in result["fills"]:
        row = events[part["ticket"]]
        row["adverse"] = str(part["adverse"]) if part["adverse"] is not None else None
        rows.append(row)
    summary = {k: str(result[k]) if result[k] is not None else None
               for k in ("vwap", "movement", "residual", "adverse")}
    return dict(method=result["method"], side=side, symbol=stream.symbol, source=stream.source,
                pid=order["position_id"], events=rows, **summary)


def attach(data, streams):
    """Attach the lesson only to a validated synthetic v2 projection."""
    if data.get("synthetic") is not True or data.get("profile") != PROFILE:
        raise ValueError("Expected synthetic v2")
    model = project(data)
    grouped = defaultdict(dict)
    for d in data["deals"]:
        if d["type"] in (0, 1):
            grouped[d["order"]][d["ticket"]] = d
    reports = {}
    for order in data["order_rows"]:
        ticket = order["ticket"]
        if (ticket in reports or model["timing"][ticket]["quality"] != "observed"
                or ticket not in grouped):
            continue
        stream = streams.get(order["symbol"])
        if stream is None:
            continue
        reports[ticket] = measure(order, grouped[ticket].values(), stream)
    model.update(synthetic=True, previewOrders=True, quotes=reports, maxAgeMs=MAX_AGE_MS)
    return model


def sample():
    """Synthetic price units, contract size 100. No terminal or private files."""
    start = 1704099600000
    data = dict(synthetic=True, profile=PROFILE, server="Tickmill-Demo", currency="USD",
                build=0, captured="2024-01-02T00:00:00+00:00", balance="108.60", equity="108.60",
                credit=0, order_rows=[], deals=[], positions=[])

    def add(ticket, pid, symbol, entry, offset, parts):
        setup = start + offset
        order = dict(ticket=ticket, position_id=pid, position_by_id="0", magic="101", reason=3,
                     type=entry, state=4, time_setup_msc=setup, time_done_msc=setup+parts[-1][1]+1,
                     symbol=symbol, volume_initial="1.0", volume_current=0)
        data["order_rows"].append(order)
        for deal, delay, volume, price, pnl in parts:
            data["deals"].append(dict(ticket=deal, order=ticket, position_id=pid, symbol=symbol,
                                      time_msc=setup+delay, type=entry, entry=entry, magic="101",
                                      reason=3, price=price, volume=volume, profit=pnl,
                                      commission=0, swap=0, fee=0))

    add("10", "17", "LAB-A", 0, 0, [("11", 20, "1.0", "100.03", 0)])
    add("21", "17", "LAB-A", 1, 60000, [("22", 20, "0.4", "100.17", "5.60"),
                                        ("23", 1020, "0.6", "100.08", "3.00")])
    add("30", "37", "LAB-B", 0, 120000, [("32", 20, "1.0", "100.00", 0)])
    add("31", "37", "LAB-B", 1, 180000, [("33", 20, "0.4", "100.00", 0),
                                         ("34", 80, "0.6", "100.00", 0)])
    add("40", "47", "LAB-C", 0, 240000, [("41", 20, "1.0", "100.00", 0)])
    data["positions"].append(dict(identifier="47", symbol="LAB-C", type=0, volume=1,
                                  price_open=100, price_current=100, profit=0, swap=0))
    data["orders"] = len(data["order_rows"])
    data["deals"].append(dict(data["deals"][0], ticket="9", type=2, profit=100, time_msc=start-1000))

    def tick(offset, bid, ask):
        return Quote(D(bid), D(ask), start+offset, "LAB-1")

    streams = {
        "LAB-A": Stream("LAB-A", "LAB-1", [
            tick(-10, "99.98", "100.00"), tick(19, "100.02", "100.04"),
            tick(59998, "100.20", "100.22"), tick(60019, "100.18", "100.21"),
            tick(61016, "100.10", "100.15"), tick(61021, "100.40", "100.41")]),
        "LAB-B": Stream("LAB-B", "LAB-1", [
            tick(120009, "99.98", "100.00"), tick(180000, "99.98", "100.00"),
            tick(180018, "100.00", "100.00"), tick(180076, "100.00", "100.02")],
            gaps=[(start+180077, start+180079)]),
        "LAB-C": Stream("LAB-C", "LAB-1", [])
    }
    return data, streams


def lesson():
    return dict(attach(*sample()), previewQuote="21")
