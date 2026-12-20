"""ADAPT-01. In-memory control: contiguous int32 quotes, with or without a minute index."""
import gc
import json
from time import perf_counter_ns, process_time_ns
import tracemalloc

import numpy as np

from adaptive_excursions import Archive, MINUTE, Reader
from adaptive_report import PRIVATE, RANGES, cases


class Packed:
    def __init__(self, feed):
        t = perf_counter_ns()
        self.stamps = feed.times[0]
        self.prices = [np.rint(feed.data[0][name]/feed.point).astype("i4") for name in ("bid", "ask")]
        self.setup_ms = (perf_counter_ns()-t)/1e6
        t = perf_counter_ns()
        slot = self.stamps//MINUTE
        at = np.flatnonzero(np.r_[True, slot[1:] != slot[:-1]])
        self.minutes = slot[at]*MINUTE
        self.bounds = [(np.minimum.reduceat(q, at), np.maximum.reduceat(q, at)) for q in self.prices]
        self.index_ms = (perf_counter_ns()-t)/1e6
        self.quote_bytes = self.stamps.nbytes+sum(q.nbytes for q in self.prices)
        self.index_bytes = self.minutes.nbytes+sum(a.nbytes+b.nbytes for a,b in self.bounds)

    def evaluate(self, case, threshold):
        start, stop, side = case.start, case.stop, case.sell
        if start >= stop or start < self.stamps[0] or stop > self.stamps[-1]+1:
            raise ValueError("Outside archive")
        i, j = self.stamps.searchsorted(start), self.stamps.searchsorted(stop)
        if i >= j:
            return None
        prices = self.prices[side]
        left, right = -(-start//MINUTE)*MINUTE, stop//MINUTE*MINUTE
        if threshold is None or stop-start < threshold or left >= right:
            lo, hi = prices[i:j].min(), prices[i:j].max()
        else:
            m, n = self.minutes.searchsorted(left), self.minutes.searchsorted(right)
            if n == m:
                lo, hi = prices[i:j].min(), prices[i:j].max()
            else:
                lows, highs = self.bounds[side]
                lo, hi = lows[m:n].min(), highs[m:n].max()
                for x,y in ((i,self.stamps.searchsorted(left)), (self.stamps.searchsorted(right),j)):
                    if y>x:
                        lo, hi = min(lo, prices[x:y].min()), max(hi, prices[x:y].max())
        adverse, favorable = ((int(hi)-case.entry, case.entry-int(lo)) if side
                              else (case.entry-int(lo), int(hi)-case.entry))
        return max(0, adverse), max(0, favorable)


def run():
    packed, batches, truth = [], [], []
    for i, symbol in enumerate(("EURUSD","GBPUSD","USDJPY")):
        with np.load(PRIVATE/(symbol+".npz"), allow_pickle=False) as data:
            feed = Archive(data["ticks"], {n:data[f"m{n}"] for n in (1,5,15,60)}, float(data["point"]))
        packed.append(Packed(feed))
        batch = cases(feed, 1220+i, 48)
        batches.append(batch)
        reader = Reader(feed, "resident")
        truth.append([[reader.measure(c)[:2] for c in group] for group in batch])
        del reader, feed

    def query(threshold):
        ms, cpu, results = [], process_time_ns(), []
        for k in range(len(RANGES)):
            t = perf_counter_ns()
            values = [[p.evaluate(c, threshold) for c in groups[k]] for p,groups in zip(packed,batches)]
            ms.append((perf_counter_ns()-t)/1e6)
            results.append(values)
        cpu = (process_time_ns()-cpu)/1e6
        if any(v != ref[k] for k, row in enumerate(results) for v,ref in zip(row,truth)):
            raise ValueError("Inconsistent quote path")
        return [sum(ms), cpu, *ms]

    modes = [("packed",None), ("indexed",0), ("hybrid",240*MINUTE)]
    stats = {k:[] for k,_ in modes}
    for _, threshold in modes:
        query(threshold)
    for i in range(15):
        for name, threshold in modes[i%3:]+modes[:i%3]:
            stats[name].append(query(threshold))
    result = {k:sum(getattr(p,k) for p in packed)
              for k in ("quote_bytes","index_bytes","setup_ms","index_ms")}
    for name, threshold in modes:
        gc.collect()
        tracemalloc.start()
        query(threshold)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result[name] = dict(median_ms=np.median(stats[name],axis=0).round(3).tolist(),
                            wall_range_ms=np.round(np.percentile(np.asarray(stats[name])[:,0],[0,100]),3).tolist(),
                            peak_bytes=peak)
    return result


if __name__ == "__main__":
    report = run()
    (PRIVATE/"packed.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(report)
