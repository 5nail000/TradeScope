"""Synthetic time is expressed in minutes from the start of this replay."""
import json

from latency_lab import Sample
from shift_revisions import Publication, Reading, replay


def plan(count=3):
    return tuple(tuple(range(i*20+1, i*20+21)) for i in range(count))


def readings(tickets, ms, revision=1):
    return tuple(Reading(Sample(t, ms), revision) for t in tickets)


def scenarios():
    base, slow, last, extra = plan(4)
    start = [Publication(10, 1, readings(base, 45)),
             Publication(20, 2, readings(slow, 980))]
    full = start + [Publication(30, 3, readings(last, 980))]
    return {
        "conflict": full + [
            Publication(40, 3, readings([21], 45)),
            Publication(41, 3, readings([21], 980)),
            Publication(50, 3, readings([21], 980, 2)),
            Publication(51, 3, readings([21], 45)),
            Publication(52, 3, readings([21], 980, 2))],
        "baseline": full + [
            Publication(40, 3, readings(base[:10], 980, 2)),
            Publication(50, 3, readings(base[:10], 45, 3))],
        "late": start + [
            Publication(30, 3, readings(last[:-1], 980)),
            Publication(40, 4, readings(extra, 980)),
            Publication(50, 4, readings([60], 980))],
        "isolated": [
            Publication(10, 1, readings(base, 45)),
            Publication(20, 2, readings(slow[:-1], 45)+readings([40], 1000)),
            Publication(30, 2, readings([40], 999, 2))],
        "onset": full + [
            Publication(40, 4, readings(extra, 980)),
            Publication(50, 4, readings([21], 45)),
            Publication(60, 4, readings([21], 980, 2))],
    }


def report():
    result = {}
    for name, sequence in scenarios().items():
        result[name] = [
            [s["at"], [r["n"] for r in s["reports"]], [r["delta"] for r in s["reports"]],
             [[e.signal.kind, e.signal.index, e.action, e.first_at, e.cause] for e in s["changes"]]]
            for s in replay(plan(4), sequence)]
    return result


if __name__ == "__main__":
    print(json.dumps(report()))
