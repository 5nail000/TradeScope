"""WARM-06. Reconstruct the global admission sequence from worker-local logs."""
import argparse
import json
from pathlib import Path

from stage_report import check, counters, inspect, read, references, samples, timing

TIERS=(3,1,2,0,2,3,1,3,0,2)
ORDER=sorted(range(10),key=lambda i:(TIERS[i],i))
SCENARIOS=("normal","temporary","absent","busy")
ALL=set(ORDER)
FAULTS=(2,0,1,3,0,2)


def audit(events,meta,*,departed=None):
    """Serial numbers assigned inside the exclusive section decide same-ms ties."""
    base=meta["warm"]
    active=set()
    ready=set()
    retired=set()
    retry=[0]*10
    history=[[] for i in ORDER]
    previous=base
    peak=0
    for expected,(seq,op,i,t,value) in enumerate(sorted(events),1):
        check(seq==expected and i in ALL and t>=previous,"Lost or reordered queue event")
        previous=t
        if op=="grant":
            check(len(active)<2 and t<base+12000,"Too many concurrent grants or late start")
            remaining=[r for r in ORDER if r not in ready and r not in retired]
            check(remaining,"Admission after completion")
            if meta["strategy"]==2:
                remaining=[r for r in remaining if ORDER.index(r)//2==ORDER.index(remaining[0])//2]
            allowed=[r for r in remaining if r not in active and retry[r]<=t]
            check(allowed and allowed[0]==i and ORDER.index(i)==value,"Priority, pair or retry violation")
            active.add(i)
            peak=max(peak,len(active))
            history[i].append(dict(granted=t))
        elif op=="reclaim":
            check(departed is not None and i in departed and departed[i]<=t
                  and i in active and value in ALL and value!=i,"Invalid reclaim")
            active.remove(i)
            retired.add(i)
            history[i][-1].update(reclaimed=t,observer=value)
        else:
            check(op=="release" and i in active,"Release without grant")
            active.remove(i)
            if value==-2:
                ready.add(i)
            else:
                check(i==meta["blocked"] and meta["fault"] in (1,2),"Unexpected retry")
                retry[i]=value
            history[i][-1].update(released=t,retry=value)
    check(not active and peak==2 and retired==set(departed or {}),"Orphan grant or no double admission")
    return history,ready


def validate_worker(rows,role,meta,history,ready,ref):
    base=meta["warm"]
    name=meta["symbols"][role]
    rank=ORDER.index(role)
    level=TIERS[role]
    check(rows and rows[0][:3]==["ready",str(role),name] and int(rows[0][3])<base and
          list(map(int,rows[0][5:]))==[meta["strategy"],rank,level],"Worker profile mismatch")
    check(rows[-1][:2]==["stop",str(ready).lower()] and rows[-1][3:]==[str(len(history)),"0"],
          "Stop state disagrees")
    fault=meta["fault"] if role==meta["blocked"] else 0
    attempts=[list(map(int,r[1:])) for r in rows if r[0]=="attempt"]
    injected=[list(map(int,r[1:])) for r in rows if r[0]=="injected"]
    stalls=[list(map(int,r[1:])) for r in rows if r[0]=="busy"]
    check(len(attempts)==len(history),"Attempt discrepancy")
    expected_failures=[]
    for n,(event,attempt) in enumerate(zip(history,attempts),1):
        idx,t=attempt
        check(idx==n and event["granted"]<=t<=event["released"],"Read outside grant")
        fail=fault==2 or (fault==1 and t<base+5000)
        if fail:
            expected_failures.append(attempt)
            check(event["retry"]>=t+1000*min(30,2**(n-1)),"Retry too early")
        else:
            check(event["retry"]==-2 and n==len(history),"Missing success")
    check(injected==expected_failures,"Fault simulation mismatch")
    if fault in (1,2):
        check(len(injected)==(3 if fault==1 else 4),"Unexpected number of injected failures")
    if fault==3:
        check(len(stalls)==1 and attempts and stalls[0][0]==attempts[0][1] and
              3900<=stalls[0][1]-stalls[0][0]<=6000,"Invalid blocking period")
    else:
        check(not stalls,"Unexpected block")
    clean=[r for r in rows if r[0] not in ("grant","release","attempt","injected","busy")]
    result=dict(name=name,rank=rank,level=level,attempts=len(history),ready=None,first_tick=None,
                grants=[[(a["granted"]-base),(a["released"]-base)] for a in history])
    if not ready:
        check(len(clean)==3 and clean[1][0]=="timeout" and int(clean[1][1])>=base+12000,
              "Unexplained missing coverage")
        return result
    verified=inspect(clean,role,meta,ref,priority=(rank,level),attempts=len(history))
    last=history[-1]
    check(last["granted"]<=verified["start"]+base<=verified["warm_end"]+base<=last["released"]
          <=base+verified["ready"],"Warm-up not contained in its slot")
    result.update(verified)
    return result


def trial(path,refs):
    m=timing(path)
    block=m["block"]
    check(1<=block<=6 and m["strategy"] in (2,3) and m["fault"]==FAULTS[block-1]
          and m["blocked"]==(3 if block<=3 else 8) and m["symbols"]==list(refs),"Wrong setup")
    logs=[read(path/f"worker_{i}.tsv") for i in range(10)]
    events=[]
    for i,rows in enumerate(logs):
        for r in rows:
            if r[0] in ("grant","release"):
                seq,role,t,value=map(int,r[1:])
                check(r[0]=="grant" or role==i,"Another worker released slot")
                events.append((seq,r[0],role,t,value))
    history,ready=audit(events,m)
    lanes=[validate_worker(logs[i],i,m,history[i],i in ready,refs[m["symbols"][i]]) for i in ORDER]
    available=[l for l in lanes if l["ready"] is not None]
    other=[l for l in available if l["name"]!=m["symbols"][m["blocked"]]]
    check(available and len({r[0][4] for r in logs})==1,"Missing coverage or inconsistent build")
    result=dict(block=block,mode="C" if m["strategy"]==2 else "D",case=SCENARIOS[m["fault"]],
                target=m["symbols"][m["blocked"]],build=int(logs[0][0][4]),start=m["start"],
                lanes=lanes,count=len(ready),by2=sum(l["ready"]<=2000 for l in available),
                healthy=max(l["ready"] for l in other) if len(other)==9 else None,
                full=max(l["ready"] for l in available) if len(ready)==10 else None,
                first_data=max(l["first_tick"] for l in available) if len(ready)==10 else None,
                max_gap=max(l["max_gap"] for l in available),ticks=sum(l["ticks"] for l in available),
                **counters(samples(path),m["warm"]))
    return result


def analyze(control,paths):
    refs=references(control)
    trials=sorted([trial(p,refs) for p in paths],key=lambda t:t["start"])
    check([(t["block"],t["mode"]) for t in trials]==
          [(i,m) for i in range(1,7) for m in ("CD" if i%2 else "DC")],"Missing or reordered trial")
    check(len({(t["cores"],t["build"]) for t in trials})==1,"Configuration changed")
    for t in trials:
        del t["start"]
    return dict(trials=trials,streams=sum(t["count"] for t in trials),ticks=sum(t["ticks"] for t in trials))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("control",type=Path)
    cli.add_argument("runs",nargs="+",type=Path)
    cli.add_argument("--full",action="store_true")
    args=cli.parse_args()
    result=analyze(args.control,args.runs)
    if not args.full:
        for t in result["trials"]:
            del t["lanes"]
    print(json.dumps(result,indent=2))
