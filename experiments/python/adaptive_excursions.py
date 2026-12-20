"""ADAPT-01. Price excursions against a fixed, ordered quote archive, in integer points."""
from dataclasses import dataclass
from time import perf_counter_ns

import numpy as np

MINUTE = 60_000
METHODS = ("full", "resident", "native", "m1", "dual")
DUAL = np.dtype([("time", "i8"), ("bid_lo", "i4"), ("bid_hi", "i4"),
                 ("ask_lo", "i4"), ("ask_hi", "i4")])


@dataclass(frozen=True)
class Case:
    start: int  # first included ms
    stop: int   # first excluded ms
    entry: int  # integer points
    sell: bool


def chunks(start, stop, coarse):
    """Cover [start,stop) once. A zero width denotes a tick request."""
    if stop <= start:
        raise ValueError("Invalid interval")
    left = -(-start // MINUTE) * MINUTE
    right = stop // MINUTE * MINUTE
    if left >= right:
        yield 0, start, stop
        return
    if left > start:
        yield 0, start, left
    width = coarse * MINUTE
    a, b = -(-left // width) * width, right // width * width
    if coarse == 1 or a >= b:
        yield 1, left, right
    else:
        if left < a:
            yield 1, left, a
        yield coarse, a, b
        if b < right:
            yield 1, b, right
    if right < stop:
        yield 0, right, stop


def width(ms):
    minutes = ms // MINUTE
    return 60 if minutes >= 1440 else 15 if minutes >= 240 else 5 if minutes >= 60 else 1


def aggregate(ticks, point, minutes=1):
    """One range per populated bucket, based only on Bid/Ask, never Last."""
    times = (ticks["time_msc"] // (MINUTE * minutes)) * (60 * minutes)
    idx = np.flatnonzero(np.r_[True, times[1:] != times[:-1]])
    result = np.empty(len(idx), dtype=DUAL)
    result["time"] = times[idx]
    for name in ("bid", "ask"):
        values = np.rint(ticks[name] / point)
        if np.any((values < 1) | (values > np.iinfo("i4").max)):
            raise ValueError("Price out of range")
        result[name+"_lo"] = np.minimum.reduceat(values, idx)
        result[name+"_hi"] = np.maximum.reduceat(values, idx)
    return result


class Archive:
    def __init__(self, ticks, bars, point):
        self.point = point
        if not np.isfinite(point) or point <= 0 or not len(ticks):
            raise ValueError("Bad point or empty feed")
        if (np.any(np.diff(ticks["time_msc"]) < 0) or np.any(ticks["bid"] <= 0)
                or np.any(ticks["bid"] > ticks["ask"])
                or not all(np.isfinite(ticks[k]).all() for k in ("bid", "ask"))):
            raise ValueError("Invalid feed")
        self.data = {0: ticks, **bars}
        start = perf_counter_ns()
        self.data[-1] = aggregate(ticks, point)
        self.index_ms = (perf_counter_ns()-start)/1e6
        # Reject any Bid bar inconsistent with the reference, including a missing time.
        for n in (1, 5, 15, 60):
            src = self.data[n]
            truth = self.data[-1] if n == 1 else aggregate(ticks, point, n)
            if (not np.array_equal(src["time"], truth["time"])
                    or not np.array_equal(np.rint(src["low"]/point), truth["bid_lo"])
                    or not np.array_equal(np.rint(src["high"]/point), truth["bid_hi"])
                    or np.any(src["spread"] < 0)):
                raise ValueError("Incompatible Bid archive")
        self.times = {k: np.ascontiguousarray(v["time"] * 1000 if k else v["time_msc"])
                      for k, v in self.data.items()}


class Reader:
    def __init__(self, archive, mode):
        if mode not in METHODS:
            raise ValueError("Unknown method")
        self.archive, self.mode = archive, mode
        self.payload = self.calls = self.tick_count = self.bar_count = 0

    def bounds(self, key, start, stop, sell):
        times = self.archive.times[key]
        i, j = times.searchsorted(start), times.searchsorted(stop)
        self.calls += 1
        if i == j:
            return None
        rows = self.archive.data[key][i:j]
        self.payload += rows.nbytes
        if self.mode != "resident":
            # Simulate the allocation of an independent array returned by a range read.
            rows = np.frombuffer(rows.tobytes(), dtype=rows.dtype)
        if key == 0:
            self.tick_count += len(rows)
            q = rows["ask" if sell else "bid"]
            return round(float(q.min())/self.archive.point), round(float(q.max())/self.archive.point)
        self.bar_count += len(rows)
        if key == -1:
            side = "ask" if sell else "bid"
            return int(rows[side+"_lo"].min()), int(rows[side+"_hi"].max())
        if sell:
            spread = rows["spread"]
            lo = (np.rint(rows["low"]/self.archive.point)+spread).min()
            hi = (np.rint(rows["high"]/self.archive.point)+spread).max()
            return int(lo), int(hi)
        return (round(float(rows["low"].min())/self.archive.point),
                round(float(rows["high"].max())/self.archive.point))

    def measure(self, case):
        a, b, sell = case.start, case.stop, case.sell
        times = self.archive.times[0]
        if a >= b or a < times[0] or b > times[-1]+1:
            raise ValueError("Outside archive")
        if self.mode in ("full", "resident"):
            plan = ((0, a, b),)
        else:
            plan = chunks(a, b, width(b-a) if self.mode == "native" else 1)
        low = high = None
        approximate = False
        for n, x, y in plan:
            key = -1 if n and self.mode == "dual" else n
            pair = self.bounds(key, x, y, sell)
            if pair is None:
                continue
            approximate |= bool(sell and key > 0)
            low = pair[0] if low is None else min(low, pair[0])
            high = pair[1] if high is None else max(high, pair[1])
        if low is None:
            return None
        adverse, favorable = ((high-case.entry, case.entry-low) if sell
                              else (case.entry-low, high-case.entry))
        return max(0, adverse), max(0, favorable), approximate
