"""Offline analysis of one isolated DemoSource series. No terminal API."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re

from evidence import DURATION, LOGIN, distribution, observer_report

KINDS = ("open", "stop", "close", "place", "modify", "cancel")
ACTIONS = ("1", "6", "1", "5", "7", "8")
OBJECT = re.compile(r"^'(\d+)': (order|modify|cancel) #(\d+)\b", re.I)


def rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        return [r for r in csv.reader(src, delimiter="\t") if r]


def journal(path):
    times = defaultdict(list)
    active = None
    for line in Path(path).read_text(encoding="utf-16-le").splitlines():
        fields = line.split("\t", 4)
        if len(fields) != 5:
            continue
        origin, msg = fields[3:]
        if origin == "Network":
            match = LOGIN.search(msg)
            if match:
                active = match[1] if match[2] == "MetaQuotes-Demo" else None
            elif "disconnected" in msg or "authorization on " in msg:
                active = None
        if origin == "Trades":
            obj, elapsed = OBJECT.match(msg), DURATION.search(msg)
            if obj and active == obj[1] and elapsed:
                times[obj[2].lower(), obj[3]].append(float(elapsed[1].replace(",", ".")))
    return times


def series(source):
    raw = rows(source)
    if not raw or raw[-1] != ["end", "complete", "72", "0", "0"]:
        raise ValueError("Incomplete series or residual exposure")
    calls = [r for r in raw if r[0] == "call"]
    replies = [r for r in raw if r[0] == "reply"]
    ids = {c[8] for c in calls}
    if len(calls) != 72 or len(replies) != 72 or len(ids) != 72 or "0" in ids:
        raise ValueError("Missing or repeated requests")
    for step, (c, r) in enumerate(zip(calls, replies)):
        k = step % 6
        if not (c[1] == r[1] == str(step) and c[8] == r[2] and c[3] == ACTIONS[k]
                and c[7] == "true" and r[4] == "10009"
                and c[4] == ("true" if step // 6 % 2 else "false")
                and c[2] == ("EURUSD" if step < 36 else "GBPUSD")
                and int(c[5]) <= int(c[6]) <= int(r[3])):
            raise ValueError(f"Unexpected control data at step {step}")
        key = (("order", "modify", "order", "order", "modify", "cancel")[k],
               c[14] if k == 1 else c[13] if k >= 4 else r[5])
        if key[1] == "0" or (k in (0, 2) and r[6] == "0"):
            raise ValueError("Missing control object")
        yield c, r, key


def timings(control, times):
    counts = Counter(key for _, _, key in control)
    buckets = defaultdict(lambda: defaultdict(list))
    for c, r, key in control:
        mode = "async" if c[4] == "true" else "sync"
        kind = KINDS[int(c[1]) % 6]
        call = (int(c[6]) - int(c[5])) / 1000
        reply = (int(r[3]) - int(c[5])) / 1000
        metrics = {"call": call, "reply": reply}
        if counts[key] == 1 and len(times.get(key, ())) == 1:
            duration = times[key][0]
            metrics.update(journal=duration, abs_reply_gap=round(abs(duration - reply), 3),
                           abs_call_gap=round(abs(duration - call), 3))
        for group in (mode, mode + "_" + kind, mode + "_" + c[2]):
            for name, value in metrics.items():
                buckets[group][name].append(value)
    return {group: {k: distribution(v) for k, v in metrics.items()}
            for group, metrics in buckets.items()}


def visibility(control, path):
    events = [r for r in rows(path) if r[0] == "event"]
    requests = Counter((e[5], e[4], e[6], e[7], e[8], e[10], e[11])
                       for e in events if e[3] == "10")
    fills = Counter((e[7], e[8], e[11]) for e in events if e[3] == "6")
    expected = Counter((r[5], r[6], c[2]) for c, r, _ in control if c[3] == "1")
    return dict(requests=requests.total(), matched_requests=sum(
        requests[c[8], c[3], r[4], r[5], r[6], "5870052026", c[2]] == 1
        for c, r, _ in control), fills=fills.total(),
        matched_fills=sum(fills[key] == 1 and n == 1 for key, n in expected.items()),
        same_fill_set=fills == expected, **observer_report(path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "observer_a", "observer_b", "log"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    control = list(series(args.source))
    print(json.dumps({"A": visibility(control, args.observer_a),
                      "B": visibility(control, args.observer_b),
                      "ms": timings(control, journal(args.log))}, indent=2))


if __name__ == "__main__":
    main()
