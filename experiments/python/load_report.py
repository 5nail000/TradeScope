"""Compare six consecutive five-minute LoadProbe phases without launching MT5."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import mean

from evidence import distribution, excursions

SPAN = 300_000
ACTIVE = {1, 2, 5}


def rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        yield from csv.reader(src, delimiter="\t")


def cpu_stats(samples):
    if len(samples) < 2:
        raise ValueError("No CPU coverage")
    a, b = samples[0], samples[-1]
    wall = b[0] - a[0]
    gaps = [y[0] - x[0] for x, y in zip(samples, samples[1:])]
    if (wall < SPAN - 5000 or min(gaps) <= 0 or a[1] < 1
            or any(s[1] != a[1] for s in samples)
            or any(y[2] < x[2] for x, y in zip(samples, samples[1:]))):
        raise ValueError("Inconsistent CPU sample interval")
    return dict(cpu_percent=round(100*(b[2]-a[2])/wall/a[1], 4),
                cpu_samples=len(samples), cpu_span_ms=wall, cores=a[1],
                max_sample_gap_ms=max(gaps),
                working_mib=round(max(s[3] for s in samples)/2**20, 2),
                private_mib=round(max(s[4] for s in samples)/2**20, 2))


def stats(values):
    return distribution(values, milliseconds=False)


def role_stats(samples, role, phase):
    # phase, elapsed ms, gap us, work us, count, errors, memory MB, connected, cursor
    if not samples or samples[0][1] > phase*SPAN+5000 or samples[-1][1] < (phase+1)*SPAN-5000:
        raise ValueError(f"Incomplete phase {phase}, role {role}")
    if any(s[1] // SPAN != phase for s in samples):
        raise ValueError("Incorrect clock or phase")
    gaps = [s[2] for s in samples if s[2]]
    period = 250000 if role == 1 else 100000
    return dict(n=len(samples), interval_us=stats(gaps),
                late_us=stats(max(0, v-period) for v in gaps),
                double_period=sum(v >= 2*period for v in gaps),
                work_us=stats(s[3] for s in samples), first_work_us=samples[0][3],
                records=sum(s[4] for s in samples), errors=sum(s[5] for s in samples),
                memory_mb=max(s[6] for s in samples), offline=sum(not s[7] for s in samples),
                cursor=samples[-1][8])


def compare_stream(reference, replay):
    # Keep raw equality separate from matching price paths across snapshots.
    def no_flags(r):
        return tuple(r[:4] + r[5:])

    def path(seq):
        if not seq:
            return None
        prices = [(float(r[1]), float(r[2])) for r in seq]
        if any(b <= 0 or a < b for b, a in prices):
            return None
        return [excursions(prices, True, float(reference[0][2]), .00001),
                excursions(prices, False, float(reference[0][1]), .00001)]

    counts = [Counter(map(no_flags, seq)) for seq in (reference, replay)]
    common = counts[0] & counts[1]
    def aligned(seq):
        left = common.copy()
        for r in seq:
            key = no_flags(r)
            if left[key]:
                yield r
                left[key] -= 1

    a, b = list(aligned(reference)), list(aligned(replay))
    same_order = list(map(no_flags, a)) == list(map(no_flags, b))
    flags = Counter(int(x[4]) ^ int(y[4]) for x, y in zip(a, b)) if same_order else None
    expected, actual = path(reference), path(replay)
    return dict(reference=len(reference), actual=len(replay), equal=reference == replay,
                missing=(counts[0]-counts[1]).total(), extra=(counts[1]-counts[0]).total(),
                common_order=same_order, flags_xor=flags, points=actual,
                same_excursions=expected is not None and actual == expected)


def tick_comparison(ref, recorded, phase):
    if set(ref) != {0, 1} or not all(ref.values()):
        raise ValueError("Incomplete independent reference")
    return {str(k): compare_stream(v, recorded.get((phase, k), []))
            for k, v in ref.items()}


def report(folder, cpu, reference, phases_done=6):
    if not 2 <= phases_done <= 6:
        raise ValueError("Expected two to six full phases")
    ref, ticks, samples = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in rows(reference):
        if r[0] == "tick" and r[2] == "0":
            ref[int(r[1])].append(r[3:])
    for r in rows(folder / "replay.tsv"):
        phase, sym = map(int, r[:2])
        if phase not in ACTIVE or sym not in (0, 1):
            raise ValueError("Unexpected replay")
        ticks[phase, sym].append(r[2:])
    for r in list(rows(cpu))[1:]:
        data = tuple(map(int, r))
        samples[data[0] // SPAN].append(data)
    phases = [dict(phase=i, active=i in ACTIVE, **cpu_stats(samples[i])) for i in range(phases_done)]
    builds = set()
    normal_end = True
    pooled = defaultdict(list)
    for role in range(10):
        stream = list(rows(folder / f"load_{role}.tsv"))
        ended = stream[-1][0] == "end"
        normal_end &= ended
        if stream[0][:2] != ["ready", str(role)] or (phases_done == 6 and not ended):
            raise ValueError(f"Unfinished role {role}")
        builds.add(int(stream[0][3]))
        groups = defaultdict(list)
        for r in stream[1:-1] if ended else stream[1:]:
            if r[0] != "sample" or len(r) != 10:
                raise ValueError("Malformed sample")
            groups[int(r[1])].append(tuple(map(int, r[1:])))
        if not ended and phases_done not in groups:
            raise ValueError(f"Unconfirmed end of phase for role {role}")
        for i, phase in enumerate(phases):
            summary = role_stats(groups[i], role, i)
            name = "control" if role == 0 else "probe" if role == 1 else "workers"
            pooled[phase["active"], name].extend(groups[i])
            if role == 0:
                phase["control"] = summary
            elif role == 1:
                phase["probe"] = summary
                if phase["active"]:
                    phase["ticks"] = tick_comparison(ref, ticks, i)
            else:
                phase.setdefault("workers", []).append(summary)
    if len(builds) != 1:
        raise ValueError("Build changed")
    for p in phases:
        roles = [p["control"], p["probe"], *p["workers"]]
        p["errors"] = sum(r["errors"] for r in roles)
        p["offline"] = sum(r["offline"] for r in roles)
        p["complete"] = (not p["errors"] and not p["offline"]
                         and p["probe"]["cursor"] == (SPAN if p["active"] else 0)
                         and p["probe"]["records"] == sum(t["actual"] for t in p.get("ticks", {}).values()))
    delta = (mean(p["cpu_percent"] for p in phases if p["active"]) -
             mean(p["cpu_percent"] for p in phases if not p["active"]))
    repeated = sorted(i for i in ACTIVE if i < phases_done)
    modes = {}
    for active, label in ((False, "baseline"), (True, "replay")):
        subset = [p for p in phases if p["active"] == active]
        modes[label] = dict(cpu_percent=round(mean(p["cpu_percent"] for p in subset), 4))
        for name in ("control", "probe", "workers"):
            group = pooled[active, name]
            period = 250000 if name == "probe" else 100000
            modes[label][name] = dict(n=len(group), work_us=stats(s[3] for s in group),
                                       interval_us=stats(s[2] for s in group if s[2]),
                                       late_us=stats(max(0, s[2]-period) for s in group if s[2]))
    return dict(build=builds.pop(), phases=phases, cpu_delta_pp=round(delta, 4),
                modes=modes,
                complete=phases_done == 6 and normal_end and all(p["complete"] for p in phases),
                exact_reference=all(t["equal"] for p in phases for t in p.get("ticks", {}).values()),
                identical_replays=(all(ticks[i, k] == ticks[1, k] for i in repeated for k in ref)
                                   if len(repeated) > 1 else None))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "cpu", "reference"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--phases-done", type=int, default=6,
                        help="Use only complete initial phases after interruption")
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
