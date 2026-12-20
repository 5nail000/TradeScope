"""Pure, offline measurements. Inputs can contain private tickets, outputs are aggregates."""
from collections import Counter, defaultdict
from decimal import Decimal
import csv
import math
from pathlib import Path
import re


def distribution(values, *, milliseconds=True):
    data = sorted(values)
    result = {"n": len(data)}
    if data:
        for p in (50, 90, 95, 99, 100):
            result[f"p{p}"] = data[math.ceil(p * len(data) / 100) - 1]
        for x in ((0, 500, 1000) if milliseconds else (0,)):
            result["zero" if not x else f"ge{x}"] = sum(
                v == 0 if not x else v >= x for v in data)
    return result


def durations(setup, fills, volume):
    """fills = [(time_msc, volume), ...] for one effective order. No guessed request time."""
    if not fills or not setup or any(t <= 0 or v <= 0 for t, v in fills):
        return None, None
    stamps = sorted(fills)
    first = stamps[0][0] - setup
    if first < 0:
        return None, None
    amount = sum(Decimal(str(v)) for _, v in stamps)
    full = stamps[-1][0] - setup if amount == Decimal(str(volume)) else None
    return first, full


def latency_report(orders, deals, mt):
    by_order = defaultdict(list)
    for d in deals:
        if d.type in (mt.DEAL_TYPE_BUY, mt.DEAL_TYPE_SELL):
            by_order[d.order].append(d)
    ids = {o.ticket for o in orders}
    groups = defaultdict(list)
    counts = Counter()
    for order in orders:
        ds = by_order.get(order.ticket, [])
        if not ds:
            counts["orders_without_fills"] += 1
            continue
        if order.type not in (mt.ORDER_TYPE_BUY, mt.ORDER_TYPE_SELL):
            counts["non_market_filled"] += 1
            continue
        if order.reason != mt.ORDER_REASON_EXPERT:
            counts["other_origin_market_filled"] += 1
            continue
        counts["expert_market_filled"] += 1
        if len(ds) > 1:
            counts["multi"] += 1
        first, full = durations(order.time_setup_msc, [(d.time_msc, d.volume) for d in ds],
                                order.volume_initial)
        if first is None:
            counts["missing_or_conflicting_time"] += 1
            continue
        if full is None or order.state != mt.ORDER_STATE_FILLED:
            counts["unconfirmed_full_fill"] += 1
        entry = {d.entry for d in ds}
        kind = ("entry" if entry == {mt.DEAL_ENTRY_IN} else
                "exit" if entry == {mt.DEAL_ENTRY_OUT} else "mixed")
        groups[kind].append(first)
    return {
        "orders": len(orders), "deal_records": len(deals),
        "trading_fills": sum(map(len, by_order.values())),
        "unmatched_order_ids": len(set(by_order) - ids),
        "counts": dict(counts),
        "observed_setup_to_first_ms": {k: distribution(v) for k, v in groups.items()},
        "request_to_response_ms": None,
    }


# Parse only terminal Trades records from a confirmed demo session. No raw lines leave here.
DURATION = re.compile(r"\bdone in\s+(\d+(?:[.,]\d+)?)\s*ms\b", re.I)
ORDER = re.compile(r"\border\s+#(\d+)\b", re.I)
FILL = re.compile(r"\bdeal\s+#(\d+)\b.*?\bbased on order\s+#(\d+)\b", re.I)
LOGIN = re.compile(r"'(\d+)':\s+authorized on (\S+)", re.I)


def journal_counts(folder, server, login, deals, orders):
    pairs = {(d.ticket, d.order) for d in deals}
    order_ids = {o.ticket for o in orders}
    linked, timed, seen = set(), Counter(), set()
    counts = Counter()
    for path in sorted(Path(folder).glob("20??????.log")):
        active = False  # no attribution across missing file/day boundaries
        counts["files"] += 1
        for line in path.read_bytes().decode("utf-16-le", errors="replace").splitlines():
            fields = line.split("\t", 4)
            if len(fields) != 5:
                continue
            origin, msg = fields[3:]
            if origin == "Network":
                match = LOGIN.search(msg)
                if match:
                    active = match.groups() == (str(login), server)
                elif "disconnected" in msg or "authorization on " in msg:
                    active = False
            if origin != "Trades":
                continue
            if not active or not msg.startswith(f"'{login}':"):
                counts["unattributed_lines"] += 1
                continue
            if line in seen:
                counts["duplicate_lines"] += 1
                continue
            seen.add(line)
            counts["eligible_lines"] += 1
            fill = FILL.search(msg)
            if fill:
                counts["fill_lines"] += 1
                key = tuple(map(int, fill.groups()))
                if key in pairs:
                    linked.add(key)
            if "done in" in msg.lower():
                counts["duration_candidates"] += 1
                duration, order = DURATION.search(msg), ORDER.search(msg)
                if duration and order and int(order[1]) in order_ids:
                    timed[int(order[1])] += 1
    return {"files": 0, "eligible_lines": 0, "duration_candidates": 0, "fill_lines": 0,
            **counts, "linked_unique_fills": len(linked),
            "single_duration_candidates": sum(c == 1 for c in timed.values()),
            "ambiguous_duration_orders": sum(c > 1 for c in timed.values())}


def excursions(ticks, buy, price, point):
    if not ticks or point <= 0 or price <= 0 or any(bid<=0 or ask<bid for bid,ask in ticks):
        return None
    path = [(bid - price if buy else price - ask) / point for bid, ask in ticks]
    return round(max(0, -min(path)), 6), round(max(0, max(path)), 6)


def observer_report(path):
    streams = defaultdict(list)
    times = defaultdict(list)
    failures, event_types = Counter(), Counter()
    initial = {}
    warm, warm_ready, premature = {}, None, False
    header = stop = health = reference = None
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        for row in csv.reader(src, delimiter="\t"):
            if not row:
                continue
            label = row[0]
            if label == "start":
                header = row
            elif label == "warm":
                warm[header[5 + int(row[1])]] = dict(
                    attempt=int(row[2]), count=int(row[5]), error=int(row[6]),
                    elapsed_us=int(row[7]), ok=row[8] == "true" and int(row[5]) > 0 and row[6] == "0")
            elif label == "warm_ready":
                warm_ready = int(row[1])
                premature |= len(warm) != 2 or not all(v["ok"] for v in warm.values())
            elif label == "stop":
                stop = row
            elif label == "health":
                health = row
            elif label == "reference":
                reference = row[1:] == ["true", "true"]
            elif label == "event":
                event_types[row[3]] += 1
            elif label == "tick":
                streams[int(row[1]), int(row[2])].append(tuple(row[3:]))
            elif label == "window":
                premature |= warm_ready is None
                times[int(row[1]), int(row[2])].append(int(row[7]))
                if row[2] == "250":
                    initial.setdefault(header[5 + int(row[1])], int(row[7]))
                if int(row[6]) or int(row[5]) < 0:
                    failures[row[6]] += 1
    if header is None:
        raise ValueError("Missing header")
    summaries = []
    for i in range(2):
        ref = streams[i, 0]
        if not ref:
            continue
        rows = [r for r in ref if float(r[1]) > 0 and float(r[2]) >= float(r[1])]
        if not rows:
            raise ValueError("No valid quotes")
        results = {}
        def replay(sequence):
            quotes = [(float(r[1]), float(r[2])) for r in sequence]
            if not quotes or any(b <= 0 or a < b for b, a in quotes):
                return None
            # Synthetic positions, both held for the complete reference window.
            return {"buy": excursions(quotes, True, float(ref[0][2]), 0.00001),
                    "sell": excursions(quotes, False, float(ref[0][1]), 0.00001)}

        baseline = replay(ref)
        for rate in (250, 1000):
            sample = streams[i, rate]
            results[str(rate)] = {"n": len(sample), "same_sequence": sample == ref,
                                  "same_multiplicity": Counter(sample) == Counter(ref),
                                  "same_excursions": baseline is not None and replay(sample) == baseline,
                                  "window_us": distribution(times[i, rate], milliseconds=False)}
        summaries.append({"symbol": header[5+i], "tick_count": len(ref),
                          "synthetic_points": baseline,
                          "shared_ms": sum(c > 1 for c in Counter(r[0] for r in ref).values()),
                          "invalid_quotes": len(ref)-len(rows), "streams": results,
                          "reference_us": times[i, 0]})
    return {"build": int(header[1]), "trade_allowed": header[2:4], "vps": header[4],
            "range_ms": int(header[8])-int(header[7])+1, "streams": summaries,
            "errors": dict(failures), "reference": reference, "events": dict(event_types),
            "first_window_us": initial, "warmup": warm, "ready_us": warm_ready,
            "warm_before_capture": (warm_ready is not None and not premature and len(initial) == 2)
                                   if warm or warm_ready is not None else None,
            "finished": stop is not None, "overflow": int(stop[3]) if stop else None,
            "handler_max_us": int(stop[4]) if stop else None,
            "timer_max_us": int(stop[5]) if stop else None,
            "timer_calls": int(stop[6]) if stop else None,
            "last_ping_us": int(health[5]) if health else None}
