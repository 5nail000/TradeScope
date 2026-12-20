"""ADAPT-01. Paired, offline, stratified queries over each private quote archive."""
import argparse
import gc
import json
from pathlib import Path
from time import perf_counter_ns, process_time_ns
import tracemalloc

import numpy as np
from adaptive_excursions import Archive, Case, METHODS, Reader

PRIVATE = Path(__file__).resolve().parents[2]/"private"/"adaptive"
RANGES = [(15, 60), (60, 900), (900, 3600), (3600, 14400), (14400, 86400), (86400, 129600)]


def cases(feed, seed, size):
    rng = np.random.default_rng(seed)
    ts, ticks = feed.times[0], feed.data[0]
    groups = []
    for lo, hi in RANGES:
        rows = []
        while len(rows) < size * 2:
            span = int(rng.integers(lo*1000, hi*1000))
            i = int(rng.integers(0, ts.searchsorted(ts[-1]-span-1)))
            # The synthetic fill follows the last quote at its timestamp. The exit
            # precedes any quote at its timestamp. Do not lose same-ms duplicates.
            i = ts.searchsorted(ts[i], side="right")-1
            a, b = int(ts[i])+1, int(ts[i])+span
            if ts[i+1] >= b:
                continue
            for sell in (False, True):
                entry = round(float(ticks["bid" if sell else "ask"][i])/feed.point)
                rows.append(Case(a, b, entry, sell))
        groups.append(rows)
    return groups


def query(feeds, groups, mode):
    readers = [Reader(f, mode) for f in feeds]
    results, elapsed, cpu = [], [], []
    for k in range(len(RANGES)):
        start_cpu, start = process_time_ns(), perf_counter_ns()
        results.extend(reader.measure(row) for reader, batch in zip(readers, groups)
                       for row in batch[k])
        elapsed.append((perf_counter_ns()-start)/1e6)
        cpu.append((process_time_ns()-start_cpu)/1e6)
    return results, elapsed, sum(cpu), [sum(getattr(r, field) for r in readers)
                                      for field in ("payload", "calls", "tick_count", "bar_count")]


def errors(diff):
    delta = np.abs(diff)
    return dict(n=len(diff), exact=int((delta.max(axis=1) == 0).sum()),
                mean=np.round(delta.mean(axis=0), 3).tolist(),
                p95=np.percentile(delta, 95, axis=0, method="higher").tolist(),
                peak=delta.max(axis=0).tolist(),
                under_mae=int((diff[:, 0] < 0).sum()), over_mfe=int((diff[:, 1] > 0).sum()))


def run(size=48, repetitions=5):
    feeds, groups, sources = [], [], {}
    for i, symbol in enumerate(("EURUSD", "GBPUSD", "USDJPY")):
        with np.load(PRIVATE/(symbol+".npz"), allow_pickle=False) as data:
            ticks = data["ticks"]
            bars = {n: data[f"m{n}"] for n in (1, 5, 15, 60)}
            feed = Archive(ticks, bars, float(data["point"]))
            feeds.append(feed)
            groups.append(cases(feed, 1220+i, size))
            sources[symbol] = dict(ticks=len(ticks), minutes=len(bars[1]),
                                   input_bytes=ticks.nbytes, bar_bytes=sum(x.nbytes for x in bars.values()),
                                   dual_bytes=feed.data[-1].nbytes, dual_ms=round(feed.index_ms, 2),
                                   build=int(data["build"]))
    truth = np.array(query(feeds, groups, "full")[0], dtype=np.int64)
    stats = {m: [] for m in METHODS}
    for mode in METHODS:
        query(feeds, groups, mode)  # warm-up
    for i in range(repetitions):
        for mode in METHODS[i%len(METHODS):]+METHODS[:i%len(METHODS)]:
            results, ms, cpu, counts = query(feeds, groups, mode)
            stats[mode].append((sum(ms), cpu, *ms))
            del results
    report = dict(sources=sources, samples=len(truth), repeats=repetitions, methods={})
    for mode in METHODS:
        gc.collect()
        tracemalloc.start()
        results, _, _, counts = query(feeds, groups, mode)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result = np.array(results, dtype=np.int64)
        diff = result[:, :2]-truth[:, :2]
        if np.any(diff[result[:, 2] == 0]):
            raise ValueError("An unmarked result differs from ticks")
        timing = np.asarray(stats[mode])
        sell = diff[1::2]
        report["methods"][mode] = dict(
            wall_cpu_bins_ms=np.round(np.median(timing,axis=0), 3).tolist(),
            wall_range_ms=np.round([min(timing[:, 0]), max(timing[:, 0])], 2).tolist(),
            peak_bytes=peak, payload_calls_ticks_bars=counts, approximate=int(result[:, 2].sum()),
            buy=errors(diff[::2]), sell=errors(sell),
            sell_by_duration=[errors(d) for d in np.split(sell, len(RANGES))],
            sell_by_symbol=[errors(np.concatenate([d[i*size:(i+1)*size]
                            for d in np.split(sell, len(RANGES))])) for i in range(len(feeds))])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=48)
    parser.add_argument("--repeats", type=int, default=5)
    opts = parser.parse_args()
    result = run(opts.size, opts.repeats)
    (PRIVATE/"results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result["samples"], "cases", result["repeats"], "repeats")
    for mode, data in result["methods"].items():
        print(mode, data["wall_cpu_bins_ms"],data["peak_bytes"],data["payload_calls_ticks_bars"],
              data["approximate"],data["sell"])
