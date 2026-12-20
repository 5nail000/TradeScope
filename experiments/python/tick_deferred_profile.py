"""TICKS-16. Paired, isolated recovery of exact copies of the same reserved batch."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory

from stage_report import check
from tick_anchor_store import load
from tick_package import stage_batch
from tick_package_profile import SIZES, clone, inputs, prepare, run_phase, trace_reads, verify

MODES = ("recover", "deferred")


def hashes(files):
    return tuple(sha256(p.read_bytes()).digest() for p in files)


def pair(root, files, prefix, first, reverse, modes=MODES):
    original = hashes(files)
    values = {}
    outputs = []
    for mode in reversed(modes) if reverse else modes:
        copy = clone(files, root/mode)
        check(hashes(copy) == original, "Unequal input copies")
        values[mode] = run_phase(mode, copy)
        outputs.append(hashes(copy))
        verify(copy, prefix+2, first)
    check(outputs[0] == outputs[1] and hashes(files) == original, "File contents diverged")
    return values


def summarize(rows, modes=MODES):
    baseline, candidate = modes
    results = {}
    for prefix in sorted({r["prefix"] for r in rows}):
        subset = [r["times"] for r in rows if r["prefix"] == prefix]
        item = {}
        for mode in modes:
            times = [p[mode]["wall_ms"] for p in subset]
            item[mode] = {k: median(p[mode][k] for p in subset)
                          for k in ("wall_ms", "cpu_ms", "startup_ms", "peak")}
            item[mode]["range_ms"] = [min(times), max(times)]
        for field in ("wall_ms", "cpu_ms"):
            base = item[baseline][field]
            item["reduction_"+field] = 100*(1-item[candidate][field]/base) if base else None
        item["faster_pairs"] = sum(p[candidate]["wall_ms"] < p[baseline]["wall_ms"] for p in subset)
        results[prefix] = item
    return results


def profile(sizes=SIZES, rounds=3, *, shared=False):
    modes = ("deferred", "shared") if shared else MODES
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        first, fixtures = prepare(folder, sizes)
        a, b = inputs()
        for files in fixtures.values():
            stage_batch(files[2], (*files[:2], a), load(files[2]), (b, a))
        rows = []
        for i in range(rounds):
            k = i % len(sizes)
            for n in sizes[k:] + sizes[:k]:
                root = folder/f"pair-{i}-{n}"
                root.mkdir()
                reverse = (i + sizes.index(n)) % 2 == 1
                values = pair(root, fixtures[n], n, first, reverse, modes)
                rows.append(dict(prefix=n, times=values))
        return dict(results=summarize(rows, modes), samples=rows,
                    traces={m: trace_reads(m == "deferred", m == "shared") for m in modes})


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--shared-pages"]):
        raise SystemExit("Expected optional --shared-pages")
    print(json.dumps(profile(shared=len(sys.argv) > 1)))
