"""TICKS-19. Absolute timer deadlines in a process independent of the ten readers."""
from contextlib import contextmanager
import json
from math import ceil
from multiprocessing import get_context
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

from stage_report import check
from tick_fanout import hashes, metrics, prepare, run, trial

PERIOD = 10_000_000
COMMON = 1_500_000_000
IDLE = 6_000_000_000
# Each limit appears once at each position, and each ordered transition once.
ORDERS = ((0, 2, 10, 4), (2, 4, 0, 10), (4, 10, 2, 0), (10, 0, 4, 2))


def observe(pipe):
    try:
        pipe.send("ready")
        zero = pipe.recv()
        if zero is None:
            return
        wakes = []
        duration = None
        due = PERIOD
        while True:
            elapsed = perf_counter_ns() - zero
            while elapsed < due:
                sleep((due-elapsed)/1e9)
                elapsed = perf_counter_ns() - zero
            wakes.append(elapsed)
            due = (elapsed//PERIOD + 1)*PERIOD
            if duration is None and pipe.poll():
                duration = pipe.recv()
            if duration is not None and due > duration:
                pipe.send(wakes)
                return
            check(elapsed < 155_000_000_000, "Observer deadline exceeded")
    except EOFError:
        pass
    finally:
        pipe.close()


@contextmanager
def probe():
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    proc = ctx.Process(target=observe, args=(child,))
    proc.start()
    child.close()
    try:
        check(parent.poll(30) and parent.recv() == "ready", "Observer did not start")
        yield parent
        proc.join(10)
        check(proc.exitcode == 0, "Observer failed")
    finally:
        parent.close()
        if proc.is_alive():
            proc.terminate()
            proc.join()
        proc.close()


def delays(wakes, duration_ns, period=PERIOD):
    """Charge lateness to the oldest due slot and skip expired subsequent slots."""
    check(period > 0 and duration_ns >= period, "Insufficient observation")
    slots = duration_ns//period
    due = 1
    late = []
    skipped = 0
    for wake in wakes:
        if due > slots:
            break
        check(wake >= due*period, "Early or duplicate wake")
        late.append(wake - due*period)
        last = min(slots, wake//period)
        skipped += last-due
        due = last+1
    check(due == slots+1 and len(late)+skipped == slots, "Incomplete timer trace")
    return late, skipped


def stats(batches):
    late = sorted(value for values, _ in batches for value in values)
    missed = sum(skips for _, skips in batches)
    check(late, "No scheduled samples")
    return dict(slots=len(late)+missed, wakes=len(late), skipped=missed,
                above_5ms=sum(v >= 5_000_000 for v in late),
                p95_ms=late[ceil(.95*len(late))-1]/1e6, max_ms=late[-1]/1e6)


def measure(folder, templates, limit, reference):
    with probe() as pipe:
        if limit:
            timing = trial(folder, templates, limit, reference, observer=pipe)
            check(timing["concurrency"] == limit, "Requested concurrency not reached")
        else:
            timing = run([t[0] for t in templates], 0, observer=pipe, idle_ns=IDLE)
            check(all(hashes(files) == original for files, _, _, original in templates),
                  "Idle control changed files")
    trace = timing.pop("observed")
    duration = trace["duration_ns"]
    check(duration >= COMMON, "Recovery shorter than comparison window")
    common = delays(trace["wakes"], COMMON)
    full = delays(trace["wakes"], duration)
    sample = dict(limit=limit, startup_ms=timing["startup_ms"], elapsed_ms=duration/1e6,
                  common=stats([common]), full=stats([full]))
    if limit:
        sample.update({k: metrics(timing)[k] for k in ("first", "cpu", "cores")})
    return sample, common, full


def report():
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        templates = prepare(folder, 10)
        reference = {}
        series = {k: [] for k in ORDERS[0]}
        for i, order in enumerate(ORDERS):
            for limit in order:
                series[limit].append(measure(folder/f"trial-{i}-{limit}", templates, limit, reference))
        check(len(reference) == 10, "Incomplete verification")
        result = {}
        for limit, runs in series.items():
            samples, common, full = zip(*runs)
            result[limit] = dict(common=stats(common), full=stats(full),
                                 medians={k: median(s[k] for s in samples)
                                          for k in samples[0] if k not in ("limit", "common", "full")},
                                 runs=samples)
        return dict(logical=os.process_cpu_count() if hasattr(os, "process_cpu_count") else os.cpu_count(),
                    period_ms=PERIOD/1e6, common_ms=COMMON/1e6, results=result)


if __name__ == "__main__":
    print(json.dumps(report()))
