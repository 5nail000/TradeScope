"""WARM-05. Compare nine isolated MT5 restarts against the LOAD-03 reference."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median

from scale_report import FIRST, LAST, check, samples, summarize, timing, cpu, percentile, worker

NAMES=("A","B","C")


def read(path):
    with path.open(encoding="utf-8-sig",newline="") as src:
        return list(csv.reader(src,delimiter="\t"))


def references(folder):
    meta=timing(folder)
    check(meta["mode"]=="Active" and len(set(meta["symbols"]))==10,"Expected LOAD-03")
    result={}
    for i,name in enumerate(meta["symbols"]):
        worker(folder,i,name,meta["epoch"])
        result[name]=[r[2:] for r in read(folder/f"worker_{i}.tsv") if r[:2]==["tick","-1"]]
    return result


def inspect(rows,role,meta,ref,*,priority=None,attempts=1):
    name=meta["symbols"][role]
    rank=(role-meta["rotation"])%10 if priority is None else priority[0]
    base=meta["warm"]
    check(rows and rows[0][:3]==["ready",str(role),name] and int(rows[0][3])<base,
          "Unready or wrong symbol")
    schedule=[meta["strategy"],rank] if priority is None else [meta["strategy"],*priority]
    check(list(map(int,rows[0][5:]))==schedule,"Wrong schedule")
    check(rows[-1][:2]==["stop","true"] and rows[-1][3:]==[str(attempts),"0"],"Unexpected attempts or read error")
    phase=-1
    pending=[]
    streams={-1:[],0:[]}
    windows={-1:[],0:[]}
    origin=None
    for r in rows[1:-1]:
        if r[0]=="capture":
            check(phase==-1 and len(windows[-1])==1 and not pending and int(r[1])==base,
                  "Invalid capture boundary")
            origin=int(r[2])
            check(origin>=windows[-1][0][-1],"Capture before warm-up")
            phase=0
        elif r[0]=="tick":
            check(int(r[1])==phase,"Unexpected tick")
            pending.append(r[2:])
        elif r[0]=="window":
            i,clock,left,right,n,err,read_us,work,gap,memory,end=map(int,r[1:])
            check(i==phase and clock>=base and end>=clock and work>=read_us>=0,"Timing mismatch")
            prev=windows[i][-1] if windows[i] else None
            check(left==(FIRST if prev is None else prev[2]+1) and left<=right<=LAST,
                  "Noncontiguous window")
            check(n==len(pending) and not err and all(left<=int(t[0])<=right for t in pending),
                  "Read discrepancy")
            if phase==0:
                check(right==min(LAST,FIRST+(clock-origin)*20) and clock>=origin,
                      "Wrong replay rate")
                check((not prev and gap==0) or (prev and gap==clock-prev[0]>0),"Timer mismatch")
            windows[i].append((clock,gap,right,n,work,end))
            streams[i].extend(pending)
            pending=[]
        else:
            raise ValueError("Disconnect or unexpected row")
    check(not pending and phase==0 and len(windows[0])>=3 and ref,"Incomplete capture")
    for mode in (-1,0):
        check(windows[mode][-1][2]==LAST and streams[mode]==ref,"Archive or replay mismatch")
    initial=windows[-1][0]
    target=base+(rank*500 if meta["strategy"]==1 else 0)
    check(initial[0]>=target,"Started before release")
    runs=windows[0]
    gaps=[w[1] for w in runs[1:]]
    return dict(name=name,rank=rank,build=int(rows[0][4]),ticks=len(ref),start=initial[0]-base,
                warm_end=initial[5]-base,ready=origin-base,first_tick=next(w[5]-base for w in runs if w[3]),
                first_gap=gaps[0],max_gap=max(gaps),later_max=max(gaps[1:]),
                gaps_1s=sum(g>=1000 for g in gaps),p95_gap=percentile(gaps),
                max_work_us=max(w[4] for w in runs),last=runs[-1][5]-base)


def check_pairs(lanes):
    for k in range(2,10,2):
        check(min(r["start"] for r in lanes[k:k+2])>=max(r["warm_end"] for r in lanes[k-2:k]),
              "Pair started before previous pair finished")


def counters(rows,base):
    # Same 8 seconds for all policies. Peak averaged over a full second avoids tiny samples.
    region=[p for p in rows if base<=p[0]<=base+8000]
    check(region and region[0][0]-base<250 and region[-1][0]>=base+7750,"Incomplete counters")
    check(max(b[0]-a[0] for a,b in zip(region,region[1:]))<300,"Process sampling gap")
    peaks=[]
    for j,a in enumerate(region):
        b=next((x for x in region[j+1:] if x[0]-a[0]>=1000),None)
        if b:
            peaks.append(cpu(a,b))
    idle=summarize(rows,base-5500,base-500)
    hot=summarize(rows,base,base+8000)
    return dict(cpu=hot["cpu_pct"],peak=round(max(peaks),3),ram=hot["ram_peak_mib"],
                ram_delta=round(hot["ram_peak_mib"]-idle["ram_mib"],3),
                private=hot["private_peak_mib"],cores=hot["cores"])


def trial(folder,ref):
    meta=timing(folder)
    check(meta["symbols"]==list(ref) and meta["strategy"] in range(3) and meta["block"] in (1,2,3)
          and meta["rotation"]==3*(meta["block"]-1),"Wrong test configuration")
    lanes=sorted([inspect(read(folder/f"worker_{i}.tsv"),i,meta,ref[s])
                  for i,s in enumerate(meta["symbols"])],key=lambda lane:lane["rank"])
    policy=NAMES[meta["strategy"]]
    if policy=="C":
        check_pairs(lanes)
    check(len({l["build"] for l in lanes})==1,"Build mismatch")
    first=min(l["ready"] for l in lanes)
    last=max(l["ready"] for l in lanes)
    check(last<=8000,"Extend common measurement interval for all runs")
    return dict(block=meta["block"],mode=policy,build=lanes[0]["build"],start=meta["start"],
                first=first,all_ready=last,all_data=max(l["first_tick"] for l in lanes),
                half=sorted(l["ready"] for l in lanes)[4],gap=max(l["max_gap"] for l in lanes),
                later=max(l["later_max"] for l in lanes),slow=sum(l["gaps_1s"] for l in lanes),
                lanes=lanes,**counters(samples(folder),meta["warm"]))


def aggregate(trials):
    ordered=sorted(trials,key=lambda t:t["start"])
    check([(t["block"],t["mode"]) for t in ordered]==
          [(i+1,NAMES[(i+j)%3]) for i in range(3) for j in range(3)],"Incomplete balanced series")
    check(len({(t["build"],t["cores"]) for t in ordered})==1,"Environment changed")
    result={}
    for m in NAMES:
        group=[t for t in ordered if t["mode"]==m]
        result[m]={key:median(t[key] for t in group) for key in
                   ("first","half","all_ready","all_data","cpu","peak","ram","ram_delta","private")}
        result[m].update(max_gap=max(t["gap"] for t in group),later_max=max(t["later"] for t in group),
                         gaps_1s=sum(t["slow"] for t in group))
    return result


def analyze(control,folders):
    ref=references(control)
    trials=[trial(f,ref) for f in folders]
    summary=aggregate(trials)
    for t in trials:
        del t["start"]
    return dict(summary=summary,trials=trials,per_run=sum(map(len,ref.values())))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("control",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    cli.add_argument("--full",action="store_true")
    args=cli.parse_args()
    result=analyze(args.control,args.runs)
    print(json.dumps(result if args.full else result["summary"],indent=2))
