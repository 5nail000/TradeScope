"""TICKS-15. Isolated offline timings for the synthetic package path."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns

from stage_report import check
from tick_anchor_store import confirm, load, provision
from tick_anchors_report import start
from tick_package import recover, stage_batch
from tick_recovery import FIRST, LAST, Source, connect, encode
from tick_versions import observe, sealed_view

SIZES = (1, 9, 33)
PHASES = ("stage", "recover", "retry")
TICKS = 512


def inputs():
    rows = tuple((FIRST + (LAST-FIRST)*i//(TICKS-1), "100", "101", "0", "6", "0", "0")
                 for i in range(TICKS))
    i = TICKS//3
    changed = rows[:i] + (rows[i][:4]+("4", "0", "0"),) + rows[i+1:]
    return tuple(Source(0, "S", "A"*64, r, r) for r in (rows, changed))


def peak_bytes():
    if sys.platform != "win32":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    import ctypes as c
    from ctypes import wintypes as w

    class Counters(c.Structure):
        _fields_ = [("size", w.DWORD), ("faults", w.DWORD), ("peak", c.c_size_t),
                    ("rest", c.c_size_t * 7)]

    counters = Counters()
    counters.size = c.sizeof(counters)
    current = c.WinDLL("kernel32").GetCurrentProcess
    current.restype = w.HANDLE
    info = c.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    info.argtypes = [w.HANDLE, c.POINTER(Counters), w.DWORD]
    info.restype = w.BOOL
    if not info(current(), c.byref(counters), counters.size):
        raise c.WinError(c.get_last_error())
    return counters.peak


def measure(phase, files):
    # Imports and input preparation are deliberately outside the operation.
    if phase == "stage":
        a, b = inputs()
        old = load(files[2])
    before = peak_bytes()
    wall = perf_counter_ns()
    cpu = process_time_ns()
    if phase == "stage":
        head = stage_batch(files[2], (*files[:2], a), old, (b, a))
        check(head.pending and head.pending.count == old.anchor.count+2, "Reservation mismatch")
    else:
        status = recover(*files, defer_verdict=phase == "deferred", shared=phase == "shared")
        check(status == {"recover": "recovered", "deferred": "recovered", "shared": "recovered",
                         "retry": "already_confirmed"}[phase], "Wrong result")
    cpu = process_time_ns()-cpu
    wall = perf_counter_ns()-wall
    return dict(wall_ms=wall/1e6, cpu_ms=cpu/1e6, prior_peak=before, peak=peak_bytes())


def run_phase(phase, files):
    launched = perf_counter_ns()
    result = subprocess.run([sys.executable, "-B", Path(__file__).resolve(), phase, *files],
                            text=True, capture_output=True, timeout=90, check=True)
    values = json.loads(result.stdout)
    values["startup_ms"] = (values.pop("ready_ns") - launched)/1e6
    check(values["startup_ms"] >= 0 and values["peak"] >= values["prior_peak"] > 0,
          "Incompatible clocks or memory counters")
    return values


def clone(files, folder):
    folder.mkdir()
    return tuple(Path(shutil.copyfile(p, folder/p.name)) for p in files)


def prepare(folder, sizes):
    """Reuse exact closed file images. Building the prefix isn't part of a timed phase."""
    check(sizes and tuple(sorted(set(sizes))) == sizes and all(n >= 1 and n % 2 for n in sizes),
          "Expected increasing odd prefix lengths")
    a, b = inputs()
    journal = start(folder, "local", a)
    store = folder/"proof.sqlite"
    current = provision(store, journal)
    first = current.anchor.seal
    fixtures = {}
    for n in sizes:
        for _ in range((n-current.anchor.count)//2):
            observe(*journal[:2], b)
            observe(*journal)
        current = confirm(store, journal, current)
        check(current.anchor.count == n, "Fixture length mismatch")
        fixtures[n] = clone((*journal[:2], store), folder/f"prefix-{n}")
    return first, fixtures


def verify(files, count, first, *, sources=None):
    """Independent expected bodies and hashes, including duplicate returns to A."""
    path, mark, store = files
    a, b = inputs() if sources is None else sources
    bodies = (encode(a.rows), encode(b.rows))
    expected = first
    with closing(connect(path)) as db:
        records = db.execute("SELECT n,body,seal FROM arrivals ORDER BY n").fetchall()
    check(len(records) == count, "Missing arrivals")
    for n, row in enumerate(records, 1):
        body = bodies[(n-1) % 2]
        if n != 1:
            expected = sha256(expected+n.to_bytes(8, "big")+body.encode()).digest()
        check(row == (n, body, expected), "Wrong history")
    head = load(store)
    check(head.pending is None and (head.anchor.count, head.anchor.seal) == (count, expected),
          "Wrong confirmation")
    _, verdict, _ = sealed_view(path, mark, a)
    i = TICKS//3
    stamp = a.rows[i][0]
    check(verdict["status"] == "conflict" and verdict["full_ticks"] is None
          and verdict["confirmed"] == stamp-1
          and verdict["conflicts"] == {stamp: {(a.rows[i],), (b.rows[i],)}}, "False coverage")


def trial(folder, fixture, prefix, first):
    files = clone(fixture, folder)
    size_before = sum(p.stat().st_size for p in files)
    data = {"stage": run_phase("stage", files)}
    with closing(connect(files[2])) as db:
        packet = db.execute("SELECT length(body) FROM package").fetchone()[0]
    data["recover"] = run_phase("recover", files)
    saved = [p.read_bytes() for p in files]
    data["retry"] = run_phase("retry", files)
    check(saved == [p.read_bytes() for p in files], "Retry wrote files")
    verify(files, prefix+2, first)
    return dict(prefix=prefix, before=size_before, sizes=list(map(len, saved)), packet=packet,
                phases=data)


def summarize(rows):
    results = {}
    for prefix in sorted({r["prefix"] for r in rows}):
        subset = [r for r in rows if r["prefix"] == prefix]
        item = {k: subset[0][k] for k in ("before", "sizes", "packet")}
        check(all(all(r[k] == item[k] for k in item) for r in subset), "Unstable file sizes")
        for phase in PHASES:
            samples = [r["phases"][phase] for r in subset]
            times = [s["wall_ms"] for s in samples]
            item[phase] = {k: round(median(s[k] for s in samples), 3) for k in samples[0]}
            item[phase]["range_ms"] = [round(min(times), 3), round(max(times), 3)]
        results[prefix] = item
    return results


def profile(sizes=SIZES, rounds=3):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        first, fixtures = prepare(folder, sizes)
        rows = []
        for i in range(rounds):
            k = i % len(sizes)
            for n in sizes[k:] + sizes[:k]:
                rows.append(trial(folder/f"run-{i}-{n}", fixtures[n], n, first))
        return dict(ticks=TICKS, rounds=rounds, results=summarize(rows), samples=rows)


def trace_reads(deferred=False, shared=False):
    """Separate control for read amplification. Never include these runs in timings."""
    from collections import Counter
    import sqlite3
    from unittest.mock import patch

    original = sqlite3.connect
    counts = Counter()

    def trace(statement):
        sql = " ".join(statement.upper().split())
        if sql == "PRAGMA INTEGRITY_CHECK":
            counts["integrity"] += 1
        elif sql == "SELECT SEQ,BODY,HASH FROM PAGES ORDER BY SEQ":
            counts["pages"] += 1
        elif sql == "SELECT N,BODY,SEAL FROM ARRIVALS ORDER BY N":
            counts["arrivals"] += 1

    def traced(*args, **kwargs):
        db = original(*args, **kwargs)
        db.set_trace_callback(trace)
        return db

    with TemporaryDirectory() as tmp:
        first, fixtures = prepare(Path(tmp), (1,))
        files = fixtures[1]
        a, b = inputs()
        old = load(files[2])
        report = {}
        with patch.object(sqlite3, "connect", traced):
            for phase in PHASES:
                counts.clear()
                if phase == "stage":
                    stage_batch(files[2], (*files[:2], a), old, (b, a))
                else:
                    status = recover(*files, defer_verdict=deferred, shared=shared)
                    check(status == ("recovered" if phase == "recover" else "already_confirmed"),
                          "Unexpected control outcome")
                report[phase] = dict(counts)
        verify(files, 3, first)
        return report


if __name__ == "__main__":
    ready = perf_counter_ns()
    if len(sys.argv) == 1:
        print(json.dumps(profile()))
    elif sys.argv[1:] == ["--trace"]:
        print(json.dumps(trace_reads()))
    else:
        metrics = measure(sys.argv[1], tuple(map(Path, sys.argv[2:])))
        print(json.dumps(dict(ready_ns=ready, **metrics)))
