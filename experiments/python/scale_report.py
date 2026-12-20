"""LOAD-03: ten chart workers, fixed archive, process-wide CPU and memory."""
import argparse
import csv
import json
from math import ceil
from pathlib import Path
from statistics import mean

from warm_compare import FIRST, LAST, check

INTERVALS=(250,1000,1000,250)
MIB=2**20


def samples(folder):
    with (folder/"process.tsv").open(encoding="utf-8-sig",newline="") as src:
        reader=csv.reader(src,delimiter="\t")
        # In the first bare trace only the column labels were concatenated.
        check("".join(next(reader))=="clockcorescpu_ticksworking_bytesprivate_bytes","Invalid counter header")
        rows=[tuple(map(int,r)) for r in reader]
    check(len(rows)>1 and all(len(r)==5 and r[1]==rows[0][1]>0 and min(r[3:])>0 for r in rows),
          "Invalid counters")
    check(all(0<b[0]-a[0]<=1500 and b[2]>=a[2] for a,b in zip(rows,rows[1:])),
          "Counter discontinuity")
    return rows


def cpu(a,b):
    # TotalProcessorTime.Ticks is in 100 ns units. Environment.TickCount64 is in ms.
    return (b[2]-a[2])/(100*(b[0]-a[0])*a[1])


def summarize(rows,lo,hi):
    selection=[r for r in rows if lo<=r[0]<=hi]
    check(len(selection)>=2 and selection[0][0]-lo<1000 and hi-selection[-1][0]<1000,
          "Insufficient coverage")
    a,b=selection[0],selection[-1]
    result=dict(cpu_pct=round(cpu(a,b),5),span_ms=b[0]-a[0],count=len(selection),cores=a[1],
                peak_sample_pct=round(max(cpu(x,y) for x,y in zip(selection,selection[1:])),4),
                max_gap_ms=max(y[0]-x[0] for x,y in zip(selection,selection[1:])))
    for k,index in (("ram",3),("private",4)):
        v=[r[index]/MIB for r in selection]
        result[k+"_mib"]=round(mean(v),3)
        result[k+"_peak_mib"]=round(max(v),3)
    return result


def percentile(values,p=.95):
    return sorted(values)[ceil(len(values)*p)-1]


def inspect_worker(rows,role,symbol,epoch):
    check(rows and rows[0][:3]==["ready",str(role),symbol] and rows[-1][:2]==["stop","true"],
          f"Incomplete worker {role}")
    check(int(rows[-1][3])==1 and int(rows[-1][4])==0,"Warm retry or read failure")
    data={i:[] for i in range(-1,4)}
    windows={i:[] for i in data}
    pending=[]
    phase=-1
    running=True
    for r in rows[1:-1]:
        tag=r[0]
        if tag=="begin":
            check(not pending and phase<3 and (phase==-1 or not running),"Overlapping phases")
            phase+=1
            check(int(r[1])==phase and int(r[2])==INTERVALS[phase],"Wrong schedule")
            running=True
        elif tag=="tick":
            check(running and int(r[1])==phase,"Unexpected tick")
            pending.append(tuple(r[2:]))
        elif tag=="window":
            i,clock,left,right,n,err,read,work,gap,memory,end=map(int,r[1:])
            check(i==phase and running and err==0 and n==len(pending),"Read discrepancy")
            prev=windows[i][-1] if windows[i] else None
            check(left==(FIRST if prev is None else prev["right"]+1) and left<=right<=LAST,
                  "Noncontiguous coverage")
            check(gap==(clock-prev["clock"] if prev else 0) and end>=clock and work>=read>=0,
                  "Invalid timing")
            if i>=0:
                delta=clock-(epoch+i*64000)
                check(0<=delta<64000 and right==min(LAST,FIRST+5*delta),"Wrong replay speed")
            check(all(left<=int(t[0])<=right for t in pending),"Tick outside requested range")
            data[i].extend(pending)
            pending=[]
            windows[i].append(dict(clock=clock,right=right,work=work,gap=gap,memory=memory,end=end))
        elif tag=="end":
            check(not pending and phase>=0 and int(r[1])==phase and running,"Unexpected end")
            running=False
        else:
            raise ValueError(f"Unexpected event {tag}")
    ref=data[-1]
    check(not running and phase==3 and not pending and ref and len(windows[-1])==1,
          "Incomplete reference")
    check(all(int(a[0])<=int(b[0]) for a,b in zip(ref,ref[1:])),"Unordered reference")
    for i in data:
        check(windows[i] and windows[i][-1]["right"]==LAST and data[i]==ref,
              f"{symbol}: ticks or coverage differ in phase {i}")
    return dict(symbol=symbol,build=int(rows[0][4]),ticks=len(ref),windows=windows,
                removed=int(rows[-1][2]))


def worker(folder,role,symbol,epoch):
    with (folder/f"worker_{role}.tsv").open(encoding="utf-8-sig",newline="") as f:
        return inspect_worker(list(csv.reader(f,delimiter="\t")),role,symbol,epoch)


def timing(folder):
    return json.loads((folder/"timing.json").read_text(encoding="utf-8-sig"))


def report(before,active):
    control,meta=timing(before),timing(active)
    check(control["mode"]=="Bare" and meta["mode"]=="Active" and control["symbols"]==meta["symbols"]
          and len(set(meta["symbols"]))==len(meta["symbols"])==10,"Different sets of charts")
    epoch=meta["epoch"]
    workers=[worker(active,i,s,epoch) for i,s in enumerate(meta["symbols"])]
    check(len({w["build"] for w in workers})==1,"Build mismatch")
    rows=samples(active)
    base=samples(before)
    check(rows[0][1]==base[0][1],"Changed processor count")
    pre=summarize(base,control["bare"],control["bare"]+60000)
    post=summarize(rows,meta["bare"],meta["bare"]+60000)
    check(max(w["removed"] for w in workers)<=meta["removed"]<meta["bare"],"Not unloaded")
    warm=[w["windows"][-1][0] for w in workers]
    warm_start=min(w["clock"] for w in warm)
    warm_end=max(w["end"] for w in warm)
    check(meta["warm"]<=warm_start<=warm_end<epoch,"Bad warm-up boundaries")
    warm_stats=summarize(rows,meta["warm"]-300,warm_end+300)
    warm_stats.update(span_workers_ms=warm_end-warm_start,
                      min_work_ms=min(w["work"] for w in warm)/1000,
                      max_work_ms=max(w["work"] for w in warm)/1000,
                      mql_sum_mb=sum(w["memory"] for w in warm))
    phases=[]
    for i,interval in enumerate(INTERVALS):
        start=epoch+64000*i
        phase=summarize(rows,start+1000,start+59000)
        calls=[r for w in workers for r in w["windows"][i]]
        gaps=[r["gap"] for r in calls if r["gap"]]
        check(gaps and interval*.85<=mean(gaps)<=interval*1.15,"Wrong timer cadence")
        phase.update(interval=interval,calls=len(calls),work_p95_us=percentile([c["work"] for c in calls]),
                     work_max_us=max(c["work"] for c in calls),gap_p95_ms=percentile(gaps),
                     gap_max_ms=max(gaps),mql_sum_max_mb=sum(max(c["memory"] for c in w["windows"][i])
                                                         for w in workers))
        phases.append(phase)
    combined={}
    for interval in sorted(set(INTERVALS)):
        selected=[p for p in phases if p["interval"]==interval]
        agg={k:round(mean(p[k] for p in selected),5) for k in ("cpu_pct","ram_mib","private_mib")}
        for label,ref in (("pre",pre),("post",post)):
            agg[label+"_cpu_pp"]=round(agg["cpu_pct"]-ref["cpu_pct"],5)
            agg[label+"_ram_mib"]=round(agg["ram_mib"]-ref["ram_mib"],3)
            agg[label+"_private_mib"]=round(agg["private_mib"]-ref["private_mib"],3)
        combined[interval]=agg
    return dict(build=workers[0]["build"],ticks={w["symbol"]:w["ticks"] for w in workers},
                total_ticks=sum(w["ticks"] for w in workers),pre=pre,
                loaded=summarize(rows,meta["warm"]-16000,meta["warm"]-1000),
                warm=warm_stats,phases=phases,post=post,combined=combined)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("before",type=Path)
    cli.add_argument("active",type=Path)
    args=cli.parse_args()
    print(json.dumps(report(args.before,args.active),indent=2))
