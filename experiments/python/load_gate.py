"""PERF-01. Proposed synthetic admission experiment, never a deployment permit."""
from dataclasses import dataclass
from fractions import Fraction

MODES = ("control","B","A","AB")
# One block at each rotation. Compare only within a workload and terminal.
ORDER = tuple(tuple(MODES[i:]+MODES[:i]) for i in range(4))
MEMORY = 67108864
BUFFER = 33554432
BODY = 131072


@dataclass(frozen=True)
class Trial:
    ident: str
    mode: str
    workload: str
    wall_us: int
    cpu_us: int
    cores: int
    probe_us: tuple
    # handler keys and program names come from a separately frozen manifest.
    handlers: dict
    timer_us: tuple
    io_us: tuple
    delivery_us: tuple
    heartbeat_us: tuple
    memory: tuple  # synchronous per-program byte counters
    body_bytes: int
    buffer_bytes: int
    drain_us: int
    pending: int
    loss: int
    duplicate_money: int
    control_changed: bool | None
    clock_verified: bool
    reconciled: bool
    byte_budget_verified: bool


def tail(samples, percent):
    if not samples:
        return None
    if not 1 <= percent <= 100 or any(type(v) is not int or v<0 for v in samples):
        raise ValueError("Invalid sample")
    return sorted(samples)[(percent*len(samples)+99)//100-1]


def inspect_trial(row, control, programs, classes):
    """One compatible block, aggregate costs for the declared host."""
    fail, unknown, distributions = set(),set(),{}
    if (row.mode not in MODES[1:] or control.mode != "control" or not programs or not classes
            or len(set(programs)) != len(programs) or len(set(classes)) != len(classes)):
        raise ValueError("Invalid pairing or manifest")
    paired = ((row.workload,row.wall_us,row.cores)==(control.workload,control.wall_us,control.cores)
              and row.workload and row.ident!=control.ident)
    if not paired:
        unknown.add("control")
    for item in (row,control):
        if (min(item.wall_us,item.cores)<=0 or not 0<=item.cpu_us<=item.wall_us*item.cores
                or any(type(x) is not int or x<0 for x in (item.body_bytes,item.buffer_bytes,
                    item.pending,item.drain_us,item.loss,item.duplicate_money))):
            raise ValueError("Invalid counters")
        if type(item.control_changed) is not bool or item.reconciled is not True:
            unknown.add("evidence")
        if item.control_changed is True or item.loss or item.duplicate_money or item.pending:
            fail.add("integrity")
    delta = (Fraction(100*(row.cpu_us-control.cpu_us),row.wall_us*row.cores) if paired else None)
    if delta is not None and delta>=2:
        fail.add("cpu")
    def check(key,samples,percent,min_n,maximum,exclusive=None):
        value = tail(samples,percent)
        peak = max(samples,default=None)
        distributions[key] = (len(samples),value,peak)
        if peak is not None and peak > maximum:
            fail.add(key+":max")
        if len(samples)<min_n:
            unknown.add(key+":n")
        elif exclusive is not None and value>=exclusive:
            fail.add(key+":tail")
        return value
    probe = check("probe",row.probe_us,99,100,100000)
    base = check("base",control.probe_us,99,100,100000)
    if paired and min(len(row.probe_us),len(control.probe_us))>=100 and probe-base>5000:
        fail.add("probe:delta")
    if set(classes)!=set(row.handlers):
        unknown.add("classes")
    for key,values in row.handlers.items():
        check("handler:"+key,values,99,100,50000,1000)
    check("timer",row.timer_us,95,20,50000,5000)
    check("io",row.io_us,95,20,2000000)
    if row.clock_verified is True:
        check("delivery",row.delivery_us,95,20,30000000,10000001)
    else:
        unknown.add("delivery:clock")
    check("heartbeat",row.heartbeat_us,95,20,35000000,30000001)
    peak = None
    if not row.memory:
        unknown.add("memory")
    for sample in row.memory:
        if set(sample)!=set(programs):
            unknown.add("memory:roles")
        if any(type(x) is not int or x<0 for x in sample.values()):
            raise ValueError("Invalid memory sample")
        peak = max(peak or 0,sum(sample.values()))
        if peak>=MEMORY:
            fail.add("memory")
    if row.byte_budget_verified is not True:
        unknown.add("bytes")
    if row.body_bytes>BODY or row.buffer_bytes>BUFFER:
        fail.add("bytes")
    if row.pending or row.drain_us>60000000:
        fail.add("drain")
    return dict(status="fail" if fail else "incomplete" if unknown else "within_profile",
                failures=sorted(fail),missing=sorted(unknown),memory=peak,cpu_delta=delta,
                distributions=distributions)


def series(rounds, manifest, classes):
    """Check all four rotated blocks. No pooling of unlike tails or erasing failed trials."""
    rows = [r for block in rounds for r in block]
    incomplete = (tuple(tuple(r.mode for r in block) for block in rounds)!=ORDER
                  or len({r.ident for r in rows})!=16 or not all(r.ident for r in rows)
                  or len({(r.workload,r.wall_us,r.cores) for r in rows})!=1
                  or set(manifest)!=set(MODES[1:]))
    integrity = any(r.control_changed is True or r.loss or r.duplicate_money or r.pending for r in rows)
    results = {}
    for block in rounds:
        controls = [r for r in block if r.mode=="control"]
        if len(controls)!=1:
            continue
        control = controls[0]
        for r in block:
            if r.mode in MODES[1:] and r.mode in manifest and r.ident not in results:
                results[r.ident] = inspect_trial(r,control,manifest[r.mode],classes)
    states = {v["status"] for v in results.values()}
    return dict(status="fail" if integrity or "fail" in states else
                "incomplete" if incomplete or "incomplete" in states else "within_profile",
                incomplete=incomplete,results=results)
