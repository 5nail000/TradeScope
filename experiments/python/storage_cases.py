"""Two local SQLite profiles over the same deterministic, hourly synthetic workload."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal as D
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from basket_cases import run, trade
from basket_lab import Frame, Quote
from basket_restart import Journal
from restart_cases import plan
from segment_journal import SegmentJournal


def generated(n):
    if n < 12:
        raise ValueError("Too few marks")
    for i in range(n):
        ms = 1000*i
        bid = D(100)+D((i*37)%201-100)/100
        ask = bid+D("0.02")
        events = ()
        if not i:
            buy, sell = ask,bid
            events = (trade("a","long","BUY","1",ask,fee="-1"),
                      trade("b","short","SELL","1",bid,fee="-1"))
        if i==n//3:
            add = ask
            events = (trade("c","added","BUY","2",ask),)
        if i==n//2:
            events = (trade("d","long","SELL","0.4",bid,profit=(bid-buy)*40,
                            actor="Manager",magic=77,fee="-0.5"),)
        if i==n-1:
            events = (trade("e","long","SELL","0.6",bid,profit=(bid-buy)*60),
                      trade("f","added","SELL","2",bid,profit=(bid-add)*200),
                      trade("g","short","BUY","1",ask,profit=(sell-ask)*100))
        yield Frame(ms,{"X":Quote(ms,bid,ask)},events)


def measure(cls,path,rows,step,reference):
    with closing(cls(path)) as j:
        j.record(rows)
    full = plan(rows)
    sizes = []
    elapsed = []
    for stop in range(step,len(rows)+1,step):
        with closing(cls(path)) as j:
            now = perf_counter_ns()
            part = j.resume(replace(full,entries=full.entries[:stop]),save=True)
            elapsed.append((perf_counter_ns()-now)//1000)
            if (part.restored,part.applied)!=(stop-step,step):
                raise AssertionError("Skipped a checkpoint")
            query = ("SELECT length(core) FROM heads WHERE head=?" if cls is SegmentJournal
                     else "SELECT length(body) FROM snapshots WHERE head=?")
            sizes.append(j.db.execute(query,(part.head,)).fetchone()[0])
    with closing(cls(path)) as j:
        now = perf_counter_ns()
        result = j.resume(full)
        read_us = (perf_counter_ns()-now)//1000
        if result.applied or result.report!=reference or part.report!=reference:
            raise AssertionError("Non-equivalent report")
        blocks = j.db.execute("SELECT SUM(length(body)) FROM blocks").fetchone()[0] if cls is SegmentJournal else 0
        raw = j.db.execute("SELECT SUM(length(body)) FROM frames").fetchone()[0]
    return dict(sizes=sizes,checkpoint_bytes=sum(sizes),blocks_bytes=blocks,
                combined_bytes=sum(sizes)+blocks, raw_bytes=raw, database_bytes=path.stat().st_size,
                total_resume_write_us=sum(elapsed), final_resume_us=read_us)


def compare(n=3600,step=300):
    if step<=0 or n%step:
        raise ValueError("Expected complete intervals")
    rows = list(generated(n))
    reference = run(rows)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        base = measure(Journal,root/"whole.db",rows,step,reference)
        split = measure(SegmentJournal,root/"split.db",rows,step,reference)
    return dict(synthetic=True, frames=n, checkpoints=n//step, step=step,
                final=reference["timeline"][-1]["total"], drawdown=reference["portfolio"]["drawdown"],
                whole=base, segmented=split)


if __name__=="__main__":
    print(json.dumps(compare(),default=str,indent=2))
