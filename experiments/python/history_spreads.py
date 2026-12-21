"""HISTORY-11. Alternate synthetic quote streams for one fixed latency plan."""
from decimal import Decimal as D
from statistics import median

from execution_costs import METHOD, Quote
from history_quotes import MAX_AGE_MS, Stream, attach
from history_shift import project_study, sample

POINT = D("0.00001")  # Defined by this synthetic EURUSD fixture only.
SOURCE = "LAB-1"


def paired(window, reports, *, point, source, symbol):
    """One pair per eligible order. Never change the latency detector's input or output."""
    if not point.is_finite() or point <= 0 or not source or not symbol:
        raise ValueError("Missing quote specification")
    tickets = window["tickets"]
    if len(set(tickets)) != len(tickets) or len(tickets) != window["n"]:
        raise ValueError("Inconsistent latency sample")
    def number(x):
        return None if x is None else format(x, "f")

    rows, pairs = {}, []
    for ticket in tickets:
        report = reports.get(ticket)
        if not report:
            rows[ticket] = dict(setup=None, first=None, reasons=["missing", "missing"])
            continue
        if (report["source"], report["symbol"], report["method"]) != (source, symbol, METHOD):
            raise ValueError("Incompatible quote stream")
        # HISTORY-10 emits setup, then active fills in chronological order.
        start, first = report["events"][:2]
        values = [D(q["spread"])/point if q["state"] == "ok" else None for q in (start, first)]
        rows[ticket] = dict(setup=number(values[0]), first=number(values[1]),
                            reasons=[q["state"] for q in (start, first)])
        if None not in values:
            pairs.append(values)

    return dict(rows=rows, n=len(pairs), total=len(tickets),
                setup=number(median(a for a, _ in pairs)) if pairs else None,
                first=number(median(b for _, b in pairs)) if pairs else None,
                change=number(median(b-a for a, b in pairs)) if pairs else None,
                wider=sum(b > a for a, b in pairs) if pairs else None)


def stream_for(data, windows, scenario):
    """All variants keep the same fills, source, point size and symbol."""
    if scenario not in ("stable", "wide", "gaps", "price"):
        raise ValueError("Unknown spread scenario")
    starts = {o["ticket"]: o["time_setup_msc"] for o in data["order_rows"]}
    first = {}
    for d in data["deals"]:
        if d["type"] in (0, 1):
            first[d["order"]] = min(first.get(d["order"], d["time_msc"]), d["time_msc"])
    ticks, gaps = [], []

    def tick(at, width, distance=0):
        ask = D("1.10000") - distance*POINT
        ticks.append(Quote(ask-width*POINT, ask, at, SOURCE))

    for window in windows:
        for index, ticket in enumerate(window["orders"]):
            setup, fill = starts[ticket], first[ticket]
            if scenario == "gaps" and window["index"] == 1:
                gaps.append((setup-3, fill+1))
                continue
            if scenario == "price" and window["index"]:
                # Identical BUY fill and spread, alternate Ask paths to that fill.
                tick(setup-2, 10, 10)
                tick(fill-2, 10, 2 if window["index"] == 1 else 8)
                continue
            partial = scenario == "gaps" and window["index"] == 2
            tick(setup-(11 if partial and index == 0 else 2), 10)
            tick(fill-2, 30 if scenario != "stable" and window["index"] else 10)
            if partial and index == 1:
                gaps.append((fill-1, fill))
    return Stream("EURUSD", SOURCE, ticks, gaps)


def lesson(scenarios=("stable", "wide", "gaps")):
    data, plans = sample(("shift",))
    model = project_study(data, plans)
    study = model["studies"]["shift"]
    windows = study["windows"]
    cases = {}
    for name in scenarios:
        stream = stream_for(data, windows, name)
        projection = attach(data, {stream.symbol: stream})
        if projection["timing"] != model["timing"] or projection["rows"] != model["rows"]:
            raise ValueError("Changed trade history")
        quotes = {ticket: projection["quotes"][ticket] for w in windows for ticket in w["orders"]}
        results = [paired(w, quotes, point=POINT, source=SOURCE, symbol=study["target"]["symbol"])
                   for w in windows]
        cases[name] = dict(windows=results, quotes=quotes)
    model.update(spreadCases=cases, point=str(POINT), maxAgeMs=MAX_AGE_MS)
    return model
