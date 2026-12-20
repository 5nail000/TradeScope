"""TICKS-18. Fixed resident workers, bounded recovery of independent synthetic journals."""
from contextlib import closing
from dataclasses import replace
import json
from multiprocessing import get_context
from multiprocessing.connection import wait
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns, sleep

from stage_report import check
from tick_anchor_store import load, provision
from tick_anchors_report import start
from tick_deferred_profile import hashes
from tick_package import InvalidPackage, recover, stage_batch
from tick_package_profile import clone, inputs, verify
from tick_recovery import connect


def working_set_reader(processes):
    """Sample current resident sets together, never sum individual lifetime peaks."""
    if sys.platform.startswith("linux"):
        paths = [Path(f"/proc/{p.pid}/statm") for p in processes]
        page = os.sysconf("SC_PAGE_SIZE")
        return lambda: sum(int(path.read_text().split()[1]) * page for path in paths)
    if sys.platform != "win32":
        raise RuntimeError("Working-set sampling requires Windows or Linux")
    import ctypes as c
    from ctypes import wintypes as w

    class Counters(c.Structure):
        _fields_ = [("size", w.DWORD), ("faults", w.DWORD), ("peak", c.c_size_t),
                    ("current", c.c_size_t), ("rest", c.c_size_t * 6)]

    info = c.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    info.argtypes = [w.HANDLE, c.POINTER(Counters), w.DWORD]
    info.restype = w.BOOL
    counters = Counters()
    counters.size = c.sizeof(counters)

    def sample():
        total = 0
        for proc in processes:
            if not info(proc.sentinel, c.byref(counters), counters.size):
                raise c.WinError(c.get_last_error())
            total += counters.current
        return total

    return sample


def worker(pipe, files):
    try:
        pipe.send("ready")
        if pipe.recv() != "start":
            return
        begin, cpu = perf_counter_ns(), process_time_ns()
        try:
            state = recover(*files, defer_verdict=True)
        except InvalidPackage:
            state = "invalid"
        cpu = process_time_ns() - cpu
        pipe.send((state, begin, perf_counter_ns(), cpu))
        pipe.recv()  # remain resident until the last instrument finishes
    except EOFError:
        pass
    finally:
        pipe.close()


def run(jobs, limit, *, observer=None, idle_ns=0):
    check((1 <= limit <= len(jobs) and idle_ns == 0) or
          (limit == 0 and jobs and observer is not None and 0 < idle_ns < 120_000_000_000),
          "Bad limit")
    ctx = get_context("spawn")
    procs, pipes = [], []
    launch = perf_counter_ns()
    try:
        for files in jobs:
            parent, child = ctx.Pipe()
            proc = ctx.Process(target=worker, args=(child, files))
            proc.start()
            child.close()
            procs.append(proc)
            pipes.append(parent)
        for pipe in pipes:
            check(pipe.poll(60) and pipe.recv() == "ready", "Worker not ready")
        startup = perf_counter_ns()-launch
        sample = working_set_reader(procs)
        initial = peak = sample()
        active = {}
        next_id, readings = 0, 0
        rows = [None]*len(jobs) if limit else []
        zero = last = perf_counter_ns()
        if observer is not None:
            observer.send(zero)
        latest_end = zero
        largest_gap = 0
        while active or next_id < len(rows) or last-zero < idle_ns:
            while next_id < len(rows) and len(active) < limit:
                pipe = pipes[next_id]
                pipe.send("start")
                active[pipe] = next_id
                next_id += 1
            if not active:
                sleep(.02)
            for pipe in wait(list(active), timeout=.02) if active else ():
                key = active.pop(pipe)
                state, begin, end, cpu = pipe.recv()
                check(zero <= begin <= end and cpu >= 0, "Inconsistent worker clock")
                latest_end = max(latest_end, end)
                rows[key] = dict(state=state, start_ms=(begin-zero)/1e6,
                                 end_ms=(end-zero)/1e6, cpu_ms=cpu/1e6)
            peak = max(peak, sample())
            now = perf_counter_ns()
            readings += 1
            largest_gap = max(largest_gap, now-last)
            last = now
            check(now-zero < 120_000_000_000, "Recovery timeout")
        observed = None
        if observer is not None:
            duration = idle_ns or latest_end-zero
            observer.send(duration)
            check(observer.poll(30), "Observer timeout")
            observed = dict(duration_ns=duration, wakes=observer.recv())
        for pipe in pipes:
            pipe.send("stop")
        for proc in procs:
            proc.join(10)
            check(proc.exitcode == 0, "Worker failed")
        concurrency = max((sum(r["start_ms"] <= t < r["end_ms"] for r in rows)
                           for t in (r["start_ms"] for r in rows)), default=0)
        check(concurrency <= limit, "Limit exceeded")
        result = dict(startup_ms=startup/1e6, initial_bytes=initial, peak_bytes=peak,
                      readings=readings, gap_ms=largest_gap/1e6, concurrency=concurrency, rows=rows)
        if observed is not None:
            result["observed"] = observed
        return result
    finally:
        for pipe in pipes:
            pipe.close()
        for proc in procs:
            if proc.is_alive():
                proc.terminate()
                proc.join()
            proc.close()


def prepare(folder, count):
    templates = []
    for i in range(count):
        name = f"S{i:02}"
        a, b = [replace(s, symbol=name, role=i, assignment=f"{i+1:064X}") for s in inputs()]
        journal = start(folder, name, a)
        proof = folder/(name+"-proof.sqlite")
        old = provision(proof, journal)
        stage_batch(proof, journal, old, (b, a))
        files = (*journal[:2], proof)
        templates.append((files, old.anchor.seal, (a, b), hashes(files)))
    return templates


def trial(folder, templates, limit, reference, bad=None, *, observer=None):
    folder.mkdir()
    jobs = []
    for i, (original, _, _, expected) in enumerate(templates):
        copy = clone(original, folder/str(i))
        check(hashes(copy) == expected, "Input changed")
        if i == bad:
            with closing(connect(copy[2])) as db, db:
                db.execute("UPDATE package SET body=substr(body,1,length(body)-1)")
            damaged = hashes(copy)
        jobs.append(copy)
    timing = run(jobs, limit, observer=observer)
    for i, (files, row) in enumerate(zip(jobs, timing["rows"], strict=True)):
        if i == bad:
            check(row["state"] == "invalid" and hashes(files) == damaged
                  and load(files[2]).pending is not None, "Damaged input admitted or changed")
            continue
        check(row["state"] == "recovered", "Unexpected failure")
        _, first, sources, _ = templates[i]
        result = hashes(files)
        if i not in reference:
            verify(files, 3, first, sources=sources)
            reference[i] = result
        check(result == reference[i], "Output differs from verified reference")
    return timing


def metrics(run):
    times = sorted(r["end_ms"] for r in run["rows"] if r["state"] == "recovered")
    check(times, "No successful recoveries")
    cpu = sum(r["cpu_ms"] for r in run["rows"])
    elapsed = max(r["end_ms"] for r in run["rows"])
    return dict(first=times[0], median=median(times), last=times[-1], total=elapsed,
                cpu=cpu, cores=cpu/elapsed, initial=run["initial_bytes"]/2**20,
                peak=run["peak_bytes"]/2**20, growth=(run["peak_bytes"]-run["initial_bytes"])/2**20,
                startup=run["startup_ms"])


def report(count=10, rounds=3, limits=(2, 10)):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        templates = prepare(folder, count)
        reference, runs, faults = {}, {limit: [] for limit in limits}, {}
        for repeat in range(rounds):
            for limit in reversed(limits) if repeat % 2 else limits:
                runs[limit].append(trial(folder/f"clean-{limit}-{repeat}", templates, limit, reference))
        for limit in limits:
            faults[limit] = trial(folder/f"fault-{limit}", templates, limit, reference, bad=0)
        aggregate = {}
        for limit, trials in runs.items():
            samples = [metrics(t) for t in trials]
            aggregate[limit] = {k: median(s[k] for s in samples) for k in samples[0]}
            aggregate[limit]["symbols"] = [median(t["rows"][i]["end_ms"] for t in trials)
                                             for i in range(count)]
        return dict(logical=os.process_cpu_count() if hasattr(os, "process_cpu_count") else os.cpu_count(),
                    summary=aggregate, runs=runs, faults=faults)


if __name__ == "__main__":
    print(json.dumps(report()))
