"""LAT-05. Synthetic dual-clock controls and a deterministic asymmetric transit sweep."""
from collections import Counter
from dataclasses import replace
import json
from random import Random

from clock_pair import Endpoint, Event, Exchange, Observation, compare
from stage_report import check


EVENT = Event("lab", "EURUSD", "d1", "deal_added", "v1")


def observation(role, delta=0, *, width=1000, shift=0, spacing=100000, drift=0):
    endpoint = Endpoint(role, "agent-"+role, "session-"+role, "gen-"+role, "ref-1", "block")
    entry = 100000000+delta-shift
    probes = []
    for i in (*range(-5, 0), *range(1, 6)):
        center = entry + spacing*i
        probes.append(Exchange(endpoint, str(i), center-width, center+shift, center+width))
    return Observation(endpoint, EVENT, entry, tuple(probes), 1000, drift)


def replace_probe(obs, i=0, **changes):
    rows = list(obs.probes)
    rows[i] = replace(rows[i], **changes)
    return replace(obs, probes=tuple(rows))


def cases():
    a, b = observation("A"), observation("B", 12000)
    p = a.probes
    reset = replace(a.endpoint, session="new")
    return {
        "wide": (observation("A", width=9000), observation("B", 12000, width=9000)),
        "narrow": (a, b),
        "shift": (a, observation("B", 12000, shift=400000)),
        "touch": (a, observation("B", 4000)),
        "reverse": (a, observation("B", -12000)),
        "drift": (observation("A", spacing=5000000, drift=1000),
                  observation("B", 12000, spacing=5000000, drift=1000)),
        "replay": (replace(a, probes=p+p[::-1]), b),
        "copies_only": (replace(a, probes=(p[0],)*5+(p[9],)*5), b),
        "renamed_copy": (replace(a, probes=(replace(p[1], key="copy"),)+p[1:]), b),
        "changed_copy": (replace(a, probes=p+(replace(p[0], server=p[0].server+1),)), b),
        "reset": (replace(a, endpoint=reset), b),
        "incompatible": (replace_probe(a, server=p[0].server+30000), b),
        "no_drift_limit": (replace(a, drift_ppm=None), b),
        "foreign_clock": (a, replace(b, endpoint=replace(b.endpoint, clock="ref-2"))),
        "other_ticket": (a, replace(b, event=replace(EVENT, ticket="d2"))),
        "other_type": (a, replace(b, event=replace(EVENT, kind="deal_changed"))),
        "other_account": (a, replace(b, event=replace(EVENT, account="other"))),
        "same_agent": (a, replace(b, endpoint=replace(b.endpoint, agent=a.endpoint.agent))),
    }


def asymmetric(rng, role, delta):
    shift = rng.randint(-2000000, 2000000)
    rate = rng.randint(-500, 500)
    base = observation(role, delta, shift=shift, spacing=1000000, drift=abs(rate))
    samples = []
    for p in base.probes:
        # Pick an actual reference reading between local send and receipt.
        t = p.sent + 1000
        reference = t + shift + (t-base.entry)*rate//1000000
        samples.append(replace(p, sent=t-rng.randint(1, 35000),
                               received=t+rng.randint(1, 35000), server=reference))
    return replace(base, probes=tuple(samples), error_us=1)


def sweep(size=500):
    rng = Random(5016)
    counts = Counter()
    for _ in range(size):
        exact = rng.randint(-30000, 30000)
        result = compare(asymmetric(rng, "A", 0), asymmetric(rng, "B", exact))
        check(result["interval_us"] is not None, "Known-good exchanges rejected")
        lo, hi = result["interval_us"]
        check(lo <= exact <= hi, "True delay outside interval")
        order = result["order"]
        check(order == "ambiguous" or (order == "A_first" and exact > 0) or
              (order == "B_first" and exact < 0), "False ordering")
        counts[order] += 1
    return dict(total=size, counts=dict(counts))


def report():
    outcomes = {name: compare(a, b) for name, (a, b) in cases().items()}
    wanted = {"wide": (-8000, 32000), "narrow": (8000, 16000), "shift": (8000, 16000),
              "touch": (0, 8000), "reverse": (-16000, -8000), "drift": (-2002, 26002),
              "replay": (8000, 16000)}
    for name, result in outcomes.items():
        check(result["interval_us"] == wanted.get(name), "Unexpected interval: "+name)
    check(outcomes["replay"]["repeats"] == (10, 0), "Lost copies")
    return dict(synthetic=True, outcomes=outcomes, sweep=sweep())


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
