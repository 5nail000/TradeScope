"""HISTORY-15. Full-lifetime price excursions on synthetic v2 history only."""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal as D, InvalidOperation

from order_timing import PROFILE, SIDE
from tick_excursions import Position, evaluate
from tick_windows import TickWindow
from tickmill_dashboard import project, stamp


@dataclass(frozen=True)
class Feed:
    symbol: str
    source: str
    window: TickWindow
    point: D | None
    checked: bool = False


def positive(value):
    try:
        number = D(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number > 0 else None


def measure(opening, closed, feed, *, as_of=False):
    symbol, side = opening["symbol"], SIDE[opening["type"]]
    entry = positive(opening["price"])
    point = positive(feed.point) if feed else None
    report = dict(method="excursion-v2", side=side, entry=str(entry) if entry else None,
                  source=feed.source if feed else None,
                  point=str(point) if point else None, price=None, points=None,
                  observed_price=None, observed_points=None, ticks=[], issues=[])
    if feed and (feed.symbol != symbol or not feed.source):
        raise ValueError("Mismatched or unknown tick source")
    if not entry:
        return dict(report, quality="missing", reason="unknown_entry")
    # A snapshot covers the whole cutoff millisecond. An actual exit requires tie evidence.
    position = Position(opening["position_id"], symbol, side, entry, point,
                        opening["time_msc"], closed+1 if as_of else closed,
                        close_after=0 if as_of else None)
    result = evaluate(position, symbol, feed.window if feed else None,
                      checked=feed.checked if feed else False, include_ticks=True)
    report.update(quality=result["quality"], reason=result["reason"])
    for key in ("price", "points", "observed_price", "observed_points"):
        if result[key]:
            report[key] = {name: dict(value=format(hit["value"], "f"), index=hit["index"])
                           for name, hit in result[key].items()}
    for key in ("partial_ms", "ambiguous_ms", "disputed_ms"):
        report["issues"].extend(stamp(ms) for ms in result[key])
    invalid = {i for i, _, _, cause in result["gaps"] if cause == "no_quote"}
    for i, (mark, ordinal) in enumerate(result["ticks"]):
        report["ticks"].append(dict(time=stamp(mark.ms), ms=mark.ms, ordinal=ordinal,
                                    bid=str(mark.bid) if mark.bid.is_finite() else None,
                                    ask=str(mark.ask) if mark.ask.is_finite() else None,
                                    valid=i not in invalid, flags=mark.flags))
    return report


def attach(data, feeds):
    if data.get("synthetic") is not True or data.get("profile") != PROFILE:
        raise ValueError("Expected synthetic v2")
    model = project(data)
    live = {row[0] for row in model["positions"]}
    deals = {d["ticket"]: d for d in data["deals"]}
    paths = defaultdict(list)
    for row in model["rows"]:  # validated, deduplicated and ordered, before UI date filters
        if row[3] not in live:
            paths[row[3]].append(deals[row[1]])
    reports = {}
    for pid, path in paths.items():
        opening = next(d for d in path if d["entry"] == 0)
        reports[pid] = measure(opening, path[-1]["time_msc"], feeds.get(opening["symbol"]))
    return dict(model, synthetic=True, excursions=reports)


def sample(*, distribution=False, money=False):
    """TEST-MAE-001 and independent synthetic controls, 100 USD per price unit per lot."""
    start = 1704103200000  # 2024-01-01 10:00:00.000 on the source clock
    data = dict(synthetic=True, profile=PROFILE, server="Tickmill-Demo", currency="USD",
                build=0, captured="2024-01-02T12:00:00+00:00", credit=0,
                order_rows=[], deals=[], positions=[])
    feeds = {}

    def add(pid, symbol, side, at, exits, ticks, *, partial=None, point=D("0.01"),
            entry="100.00", commission=0, final_reason=3):
        for i, (delay, volume, price) in enumerate([(0, "1", entry), *exits]):
            ticket = int(pid)*10+i
            when = at+delay
            kind = 1-side if i else side
            pnl = (D(price)-D(entry))*D(volume)*100*(1-2*side)
            reason = final_reason if i == len(exits) else 3
            common = dict(position_id=pid, magic="101", reason=reason, type=kind, symbol=symbol)
            data["order_rows"].append(dict(common, ticket=str(ticket), position_by_id="0",
                                           time_setup_msc=when-20, time_done_msc=when+1,
                                           state=4, volume_initial=volume, volume_current=0))
            data["deals"].append(dict(common, ticket=str(ticket+10000), order=str(ticket),
                                      time_msc=when, entry=int(i > 0), price=price, volume=volume,
                                      profit=str(pnl), commission=0 if i else commission, swap=0, fee=0))
        if ticks is None:
            return  # share the existing series for this symbol
        window = TickWindow(at)
        window.push(at, when, [(at+ms, bid, ask, "0", "6", "0", "0") for ms, bid, ask in ticks],
                    partial_ms=None if partial is None else at+partial)
        feeds[symbol] = Feed(symbol, "LAB-1", window, point, checked=True)

    sell = [(1, "100.00", "100.02"), (5000, "96.98", "97.00"),
            (7250, "99.90", "100.10"), (7250, "99.90", "100.50"), (10000, "98.78", "98.80")]
    exits = [(10001, "1", "98.80")]
    add("101", "LAB-SELL", 1, start, exits, sell)
    add("102", "LAB-GAP", 1, start, exits, sell[:3]+sell[4:], partial=7250)
    add("103", "LAB-BUY", 0, start+50395000, [(3000, "0.4", "100.10"), (9000, "0.6", "100.20")],
        [(100, "99.75", "99.77"), (2999, "100.10", "100.12"),
         (6000, "100.40", "100.42"), (8999, "100.20", "100.22")], final_reason=5)
    add("104", "LAB-EMPTY", 0, start, [(8000, "1", "99.80")], [])
    add("105", "LAB-PRICE", 0, start, [(7000, "1", "100.00")],
        [(10, "100.00", "100.02"), (6000, "100.15", "100.17")], point=None)
    add("106", "LAB-SELL", 0, start+6000, [(3000, "1", "99.90")], None,
        entry="99.89", commission=-2)
    if distribution:
        feeds["LAB-RANGE"] = range_feed(start+60000, add)
    if money:
        # A known zero posting does not supply the missing historical EUR/USD rate.
        add("107", "LAB-FX", 0, start, [(8000, "1", "100.00")],
            [(100, "99.80", "99.82"), (7000, "100.40", "100.42")])
    data["deals"].append(dict(data["deals"][0], ticket="9", type=2, profit=100, time_msc=start-1000))
    total = sum(D(d["profit"])+D(d["commission"]) for d in data["deals"])
    data.update(orders=len(data["order_rows"]), balance=str(total), equity=str(total))
    return data, feeds


def lesson():
    return dict(attach(*sample()), previewExcursions=True)


def range_feed(start, add):
    """HISTORY-16. One shared synthetic series, alternating BUY and SELL."""
    symbol, point = "LAB-RANGE", D("0.01")
    window = TickWindow(start)
    # Adverse, favorable and realized gross moves in points. Last group is incomplete.
    cases = [(0, 40, 20), (9, 20, 5), (10, 25, 10), (24, 60, -5),
             (25, 50, 0), (49, 15, 5), (50, 100, 15), (75, 200, 20),
             (99, 10, 2), (100, 80, 10), (199, 0, -25), (240, 300, 12),
             (None, None, 2), (15, 55, 5)]
    ticks = []
    for i, (mae, mfe, gross) in enumerate(cases):
        side, at = i % 2, start+i*10000
        step = point*(1-2*side)
        add(str(201+i), symbol, side, at, [(9000, "1", str(100+gross*step))], None,
            commission=-3 if i == 8 else 0, final_reason={3:4, 7:5, 10:4, 11:5}.get(i,3))
        if mae is None:
            continue
        for delay, move in [(100, -mae), (5000, mfe), (8999, gross)]:
            bid = 100+move*step-side*2*point
            ticks.append((at+delay, str(bid), str(bid+2*point), "0", "6", "0", "0"))
    window.push(start, at+9000, ticks, partial_ms=at+100)
    return Feed(symbol, "LAB-1", window, point, checked=True)


def distribution_lesson():
    return dict(attach(*sample(distribution=True)), previewExcursions=True, previewSymbol="LAB-RANGE")
