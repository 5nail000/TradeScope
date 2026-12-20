"""ADAPT-02. No MT5 connection. Repeat the paired queries with timestamps and ordinals."""
import gc
import json
from time import perf_counter_ns, process_time_ns
import tracemalloc

import numpy as np

from adaptive_excursions import Archive, MINUTE
from adaptive_hits import first_hits
from adaptive_packed import Packed
from adaptive_report import PRIVATE, RANGES, cases

METHODS = {"full": None, "index": 0, "hybrid": 240*MINUTE}


def run():
    feeds, groups = [], []
    for i, symbol in enumerate(("EURUSD", "GBPUSD", "USDJPY")):
        with np.load(PRIVATE/(symbol+".npz"), allow_pickle=False) as data:
            feed = Archive(data["ticks"], {n: data[f"m{n}"] for n in (1,5,15,60)}, float(data["point"]))
        feeds.append(Packed(feed))
        groups.append(cases(feed, 1220+i, 48))
        del feed
    bins = [[(p, c) for p, batch in zip(feeds, groups) for c in batch[k]] for k in range(len(RANGES))]

    def query(mode):
        threshold = METHODS[mode]
        cpu, times, out = process_time_ns(), [], []
        for batch in bins:
            start = perf_counter_ns()
            out.extend(first_hits(p, c, threshold) for p, c in batch)
            times.append((perf_counter_ns()-start)/1e6)
        return out, [sum(times), (process_time_ns()-cpu)/1e6, *times]

    expected, _ = query("full")
    stats = dict(cases=len(expected), hits=0, zero=0, repeated=0, later_minute=0,
                 same_ms_group=0, nonfirst_ordinal=0, indexed_cases=len(bins[-1])+len(bins[-2]))
    for (p,c), result in zip((pair for batch in bins for pair in batch), expected, strict=True):
        t, q = p.stamps, p.prices[c.sell]
        i, j = t.searchsorted(c.start), t.searchsorted(c.stop)
        # Separate check by equality search, not by using the index or argmin/argmax.
        path = q[i:j]
        for hit, side in zip(result, (1,-1) if c.sell else (-1,1)):
            price = int(path.max() if side > 0 else path.min())
            size = max(0, side*(price-c.entry))
            if hit.points != size:
                raise ValueError("Magnitude mismatch")
            if not size:
                stats["zero"] += 1
                if any(x is not None for x in (hit.price_points,hit.ms,hit.ordinal,hit.index)):
                    raise ValueError("Unexpected zero timestamp")
                continue
            at = np.flatnonzero(path == price)
            k = i+at[0]
            ordinal = 0
            while k-ordinal > 0 and t[k-ordinal-1] == t[k]:
                ordinal += 1
            if (hit.index,hit.ms,hit.ordinal,hit.price_points) != (at[0],t[k],ordinal,price):
                raise ValueError("First occurrence mismatch")
            stats["hits"] += 1
            stats["repeated"] += int(len(at)>1)
            stats["later_minute"] += int(t[i+at[-1]]//MINUTE != t[k]//MINUTE)
            stats["same_ms_group"] += int(ordinal>0 or (k+1 < len(t) and t[k+1]==t[k]))
            stats["nonfirst_ordinal"] += int(ordinal>0)

    order = list(METHODS)
    samples = {mode:[] for mode in order}
    for mode in order:
        if query(mode)[0] != expected:
            raise ValueError("Warm-up mismatch")
    for run_no in range(15):
        for mode in order[run_no%3:]+order[:run_no%3]:
            actual, values = query(mode)
            if actual != expected:
                raise ValueError("Indexed result mismatch")
            samples[mode].append(values)
            del actual
    for mode in order:
        gc.collect()
        tracemalloc.start()
        query(mode)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        arr = np.asarray(samples[mode])
        stats[mode] = dict(median_ms=np.median(arr,axis=0).round(3).tolist(),
                           wall_range_ms=np.percentile(arr[:,0],[0,100]).round(3).tolist(),
                           peak_bytes=peak)
    return stats


if __name__ == "__main__":
    report = run()
    (PRIVATE/"hits.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(report)
