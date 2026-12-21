"""HISTORY-20. Synthetic v2 inventory at an explicit, inclusive source-clock cutoff."""
from datetime import datetime, timezone
from decimal import Decimal as D

from historical_money import Spec, mark
from history_sources import monitoring
from history_fill_quotes import lesson as fill_quotes
from history_levels import lesson as observed_levels
from history_drawdown import daily_path, lesson as drawdown_lesson
from history_excursions import Feed, attach as closed_history, measure, positive, sample
from history_money import attach_paths, display_cents, instant, open_path
from tick_windows import TickWindow
from tickmill_dashboard import cents, stamp


# Complete inventory just before 2024-01-02 LAB-UTC, in lots and signed USD.
PRIOR_POSITIONS = {"103":("0.6","6.00","0")}


def reconcile(position, report, cutoff, specs, rates):
    """Revalue only the residual lots. Keep the snapshot and the tick calculation independent."""
    _, _, symbol, _, lots, entry, current, profit, swap = position
    result = dict(snapshot=profit+swap, swap=swap, current=current, lots=lots, calculated=None,
                  difference=None, priceMatch=None, spec=None, rate=None)
    if not report["price"] or not report["lastTick"]:
        return dict(result, state="unverified_ticks")
    tick = report["lastTick"]
    try:
        value = mark(instant(cutoff), symbol, report["side"], D(entry), D(tick["bid"]),
                     D(tick["ask"]), D(lots), specs, rates)
    except (ValueError, ArithmeticError):
        return dict(result, state="invalid_inputs")
    result.update(priceMatch=positive(current) == value["price"], spec=value["spec"], rate=value["rate"])
    if value["gross_usd"] is None:
        return dict(result, state=value["state"])
    calculated = display_cents(value["gross_usd"])+swap
    difference = calculated-result["snapshot"]
    state = "match" if result["priceMatch"] and difference == 0 else "difference"
    return dict(result, calculated=calculated, difference=difference, state=state)


def open_excursion(opening, cutoff, feed):
    """Use the whole cutoff millisecond, independently of any later exit or price."""
    r = measure(opening, cutoff, feed, as_of=True)
    last = next((tick for tick in reversed(r["ticks"]) if tick["valid"]), None)
    r.update(preliminary=True, cutoff=stamp(cutoff), spanMs=cutoff-opening["time_msc"],
             lastTick=last, ageMs=cutoff-last["ms"] if last else None)
    return r


def attach(data, feeds, cutoff, *, specs=(), rates=(), flat_starts=()):
    """Only this fixture explicitly aligns source time with the UTC snapshot."""
    model = closed_history(data, feeds)
    if type(cutoff) is not int or data.get("sourceClock") != "LAB-UTC":
        raise ValueError("Expected an aligned synthetic cutoff")
    if (datetime.fromisoformat(data["captured"]) !=
            datetime.fromisoformat(stamp(cutoff)).replace(tzinfo=timezone.utc)
            or any(d["time_msc"] > cutoff for d in data["deals"])):
        raise ValueError("Snapshot and cutoff disagree")
    openings = {d["position_id"]:d for d in data["deals"]
                if d["type"] in (0,1) and not d["entry"]}
    times = {d["ticket"]:d["time_msc"] for d in data["deals"]}
    paths = {p[0]:[] for p in model["positions"]}
    for row in model["rows"]:
        if row[3] in paths:
            paths[row[3]].append((times[row[1]], row))
    reports = {}
    for position in model["positions"]:
        pid, _, symbol, _, _, entry, *_ = position
        opening = openings[pid]
        if positive(entry) != positive(opening["price"]):
            raise ValueError("Snapshot and opening prices disagree")
        r = open_excursion(opening, cutoff, feeds.get(symbol))
        check = reconcile(position, r, cutoff, specs, rates)
        r["reconciliation"] = check
        money = open_path(paths[pid], r, specs, rates, cutoff, lots=check["lots"],
                          snapshot=check["snapshot"], swap=check["swap"], opening_flat=pid in flat_starts,
                          daily_swaps=data.get("dailySwaps",{}).get(pid))
        if not money["reason"] and money["difference"] != check["difference"]:
            raise ValueError("Path and cutoff valuation disagree")
        r["moneyPath"] = money
        reports[pid] = r
    return dict(model, openExcursions=reports, cutoff=stamp(cutoff))


def inputs(*, corrected=False):
    data, feeds = sample()
    cutoff = 1704196800000  # 2024-01-02 12:00:00.000, LAB-UTC
    data["sourceClock"] = "LAB-UTC"
    start = cutoff-10000

    def add(pid, symbol, side, current, ticks, *, partial=False, gap=None, point=D("0.01")):
        remaining = D("0.6") if partial else D(1)
        for i in range(2 if partial else 1):
            order, when = str(int(pid)*10+i), start+i*3000
            common = dict(position_id=pid, magic="101", reason=3, type=1-side if i else side, symbol=symbol)
            volume = "0.4" if i else "1"
            commission = "-1.25" if corrected else -1
            data["order_rows"].append(dict(common, ticket=order, position_by_id="0", state=4,
                                           time_setup_msc=when-20, time_done_msc=when+1,
                                           volume_initial=volume, volume_current=0))
            data["deals"].append(dict(common, ticket=str(int(order)+10000), order=order,
                                      time_msc=when, entry=i, volume=volume, price="100.10" if i else "100.00",
                                      profit=4 if i else 0, commission=commission if partial and not i else 0,
                                      swap=0, fee=0))
        floating = (D(current)-100)*remaining*100*(1-2*side)
        data["positions"].append(dict(identifier=pid, symbol=symbol, type=side, volume=str(remaining),
                                      price_open="100.00", price_current=current, profit=str(floating),
                                      swap="-0.50" if partial else "0"))
        window = TickWindow(start)
        window.push(start, cutoff+1, [(start+t,b,a,"0","6","0","0") for t,b,a in ticks],
                    partial_ms=None if gap is None else start+gap)
        feeds[symbol] = Feed(symbol, "LAB-1", window, point, checked=True)

    add("301","OPEN-SELL",1,"100.30",[
        (1,"100.00","100.02"), (5000,"96.98","97.00"), (7250,"99.90","100.10"),
        (7250,"99.90","100.50"), (10000,"100.00","100.20"), (10000,"100.00","100.30"),
        (10001,"104.80","105.00")])
    add("302","OPEN-BUY",0,"99.90",[
        (100,"99.75","99.77"), (2999,"100.10","100.12"), (6000,"100.40","100.42"),
        (9750,"99.90","99.92")], partial=True)
    add("303","OPEN-GAP",1,"99.70",[(500,"99.95","100.15"), (9990,"99.68","99.70")],gap=500)
    add("304","OPEN-EMPTY",0,"100.05",[(10001,"110.00","110.02")])
    add("305","OPEN-PRICE",0,"100.00",[(1000,"100.15","100.17"), (8000,"100.01","100.03")],point=None)
    # Independent noon observations. A change to the ledger must not repair these automatically.
    balance, equity = ("337.75", "336.25") if corrected else ("338.00", "336.50")
    data.update(orders=len(data["order_rows"]), balance=balance, equity=equity)
    return data, feeds, cutoff


def contracts(data, *, closed_symbols=()):
    return [Spec(datetime(2024,1,1,tzinfo=timezone.utc),datetime(2024,1,3,tzinfo=timezone.utc),
                 "LAB-2024", symbol, D(100), "USD", D("0.01"), D("0.1"))
            for symbol in sorted({p["symbol"] for p in data["positions"]}.union(closed_symbols))]


def prior_snapshot(model, day, observations):
    """Validate a complete synthetic end-of-day inventory against postings before midnight."""
    boundary = datetime.fromisoformat(day).date()
    if not model.get("synthetic") or boundary.isoformat() != day or day >= model["captured"][:10]:
        raise ValueError("Invalid snapshot day")
    remaining = {}
    for row in model["rows"]:
        if row[0][:10] <= day:
            pid = row[3]
            remaining[pid] = remaining.get(pid,D(0)) + D(row[10]) * (-1 if row[7] else 1)
    if set(observations) != {pid for pid,lots in remaining.items() if lots}:
        raise ValueError("Incomplete end-of-day inventory")
    result = {}
    for pid,(lots,profit,swap) in observations.items():
        if D(lots) != remaining[pid]:
            raise ValueError("Unexpected end-of-day volume")
        result[pid] = cents(profit)+cents(swap)
    return result


def lesson(*, corrected=False):
    data, feeds, cutoff = inputs(corrected=corrected)
    # Only these synthetic entries attest a zero initial mark before costs.
    model = attach(data, feeds, cutoff, specs=contracts(data), flat_starts={"301","302","303","304","305"})
    # LAB closed contracts have the same linear USD terms as the standalone money lesson.
    symbols = {row[5] for row in model["rows"] if row[3] in model["excursions"]}
    attach_paths(model, data, contracts(data, closed_symbols=symbols), flat_starts=set(model["excursions"]))
    # Independent synthetic snapshot. #103 still holds 0.6 lots after the first exit.
    day = "2024-01-01"
    prior = prior_snapshot(model, day, PRIOR_POSITIONS)
    # Independent account observations in USD cents. Never derive them from the ledger under test.
    model.update(previewOpen=True, floatingSnapshots={day:prior}, drawdownLab=drawdown_lesson(),
                 accountSnapshots={day:dict(balance=32300, equity=32900)})
    # Independent synthetic account observations in cents. Missing position ticks do not
    # authorize reconstruction of account equity or its attribution to a strategy.
    samples = [(0,32300,32900), (1000,32300,34700), (3999,32300,33500), (4000,33500,33500),
               (43189000,33500,33500)]
    if corrected:
        samples.extend([(43191000,33375,30675), (43195000,33775,64325),
                        (43197250,33775,31125), (43200000,33775,33625)])
    else:
        samples.extend([(43191000,33400,30700), (43195000,33800,64350),
                        (43197250,33800,31150), (43200000,33800,33650)])
    # Known installation membership is an explicit fixture, never inferred from Magic alone.
    model["assignment"] = dict(account="LAB",product="Orion",instance="LAB-ORION-01",magic="101",
                               positions=["101","102","103","104","105","106","301","302","303","304","305"],
                               symbols=["LAB-SELL","LAB-GAP","LAB-BUY","LAB-EMPTY","LAB-PRICE",
                                        "OPEN-SELL","OPEN-BUY","OPEN-GAP","OPEN-EMPTY","OPEN-PRICE"])
    model["positionLevels"] = observed_levels(data,cutoff)
    model["fillQuotes"] = fill_quotes(model)
    model["monitoring"] = monitoring(model["cutoff"])
    model["dayDrawdown"] = daily_path(model,samples,max_age_ms=5000)
    return model
