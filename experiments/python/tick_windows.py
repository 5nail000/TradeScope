"""POC-007. Replay one symbol and one snapshot at a time, with inclusive windows."""
import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from load_report import compare_stream, rows


def digest(ticks):
    data = json.dumps(ticks, separators=(",", ":"), ensure_ascii=True)
    return sha256(data.encode("ascii")).hexdigest()


class TickWindow:
    """An incomplete group is a known prefix. Later groups can wait behind it."""
    def __init__(self, first):
        self.first = first
        self.seen = first - 1
        self.groups = {}
        self.partial = set()
        self.conflicts = {}

    @property
    def confirmed(self):
        return min([self.seen, *(x-1 for x in self.partial), *(x-1 for x in self.conflicts)])

    def ticks(self, *, committed=False):
        end = self.confirmed if committed else self.seen
        return [r for t in sorted(self.groups) if t <= end and t not in self.conflicts
                for r in self.groups[t]]

    def push(self, start, end, rows, *, partial_ms=None):
        """Other than partial_ms, the caller attests complete, ordered coverage."""
        if start < self.first or end < start or start > self.seen+1:
            raise ValueError("Invalid bounds or uncovered interval")
        if partial_ms is not None and not start <= partial_ms <= end:
            raise ValueError("Partial timestamp lies outside this window")
        ticks = [tuple(row) for row in rows]
        if (any(not start <= r[0] <= end for r in ticks)
                or any(a[0] > b[0] for a, b in zip(ticks, ticks[1:]))):
            raise ValueError("Invalid tick order or range")
        incoming = {t: tuple(group) for t, group in groupby(ticks, key=lambda x: x[0])}
        # Include previously nonempty groups omitted from a subsequent complete read.
        stamps = set(incoming) | {t for t in self.groups if start <= t <= end}
        if partial_ms is not None:
            stamps.add(partial_ms)
        for t in sorted(stamps):
            new = incoming.get(t, ())
            old = self.groups.get(t, ())
            if t <= self.seen:
                if t in self.conflicts:
                    self.conflicts[t].add(new)
                    continue
                if t == partial_ms and new == old[:len(new)]:
                    # An even shorter prefix cannot erase evidence already received.
                    continue
                if old != new and not (t in self.partial and old == new[:len(old)]):
                    self.conflicts[t] = {old, new}
                    continue
            self.groups[t] = new
            if t == partial_ms:
                self.partial.add(t)
            else:
                self.partial.discard(t)
        self.seen = max(self.seen, end)

    def checkpoint(self):
        return json.dumps(dict(first=self.first, seen=self.seen, groups=self.groups,
                               partial=sorted(self.partial),
                               conflicts={t: sorted(v) for t, v in self.conflicts.items()}))

    @classmethod
    def restore(cls, saved):
        data = json.loads(saved)
        state = cls(data["first"])
        state.seen = data["seen"]
        state.groups = {int(t): tuple(map(tuple, g)) for t, g in data["groups"].items()}
        state.partial = set(data["partial"])
        state.conflicts = {int(t): {tuple(map(tuple, g)) for g in variants}
                           for t, variants in data["conflicts"].items()}
        return state


def points(ticks, buy, price, point):
    if not ticks:
        return None
    if point <= 0 or price <= 0:
        raise ValueError("Invalid entry or point")
    path = []
    for row in ticks:
        bid, ask = Decimal(row[1]), Decimal(row[2])
        if bid <= 0 or ask < bid:
            raise ValueError("Invalid quote")
        path.append((bid-price if buy else price-ask)/point)
    return round(float(max(0, -min(path))), 6), round(float(max(0, max(path))), 6)


def replay(reference, at, prefix, *, recover=True, restart=True):
    """Split at a group, optionally restart, read the right window three times."""
    start, end = reference[0][0], reference[-1][0]
    group = [r for r in reference if r[0] == at]
    if not 0 < prefix <= len(group):
        raise ValueError("Invalid boundary group size")
    left = [r for r in reference if r[0] < at] + group[:prefix]
    right = [r for r in reference if r[0] >= at]
    partial = at if prefix < len(group) else None
    if not recover:
        right = group[:prefix] + [r for r in reference if r[0] > at]
    history = []

    def record(state):
        visible = state.ticks()
        committed = state.ticks(committed=True)
        history.append(dict(accepted=len(visible), committed=len(committed),
                            waiting=len(visible)-len(committed), through=state.confirmed))

    state = TickWindow(start)
    state.push(start, at, left, partial_ms=partial)
    record(state)
    if restart:
        state = TickWindow.restore(state.checkpoint())
    for _ in range(3):
        state.push(at, end, right, partial_ms=None if recover else partial)
        record(state)
    return state, history


def fixture(extra):
    values = [(1, "100.00", "100.02"), (5000, "96.98", "97.00"),
              (7250, "99.90", "100.10"), (7250, "99.90", "100.50"),
              (10000, "98.78", "98.80")]
    if extra:
        values.insert(3, values[2])
    return values


def synthetic(extra):
    ref = fixture(extra)
    at = 7250
    size = 2 + int(extra)
    full = TickWindow(1)
    full.push(1, 10000, ref)
    labels = dict(zip(fixture(False), ["T1", "T2", "T3", "T4", "T5"]))

    def measure(seq):
        return points(seq, False, Decimal("100"), Decimal("0.01"))

    cases = {}
    for name, prefix, recover in [("overlap", size, True), ("restart", 1, True),
                                  ("truncated", size-1, True), ("unavailable", size-1, False)]:
        state, history = replay(ref, at, prefix, recover=recover, restart=name == "restart")
        actual = state.ticks()
        complete = state.confirmed == ref[-1][0] and not state.conflicts
        exact = digest(actual) == digest(full.ticks())
        expected = ref if recover else ref[:-2]+ref[-1:]
        if (actual != expected or exact != recover or complete != recover
                or state.confirmed != (10000 if recover else 7249)
                or measure(actual) != ((50, 300) if recover else (10, 300))):
            raise AssertionError(f"Unverified {name} case")
        cases[name] = dict(before=[labels[r] for r in ref[2:2+prefix]],
                           after=[labels[r] for r in state.groups[at]],
                           history=history, same_multiplicity=Counter(ref) == Counter(actual),
                           same_hash=exact, observed=measure(actual),
                           full=measure(actual) if complete else None)
    # Negative controls. Timestamp-only skips the rest of a cut group.
    # Row-level deduplication collapses a legitimate identical second occurrence.
    for name, bad in (("time_only", ref[:3]+[r for r in ref if r[0] > at]),
                      ("set", list(dict.fromkeys(ref[:3]+ref[2:])))):
        cases[name] = dict(n=len(bad), observed=measure(bad), same_hash=digest(bad) == digest(ref))
    # In this fixture each point costs exactly 1 USD for the full position.
    path = [int((Decimal("100")-Decimal(r[2]))*100) for r in ref]
    drawdown = max(max([0]+path[:i+1])-value for i, value in enumerate(path))
    return dict(n=len(ref), hash=digest(ref), path_usd=path, drawdown_usd=drawdown, cases=cases)


def saved(warmup, load, earlier=None):
    def snapshot(file):
        bounds = None
        complete = False
        streams = {}
        for r in rows(file):
            if r[0] == "start":
                if bounds is not None or r[5:7] != ["EURUSD", "GBPUSD"]:
                    raise ValueError("Unexpected symbols or multiple snapshots")
                bounds = tuple(map(int, r[7:9]))
            elif r[0] == "reference":
                complete = r[1:] == ["true", "true"]
            elif r[0] == "tick":
                streams.setdefault((r[1], "warm"+r[2]), []).append((int(r[3]), *r[4:]))
        if not bounds or not complete:
            raise ValueError("Missing range or incomplete reference")
        return bounds, streams

    bounds, streams = snapshot(warmup)
    for r in rows(load):
        streams.setdefault((r[1], "load"+r[0]), []).append((int(r[2]), *r[3:]))
    previous = None
    if earlier:
        old_bounds, previous = snapshot(earlier)
        if old_bounds != bounds:
            raise ValueError("Incompatible reference ranges")
    output = {}
    for i, symbol in enumerate(("EURUSD", "GBPUSD")):
        key = str(i)
        ref = streams[key, "warm0"]
        groups = Counter(t[0] for t in ref)
        shared = [t for t, count in groups.items() if count > 1]
        entry = ref[0]

        def metrics(seq):
            return [points(seq, buy, Decimal(entry[2 if buy else 1]), Decimal("0.00001"))
                    for buy in (True, False)]

        comparisons = {}
        for label in ("warm250", "warm1000", "load1", "load2", "load5"):
            sample = streams[key, label]
            comparisons[label] = (Counter(sample) == Counter(ref) and digest(sample) == digest(ref)
                                  and metrics(sample) == metrics(ref))
        cuts = 0
        for t in shared:
            for n in range(1, groups[t]+1):
                state, history = replay(ref, t, n)
                if (state.ticks(committed=True) != ref or history[-1]["waiting"]
                        or metrics(state.ticks()) != metrics(ref)):
                    raise AssertionError("Boundary replay changed the reference")
                cuts += 1
        info = dict(n=len(ref), shared_ms=len(shared), identical_rows=len(ref)-len(set(ref)),
                    comparisons=comparisons, replay_checks=cuts, buy_sell=metrics(ref))
        if earlier:
            old = previous[key, "warm0"]
            left, right = bounds
            state = TickWindow(left)
            for seq in (old, ref):
                state.push(left, right, seq)
            info["earlier"] = dict(conflicting_ms=len(state.conflicts),
                                   **compare_stream(old, ref))
        output[symbol] = info
    return output


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--warmup", type=Path)
    cli.add_argument("--load", type=Path)
    cli.add_argument("--earlier", type=Path)
    args = cli.parse_args()
    result = {"synthetic": [synthetic(False), synthetic(True)]}
    if args.warmup or args.load or args.earlier:
        if not (args.warmup and args.load):
            cli.error("Supply both WARM-01 and LOAD-02 files")
        result["saved"] = saved(args.warmup, args.load, args.earlier)
    print(json.dumps(result, indent=2))
