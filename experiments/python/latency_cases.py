"""Fixed synthetic clocks, stop quotes and order-delay cohorts for the offline viewer."""
from dataclasses import replace
import json

from latency_lab import Probe, Quote, Sample, arrival_difference, bounds, detect, stop_delay


def calibration(event, session, half_width, shift=0):
    return [Probe(session, event+step-half_width, event+step+shift, event+step+half_width)
            for step in range(-500, 501, 100) if step]


def clock_case(width, shift=0):
    def one(ms, session, offset):
        probes = calibration(ms, session, width-1, offset)
        return bounds(ms, session, probes, resolution_ms=1, drift_ppm=0)
    return arrival_difference(one(1000, "A", 0), one(1012-shift, "B", shift))


def stop_cases():
    buy = [Quote(-20, 9997, 9999), Quote(0, 9999, 10001)]
    sell = [Quote(-20, 10001, 10003), Quote(0, 9999, 10001)]

    def run(kind="BUY_STOP", ticks=buy, **kw):
        return stop_delay(kind, 10000, -3600000, 80, ticks, **kw)

    return dict(buy=run(), sell=run("SELL_STOP", sell),
                touch=run(ticks=[buy[0], Quote(0, 9998, 10000)]),
                opposite=run("SELL_STOP", [sell[0], Quote(0, 10001, 10004)]),
                gap=run(complete=False), changed=run(complete=False, level_known=False),
                tied=run(ticks=[buy[0], Quote(0, 9998, 9999), buy[1]], ordered=False),
                stop_limit=run("BUY_STOP_LIMIT"))


def blocks(scenario):
    if scenario not in ("shift", "steady", "isolated", "partial", "hidden"):
        raise ValueError("Unknown scenario")
    for index in range(4 if scenario == "isolated" else 3):
        slow = scenario in ("shift", "partial") and index > 0
        block = [Sample(20*index+j+1, 980 if slow else 45,ping_us=3200) for j in range(20)]
        if scenario == "isolated" and index == 1:
            block[-1] = replace(block[-1], ms=1000)
        if scenario == "partial" and index == 2:
            block[-1] = replace(block[-1], cohort=replace(block[-1].cohort, method="roundtrip"))
        yield block


def report():
    cases = {s: list(detect(blocks(s))) for s in ("shift", "steady", "isolated", "partial", "hidden")}
    return dict(synthetic=True, wide=clock_case(10), narrow=clock_case(2), skewed=clock_case(2, 400),
                stop=stop_cases(), windows=cases, hidden_control=[
                    dict(visible_ms=45, injected_before_ms=x, actual_ms=x+45, inferred_roundtrip=None)
                    for x in (10, 1010, 1010)])


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
