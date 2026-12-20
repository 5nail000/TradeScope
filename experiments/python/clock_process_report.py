"""LAT-06. One host, two live pipe clients. No network or trading terminal."""
from collections import Counter
import json
from statistics import median
from time import get_clock_info

from clock_process import run
from stage_report import check


def plans():
    for i in range(30):
        first = "AB"[i % 2]
        yield "control", first, 0, 0, None
        if i < 20:
            yield "delay_b", first, 0, 12000, None
            yield "delay_a", first, 12000, 0, None
            if i % 5 == 0:
                yield "second_b", first, 0, 1000000, None
    yield "missing", "A", 0, 12000, "missing"
    yield "restart", "B", 12000, 0, "restart"
    yield "new_session", "A", 0, 0, None


def summarize(rows):
    results = {}
    for case in dict.fromkeys(r["case"] for r in rows):
        selected = [r for r in rows if r["case"] == case]
        stats = dict(count=len(selected), order=dict(Counter(r["order"] for r in selected)),
                     sent_a_first=sum(r["sent_first"] == "A" for r in selected))
        if "reason" in selected[0]:
            stats["reason"] = selected[0]["reason"]
        else:
            for field in ("exact_us", "width_us", "receipt_delta_us", "wait_a_us", "wait_b_us"):
                values = [r[field] for r in selected]
                stats[field] = [min(values), median(values), max(values)]
        results[case] = stats
    return results


def report():
    clock = get_clock_info("perf_counter")
    check(clock.monotonic and clock.resolution <= 1e-6, "Unsuitable clock")
    rows = run(plans())
    return dict(clock=clock.implementation, resolution_ns=clock.resolution*1e9,
                total=len(rows), comparable=sum("exact_us" in r for r in rows),
                results=summarize(rows))


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
