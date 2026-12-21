"""TEST-LAT-001. Two controlled market entries on separate synthetic clocks."""
from dataclasses import replace

from history_shift import sample
from latency_lab import Boundary, execution
from ping_lab import Reading, Stream, summarize
from tickmill_dashboard import project


def scenarios(ticket, setup, fill, duration):
    server = Boundary("LAB", ticket, "broker", "calendar", setup*1000, uncertainty_us=0)
    first = replace(server, us=fill*1000)
    start = Boundary("LAB", ticket, "A", "S1", 1_000_000 if ticket=="1" else 61_000_000,
                     "LAB-"+ticket, 0)
    end = replace(start, us=start.us+duration*1000)

    def observe(mode, returned, reply):
        return execution(server, first, sender="A", mode=mode, request=start.request,
                         before=start, returned=returned, reply=reply)

    return dict(history=execution(server, first), sync=observe("sync", end, end),
                async_call=observe("async", replace(start, us=start.us+2000), end),
                unrelated=observe("sync", None, replace(end, request="other")),
                conflict=observe("sync", None, replace(end, us=start.us-1000)))


def readings():
    stream = Stream("LAB", "A", "S1")
    rows = [Reading(stream, i+1, i*250000, i*250000+5, True, 3200) for i in range(100)]

    def at(key, age):
        return summarize(rows, key, rows[-1].end_us+age, cadence_us=250000, max_read_age_us=500000)

    return dict(recent=at(stream, 0), stale=at(stream, 2000000), other=at(Stream("LAB","B","S1"), 0))


def lesson():
    # Reuse the ordinary synthetic v2 lifecycle. Keep both exits outside the entry analysis.
    data, _ = sample(("shift",))
    ids = {"1", "2", "10001", "10002"}
    data["order_rows"] = [o for o in data["order_rows"] if o["ticket"] in ids]
    data["deals"] = [d for d in data["deals"] if d["order"] in ids or d["type"]==2]
    data["orders"] = len(data["order_rows"])
    comparisons = {}
    for ticket, placement, execution_ms, response in [("1",10,1010,1020), ("2",1010,1015,1025)]:
        order = next(o for o in data["order_rows"] if o["ticket"]==ticket)
        deal = next(d for d in data["deals"] if d["order"]==ticket and d["type"]==0)
        zero = order["time_setup_msc"]
        order.update(time_setup_msc=zero+placement, time_done_msc=zero+execution_ms)
        deal["time_msc"] = zero+execution_ms
        comparisons[ticket] = scenarios(ticket, order["time_setup_msc"], deal["time_msc"], response)
    result = project(data)
    for ticket, variants in comparisons.items():
        if result["timing"][ticket]["first_ms"]!=variants["history"]["history"]["ms"]:
            raise ValueError("Mismatched synthetic history")
    return dict(result, synthetic=True, previewOrders=True, responseLab=dict(orders=comparisons, ping=readings()))
