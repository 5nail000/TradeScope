"""HISTORY-17. Money paths on synthetic single-entry v2 positions, clock aligned to UTC."""
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, ROUND_HALF_UP

from historical_money import Spec, mark, usd
from history_excursions import attach as excursions, sample
from position_path import Mark, evaluate
from tickmill_dashboard import stamp
from tick_windows import TickWindow


def instant(ms):
    # Explicit fixture clock only. The actual broker offset cannot be inferred here.
    return datetime.fromtimestamp(ms//1000, timezone.utc)+timedelta(milliseconds=ms%1000)


def display_cents(value):
    return int(usd(value)*100) if value is not None else None


def display_percent(fraction):
    if fraction is None:
        return None
    return str((fraction*100).quantize(D("0.1"), rounding=ROUND_HALF_UP))


def path_summary(stats):
    """Keep durations and event references exact, even when two marks have the same time."""
    if stats["quality"] != "complete":
        return None
    if sum(stats[field] for field in ("loss_ms","profit_ms","flat_ms")) != stats["duration_ms"]:
        raise ValueError("Timeline durations do not reconcile")
    return dict(timeMethod="underwater-step-v1", captureMethod="capture-net-v1",
                duration=stats["duration_ms"], loss=stats["loss_ms"], profit=stats["profit_ms"],
                flat=stats["flat_ms"], belowPeak=stats["below_peak_ms"],
                lossPct=display_percent(stats["loss_fraction"]), longest=stats["longest_loss_ms"],
                longestStart=stats["longest_start_index"], longestEnd=stats["longest_end_index"],
                recovery=stats["first_recovery_ms"], recovered=stats["recovered"],
                recoveryIndex=stats["first_recovery_index"], lowIndex=stats["low_index"],
                peakIndex=stats["peak_index"], peakToClose=stats["peak_to_close_ms"],
                lowToClose=stats["low_to_close_ms"], capturePct=display_percent(stats["capture"]),
                giveback=display_cents(stats["giveback_usd"]))


def swap_schedule(start, end, path, outstanding, daily):
    """Signed cents by reporting date, exclusively on the explicitly aligned LAB-UTC clock."""
    days = (end.date()-start.date()).days
    settled = [(ms,row[14]) for ms,row in path if row[14]]
    if not days:
        return {}, "swap_without_rollover" if settled or outstanding or daily else None
    first = start.replace(hour=0, minute=0, second=0, microsecond=0)+timedelta(days=1)
    if any(ms < int(first.timestamp())*1000 for ms,_ in settled):
        return {}, "swap_without_rollover"
    total = outstanding + sum(value for _,value in settled)
    if daily is None:
        if days > 1:
            return {}, "swap_schedule_missing"
        if not outstanding and not settled:
            return {}, None
        daily = {first.date().isoformat():total}
    if not isinstance(daily,dict) or any(type(v) is not int for v in daily.values()):
        return {}, "swap_schedule_conflict"
    if len(daily) < days:
        return {}, "swap_schedule_missing"
    boundaries = [first+timedelta(days=i) for i in range(days)]
    if set(daily) != {d.date().isoformat() for d in boundaries} or sum(daily.values()) != total:
        return {}, "swap_schedule_conflict"
    return {int(d.timestamp())*1000:daily[d.date().isoformat()] for d in boundaries}, None


def measure(path, report, specs, rates, opening_flat, *, cutoff=None, outstanding_swap=0, daily_swaps=None):
    """Use ordered ticks and reconciled postings. Never price a remainder at the fill."""
    preliminary = cutoff is not None
    if preliminary != bool(report.get("preliminary")):
        raise ValueError("Mismatched open path cutoff")
    postings = sum(row[-1] for _,row in path)
    result = dict(method="position-path-v1", valuation="LAB-linear-v1",
                  final=None if preliminary else postings, loss=None, peak=None,
                  drawdown=None, events=[], summary=None, reason=None)
    if preliminary:
        result.update(preliminary=True, booked=postings, atCutoff=None)
        if (report.get("cutoff") != stamp(cutoff) or
                any(ms > cutoff for ms, _ in path) or any(t["ms"] > cutoff for t in report["ticks"])):
            raise ValueError("Mismatched open path cutoff")
    if report["quality"] != "complete" or not report["price"]:
        return dict(result, reason=report["reason"] or "incomplete")
    if not opening_flat:
        return dict(result, reason="unknown_start")
    if any(row[7] == 3 for _,row in path):
        return dict(result, reason="close_by")
    times = {ms for ms,_ in path}
    ticks = report["ticks"]
    if len(times) != len(path) or any(t["ms"] in times for t in ticks):
        return dict(result, reason="boundary_order")
    symbol, entry = path[0][1][5], D(report["entry"])
    start, end = instant(path[0][0]), instant(cutoff if preliminary else path[-1][0])
    schedule, issue = swap_schedule(start,end,path,outstanding_swap,daily_swaps)
    if issue:
        return dict(result, reason=issue)
    if times.intersection(schedule) or any(t["ms"] in schedule for t in ticks):
        return dict(result, reason="boundary_order")
    contracts = [s for s in specs if s.symbol == symbol and s.start <= end and s.end > start]
    if not contracts:
        return dict(result, reason="missing_spec")
    if len(contracts) != 1 or contracts[0].start > start or contracts[0].end <= end:
        return dict(result, reason="contract_change")
    sequence = [(ms,"fill",row) for ms,row in path]+[(t["ms"],"tick",t) for t in ticks]
    sequence.extend((ms,"swap",value) for ms,value in schedule.items())
    sequence.sort(key=lambda event:event[0])  # stable within a proven group of ticks
    if preliminary:
        sequence.append((cutoff,"cutoff",None))  # after all events of that millisecond
    booked = lots = D(0)
    accrued = 0  # signed USD cents still in floating P/L
    quote = None
    marks, events = [], []
    for ms,kind,item in sequence:
        row = item if kind == "fill" else None
        if kind == "fill":
            lots += D(row[10]) * (-1 if row[7] else 1)
            booked += D(row[-1])/100
            if row[14] and (row[14]*accrued <= 0 or abs(row[14]) > abs(accrued)):
                return dict(result, reason="swap_schedule_conflict")
            accrued -= row[14]  # moved into the posting above
            kind = "entry" if not row[7] else "partial" if lots else "exit"
        elif kind == "tick":
            quote = item
        elif kind == "swap":
            accrued += item
        elif lots <= 0:
            raise ValueError("Expected a positive open remainder")
        floating, rate = D(0), None
        if lots and kind != "entry":
            if quote is None:
                return dict(result, reason="missing_mark")
            try:
                price = mark(instant(ms), symbol, report["side"], entry, D(quote["bid"]),
                             D(quote["ask"]), lots, contracts, rates)
            except (ValueError, ArithmeticError):
                return dict(result, reason="invalid_inputs")
            floating, rate = price["gross_usd"], price["rate"]
            if floating is None:
                return dict(result, reason=price["state"])
            floating += D(accrued)/100
        point = Mark(ms, booked, floating)
        marks.append(point)
        events.append(dict(time=stamp(ms), elapsed=ms-path[0][0], kind=kind,
                           deal=row[1] if row else None, lots=str(lots), rate=rate,
                           quote=quote if kind in ("tick","partial","swap","cutoff") else None,
                           booked=display_cents(booked), floating=display_cents(floating),
                           total=display_cents(point.value)))
        if schedule:
            events[-1]["accruedSwap"] = accrued
            if kind == "swap":
                events[-1]["swapChange"] = item
    if accrued != outstanding_swap:
        return dict(result, reason="swap_schedule_conflict")
    stats = evaluate(marks, closed=not preliminary)
    if preliminary:
        result["atCutoff"] = events[-1]["total"]
    else:
        if display_cents(stats["final_usd"]) != result["final"]:
            raise ValueError("Money path differs from the ledger")
        result["lossExact"] = str(stats["loss_usd"])  # closed-position ranking only
    result.update(events=events, summary=path_summary(stats), spec=contracts[0].source, side=report["side"],
                  loss=display_cents(stats["loss_usd"]), peak=display_cents(stats["peak_usd"]),
                  drawdown=display_cents(stats["drawdown_usd"]))
    return result


def open_path(path, report, specs, rates, cutoff, *, lots, snapshot, swap, opening_flat, daily_swaps=None):
    """Compare only the residual mark. The snapshot remains the independent reference."""
    result = measure(path, report, specs, rates, opening_flat, cutoff=cutoff,
                     outstanding_swap=swap, daily_swaps=daily_swaps)
    result["difference"] = None
    if not result["reason"]:
        last = result["events"][-1]
        if D(last["lots"]) != D(lots):
            raise ValueError("Money path and open inventory disagree")
        result["difference"] = last["floating"] - snapshot
    return result


def attach(data, feeds, specs, rates=(), *, flat_starts=()):
    """LAB only. Flat starts attest zero opening revaluation before the posted costs."""
    return attach_paths(excursions(data, feeds), data, specs, rates, flat_starts=flat_starts)


def attach_paths(model, data, specs, rates=(), *, flat_starts=()):
    """Enrich the same synthetic snapshot, including closed positions only."""
    if not model.get("synthetic"):
        raise ValueError("Synthetic history required")
    times = {d["ticket"]:d["time_msc"] for d in data["deals"]}
    paths = defaultdict(list)
    for row in model["rows"]:
        if row[3] in model["excursions"]:
            paths[row[3]].append((times[row[1]],row))
    reports = {pid:measure(path, model["excursions"][pid], specs, rates,
                           pid in flat_starts, daily_swaps=data.get("dailySwaps",{}).get(pid))
               for pid,path in paths.items()}
    # One USD account, one valuation policy. Sort before rounding, then filter in the UI.
    losses = {pid:D(r.pop("lossExact")) for pid,r in reports.items() if not r["reason"]}
    model["lossOrder"] = sorted(losses, key=lambda pid:(-losses[pid],int(pid),pid))
    model["moneyPaths"] = reports
    return model


def inputs():
    data, feeds = sample(money=True, distribution=True)
    specs = [Spec(datetime(2024,1,1,tzinfo=timezone.utc),datetime(2024,1,3,tzinfo=timezone.utc),
                  "LAB-2024", symbol, D(100), "EUR" if symbol == "LAB-FX" else "USD",
                  D("0.01"), D("0.1")) for symbol in feeds]
    starts = {d["position_id"] for d in data["deals"] if d["type"] in (0,1) and not d["entry"]}
    return data, feeds, specs, starts


def rollover_inputs():
    """Isolated synthetic position. No changes to the risk lesson's ledger or ranking."""
    data, feeds, specs, _ = inputs()
    first, second = 1704153600000, 1704240000000  # Jan 2 and 3 at 00:00 LAB-UTC
    orders = {r["ticket"]:r for r in data["order_rows"]}
    rows = [d for d in data["deals"] if d["position_id"] == "103"]
    for d, ms, swap in zip(rows, (first-5000,first+1000,second+4000), ("0","-0.20","-1.20"), strict=True):
        d.update(time_msc=ms, swap=swap, position_id="401")
        orders[d["order"]].update(time_setup_msc=ms-20, time_done_msc=ms+1, position_id="401")
    data.update(captured="2024-01-03T00:00:05+00:00", sourceClock="LAB-UTC", deals=rows,
                order_rows=[orders[d["order"]] for d in rows], orders=3, balance="14.60", equity="14.60",
                dailySwaps={"401":{"2024-01-02":-50,"2024-01-03":-90}})
    symbol = rows[0]["symbol"]
    window = TickWindow(first-5000)
    window.push(first-5000, second+4000, [
        (ms,bid,ask,"0","6","0","0") for ms,bid,ask in (
            (first-1,"100.10","100.12"), (first+999,"100.10","100.12"),
            (second-1,"100.10","100.12"), (second+3999,"100.20","100.22"))])
    spec = next(s for s in specs if s.symbol == symbol)
    return data, {symbol:replace(feeds[symbol],window=window)}, [replace(spec,end=instant(second+5000))]


def rollover_example():
    model = attach(*rollover_inputs(), flat_starts={"401"})
    path = model["moneyPaths"]["401"]
    if path["reason"] or path["final"] != 1460:
        raise ValueError("Unverified rollover example")
    return dict(pid="401",symbol=model["rows"][0][5],path=path)


def lesson():
    data, feeds, specs, starts = inputs()
    return dict(attach(data, feeds, specs, flat_starts=starts), previewExcursions=True,
                previewWinners=True)
